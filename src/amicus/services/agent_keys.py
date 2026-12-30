"""What outside agents authenticate with, and what they may do.

Agent keys and OAuth connections (services/oauth) are rows of one table, each
bound to one User and one Entity. A key is shown once; only its digest is
kept. Every request checks it again: live, its User still on the allowlist and
still able to reach its Entity. Adapted from Praystill's `services/api_keys`.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit, dtos
from amicus.config import Settings
from amicus.models import AgentKey, Entity, User
from amicus.repositories import ledger as repo
from amicus.services.errors import ForbiddenError, NotFoundError, RejectionError
from amicus.services.ledger import entity_for

PREFIX = "amk_"
# A connection's access token.
CONNECTION_PREFIX = "amo_"
MAX_KEYS = 10
# last_used_at is written at most this often, so each MCP call is not a write.
TOUCH_EVERY = timedelta(minutes=5)


def digest(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def _live():
    """Not revoked, and a connection still able to refresh."""
    return (
        AgentKey.revoked_at.is_(None),
        or_(
            AgentKey.refresh_expires_at.is_(None),
            AgentKey.refresh_expires_at > func.now(),
        ),
    )


def _out(row: AgentKey) -> dtos.AgentKeyOut:
    return dtos.AgentKeyOut(
        id=row.id,
        name=row.name,
        hint=row.hint,
        kind="connection" if row.client_id else "key",
        client_host=row.client_host,
        created_at=row.created_at,
        last_used_at=row.last_used_at,
    )


async def create(
    session: AsyncSession, user: User, entity_id: uuid.UUID, name: str
) -> dtos.AgentKeyCreated:
    await entity_for(session, user, entity_id)
    live = await session.scalars(
        select(AgentKey.id).where(
            AgentKey.user_id == user.id,
            AgentKey.client_id.is_(None),
            AgentKey.revoked_at.is_(None),
        )
    )
    if len(live.all()) >= MAX_KEYS:
        raise RejectionError(
            "too_many_keys", f"Revoke a key first: at most {MAX_KEYS} at a time.", 409
        )
    key = PREFIX + secrets.token_urlsafe(32)
    row = AgentKey(
        user_id=user.id,
        entity_id=entity_id,
        name=name.strip(),
        key_digest=digest(key),
        hint=key[-4:],
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return dtos.AgentKeyCreated(**_out(row).model_dump(), key=key)


async def listed(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.AgentKeyOut]:
    """The User's own live keys and connections for this Entity."""
    await entity_for(session, user, entity_id)
    rows = await session.scalars(
        select(AgentKey)
        .where(AgentKey.user_id == user.id, AgentKey.entity_id == entity_id, *_live())
        .order_by(AgentKey.created_at.desc())
    )
    return [_out(row) for row in rows]


async def revoke(
    session: AsyncSession, user: User, entity_id: uuid.UUID, key_id: uuid.UUID
) -> None:
    await entity_for(session, user, entity_id)
    done = await session.execute(
        update(AgentKey)
        .where(
            AgentKey.id == key_id,
            AgentKey.user_id == user.id,
            AgentKey.entity_id == entity_id,
            AgentKey.revoked_at.is_(None),
        )
        .values(revoked_at=func.now())
        .returning(AgentKey.id)
        .execution_options(audit="recorded")
    )
    if done.scalar() is None:
        raise NotFoundError()
    audit.record(
        session,
        "agent_key.revoked",
        "agent_key",
        key_id,
        entity_id=entity_id,
        fields=["revoked_at"],
    )
    await session.commit()


async def authenticate(
    session: AsyncSession, key: str, config: Settings
) -> tuple[AgentKey, User, Entity] | None:
    """The key, its User and its Entity, if the key is live, the User's email
    is still on the allowlist and the User can still reach the Entity."""
    if not key.startswith((PREFIX, CONNECTION_PREFIX)) or len(key) > 100:
        return None
    found = (
        await session.execute(
            select(AgentKey, User)
            .join(User, User.id == AgentKey.user_id)
            .where(
                AgentKey.key_digest == digest(key),
                AgentKey.revoked_at.is_(None),
                or_(AgentKey.expires_at.is_(None), AgentKey.expires_at > func.now()),
            )
        )
    ).first()
    if found is None or not user_allowed(config, found[1].email):
        return None
    row, user = found
    entity = await repo.reachable_entity(session, user.id, row.entity_id)
    if entity is None:
        return None
    now = datetime.now(UTC)
    if row.last_used_at is None or row.last_used_at < now - TOUCH_EVERY:
        row.last_used_at = now
        await session.commit()
    return row, user, entity


def user_allowed(config: Settings, email: str | None) -> bool:
    """On the allowlist; in development without sign-in, the dev User."""
    if config.email_allowed(email):
        return True
    return (
        config.environment == "development"
        and bool(config.dev_user_email)
        and isinstance(email, str)
        and email.casefold() == config.dev_user_email.casefold()
    )


def settings_out(entity: Entity) -> dtos.AgentSettings:
    return dtos.AgentSettings.model_validate(
        {"outside_access": entity.outside_access, "outside_mode": entity.outside_mode}
    )


async def read_settings(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> dtos.AgentSettings:
    return settings_out(await entity_for(session, user, entity_id))


async def change_settings(
    session: AsyncSession, user: User, entity_id: uuid.UUID, body: dtos.AgentSettings
) -> dtos.AgentSettings:
    entity = await entity_for(session, user, entity_id)
    if entity.owner_id != user.id:
        raise ForbiddenError("Only the Entity's owner can change what agents may do.")
    entity.outside_access = body.outside_access
    entity.outside_mode = body.outside_mode
    await session.commit()
    return settings_out(entity)
