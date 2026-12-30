"""Request access: the one write that needs no sign-in."""

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from amicus import dtos
from amicus.auth import Session
from amicus.config import settings
from amicus.services import access_requests

router = APIRouter(prefix="/api/access-requests", tags=["access requests"])


@router.post("", status_code=202)
async def request_access(body: dtos.AccessRequestIn, session: Session) -> JSONResponse:
    if not body.website:
        await access_requests.request_access(
            session,
            body.email,
            body.note,
            hourly_limit=settings.access_requests_per_hour,
        )
    return JSONResponse({"requested": True}, status_code=202)
