"""Amicus as the OAuth authorization server for its own MCP server.

Hosted apps such as claude.ai connect this way instead of with an agent key.
Ported from Praystill's `services/oauth`, with one change: the person chooses
the Entity a connection may reach when they approve it.

- **Requests.** `GET /oauth/authorize` stores a checked request as `pending` for
  10 minutes, bound by a cookie to the browser that started it.
- **Consent.** The person answers once, in the app: the first answer wins.
  Approving stores the digest of a one-time code, good for 60 seconds.
- **Codes.** Redeeming is one conditional update, so a code is spent from then
  on, whatever the checks find. When they pass, the same transaction makes the
  connection, an `agent_keys` row. A code presented again revokes the
  connection it made, since a replayed code means it leaked.
- **Refresh.** Rotates both tokens on the same row. Access tokens last an hour,
  refresh tokens 90 days from their last use. Presenting a replaced refresh
  token revokes the connection.
- **Races.** Within `RACE_WINDOW` a repeated code or refresh token is refused
  without revoking: it is the app's own second request running at once.
- **Limits.** Authorize needs no sign-in and makes an outbound fetch, so it is
  capped for everyone; approvals are capped per person.

A connection then acts as an agent key does: the Entity's agent settings, the
allowlist and revoking all apply. Tokens and codes are stored only as digests,
and errors never quote what was sent.
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit
from amicus.config import Settings
from amicus.models import AgentKey, OAuthRequest, User
from amicus.repositories import ledger as repo
from amicus.services.agent_keys import CONNECTION_PREFIX, digest, user_allowed
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.oauth_metadata import ClientMetadata

SCOPE = "mcp"
REQUEST_LIFETIME = timedelta(minutes=10)
CODE_LIFETIME = timedelta(seconds=60)
ACCESS_TOKEN_LIFETIME = timedelta(hours=1)
REFRESH_TOKEN_LIFETIME = timedelta(days=90)
APPROVALS_PER_HOUR = 10
REQUESTS_PER_HOUR = 300
RACE_WINDOW = timedelta(seconds=10)
# Each new request deletes the ones this long past their expiry.
PRUNE_AFTER = timedelta(days=1)


def issuer(config: Settings) -> str:
    """The configured origin, never the request's `Host`."""
    return config.browser_origin.rstrip("/")


def resource(config: Settings) -> str:
    """The protected resource, the MCP server (RFC 8707)."""
    return issuer(config) + "/mcp"


def is_our_resource(value: str | None, config: Settings) -> bool:
    return value is None or value.rstrip("/") == resource(config)


def is_our_scope(value: str | None) -> bool:
    return value is None or not set(value.split()) - {SCOPE}


class OAuthError(Exception):
    """An RFC 6749 token error: its code, with a fixed description."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(description)
        self.error, self.description = error, description


def _invalid_grant() -> OAuthError:
    return OAuthError("invalid_grant", "The grant is invalid, expired or used.")


@dataclass(frozen=True)
class TokenSet:
    access_token: str
    refresh_token: str
    expires_in: int = int(ACCESS_TOKEN_LIFETIME.total_seconds())


def _new_tokens() -> TokenSet:
    return TokenSet(
        CONNECTION_PREFIX + secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    )


def pkce_matches(verifier: str, challenge: str) -> bool:
    """RFC 7636 S256: `BASE64URL(SHA256(verifier)) == challenge`."""
    if not 43 <= len(verifier) <= 128:
        return False
    hashed = hashlib.sha256(verifier.encode()).digest()
    expected = base64.urlsafe_b64encode(hashed).rstrip(b"=")
    return hmac.compare_digest(expected, challenge.encode())


async def too_many_requests(session: AsyncSession) -> bool:
    """Whether everyone's authorize requests this hour have reached the cap."""
    recent = await session.scalar(
        select(func.count()).where(
            OAuthRequest.created_at > func.now() - timedelta(hours=1)
        )
    )
    return (recent or 0) >= REQUESTS_PER_HOUR


async def begin_request(
    session: AsyncSession,
    client: ClientMetadata,
    *,
    redirect_uri: str,
    code_challenge: str,
    state: str | None,
) -> tuple[uuid.UUID, str]:
    """Store a checked request; return its ID and the browser's binding."""
    binding, request_id = secrets.token_urlsafe(32), uuid.uuid4()
    await session.execute(
        delete(OAuthRequest).where(OAuthRequest.expires_at < func.now() - PRUNE_AFTER)
    )
    session.add(
        OAuthRequest(
            id=request_id,
            client_id=client.client_id,
            client_name=client.client_name,
            client_host=client.host,
            redirect_uri=redirect_uri,
            loopback=client.loopback,
            code_challenge=code_challenge,
            state=state,
            binding_digest=digest(binding),
            expires_at=func.now() + REQUEST_LIFETIME,
        )
    )
    await session.commit()
    return request_id, binding


