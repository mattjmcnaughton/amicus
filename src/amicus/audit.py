"""The audit log: who or what changed which record, and when, written in one place.

Every write goes through a SQLAlchemy session, so the log is captured there and
nowhere else. ``after_flush`` notes one entry per row the flush created, changed
or deleted, and ``before_commit`` writes the entries in the same transaction as
the change: an entry exists exactly when its change does. A new model or write
path is logged without any extra code; a model that should not be is listed in
``NOT_LOGGED`` with the reason (a unit test fails on an unlisted one).

An entry holds IDs, the action, the actor, the time and the names of the
columns that changed. Never a value, a name, a provider or document text: the
Activity screen looks those up from the records when it is shown. Entries never
go to stdout logs.

Who acted sits on ``session.info``: ``current_user`` sets the person, the MCP
write runner sets the agent key or OAuth connection, and chat wraps the model's
own writes in ``acting(session, chat(user))``. Writes with no actor (seeding is
switched off; the token endpoint's revocations) are the system's.

Bulk ``insert()``, ``update()`` and ``delete()`` statements skip the flush, so
one on a logged table must say how it is logged: ``execution_options(audit=...)``
with ``"recorded"`` (the caller calls ``record``), ``"covered"`` (another entry
in the same request already says it) or ``"not_logged"`` (bookkeeping no person
decides). Without it the statement is refused.
"""

import contextlib
import uuid
from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import event, insert, inspect
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import ORMExecuteState, Session, SessionTransaction

from amicus import models as m

USER, CHAT, AGENT_KEY, SYSTEM = "user", "chat", "agent_key", "system"


@dataclass(frozen=True)
class Actor:
    """``user``: the person; ``chat``: the model in that person's chat (``id`` is
    the person); ``agent_key``: an MCP key or OAuth connection; ``system``."""

    type: str
    id: uuid.UUID | None = None


SYSTEM_ACTOR = Actor(SYSTEM)


def person(user_id: uuid.UUID) -> Actor:
    return Actor(USER, user_id)


def chat(user_id: uuid.UUID) -> Actor:
    return Actor(CHAT, user_id)


def agent_key(key_id: uuid.UUID) -> Actor:
    return Actor(AGENT_KEY, key_id)


@dataclass
class _Entry:
    action: str
    target_type: str
    target_id: uuid.UUID | None
    entity_id: uuid.UUID | None
    user_id: uuid.UUID | None
    actor: Actor
    fields: list[str] = field(default_factory=list)


# --- who is acting --------------------------------------------------------------


def _info(session: Session | AsyncSession) -> dict[str, Any]:
    return (
        session.sync_session.info if isinstance(session, AsyncSession) else session.info
    )


def act_as(
    session: Session | AsyncSession, actor: Actor, group: uuid.UUID | None = None
) -> None:
    """Attribute the rest of this session's writes to ``actor``; ``group`` joins
    them to another session's, when one action spans several sessions."""
    _info(session)["audit_actor"] = actor
    if group is not None:
        _info(session)["audit_group"] = group


def group_of(session: Session | AsyncSession) -> uuid.UUID:
    """This session's group, for another session doing part of the same action."""
    return _info(session).setdefault("audit_group", uuid.uuid4())


def off(session: Session | AsyncSession) -> None:
    """Log nothing in this session (seeding the synthetic fixtures)."""
    _info(session)["audit_off"] = True


@contextlib.asynccontextmanager
async def acting(session: AsyncSession, actor: Actor) -> AsyncGenerator[None]:
    """Attribute the writes made inside to ``actor``, then go back.

    Entries are noted when a flush runs, so this flushes on the way in (what came
    before is the previous actor's) and on the way out (what came inside is
    ``actor``'s)."""
    info = _info(session)
    before = info.get("audit_actor", SYSTEM_ACTOR)
    await session.flush()
    info["audit_actor"] = actor
    try:
        yield
        await session.flush()
    finally:
        info["audit_actor"] = before


