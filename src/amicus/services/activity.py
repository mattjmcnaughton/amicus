"""Reading the audit log (``amicus/audit.py``) for the Activity screen.

Entries hold only IDs, so names come from the records as they are now: who
acted (a person's email, a key's or connection's name) and what each record is
called. A record deleted since has no label. Nothing here writes, and entries
are never logged.
"""

import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit, dtos
from amicus import models as m
from amicus.services import agent_writes
from amicus.services.ledger import entity_for

PAGE = 50


def _when(d: Any) -> str:
    return f"{d:%b} {d.day}, {d.year}" if d else ""


def _method(method: str) -> str:
    return method.upper() if method in ("hsa", "fsa") else method.capitalize()


def _join(*parts: str | None) -> str:
    return " · ".join(p for p in parts if p)


# target_type -> (model, label from the record now)
LABELS: dict[str, tuple[type[Any], Callable[[Any], str]]] = {
    "entity": (m.Entity, lambda r: r.name),
    "visit": (m.Visit, lambda r: _join(r.summary, r.patient, _when(r.date))),
    "expense": (m.Expense, lambda r: _join(r.provider, r.patient, _when(r.date))),
    "provider": (m.Provider, lambda r: r.name),
    "payment": (m.Payment, lambda r: _join(_method(r.payment_method), _when(r.date))),
    "reimbursement": (
        m.Reimbursement,
        lambda r: _join(_method(r.source), _when(r.date)),
    ),
    "document": (m.Document, lambda r: r.label),
    "plan": (m.Plan, lambda r: r.name or r.payer or "Health plan"),
    "proposal": (
        m.Proposal,
        lambda r: {"plan": "A plan", "expense_update": "A claim update"}.get(
            r.kind, "A new claim"
        ),
    ),
    "agent_key": (m.AgentKey, lambda r: r.name),
    "agent_write": (
        m.AgentWrite,
        lambda r: tool.label if (tool := agent_writes.BY_NAME.get(r.tool)) else r.tool,
    ),
    "oauth_request": (m.OAuthRequest, lambda r: r.name or r.client_name),
    "member": (m.User, lambda r: r.email),
    "user": (m.User, lambda r: r.email),
}


async def _labels(
    session: AsyncSession, entries: list[m.AuditEvent]
) -> dict[tuple[str, uuid.UUID], str]:
    wanted: dict[str, set[uuid.UUID]] = {}
    for e in entries:
        if e.target_id is not None and e.target_type in LABELS:
            wanted.setdefault(e.target_type, set()).add(e.target_id)
    out: dict[tuple[str, uuid.UUID], str] = {}
    for kind, ids in wanted.items():
        model, label = LABELS[kind]
        for row in await session.scalars(select(model).where(model.id.in_(ids))):
            out[(kind, row.id)] = label(row)
    return out


async def _actors(
    session: AsyncSession, entries: list[m.AuditEvent]
) -> dict[tuple[str, uuid.UUID], dtos.ActivityActor]:
    people = {e.actor_id for e in entries if e.actor_type in (audit.USER, audit.CHAT)}
    keys = {e.actor_id for e in entries if e.actor_type == audit.AGENT_KEY}
    out: dict[tuple[str, uuid.UUID], dtos.ActivityActor] = {}
    if people:
        for u in await session.scalars(select(m.User).where(m.User.id.in_(people))):
            out[(audit.USER, u.id)] = dtos.ActivityActor(type="user", name=u.email)
            out[(audit.CHAT, u.id)] = dtos.ActivityActor(
                type="chat", name="Chat", on_behalf_of=u.email
            )
    if keys:
        for k in await session.scalars(
            select(m.AgentKey).where(m.AgentKey.id.in_(keys))
        ):
            out[(audit.AGENT_KEY, k.id)] = dtos.ActivityActor(
                type="agent_key", name=k.name, connection_host=k.client_host
            )
    return out


def _actor(
    e: m.AuditEvent, known: dict[tuple[str, uuid.UUID], dtos.ActivityActor]
) -> dtos.ActivityActor:
    if e.actor_type == audit.SYSTEM or e.actor_id is None:
        return dtos.ActivityActor(type="system", name="Amicus")
    gone = {audit.AGENT_KEY: "A deleted key", audit.CHAT: "Chat"}
    return known.get((e.actor_type, e.actor_id)) or dtos.ActivityActor(
        type=e.actor_type,  # ty: ignore[invalid-argument-type]
        name=gone.get(e.actor_type, "A former member"),
    )


async def list_entries(
    session: AsyncSession,
    user: m.User,
    entity_id: uuid.UUID,
    before: int | None = None,
    limit: int = PAGE,
) -> dtos.ActivityPage:
    """The Entity's entries and the caller's own (sign-ins, AI key), newest first."""
    entity = await entity_for(session, user, entity_id)
    query = select(m.AuditEvent).where(
        or_(m.AuditEvent.entity_id == entity.id, m.AuditEvent.user_id == user.id)
    )
    if before is not None:
        query = query.where(m.AuditEvent.id < before)
    entries = list(
        await session.scalars(query.order_by(m.AuditEvent.id.desc()).limit(limit))
    )
    labels = await _labels(session, entries)
    actors = await _actors(session, entries)
    return dtos.ActivityPage(
        entries=[
            dtos.ActivityEntry(
                id=e.id,
                occurred_at=e.occurred_at,
                action=e.action,
                actor=_actor(e, actors),
                target=dtos.ActivityTarget(
                    type=e.target_type,
                    id=e.target_id,
                    label=labels.get((e.target_type, e.target_id))
                    if e.target_id
                    else None,
                ),
                fields=e.fields,
                group_id=e.group_id,
            )
            for e in entries
        ],
        next_before=entries[-1].id if len(entries) == limit else None,
    )
