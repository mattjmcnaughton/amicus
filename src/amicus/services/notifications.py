"""Notifications over Web Push: Devices, preferences and the tick's sends.

Ported from Accanto's services/notifications.py (TDD 20). A User's preferences
apply to every Entity they own or are a member of, and every Device they
registered. The tick sends each kind at most once per User, Entity and local
date, at or after the Entity's check-in hour in its time zone. A send is claimed
in notification_sends before delivery, so an overlapping or retried tick sends
nothing twice. Logs carry event names, counts and outcomes only; a Device's
endpoint is a capability and never leaves the database and the sender.
"""

import datetime as dt
import uuid
from collections.abc import Callable
from dataclasses import replace

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from amicus import audit, dtos
from amicus.config import Settings, settings
from amicus.models import (
    Entity,
    NotificationPreference,
    NotificationSend,
    PushDevice,
    User,
)
from amicus.repositories.ledger import reachable_entities
from amicus.services import checkin, ledger, nudges, plans, weekly_checkin
from amicus.services import notification_rules as rules
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.lifecycle import Lifecycle
from amicus.services.push import (
    Device,
    PushResult,
    PushSender,
    configured_key,
    sender_for,
    subscription_keys,
)

log = structlog.get_logger(__name__)

Rule = Callable[[rules.CheckinStatus], rules.Notice | None]
# The kinds the tick sends, in order, each with the rule that decides it.
# Weekly nudges join here: add the kind with its rule (and its preference to
# rules.DEFAULTS and the models); a rule that needs more stored data than the
# check-in status gets it from _status().
SCHEDULED: tuple[tuple[str, Rule], ...] = (
    ("checkin_due", rules.checkin_due),
    ("checkin_reminder", rules.checkin_reminder),
    ("deadlines", rules.deadlines),
)


def push_config(config: Settings = settings) -> dtos.PushConfigOut:
    key = configured_key(config)
    if key is None:
        raise RejectionError("push_not_configured", "Notifications are off.", 404)
    return dtos.PushConfigOut(public_key=key)


async def _preferences(session: AsyncSession, user_id: uuid.UUID) -> dict[str, bool]:
    row = await session.get(NotificationPreference, user_id)
    if row is None:
        return dict(rules.DEFAULTS)
    return {kind: getattr(row, kind) for kind in rules.DEFAULTS}


async def read_preferences(
    session: AsyncSession, user: User
) -> dtos.NotificationPreferences:
    return dtos.NotificationPreferences(**await _preferences(session, user.id))


async def write_preferences(
    session: AsyncSession, user: User, body: dtos.NotificationPreferences
) -> dtos.NotificationPreferences:
    values = body.model_dump()
    table = NotificationPreference.__table__
    stored = (
        await session.execute(select(table).where(table.c.user_id == user.id))
    ).first()
    before = stored._asdict() if stored else dict(rules.DEFAULTS)
    await session.execute(
        insert(NotificationPreference)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(index_elements=["user_id"], set_=values)
        .execution_options(audit="recorded")
    )
    if changed := sorted(k for k, v in values.items() if before.get(k) != v):
        audit.record(
            session,
            "notification_preferences.updated",
            "notification_preferences",
            user.id,
            user_id=user.id,
            fields=changed,
        )
    await session.commit()
    return await read_preferences(session, user)


async def register_device(
    session: AsyncSession, user: User, body: dtos.DeviceIn
) -> dtos.DeviceOut:
    """Upsert on the endpoint: a Device belongs to whoever registered it last."""
    if not rules.is_allowed_endpoint(body.endpoint):
        raise RejectionError(
            "push_endpoint_not_allowed", "This push service is not supported."
        )
    try:
        subscription_keys(body.keys.p256dh, body.keys.auth)
    except ValueError:
        raise RejectionError(
            "push_keys_invalid", "The subscription keys are invalid."
        ) from None
    values = {"user_id": user.id, "p256dh": body.keys.p256dh, "auth": body.keys.auth}
    device_id = (
        await session.execute(
            insert(PushDevice)
            .values(endpoint=body.endpoint, **values)
            .on_conflict_do_update(
                index_elements=["endpoint"],
                set_={**values, "registered_at": dt.datetime.now(dt.UTC)},
            )
            .returning(PushDevice.id)
        )
    ).scalar_one()
    await session.commit()
    return dtos.DeviceOut(id=device_id)


async def remove_device(
    session: AsyncSession, user: User, device_id: uuid.UUID
) -> None:
    removed = await session.scalar(
        delete(PushDevice)
        .where(PushDevice.id == device_id, PushDevice.user_id == user.id)
        .returning(PushDevice.id)
    )
    await session.commit()
    if removed is None:
        raise NotFoundError()


async def _devices(session: AsyncSession, user_id: uuid.UUID) -> list[Device]:
    rows = await session.scalars(
        select(PushDevice).where(PushDevice.user_id == user_id).order_by(PushDevice.id)
    )
    return [Device(d.id, d.endpoint, d.p256dh, d.auth) for d in rows]


