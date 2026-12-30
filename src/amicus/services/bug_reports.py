"""Bug reports: an admin's notes about Amicus itself, kept only in Amicus.

Matt chose on 2026-12-30 that reports stay inside Amicus: nothing goes to
GitHub, a model or any other service, and logs never hold a note. Only Users in
ADMIN_EMAILS have the feature: the router refuses anyone else with 404 before
reading the request. Each admin sees and changes only their own reports.
Adapted from Accanto's TDD 21.

What a report stores besides the note holds no values. Each API path the
browser sends is replaced by the template of the route it matched, such as
/api/entities/{entity_id}/people/{name}, from the app's own routes, so a new
route needs no change here; a path no route matches is dropped. A screen this
file doesn't know is stored as "other".
"""

import re
import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import BugReport, User
from amicus.services.errors import NotFoundError

LISTED = 200
SCREENS = {"chat", "log", "spending", "settings"}

Routes = list[tuple[re.Pattern[str], str]]


def api_routes(templates: Iterable[str]) -> Routes:
    """Each /api route template with a pattern for the paths it serves.

    Routes with more fixed segments come first, so a fixed segment wins over a
    parameter in the same place.
    """
    routes = []
    for template in templates:
        if not template.startswith("/api/"):
            continue
        parts = template.split("/")
        pattern = "/".join(
            "[^/]+" if p.startswith("{") and p.endswith("}") else re.escape(p)
            for p in parts
        )
        fixed = sum(not p.startswith("{") for p in parts)
        routes.append((fixed, re.compile(pattern), template))
    routes.sort(key=lambda r: -r[0])
    return [(pattern, template) for _, pattern, template in routes]


def route_template(routes: Routes, path: str) -> str | None:
    return next((t for pattern, t in routes if pattern.fullmatch(path)), None)


def _context(body: dtos.ReportContext, routes: Routes) -> dict:
    context = body.model_dump(mode="json")
    context["screen"] = body.screen if body.screen in SCREENS else "other"
    context["api"] = [
        {**call, "path": template}
        for call in context["api"]
        if (template := route_template(routes, call["path"]))
    ]
    return context


def _out(row: BugReport) -> dtos.ReportOut:
    return dtos.ReportOut.model_validate(row, from_attributes=True)


async def create(
    session: AsyncSession, user: User, body: dtos.ReportIn, routes: Routes
) -> dtos.ReportOut:
    row = BugReport(
        user_id=user.id,
        kind=body.kind,
        note=body.note,
        context=_context(body.context, routes),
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
