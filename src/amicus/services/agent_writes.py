"""Changes outside agents make over MCP: the write tools, and their answers.

Each write tool runs the same service operation as the app's route. Its Entity's
`outside_mode` decides what happens: Read only refuses it, Apply directly runs it
at once as the key's User, and Ask first stores it open for a person to apply or
decline in Amicus, who then runs it as themselves. Every write is an
`AgentWrite` row under the request ID the agent chose, so a retry returns the
first answer instead of writing twice. A write's arguments are checked against
its schema when it is asked for and against the rules when it is applied.
"""

import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit, db, dtos
from amicus.models import AgentKey, AgentWrite, User
from amicus.services import ledger, visits
from amicus.services.errors import NotFoundError, RejectionError

RequestId = Field(
    description="A new UUID you choose for this change; reuse it only to retry it."
)


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: uuid.UUID = RequestId


class AddProvider(_Args):
    provider: dtos.ProviderIn


class UpdateProvider(_Args):
    provider_id: uuid.UUID
    provider: dtos.ProviderIn


class AddVisit(_Args):
    visit: dtos.VisitIn


class UpdateVisit(_Args):
    visit_id: uuid.UUID
    visit: dtos.VisitIn


class AddClaim(_Args):
    claim: dtos.ExpenseIn


class UpdateClaim(_Args):
    claim_id: uuid.UUID
    claim: dtos.ExpenseIn


class SetClaimStatus(_Args):
    claim_id: uuid.UUID
    status: dtos.ClaimIn


class SetServiceLines(_Args):
    claim_id: uuid.UUID
    lines: list[dtos.ServiceLineIn] = Field(max_length=100)


class RecordPayment(_Args):
    payment: dtos.PaymentIn


class AddReimbursement(_Args):
    claim_id: uuid.UUID
    reimbursement: dtos.ReimbursementIn


Handler = Callable[[AsyncSession, User, uuid.UUID, Any], Awaitable[BaseModel]]


@dataclass(frozen=True)
class WriteTool:
    name: str
    description: str
    input: type[_Args]
    run: Handler
    # What the person sees in Amicus when it waits for them.
    label: str


async def _named(providers: list[dtos.ProviderOut], name: str) -> dtos.ProviderOut:
    wanted = " ".join(name.split()).lower()
    return next(p for p in providers if p.name.lower() == wanted)


async def _add_provider(session, user, entity_id, a: AddProvider):
    listed = await visits.create_provider(session, user, entity_id, a.provider)
    return await _named(listed, a.provider.name)


async def _update_provider(session, user, entity_id, a: UpdateProvider):
    listed = await visits.update_provider(
        session, user, entity_id, a.provider_id, a.provider
    )
    return next(p for p in listed if p.id == a.provider_id)


WRITE_TOOLS = [
    WriteTool(
        "add_provider",
        "Add a care provider (a practice, facility or pharmacy) to the shared list"
        " every claim from it uses.",
        AddProvider,
        _add_provider,
        "Add a provider",
    ),
    WriteTool(
        "update_provider",
        "Edit a provider's shared record; a rename shows on every claim from it.",
        UpdateProvider,
        _update_provider,
        "Edit a provider",
    ),
    WriteTool(
        "add_visit",
        "Add a visit: one patient's care on one occasion. It waits as No EOB yet"
        " until a claim is linked.",
        AddVisit,
        lambda s, u, e, a: visits.create_visit(s, u, e, a.visit),
        "Add a visit",
    ),
    WriteTool(
        "update_visit",
        "Edit a visit. Its patient can change only while it has no claims.",
        UpdateVisit,
        lambda s, u, e, a: visits.update_visit(s, u, e, a.visit_id, a.visit),
        "Edit a visit",
    ),
    WriteTool(
        "add_claim",
        "Add a claim: one provider's charge for a visit, with what the plan paid"
        " and what the person paid. Give visit_id to link a visit; leave it out to"
        " start a new visit. provider is a name: an existing provider with that"
        " name is reused.",
        AddClaim,
        lambda s, u, e, a: ledger.create_visit(s, u, e, a.claim),
        "Add a claim",
    ),
    WriteTool(
        "update_claim",
        "Edit a claim. Fields you leave out keep their value; visit_id null"
        " unlinks it from its visit.",
        UpdateClaim,
        lambda s, u, e, a: ledger.update_visit(s, u, e, a.claim_id, a.claim),
        "Edit a claim",
    ),
    WriteTool(
        "set_claim_status",
        "Record where a claim stands with the plan: submitted, processed, denied"
        " or appealed, its claim number and dates.",
        SetClaimStatus,
        lambda s, u, e, a: ledger.set_claim(s, u, e, a.claim_id, a.status),
        "Update a claim's status",
    ),
    WriteTool(
        "set_service_lines",
        "Replace a claim's service lines (the rows of an itemized bill or EOB),"
        " in order.",
        SetServiceLines,
        lambda s, u, e, a: visits.set_service_lines(s, u, e, a.claim_id, a.lines),
        "Set a claim's service lines",
    ),
    WriteTool(
        "record_payment",
        "Record money the person paid, split across the claims it paid.",
        RecordPayment,
        lambda s, u, e, a: visits.record_payment(s, u, e, a.payment),
        "Record a payment",
    ),
    WriteTool(
        "add_reimbursement",
        "Record money paid back for a claim from the HSA, FSA or insurance."
        " It can't exceed what was paid.",
        AddReimbursement,
        lambda s, u, e, a: ledger.add_reimbursement(
            s, u, e, a.claim_id, a.reimbursement
        ),
        "Add a reimbursement",
    ),
]
BY_NAME = {tool.name: tool for tool in WRITE_TOOLS}


