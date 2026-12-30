"""The weekly check-in: who still needs an answer this week."""

import datetime as dt
import uuid

from fastapi import APIRouter

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import weekly_checkin

router = APIRouter(prefix="/api/entities/{entity_id}/checkin", tags=["checkin"])
PERSON = "/{checkin_on}/people/{name}"


@router.get("")
async def overview(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.CheckinOut:
    return await weekly_checkin.overview(session, user, entity_id)


@router.put(PERSON)
async def answer_no_visits(
    entity_id: uuid.UUID,
    checkin_on: dt.date,
    name: str,
    session: Session,
    user: CurrentUser,
) -> dtos.CheckinWeekOut:
    return await weekly_checkin.answer_no_visits(
        session, user, entity_id, checkin_on, name
    )


@router.delete(PERSON)
async def clear_answer(
    entity_id: uuid.UUID,
    checkin_on: dt.date,
    name: str,
    session: Session,
    user: CurrentUser,
) -> dtos.CheckinWeekOut:
    return await weekly_checkin.clear_answer(session, user, entity_id, checkin_on, name)
