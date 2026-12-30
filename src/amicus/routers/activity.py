"""The audit log, read by an Entity's members: who changed what, and when."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import activity

router = APIRouter(prefix="/api/entities/{entity_id}", tags=["activity"])


@router.get("/activity")
async def list_activity(
    entity_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
    before: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = activity.PAGE,
) -> dtos.ActivityPage:
    """Newest first: the Entity's entries and your own sign-ins and AI key.
    Entries hold IDs and field names; labels are today's names of the records."""
    return await activity.list_entries(session, user, entity_id, before, limit)