def record(
    session: Session | AsyncSession,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None,
    *,
    entity_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    fields: list[str] | None = None,
) -> None:
    """Note an entry a bulk statement made (the flush cannot see those). Give
    ``entity_id`` for an Entity's records, else ``user_id`` for a person's own."""
    info = _info(session)
    if info.get("audit_off"):
        return
    assert (entity_id is None) != (user_id is None), "one scope: entity or user"
    info.setdefault("audit_pending", []).append(
        _Entry(
            action,
            target_type,
            target_id,
            entity_id,
            user_id,
            info.get("audit_actor", SYSTEM_ACTOR),
            fields or [],
        )
    )


# --- what is logged -------------------------------------------------------------

Scope = tuple[uuid.UUID | None, uuid.UUID | None]  # (entity_id, user_id)


@dataclass(frozen=True)
class Kind:
    name: str
    # Columns no person decides: changing only these writes no entry.
    skip: frozenset[str] = frozenset()
    # created/updated/deleted -> a more telling verb, given the row and changed columns.
    verb: Callable[[Any, str, list[str]], str] | None = None
    target: Callable[[Any], uuid.UUID | None] = lambda row: row.id


def _entity_scope(session: Session, row: Any) -> Scope:
    return row.entity_id, None


def _status_verb(*statuses: str) -> Callable[[Any, str, list[str]], str]:
    """``updated`` with a status change to one of ``statuses`` is that status."""

    def verb(row: Any, op: str, fields: list[str]) -> str:
        if op == "created" and row.status == "proposed":
            return "proposed"
        if op == "updated" and "status" in fields and row.status in statuses:
            return row.status
        return op

    return verb


def _key_verb(row: m.AgentKey, op: str, fields: list[str]) -> str:
    if op == "updated" and "revoked_at" in fields and row.revoked_at is not None:
        return "revoked"
    if op == "updated" and fields == ["name"]:
        return "renamed"
    return op


def _member_verb(row: Any, op: str, fields: list[str]) -> str:
    return {"created": "added", "deleted": "removed"}.get(op, op)


def _agent_write_verb(row: Any, op: str, fields: list[str]) -> str:
    # A direct write the rules refused is deleted, so a corrected retry may reuse
    # its request ID.
    return {"created": "requested", "deleted": "failed"}.get(op, op)


def _ai_key_verb(row: Any, op: str, fields: list[str]) -> str:
    return "removed" if op == "deleted" else "saved"


_TOKEN_BOOKKEEPING = frozenset(
    {
        "last_used_at",
        "key_digest",
        "hint",
        "expires_at",
        "refresh_digest",
        "previous_refresh_digest",
        "refresh_expires_at",
    }
)

LOGGED: dict[type, Kind] = {
    m.Entity: Kind("entity"),
    m.EntityMember: Kind("member", verb=_member_verb, target=lambda r: r.user_id),
    m.AgentKey: Kind("agent_key", skip=_TOKEN_BOOKKEEPING, verb=_key_verb),
    m.ModelKey: Kind(
        "ai_key",
        skip=frozenset({"hint"}),
        verb=_ai_key_verb,
        target=lambda r: r.user_id,
    ),
    m.BrowserSession: Kind(
        "user",
        skip=frozenset({"expires_at"}),
        verb=lambda row, op, fields: "signed_in" if op == "created" else op,
        target=lambda r: r.user_id,
    ),
    m.Provider: Kind("provider"),
    # Whether a person has chosen it yet is bookkeeping, not a change anyone made.
    m.Visit: Kind("visit", skip=frozenset({"started_from_document"})),
    m.Expense: Kind("expense"),
    m.Payment: Kind("payment"),
    m.Reimbursement: Kind("reimbursement"),
    m.Document: Kind("document"),
    m.Plan: Kind(
        "plan", skip=frozenset({"provenance"}), verb=_status_verb("confirmed")
    ),
    # Status changes are bulk updates, recorded in services/agent_writes.py.
    m.AgentWrite: Kind(
        "agent_write",
        skip=frozenset({"result", "answered_at", "answered_by"}),
        verb=_agent_write_verb,
    ),
    # Answers and preferences are upserts, recorded where they are written.
    m.CheckinAnswer: Kind(
        "checkin_answer",
        verb=lambda row, op, fields: {"created": "answered", "deleted": "cleared"}.get(
            op, op
        ),
        target=lambda r: None,
    ),
    m.NotificationPreference: Kind(
        "notification_preferences", target=lambda r: r.user_id
    ),
    m.Proposal: Kind(
        "proposal",
        # Confirming rewrites these alongside the status; the status is the decision.
        skip=frozenset({"payload", "provenance", "expense_id", "plan_id", "visit_id"}),
        verb=_status_verb("confirmed", "discarded"),
    ),
}

