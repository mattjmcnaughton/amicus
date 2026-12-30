"""Bug reports: admin-only notes about Amicus, kept in Amicus.

Browser only: agent keys and OAuth connections reach /mcp, never these routes.
For anyone outside ADMIN_EMAILS every route answers 404, even before the body
is validated, so the feature reveals nothing.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.config import settings
from amicus.models import User
from amicus.services import bug_reports

router = APIRouter(prefix="/api/bug-reports", tags=["bug reports"])


def admin_user(user: CurrentUser) -> User:
    if not settings.is_admin(user.email):
        raise HTTPException(404, "Not found.")
    return user


Admin = Annotated[User, Depends(admin_user)]


@router.get("")
async def list_reports(session: Session, user: Admin) -> list[dtos.ReportOut]:
    return await bug_reports.list_own(session, user)


@router.post("", status_code=201)
async def file_report(
    user: Admin, body: dtos.ReportIn, session: Session, request: Request
) -> dtos.ReportOut:
    routes = bug_reports.api_routes(request.app.openapi()["paths"])
    return await bug_reports.create(session, user, body, routes)


@router.patch("/{report_id}")
async def change_status(
    user: Admin, report_id: uuid.UUID, body: dtos.ReportStatusIn, session: Session
) -> dtos.ReportOut:
    return await bug_reports.set_status(session, user, report_id, body.status)