async def _run(
    tool: WriteTool,
    user: User,
    entity_id: uuid.UUID,
    arguments: dict,
    key_id: uuid.UUID | None,
    group: uuid.UUID,
):
    """Run the write in its own session; return its result as JSON.

    `key_id` is the agent key that wrote it directly, or None when a person
    applied it (the audit log's actor).
    """
    args = tool.input.model_validate(arguments)
    async with db.async_session() as session:
        actor = audit.agent_key(key_id) if key_id else audit.person(user.id)
        audit.act_as(session, actor, group)
        result = await tool.run(session, user, entity_id, args)
    return result.model_dump(mode="json")


def _arguments(args: _Args) -> dict[str, Any]:
    # Unset fields stay unset, so an update keeps what it leaves out.
    return args.model_dump(mode="json", exclude_unset=True)


async def ask(
    tool: WriteTool,
    *,
    key_id: uuid.UUID,
    user: User,
    entity_id: uuid.UUID,
    mode: str,
    args: _Args,
) -> dict[str, Any]:
    """An agent asks for a write: refused, stored open, or applied at once.

    Returns {"status", "write_id", "result"}; result only once applied.
    """
    if mode == "read_only":
        raise RejectionError(
            "read_only",
            "This Entity lets outside agents read only. The person can change it"
            " in Amicus's Settings.",
        )
    arguments = _arguments(args)
    group = uuid.uuid4()  # one tool call, over several sessions
    async with db.async_session() as session:
        audit.act_as(session, audit.agent_key(key_id), group)
        row = AgentWrite(
            entity_id=entity_id,
            agent_key_id=key_id,
            request_id=args.request_id,
            tool=tool.name,
            arguments=arguments,
        )
        session.add(row)
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            return await _retried(session, key_id, args.request_id, tool, arguments)
        write_id = row.id
    if mode == "ask_first":
        return {"status": "open", "write_id": str(write_id), "result": None}
    try:
        result = await _run(tool, user, entity_id, arguments, key_id, group)
    except Exception:
        # Not written: forget it, so a corrected retry can use the same ID.
        async with db.async_session() as session:
            audit.act_as(session, audit.agent_key(key_id), group)
            await session.delete(await session.get(AgentWrite, write_id))
            await session.commit()
        raise
    async with db.async_session() as session:
        audit.act_as(session, audit.agent_key(key_id), group)
        await session.execute(
            update(AgentWrite)
            .where(AgentWrite.id == write_id)
            .values(status="applied", result=result, answered_at=datetime.now(UTC))
            .execution_options(audit="recorded")
        )
        _status(session, "applied", write_id, entity_id)
        await session.commit()
    return {"status": "applied", "write_id": str(write_id), "result": result}


async def _retried(
    session: AsyncSession,
    key_id: uuid.UUID,
    request_id: uuid.UUID,
    tool: WriteTool,
    arguments: dict,
) -> dict[str, Any]:
    row = await session.scalar(
        select(AgentWrite).where(
            AgentWrite.agent_key_id == key_id, AgentWrite.request_id == request_id
        )
    )
    if row is None or row.tool != tool.name or row.arguments != arguments:
        raise RejectionError(
            "conflict",
            "That request_id was already used for another change. Use a new one,"
            " or retry with the same tool and arguments.",
            409,
        )
    return {"status": row.status, "write_id": str(row.id), "result": row.result}


