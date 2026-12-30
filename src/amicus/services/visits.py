"""Visits, providers, service lines and payments for the signed-in User.

A visit holds one patient's care on one occasion and the claims (expenses) each
provider sent for it. A claim may wait without a visit (Needs a visit), and a
visit may have no claims yet (No EOB yet); each lists likely matches for the
other. Statuses come from services/lifecycle.py.
"""

import uuid
from typing import cast

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import (
    Document,
    Entity,
    Expense,
    Payment,
    PaymentAllocation,
    Provider,
    ServiceLine,
    User,
    Visit,
)
from amicus.repositories import ledger as repo
from amicus.services import ledger, lifecycle
from amicus.services.errors import NotFoundError, RejectionError

# --- Providers ----------------------------------------------------------------


async def list_providers(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.ProviderOut]:
    entity = await ledger.entity_for(session, user, entity_id)
    counts = await repo.claim_counts(session, entity.id)
    return [
        dtos.ProviderOut(
            id=p.id,
            name=p.name,
            kind=cast("dtos.ProviderKind", p.kind),
            npi=p.npi,
            address=p.address,
            note=p.note,
            claim_count=counts.get(p.id, 0),
        )
        for p in await repo.providers(session, entity.id)
    ]


async def _provider(
    session: AsyncSession, user: User, entity_id: uuid.UUID, provider_id: uuid.UUID
) -> Provider:
    entity = await ledger.entity_for(session, user, entity_id)
    found = await _provider_of(session, entity.id, provider_id)
    if found is None:
        raise NotFoundError()
    return found


async def _provider_of(
    session: AsyncSession, entity_id: uuid.UUID, provider_id: uuid.UUID
) -> Provider | None:
    return await session.scalar(
        select(Provider).where(
            Provider.entity_id == entity_id, Provider.id == provider_id
        )
    )


async def _name_free(
    session: AsyncSession, entity_id: uuid.UUID, name: str, keep: uuid.UUID | None
) -> None:
    taken = await session.scalar(
        select(Provider.id).where(
            Provider.entity_id == entity_id,
            func.lower(Provider.name) == name.lower(),
            Provider.id.is_distinct_from(keep),
        )
    )
    if taken:
        raise RejectionError(
            "provider_exists", "A provider with that name is already listed.", 409
        )


async def create_provider(
    session: AsyncSession, user: User, entity_id: uuid.UUID, data: dtos.ProviderIn
) -> list[dtos.ProviderOut]:
    entity = await ledger.entity_for(session, user, entity_id)
    name = " ".join(data.name.split())
    await _name_free(session, entity.id, name, None)
    session.add(Provider(entity_id=entity.id, **{**data.model_dump(), "name": name}))
    await session.commit()
    return await list_providers(session, user, entity_id)


async def update_provider(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    provider_id: uuid.UUID,
    data: dtos.ProviderIn,
) -> list[dtos.ProviderOut]:
    """Edits the shared record, so a rename shows on every claim from it."""
    provider = await _provider(session, user, entity_id, provider_id)
    name = " ".join(data.name.split())
    await _name_free(session, provider.entity_id, name, provider.id)
    for key, value in {**data.model_dump(exclude_unset=True), "name": name}.items():
        setattr(provider, key, value)
    await session.commit()
    return await list_providers(session, user, entity_id)


async def delete_provider(
    session: AsyncSession, user: User, entity_id: uuid.UUID, provider_id: uuid.UUID
) -> list[dtos.ProviderOut]:
    provider = await _provider(session, user, entity_id, provider_id)
    if await session.scalar(
        select(Expense.id).where(Expense.provider_id == provider.id)
    ):
        raise RejectionError(
            "provider_in_use", "Claims name this provider. Edit it instead.", 409
        )
    await session.delete(provider)
    await session.commit()
    return await list_providers(session, user, entity_id)


# --- Visits -------------------------------------------------------------------


def visit_out(visit: Visit, unlinked: list[lifecycle.ClaimRef]) -> dtos.VisitOut:
    facts = ledger.visit_facts(visit)
    stage = lifecycle.visit_stage(facts, ledger.today())
    return dtos.VisitOut(
        id=visit.id,
        date=visit.date,
        patient=visit.patient,
        summary=visit.summary,
        note=visit.note,
        provider_id=visit.provider_id,
        provider=visit.provider_record.name if visit.provider_record else None,
        category=cast("dtos.Category | None", visit.category),
        all_claims_in=visit.all_claims_in,
        no_claim_expected=visit.no_claim_expected,
        claim_ids=[c.id for c in visit.claims],
        status=stage.status,
        next_step=stage.next_step,
        suggested_claim_ids=cast(
            "list[uuid.UUID]",
            []
            if visit.no_claim_expected
            else lifecycle.suggest_claims(facts, unlinked),
        ),
    )


async def _unlinked(session: AsyncSession, entity_id: uuid.UUID) -> list:
    rows = await session.scalars(
        select(Expense).where(
            Expense.entity_id == entity_id, Expense.visit_id.is_(None)
        )
    )
    return [ledger.claim_ref(e) for e in rows]


async def list_visits(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.VisitOut]:
    entity = await ledger.entity_for(session, user, entity_id)
    unlinked = await _unlinked(session, entity.id)
    return [visit_out(v, unlinked) for v in await repo.visits(session, entity.id)]


async def _visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> Visit:
    entity = await ledger.entity_for(session, user, entity_id)
    found = await repo.visit(session, entity.id, visit_id)
    if found is None:
        raise NotFoundError()
    return found


def _known_patient(people: list[str], patient: str) -> None:
    if patient not in people:
        raise RejectionError(
            "unknown_patient", "Add this person on the People screen first."
        )


