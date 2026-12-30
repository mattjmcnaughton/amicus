"""Request access: anyone signed out may leave an email and a short note.

The answer never says whether the email was already listed or allowlisted, so
the form cannot be used to learn who uses Amicus. Neither the email nor the note
is ever logged; only the operator's CLI prints them.
"""

from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.models import AccessRequest
from amicus.services.errors import NotFoundError, RejectionError

log = structlog.get_logger()


async def request_access(
    session: AsyncSession, email: str, note: str, *, hourly_limit: int
) -> None:
    async with session.begin():
        recent = await session.scalar(
            select(func.count()).where(
                AccessRequest.created_at > datetime.now(UTC) - timedelta(hours=1)
            )
        )
        if (recent or 0) >= hourly_limit:
            log.warning("access_request_limited", recent=recent)
            raise RejectionError(
                "too_many_requests",
                "Too many requests right now. Try again later.",
                429,
            )
        await session.execute(
            insert(AccessRequest)
            .values(email=email, note=note)
            .on_conflict_do_nothing(index_elements=["email"])
        )
    log.info("access_requested")


async def listed(session: AsyncSession) -> list[AccessRequest]:
    rows = await session.scalars(
        select(AccessRequest).order_by(AccessRequest.created_at)
    )
    return list(rows)


async def decide(session: AsyncSession, email: str, status: str) -> None:
    """Approve or decline. Approving does not admit anyone by itself: the email
    still has to be added to OIDC_ALLOWED_EMAILS."""
    async with session.begin():
        result = await session.execute(
            update(AccessRequest)
            .where(AccessRequest.email == email.strip().lower())
            .values(status=status, decided_at=func.now())
        )
        if not result.rowcount:  # ty: ignore[missing-attribute]
            raise NotFoundError()