# Parts of a record, logged as a change to the record they belong to: an edit to
# a service line reads "changed expense: service_lines.billed_amount".
FOLDED: dict[type, tuple[type, str, str]] = {
    m.ServiceLine: (m.Expense, "expense_id", "service_lines"),
    m.Claim: (m.Expense, "expense_id", "claim"),
    m.PaymentAllocation: (m.Payment, "payment_id", "allocations"),
    m.NetworkTier: (m.Plan, "plan_id", "tiers"),
    m.Accumulator: (m.Plan, "plan_id", "accumulators"),
    m.CostShare: (m.Plan, "plan_id", "cost_shares"),
    m.PlanDeadline: (m.Plan, "plan_id", "deadlines"),
    m.DocumentFile: (m.Document, "document_id", "file"),
    m.DocumentPage: (m.Document, "document_id", "page_text"),
}

NOT_LOGGED: dict[type, str] = {
    m.User: "a User row is an email; adding a member and signing in are logged",
    m.LoginTransaction: "a pending sign-in redirect, gone in minutes",
    m.OAuthRequest: "an app's request to connect; the answer is recorded explicitly",
    m.Conversation: "chat history is its own record",
    m.Message: "chat history is its own record",
    m.AccessRequest: "a signed-out visitor's request, outside every Entity",
    m.BugReport: "an admin's note about Amicus itself, outside every Entity",
    m.PushDevice: "a browser's push subscription, which refreshes on its own",
    m.NotificationSend: "the push job's record of what it sent",
}


Find = Callable[[type, Any], Any]


def _scope(find: Find, row: Any) -> Scope:
    if isinstance(row, m.Entity):
        return row.id, None
    if isinstance(row, m.BrowserSession | m.ModelKey | m.NotificationPreference):
        return None, row.user_id
    if isinstance(row, m.Reimbursement):
        expense = find(m.Expense, row.expense_id)
        return (expense.entity_id if expense else None), None
    return row.entity_id, None


# --- capture --------------------------------------------------------------------


def _changed(row: Any) -> list[str]:
    state = inspect(row)
    return sorted(
        a.key
        for a in state.mapper.column_attrs
        if state.attrs[a.key].history.has_changes()
    )


def _note(find: Find, row: Any, op: str, pending: list[_Entry], actor: Actor) -> None:
    cls = type(row)
    if cls in FOLDED:
        parent_cls, fk, prefix = FOLDED[cls]
        parent = find(parent_cls, getattr(row, fk))
        if parent is None:
            return
        if op == "updated":
            names = [f"{prefix}.{c}" for c in _changed(row) if c != "id" and c != fk]
            if not names:
                return
        else:
            names = [prefix]
        kind = LOGGED[parent_cls]
        entity_id, user_id = _scope(find, parent)
        pending.append(
            _Entry(
                f"{kind.name}.updated",
                kind.name,
                parent.id,
                entity_id,
                user_id,
                actor,
                names,
            )
        )
        return
    kind = LOGGED.get(cls)
    if kind is None:
        return
    fields: list[str] = []
    if op == "updated":
        fields = [c for c in _changed(row) if c not in kind.skip]
        if not fields:
            return
    verb = kind.verb(row, op, fields) if kind.verb else op
    entity_id, user_id = _scope(find, row)
    if entity_id is None and user_id is None:
        return
    pending.append(
        _Entry(
            f"{kind.name}.{verb}",
            kind.name,
            kind.target(row),
            entity_id,
            user_id,
            actor,
            fields,
        )
    )


