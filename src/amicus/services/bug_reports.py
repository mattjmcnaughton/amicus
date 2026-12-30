"""Bug reports: an admin's notes about Amicus itself, kept only in Amicus.

Matt chose on 2026-12-30 that reports stay inside Amicus: nothing goes to
GitHub, a model or any other service, and logs never hold a note. Only Users in
ADMIN_EMAILS have the feature: the router refuses anyone else with 404 before
reading the request. Each admin sees and changes only their own reports.
Adapted from Accanto's TDD 21.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import BugReport, User
from amicus.services.errors import NotFoundError

LISTED = 200


def _out(row: BugReport) -> dtos.ReportOut:
    return dtos.ReportOut.model_validate(row, from_attributes=True)


async def create(
    session: AsyncSession, user: User, body: dtos.ReportIn
) -> dtos.ReportOut:
    row = BugReport(
        user_id=user.id,
        kind=body.kind,
        note=body.note,
        context=body.context.model_dump(mode="json"),
        status="open",
    )
    session.add(row)
    await session.commit()
    await session.refresh(row)
    return _out(row)


async def list_own(session: AsyncSession, user: User) -> list[dtos.ReportOut]:
    """The admin's latest reports, newest first."""
    rows = await session.scalars(
        select(BugReport)
        .where(BugReport.user_id == user.id)
        .order_by(BugReport.created_at.desc(), BugReport.id)
        .limit(LISTED)
    )
    return [_out(row) for row in rows]


async def set_status(
    session: AsyncSession,
    user: User,
    report_id: uuid.UUID,
    status: dtos.ReportStatus,
) -> dtos.ReportOut:
    row = await session.scalar(
        select(BugReport).where(BugReport.id == report_id, BugReport.user_id == user.id)
    )
    if row is None:
        raise NotFoundError
    row.status = status
    row.resolved_at = None if status == "open" else datetime.now(UTC)
    await session.commit()
    await session.refresh(row)
    return _out(row)