async def _deliver(
    session: AsyncSession,
    sender: PushSender,
    devices: list[Device],
    notice: rules.Notice,
) -> dtos.PushOutcome:
    """Send to each Device and forget the ones the push service reports gone.

    The session holds no transaction while waiting on the network.
    """
    await session.commit()
    results = [await sender.send(device, notice) for device in devices]
    gone = [d.id for d, r in zip(devices, results, strict=True) if r == PushResult.GONE]
    if gone:
        await session.execute(delete(PushDevice).where(PushDevice.id.in_(gone)))
        await session.commit()
    outcomes: tuple[dtos.PushOutcome, ...] = ("delivered", "error", "gone")
    for outcome in outcomes:
        if outcome in results:
            return outcome
    return "disabled"


async def send_test(
    session: AsyncSession,
    user: User,
    device_id: uuid.UUID,
    sender: PushSender | None = None,
) -> dtos.PushTestOut:
    """'Send a test' to this browser's Device: proof the phone setup works."""
    devices = [d for d in await _devices(session, user.id) if d.id == device_id]
    if not devices:
        raise NotFoundError()
    outcome = await _deliver(
        session, sender or sender_for(settings), devices, rules.confirmation()
    )
    log.info("notification_test", outcome=outcome)
    return dtos.PushTestOut(outcome=outcome)


async def _status(
    session: AsyncSession, user: User, entity: Entity, now: dt.datetime
) -> rules.CheckinStatus:
    """The Entity's current check-in, who still needs to answer, and its nudges."""
    schedule = checkin.Schedule(
        entity.checkin_weekday, entity.checkin_hour, entity.time_zone
    )
    current = checkin.current_checkin(now, schedule)
    local = checkin.local_now(now, schedule)
    today = local.date()
    items = [
        nudges.Item(
            e.id,
            Lifecycle(**e.lifecycle.model_dump()),
            (e.claim.submitted_on if e.claim else None) or e.date,
        )
        for e in await ledger.list_visits(session, user, entity.id)
    ]
    counts = nudges.weekly_counts(items, today)
    hits = nudges.claim_deadlines(items, today)
    for plan in await plans.plans_of(session, entity.id):
        hit = nudges.fsa_deadline(plan.id, plan.fsa_run_out_date, today)
        if plan.status == "confirmed" and hit is not None:
            hits.append(hit)
    return rules.CheckinStatus(
        entity=str(entity.id),
        local=local,
        checkin_on=current,
        hour=schedule.hour,
        unanswered=await weekly_checkin.unanswered(session, entity, current),
        weekly=tuple(nudges.weekly_sentences(counts)),
        deadlines=tuple(nudges.deadline_sentences(hits, counts.reimbursement_ready)),
    )


def with_entity(notice: rules.Notice, entity_id: str, several: bool) -> rules.Notice:
    """A User with several Entities opens the one the Notification is about."""
    if not several:
        return notice
    joiner = "&" if "?" in notice.path else "?"
    return replace(notice, path=f"{notice.path}{joiner}e={entity_id}")


async def send_due(
    session_factory: async_sessionmaker[AsyncSession],
    now: dt.datetime | None = None,
    sender: PushSender | None = None,
) -> dict[str, int]:
    """The tick step: each enabled kind with something to say, once a local day."""
    now = now or dt.datetime.now(dt.UTC)
    sender = sender or sender_for(settings)
    counts = {"notified": 0, "delivered": 0, "not_delivered": 0}
    async with session_factory() as session:
        users = list(await session.scalars(select(PushDevice.user_id).distinct()))
    for user_id in users:
        async with session_factory() as session:
            prefs = await _preferences(session, user_id)
            if not any(prefs.get(kind, True) for kind, _ in SCHEDULED):
                continue
            user = await session.get(User, user_id)
            if user is None:
                continue
            entities = await reachable_entities(session, user_id)
            statuses = [await _status(session, user, e, now) for e in entities]
        for status in statuses:
            for kind, rule in SCHEDULED:
                notice = rule(status) if prefs.get(kind, True) else None
                if notice is None:
                    continue
                local_date = status.local.date()
                async with session_factory() as session:
                    claimed = await session.scalar(
                        insert(NotificationSend)
                        .values(
                            user_id=user_id,
                            entity_id=uuid.UUID(status.entity),
                            kind=kind,
                            local_date=local_date,
                        )
                        .on_conflict_do_nothing()
                        .returning(NotificationSend.kind)
                    )
                    await session.commit()
                    if claimed is None:
                        continue
                    devices = await _devices(session, user_id)
                    notice = with_entity(notice, status.entity, len(statuses) > 1)
                    outcome = await _deliver(session, sender, devices, notice)
                    await session.execute(
                        update(NotificationSend)
                        .where(
                            NotificationSend.user_id == user_id,
                            NotificationSend.entity_id == uuid.UUID(status.entity),
                            NotificationSend.kind == kind,
                            NotificationSend.local_date == local_date,
                        )
                        .values(outcome=outcome)
                    )
                    await session.commit()
                counts["notified"] += 1
                counts["delivered" if outcome == "delivered" else "not_delivered"] += 1
    # A refused push is reported, not a tick failure: the next send tries again.
    return counts