async def _bound(
    session: AsyncSession, user: User, request_id: uuid.UUID, binding: str | None
) -> OAuthRequest:
    """The request, if this browser started it and nobody else answered it."""
    row = await session.scalar(
        select(OAuthRequest)
        .where(OAuthRequest.id == request_id)
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise NotFoundError()
    if (
        not binding
        or not hmac.compare_digest(digest(binding), row.binding_digest)
        or row.user_id not in (None, user.id)
    ):
        raise RejectionError(
            "other_browser", "Open this page in the browser that started it.", 403
        )
    return row


def _check_open(row: OAuthRequest) -> None:
    if row.status != "pending":
        raise RejectionError("answered", "This request was already answered.", 409)
    if row.expires_at <= datetime.now(UTC):
        raise RejectionError(
            "expired", "This request has expired. Start again in the app.", 410
        )


async def read_request(
    session: AsyncSession, user: User, request_id: uuid.UUID, binding: str | None
) -> OAuthRequest:
    """A request still waiting for the person's answer."""
    row = await _bound(session, user, request_id, binding)
    _check_open(row)
    return row


def _back(row: OAuthRequest, config: Settings, **params: str) -> str:
    """The app's redirect URI with `params`, `state` as it came, and `iss`."""
    if row.state is not None:
        params["state"] = row.state
    query = urlencode({**params, "iss": issuer(config)})
    separator = "&" if "?" in row.redirect_uri else "?"
    return f"{row.redirect_uri}{separator}{query}"


async def _answer(
    session: AsyncSession, user: User, request_id: uuid.UUID, **values
) -> OAuthRequest:
    """Answer a pending request once: the first answer wins."""
    row = await session.scalar(
        update(OAuthRequest)
        .where(
            OAuthRequest.id == request_id,
            OAuthRequest.status == "pending",
            OAuthRequest.expires_at > func.now(),
        )
        .values(user_id=user.id, answered_at=func.now(), **values)
        .returning(OAuthRequest)
        .execution_options(populate_existing=True)
    )
    if row is None:
        # Another answer won since `_bound` read it, or it expired just now.
        raise RejectionError("answered", "This request was already answered.", 409)
    return row


async def approve(
    session: AsyncSession,
    user: User,
    request_id: uuid.UUID,
    binding: str | None,
    name: str,
    entity_id: uuid.UUID,
    config: Settings,
) -> str:
    """Connect the app as `name` to one Entity; return where the browser goes."""
    _check_open(await _bound(session, user, request_id, binding))
    if await repo.reachable_entity(session, user.id, entity_id) is None:
        raise NotFoundError()
    # One approval at a time per person, so the count below holds.
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    approvals = await session.scalar(
        select(func.count()).where(
            OAuthRequest.user_id == user.id,
            OAuthRequest.status == "approved",
            OAuthRequest.answered_at > func.now() - timedelta(hours=1),
        )
    )
    if (approvals or 0) >= APPROVALS_PER_HOUR:
        await session.rollback()
        raise RejectionError(
            "too_many_approvals",
            f"At most {APPROVALS_PER_HOUR} apps an hour. Try again later.",
            429,
        )
    code = secrets.token_urlsafe(32)
    row = await _answer(
        session,
        user,
        request_id,
        status="approved",
        name=name.strip(),
        entity_id=entity_id,
        code_digest=digest(code),
        code_expires_at=func.now() + CODE_LIFETIME,
    )
    audit.record(
        session, "connection.approved", "oauth_request", row.id, entity_id=entity_id
    )
    await session.commit()
    return _back(row, config, code=code)


async def deny(
    session: AsyncSession,
    user: User,
    request_id: uuid.UUID,
    binding: str | None,
    config: Settings,
) -> str:
    """Deny; return the app's redirect with `error=access_denied`."""
    _check_open(await _bound(session, user, request_id, binding))
    row = await _answer(session, user, request_id, status="denied")
    audit.record(session, "connection.denied", "oauth_request", row.id, user_id=user.id)
    await session.commit()
    return _back(row, config, error="access_denied")


async def _revoke(session: AsyncSession, *where) -> None:
    """Revoke a replayed connection; the log names Amicus as who did it."""
    revoked = await session.execute(
        update(AgentKey)
        .where(AgentKey.revoked_at.is_(None), *where)
        .values(revoked_at=func.now())
        .returning(AgentKey.id, AgentKey.entity_id)
        .execution_options(audit="recorded")
    )
    for key_id, entity_id in revoked.all():
        audit.record(
            session,
            "agent_key.revoked",
            "agent_key",
            key_id,
            entity_id=entity_id,
            fields=["revoked_at"],
        )


async def _admitted(
    session: AsyncSession, user_id: uuid.UUID, entity_id: uuid.UUID, config: Settings
) -> bool:
    """The User is still on the allowlist and still reaches the Entity."""
    email = await session.scalar(select(User.email).where(User.id == user_id))
    return user_allowed(config, email) and (
        await repo.reachable_entity(session, user_id, entity_id) is not None
    )


async def redeem_code(
    session: AsyncSession,
    *,
    code: str,
    client_id: str,
    redirect_uri: str,
    code_verifier: str,
    config: Settings,
) -> TokenSet:
    """Redeem a code, once, for a new connection's tokens."""
    if not code:
        raise OAuthError("invalid_request", "A code is required.")
    tokens = _new_tokens()
    grant = await session.scalar(
        update(OAuthRequest)
        .where(
            OAuthRequest.code_digest == digest(code),
            OAuthRequest.code_used_at.is_(None),
            OAuthRequest.code_expires_at > func.now(),
        )
        .values(code_used_at=func.now())
        .returning(OAuthRequest)
    )
    redeemed = False
    if grant is None:
        await _revoke(
            session,
            AgentKey.id.in_(
                select(OAuthRequest.agent_key_id).where(
                    OAuthRequest.code_digest == digest(code),
                    OAuthRequest.code_used_at < func.now() - RACE_WINDOW,
                    OAuthRequest.agent_key_id.is_not(None),
                )
            ),
        )
    elif (
        grant.client_id == client_id
        and grant.redirect_uri == redirect_uri
        and pkce_matches(code_verifier, grant.code_challenge)
        and grant.user_id is not None
        and grant.entity_id is not None
        and await _admitted(session, grant.user_id, grant.entity_id, config)
    ):
        # The person who approved it made this connection.
        audit.act_as(session, audit.person(grant.user_id))
        key = AgentKey(
            user_id=grant.user_id,
            entity_id=grant.entity_id,
            name=grant.name or grant.client_name,
            key_digest=digest(tokens.access_token),
            hint=tokens.access_token[-4:],
            client_id=grant.client_id,
            client_host=grant.client_host,
            expires_at=func.now() + ACCESS_TOKEN_LIFETIME,
            refresh_digest=digest(tokens.refresh_token),
            refresh_expires_at=func.now() + REFRESH_TOKEN_LIFETIME,
        )
        session.add(key)
        await session.flush()
        grant.agent_key_id = key.id
        redeemed = True
    # Refusals commit too: the code stays spent, and a replay stays revoked.
    await session.commit()
    if not redeemed:
        raise _invalid_grant()
    return tokens


async def refresh(
    session: AsyncSession, *, refresh_token: str, client_id: str, config: Settings
) -> TokenSet:
    """Rotate a connection's tokens; a replaced refresh token revokes it."""
    if not refresh_token:
        raise OAuthError("invalid_request", "A refresh token is required.")
    presented = digest(refresh_token)
    tokens = _new_tokens()
    rotated = None
    current = (
        await session.execute(
            select(AgentKey.user_id, AgentKey.entity_id).where(
                AgentKey.refresh_digest == presented
            )
        )
    ).first()
    if current is None:
        await _revoke(
            session,
            AgentKey.previous_refresh_digest == presented,
            # Rotated longer ago than RACE_WINDOW.
            AgentKey.expires_at < func.now() + ACCESS_TOKEN_LIFETIME - RACE_WINDOW,
        )
    elif await _admitted(session, current.user_id, current.entity_id, config):
        # Conditional on the current token: of two at once, one rotates.
        rotated = await session.scalar(
            update(AgentKey)
            .where(
                AgentKey.refresh_digest == presented,
                AgentKey.client_id == client_id,
                AgentKey.revoked_at.is_(None),
                AgentKey.refresh_expires_at > func.now(),
            )
            .values(
                key_digest=digest(tokens.access_token),
                hint=tokens.access_token[-4:],
                expires_at=func.now() + ACCESS_TOKEN_LIFETIME,
                refresh_digest=digest(tokens.refresh_token),
                previous_refresh_digest=presented,
                refresh_expires_at=func.now() + REFRESH_TOKEN_LIFETIME,
            )
            .returning(AgentKey.id)
            .execution_options(audit="not_logged")  # token rotation is bookkeeping
        )
    await session.commit()
    if rotated is None:
        raise _invalid_grant()
    return tokens