async def read_write(
    key_id: uuid.UUID, entity_id: uuid.UUID, write_id: uuid.UUID
) -> dict[str, Any]:
    """A change this key asked for: open, applied (with its result) or declined."""
    async with db.async_session() as session:
        row = await session.scalar(
            select(AgentWrite).where(
                AgentWrite.id == write_id,
                AgentWrite.agent_key_id == key_id,
                AgentWrite.entity_id == entity_id,
            )
        )
    if row is None:
        raise NotFoundError()
    return {"status": row.status, "write_id": str(row.id), "result": row.result}


# --- The person's answers -----------------------------------------------------


def _out(row: AgentWrite, key_name: str) -> dtos.AgentWriteOut:
    tool = BY_NAME.get(row.tool)
    return dtos.AgentWriteOut(
        id=row.id,
        tool=row.tool,
        label=tool.label if tool else row.tool,
        agent=key_name,
        arguments=row.arguments,
        status=row.status,  # ty: ignore[invalid-argument-type]
        created_at=row.created_at,
    )


async def list_open(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.AgentWriteOut]:
    """Changes waiting for a person, oldest first."""
    entity = await ledger.entity_for(session, user, entity_id)
    rows = await session.execute(
        select(AgentWrite, AgentKey.name)
        .join(AgentKey, AgentKey.id == AgentWrite.agent_key_id)
        .where(AgentWrite.entity_id == entity.id, AgentWrite.status == "open")
        .order_by(AgentWrite.created_at)
    )
    return [_out(row, name) for row, name in rows.all()]


def _status(
    session: AsyncSession, verb: str, write_id: uuid.UUID, entity_id: uuid.UUID
) -> None:
    audit.record(
        session,
        f"agent_write.{verb}",
        "agent_write",
        write_id,
        entity_id=entity_id,
        fields=["status"],
    )


async def _claim(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    write_id: uuid.UUID,
    to: str,
) -> AgentWrite:
    """Move an open write to `to`, once: of two answers, the first wins."""
    entity = await ledger.entity_for(session, user, entity_id)
    row = await session.scalar(
        update(AgentWrite)
        .where(
            AgentWrite.id == write_id,
            AgentWrite.entity_id == entity.id,
            AgentWrite.status == "open",
        )
        .values(status=to, answered_at=datetime.now(UTC), answered_by=user.id)
        .returning(AgentWrite)
        .execution_options(audit="recorded")
    )
    if row is None:
        exists = await session.scalar(
            select(AgentWrite.id).where(
                AgentWrite.id == write_id, AgentWrite.entity_id == entity.id
            )
        )
        await session.rollback()
        if exists is None:
            raise NotFoundError()
        raise RejectionError(
            "already_decided", "This change was already answered.", 409
        )
    _status(session, to, row.id, entity.id)
    await session.commit()
    return row


async def apply(
    session: AsyncSession, user: User, entity_id: uuid.UUID, write_id: uuid.UUID
) -> dtos.AgentWriteOut:
    """The person applies an open write, as themselves."""
    row = await _claim(session, user, entity_id, write_id, "applied")
    tool = BY_NAME[row.tool]
    try:
        result = await _run(
            tool, user, entity_id, row.arguments, None, audit.group_of(session)
        )
    except Exception:
        # The rules refused it: it stays open, so the person can decline it.
        await session.execute(
            update(AgentWrite)
            .where(AgentWrite.id == row.id)
            .values(status="open", answered_at=None, answered_by=None)
            .execution_options(audit="recorded")
        )
        _status(session, "reopened", row.id, entity_id)
        await session.commit()
        raise
    row.result = result
    await session.commit()
    name = await session.scalar(
        select(AgentKey.name).where(AgentKey.id == row.agent_key_id)
    )
    return _out(row, name or "")


async def decline(
    session: AsyncSession, user: User, entity_id: uuid.UUID, write_id: uuid.UUID
) -> dtos.AgentWriteOut:
    row = await _claim(session, user, entity_id, write_id, "declined")
    name = await session.scalar(
        select(AgentKey.name).where(AgentKey.id == row.agent_key_id)
    )
    return _out(row, name or "")
