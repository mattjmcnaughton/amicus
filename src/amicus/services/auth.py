"""Sign-in: login transactions, admission and browser sessions.

Cookies hold random tokens; the database holds only their SHA-256 digests.
Adapted from Praystill.
"""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit
from amicus.config import Settings
from amicus.models import BrowserSession, Entity, LoginTransaction, User
from amicus.repositories import ledger as repo
from amicus.services.errors import RejectionError


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def csrf_token(session_token: str, config: Settings) -> str:
    return hmac.new(
        config.browser_csrf_secret.get_secret_value().encode(),
        session_token.encode(),
        hashlib.sha256,
    ).hexdigest()


def _expired() -> RejectionError:
    return RejectionError(
        "sign_in_expired", "Sign-in expired or is invalid. Start again.", 401
    )


async def begin_login(session: AsyncSession) -> tuple[str, str, str, str]:
    """Record a pending redirect; return its state, cookie binding, nonce, verifier."""
    state, binding, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
    now = datetime.now(UTC)
    await session.execute(
        delete(LoginTransaction).where(LoginTransaction.expires_at <= now)
    )
    session.add(
        LoginTransaction(
            state_digest=digest(state),
            binding_digest=digest(binding),
            nonce=nonce,
            verifier=verifier,
            expires_at=now + timedelta(minutes=10),
        )
    )
    await session.commit()
    return state, binding, nonce, verifier


async def consume_login(
    session: AsyncSession, state: str, binding: str
) -> LoginTransaction:
    """Delete and return the matching transaction; each one is usable once."""
    row = await session.scalar(
        select(LoginTransaction).where(
            LoginTransaction.state_digest == digest(state),
            LoginTransaction.binding_digest == digest(binding),
        )
    )
    if row is not None:
        await session.delete(row)
        await session.commit()
    if row is None or row.expires_at <= datetime.now(UTC):
        raise _expired()
    return row


def admitted(claims: dict, config: Settings) -> bool:
    """A verified email on the allowlist, from the configured issuer."""
    return (
        claims.get("iss") == config.oidc_issuer
        and claims.get("email_verified") is True
        and config.email_allowed(claims.get("email"))
    )


async def _user_for(session: AsyncSession, claims: dict, config: Settings) -> User:
    """The User for this (issuer, subject).

    A first sign-in claims a User added by email who has never signed in, so an
    Entity shared before then is waiting. It never takes over a User that
    another identity already signed in as.
    """
    key = (User.issuer == config.oidc_issuer, User.subject == claims["sub"])
    user = await session.scalar(select(User).where(*key))
    if user is not None:
        return user
    email = claims["email"].strip().lower()
    user = await repo.user_by_email(session, email)
    if user is not None and user.subject is None:
        user.issuer, user.subject = config.oidc_issuer, claims["sub"]
        return user
    if user is not None:
        raise RejectionError(
            "email_taken", "Another sign-in already uses this email.", 409
        )
    try:
        async with session.begin_nested():
            user = User(email=email, issuer=config.oidc_issuer, subject=claims["sub"])
            session.add(user)
    except IntegrityError:  # a concurrent first sign-in created it
        user = await session.scalar(select(User).where(*key))
    assert user is not None
    return user


async def admit_identity(session: AsyncSession, claims: dict, config: Settings) -> str:
    """Find or create the User, give a new User their own Entity, issue a session."""
    user = await _user_for(session, claims, config)
    await session.flush()
    audit.act_as(session, audit.person(user.id))
    if not await repo.reachable_entities(session, user.id):
        session.add(Entity(name="My health expenses", owner_id=user.id, people=["Me"]))
    token = secrets.token_urlsafe(32)
    session.add(
        BrowserSession(
            token_digest=digest(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + timedelta(hours=config.session_hours),
        )
    )
    await session.commit()
    return token


async def resolve_session(
    session: AsyncSession, token: str, config: Settings
) -> User | None:
    """The signed-in User for a session cookie, or None when it is unknown,
    expired, or its email has left the allowlist."""
    user = await session.scalar(
        select(User)
        .join(BrowserSession, BrowserSession.user_id == User.id)
        .where(
            BrowserSession.token_digest == digest(token),
            BrowserSession.expires_at > datetime.now(UTC),
        )
    )
    if user is None or not config.email_allowed(user.email):
        return None
    return user


async def revoke_session(session: AsyncSession, token: str) -> None:
    user_id = await session.scalar(
        delete(BrowserSession)
        .where(BrowserSession.token_digest == digest(token))
        .returning(BrowserSession.user_id)
        .execution_options(audit="recorded")
    )
    if user_id is not None:
        audit.act_as(session, audit.person(user_id))
        audit.record(session, "user.signed_out", "user", user_id, user_id=user_id)
    await session.commit()