async def _visit_reply(session: AsyncSession, visit: Visit) -> dtos.VisitOut:
    await session.refresh(visit, ["claims"])
    return visit_out(visit, await _unlinked(session, visit.entity_id))


async def add_visit(session: AsyncSession, entity: Entity, data: dtos.VisitIn) -> Visit:
    """Adds a visit with no claims yet, past or upcoming; the caller commits.

    Every way a visit is made goes through here: the Log's New visit, an
    agent's add_visit, and a confirmed visit proposal in chat.
    """
    _known_patient(entity.people, data.patient)
    await _own_provider(session, entity.id, data.provider_id)
    visit = Visit(entity_id=entity.id, **data.model_dump())
    session.add(visit)
    await session.flush()
    await session.refresh(visit, ["provider_record"])
    return visit


async def _own_provider(
    session: AsyncSession, entity_id: uuid.UUID, provider_id: uuid.UUID | None
) -> None:
    if (
        provider_id is not None
        and await _provider_of(session, entity_id, provider_id) is None
    ):
        raise RejectionError("unknown_provider", "Pick one of this Entity's providers.")


async def create_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, data: dtos.VisitIn
) -> dtos.VisitOut:
    """A visit with no claims yet: Upcoming until its date, then No EOB yet
    until a claim is linked."""
    entity = await ledger.entity_for(session, user, entity_id)
    visit = await add_visit(session, entity, data)
    await session.commit()
    return await _visit_reply(session, visit)


async def update_visit(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    visit_id: uuid.UUID,
    data: dtos.VisitIn,
) -> dtos.VisitOut:
    visit = await _visit(session, user, entity_id, visit_id)
    if data.patient != visit.patient:
        entity = await ledger.entity_for(session, user, entity_id)
        _known_patient(entity.people, data.patient)
        if visit.claims:
            raise RejectionError(
                "visit_has_claims",
                "Unlink this visit's claims before changing its patient.",
            )
    await _own_provider(session, visit.entity_id, data.provider_id)
    # A field the request leaves out keeps its value, so a client that does not
    # know a newer field (such as provider_id) never clears it.
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(visit, key, value)
    visit.started_from_document = False
    await session.commit()
    return await _visit_reply(session, visit)


async def delete_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> None:
    """Deletes the visit; its claims stay, waiting in Needs a visit."""
    visit = await _visit(session, user, entity_id, visit_id)
    for claim in visit.claims:
        claim.visit_id = None
    await session.delete(visit)
    await session.commit()


# --- Service lines ------------------------------------------------------------


async def set_service_lines(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    lines: list[dtos.ServiceLineIn],
) -> dtos.ExpenseOut:
    """Replaces the claim's service lines, in the order given."""
    entity = await ledger.entity_for(session, user, entity_id)
    expense = await repo.expense(session, entity.id, expense_id, lock=True)
    if expense is None:
        raise NotFoundError()
    # Through the relationship, so the old lines are deleted as orphans and the
    # audit log sees the change.
    expense.service_lines = [
        ServiceLine(position=position, **line.model_dump())
        for position, line in enumerate(lines)
    ]
    await session.commit()
    return await ledger.expense_reply(session, expense)


# --- Payments -----------------------------------------------------------------


def payment_out(payment: Payment) -> dtos.PaymentOut:
    return dtos.PaymentOut(
        id=payment.id,
        date=payment.date,
        amount=payment.amount,
        payment_method=cast("dtos.PaymentMethod", payment.payment_method),
        confirmation_id=payment.confirmation_id,
        proof_document_id=payment.proof_document_id,
        allocations=[
            dtos.AllocationIn(expense_id=a.expense_id, amount=a.amount)
            for a in payment.allocations
        ],
    )


async def list_payments(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.PaymentOut]:
    entity = await ledger.entity_for(session, user, entity_id)
    return [payment_out(p) for p in await repo.payments(session, entity.id)]


async def record_payment(
    session: AsyncSession, user: User, entity_id: uuid.UUID, data: dtos.PaymentIn
) -> dtos.PaymentOut:
    """Records a payment split across the Entity's expenses, with optional proof."""
    entity = await ledger.entity_for(session, user, entity_id)
    ids = [a.expense_id for a in data.allocations]
    if len(set(ids)) != len(ids):
        raise RejectionError("duplicate_expense", "List each expense once.")
    if sum(a.amount for a in data.allocations) > data.amount:
        raise RejectionError(
            "allocations_exceed_payment",
            "The parts can't add up to more than the payment.",
        )
    found = await session.scalars(
        select(Expense.id).where(Expense.entity_id == entity.id, Expense.id.in_(ids))
    )
    if len(set(found)) != len(ids):
        raise NotFoundError()
    if data.proof_document_id and not await session.scalar(
        select(Document.id).where(
            Document.entity_id == entity.id, Document.id == data.proof_document_id
        )
    ):
        raise NotFoundError()
    payment = Payment(
        entity_id=entity.id,
        **data.model_dump(exclude={"allocations"}),
        allocations=[
            PaymentAllocation(expense_id=a.expense_id, amount=a.amount)
            for a in data.allocations
        ],
    )
    session.add(payment)
    await session.commit()
    return payment_out(payment)


async def delete_payment(
    session: AsyncSession, user: User, entity_id: uuid.UUID, payment_id: uuid.UUID
) -> None:
    entity = await ledger.entity_for(session, user, entity_id)
    payment = await session.scalar(
        select(Payment).where(Payment.entity_id == entity.id, Payment.id == payment_id)
    )
    if payment is None:
        raise NotFoundError()
    await session.delete(payment)
    await session.commit()
