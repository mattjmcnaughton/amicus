"""The weekly check-in for the signed-in User: who still needs an answer.

Each person on the Entity answers each week's check-in, either with a visit
dated in that week or with "No visits". The check-in is done once everyone has
answered. Visits are recorded through the visits API; this module stores only
"No visits" answers. Dates and states follow services/checkin.py.
"""

import datetime as dt
import uuid

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit, dtos
from amicus.models import CheckinAnswer, Entity, User, Visit
from amicus.services import checkin, ledger
from amicus.services.errors import NotFoundError, RejectionError

HISTORY_WEEKS = 8


def now() -> dt.datetime:
    """The current time; tests replace it to check the schedule on fixed dates."""
    return dt.datetime.now(dt.UTC)


def _schedule(entity: Entity) -> checkin.Schedule:
    return checkin.Schedule(
        entity.checkin_weekday, entity.checkin_hour, entity.time_zone
    )


async def _weeks(
    session: AsyncSession, entity: Entity, dates: list[dt.date]
) -> list[dtos.CheckinWeekOut]:
    """Each check-in date with its people's answers, in two queries."""
    schedule = _schedule(entity)
    current = checkin.current_checkin(now(), schedule)
    today = checkin.local_now(now(), schedule).date()
    first, last = checkin.week_covered(min(dates))[0], max(dates)
    answers = {
        (on, name)
        for on, name in await session.execute(
            select(CheckinAnswer.checkin_on, CheckinAnswer.patient).where(
                CheckinAnswer.entity_id == entity.id,
                CheckinAnswer.checkin_on.in_(dates),
            )
        )
    }
    visits = [
        (visit_id, day, patient)
        for visit_id, day, patient in await session.execute(
            select(Visit.id, Visit.date, Visit.patient)
            .where(
                Visit.entity_id == entity.id,
                Visit.date >= first,
                Visit.date <= last,
            )
            .order_by(Visit.date)
        )
    ]
    out = []
    for on in dates:
        start, end = checkin.week_covered(on)
        people = []
        for name in entity.people:
            ids = [v for v, d, p in visits if p == name and start <= d <= end]
            status = (
                "visits_recorded"
                if ids
                else "no_visits"
                if (on, name) in answers
                else "not_answered"
            )
            people.append(
                dtos.CheckinPersonOut(name=name, status=status, visit_ids=ids)
            )
        done = all(p.status != "not_answered" for p in people)
        out.append(
            dtos.CheckinWeekOut(
                checkin_on=on,
                week_start=start,
                week_end=end,
                state=checkin.state(on, current, today, done),
                people=people,
            )
        )
    return out


async def overview(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> dtos.CheckinOut:
    """The current check-in and the ones before it, newest first."""
    entity = await ledger.entity_for(session, user, entity_id)
    current = checkin.current_checkin(now(), _schedule(entity))
    dates = [current - dt.timedelta(weeks=n) for n in range(HISTORY_WEEKS)]
    weeks = await _weeks(session, entity, dates)
    return dtos.CheckinOut(current=weeks[0], earlier=weeks[1:])


async def _writable(
    session: AsyncSession, user: User, entity_id: uuid.UUID, on: dt.date, name: str
) -> Entity:
    entity = await ledger.entity_for(session, user, entity_id)
    schedule = _schedule(entity)
    if on.weekday() != schedule.weekday or on > checkin.current_checkin(
        now(), schedule
    ):
        raise RejectionError(
            "not_scheduled", "That date isn't a check-in that has started."
        )
    if name not in entity.people:
        raise NotFoundError()
    return entity


async def _week(
    session: AsyncSession, entity: Entity, on: dt.date
) -> dtos.CheckinWeekOut:
    (week,) = await _weeks(session, entity, [on])
    return week


async def unanswered(session: AsyncSession, entity: Entity, on: dt.date) -> int:
    """How many people on the Entity have not answered the check-in on `on`."""
    week = await _week(session, entity, on)
    return sum(p.status == "not_answered" for p in week.people)


async def answer_no_visits(
    session: AsyncSession, user: User, entity_id: uuid.UUID, on: dt.date, name: str
) -> dtos.CheckinWeekOut:
    entity = await _writable(session, user, entity_id, on, name)
    made = await session.scalar(
        insert(CheckinAnswer)
        .values(entity_id=entity.id, checkin_on=on, patient=name, answered_by=user.id)
        .on_conflict_do_nothing()
        .returning(CheckinAnswer.entity_id)
        .execution_options(audit="recorded")
    )
    if made is not None:
        audit.record(
            session,
            "checkin_answer.answered",
            "checkin_answer",
            None,
            entity_id=entity.id,
        )
    await session.commit()
    return await _week(session, entity, on)


async def clear_answer(
    session: AsyncSession, user: User, entity_id: uuid.UUID, on: dt.date, name: str
) -> dtos.CheckinWeekOut:
    entity = await _writable(session, user, entity_id, on, name)
    cleared = await session.scalar(
        delete(CheckinAnswer)
        .where(
            CheckinAnswer.entity_id == entity.id,
            CheckinAnswer.checkin_on == on,
            CheckinAnswer.patient == name,
        )
        .returning(CheckinAnswer.entity_id)
        .execution_options(audit="recorded")
    )
    if cleared is not None:
        audit.record(
            session,
            "checkin_answer.cleared",
            "checkin_answer",
            None,
            entity_id=entity.id,
        )
    await session.commit()
    return await _week(session, entity, on)