@event.listens_for(Session, "after_flush")
def _after_flush(session: Session, _flush_context: Any) -> None:
    info = session.info
    if info.get("audit_off"):
        return
    actor = info.get("audit_actor", SYSTEM_ACTOR)
    pending: list[_Entry] = info.setdefault("audit_pending", [])
    changes = (
        ("created", list(session.new)),
        ("updated", list(session.dirty)),
        ("deleted", list(session.deleted)),
    )
    # A parent written in this same flush is not in the identity map yet, and
    # loading it here would replace the flushed object; look among these first.
    flushed = {
        (type(r), tuple(inspect(r).mapper.primary_key_from_instance(r))): r
        for _, rows in changes
        for r in rows
    }

    def find(cls: type, key: Any) -> Any:
        if key is None:
            return None
        return flushed.get((cls, (key,))) or session.get(cls, key)

    with session.no_autoflush:
        for op, rows in changes:
            for row in rows:
                if op == "updated" and not session.is_modified(row):
                    continue
                _note(find, row, op, pending, actor)


def _merged(entries: list[_Entry]) -> list[_Entry]:
    """One entry per (action, target, actor) in a transaction, its fields joined.
    A record created or deleted here needs no separate "updated" entry."""
    made = {
        (e.target_type, e.target_id)
        for e in entries
        if not e.action.endswith(".updated")
    }
    out: dict[tuple, _Entry] = {}
    for e in entries:
        if e.action.endswith(".updated") and (e.target_type, e.target_id) in made:
            continue
        key = (e.action, e.target_type, e.target_id, e.actor)
        if key in out:
            out[key].fields = sorted(set(out[key].fields) | set(e.fields))
        else:
            out[key] = e
    return list(out.values())


@event.listens_for(Session, "before_commit")
def _before_commit(session: Session) -> None:
    info = session.info
    if info.get("audit_off"):
        return
    session.flush()  # note what the commit is about to write
    pending = _merged(info.pop("audit_pending", []))
    if not pending:
        return
    group = info.setdefault("audit_group", uuid.uuid4())
    session.execute(
        insert(m.AuditEvent),
        [
            {
                "entity_id": e.entity_id,
                "user_id": e.user_id,
                "actor_type": e.actor.type,
                "actor_id": e.actor.id,
                "action": e.action,
                "target_type": e.target_type,
                "target_id": e.target_id,
                "fields": e.fields,
                "group_id": group,
            }
            for e in pending
        ],
    )


@event.listens_for(Session, "after_transaction_create")
def _savepoint_mark(session: Session, transaction: SessionTransaction) -> None:
    if transaction.nested:
        marks = session.info.setdefault("audit_marks", {})
        marks[transaction] = len(session.info.get("audit_pending", []))


@event.listens_for(Session, "after_soft_rollback")
def _forget(session: Session, previous: SessionTransaction) -> None:
    """Entries noted in a rolled-back savepoint or transaction never happened."""
    marks = session.info.get("audit_marks", {})
    if previous in marks:
        del session.info.setdefault("audit_pending", [])[marks.pop(previous) :]
    elif previous.parent is None:
        session.info.pop("audit_pending", None)
        marks.clear()


BULK_OPTIONS = frozenset({"recorded", "covered", "not_logged"})


@event.listens_for(Session, "do_orm_execute")
def _bulk_guard(state: ORMExecuteState) -> None:
    bulk = state.is_update or state.is_delete or state.is_insert
    if not bulk or state.session.info.get("audit_off"):
        return
    mapper = state.bind_mapper
    cls = mapper.class_ if mapper is not None else None
    if (
        cls is not None
        and (cls in LOGGED or cls in FOLDED)
        and (state.execution_options.get("audit") not in BULK_OPTIONS)
    ):
        raise RuntimeError(
            f"A bulk write to {cls.__name__} must set"
            " execution_options(audit=...): see amicus.audit"
        )
