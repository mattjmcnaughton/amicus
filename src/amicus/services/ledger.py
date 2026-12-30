"""Expenses, reimbursements and Entity members for the signed-in User.

An expense is one provider's claim for a visit. Visits, providers and payments
have their own module, services/visits.py.
"""

import datetime as dt
import uuid
from typing import Literal, cast

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import (
    CheckinAnswer,
    Claim,
    Entity,
    EntityMember,
    Expense,
    ModelKey,
    Payment,
    Plan,
    Reimbursement,
    User,
    Visit,
)
from amicus.repositories import ledger as repo
from amicus.services import billing_codes, checkin, lifecycle, plans
from amicus.services.errors import ForbiddenError, NotFoundError, RejectionError
from amicus.services.rules import check_reimbursement, check_visit_amounts


async def entity_for(session: AsyncSession, user: User, entity_id: uuid.UUID) -> Entity:
    entity = await repo.reachable_entity(session, user.id, entity_id)
    if entity is None:
        raise NotFoundError()
    return entity


def _role(entity: Entity, user: User) -> Literal["owner", "member"]:
    return "owner" if entity.owner_id == user.id else "member"


async def session_for(session: AsyncSession, user: User) -> dtos.SessionOut:
    entities = await repo.reachable_entities(session, user.id)
    return dtos.SessionOut(
        email=user.email,
        entities=[
            dtos.EntityOut(
                id=e.id,
                name=e.name,
                role=_role(e, user),
                people=e.people,
                checkin_schedule=_schedule_out(e),
            )
            for e in entities
        ],
    )


def _schedule_out(entity: Entity) -> dtos.CheckinScheduleIn:
    return dtos.CheckinScheduleIn(
        weekday=entity.checkin_weekday,
        hour=entity.checkin_hour,
        time_zone=entity.time_zone,
    )


async def set_checkin_schedule(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    body: dtos.CheckinScheduleIn,
) -> dtos.CheckinScheduleIn:
    """The owner chooses when the Entity's weekly check-in is due."""
    entity = await entity_for(session, user, entity_id)
    if entity.owner_id != user.id:
        raise ForbiddenError("Only the owner can change the check-in schedule.")
    checkin.check_schedule(checkin.Schedule(body.weekday, body.hour, body.time_zone))
    entity.checkin_weekday = body.weekday
    entity.checkin_hour = body.hour
    entity.time_zone = body.time_zone
    await session.commit()
    return _schedule_out(entity)


def today() -> dt.date:
    """Today's date; tests replace it to check deadlines on fixed dates."""
    return dt.date.today()


def facts(v: Expense) -> lifecycle.ExpenseFacts:
    return lifecycle.ExpenseFacts(
        date=v.date,
        coverage=v.coverage,
        network_status=v.network_status,
        category=v.category,
        billed_amount=v.billed_amount,
        allowed_amount=v.allowed_amount,
        plan_paid=v.plan_paid,
        patient_responsibility=v.patient_responsibility,
        amount_paid=v.amount_paid,
        payment_method=v.payment_method,
        qualified_medical_expense=v.qualified_medical_expense,
        document_types=frozenset(d.type for d in v.documents),
        reimbursed=sum(r.amount for r in v.reimbursements),
        insurance_reimbursed=sum(
            r.amount for r in v.reimbursements if r.source == "insurance"
        ),
        reimbursement_pending=any(r.pending for r in v.reimbursements),
        claim_status=cast("lifecycle.ClaimStatus", v.claim.status) if v.claim else None,
        claim_submitted_on=v.claim.submitted_on if v.claim else None,
        claim_processed_on=v.claim.processed_on if v.claim else None,
        proven_paid=sum(a.amount for a in v.allocations if proven(a.payment)),
    )


def proven(payment: Payment) -> bool:
    """A payment counts as proof with a receipt or a confirmation ID."""
    return bool(payment.proof_document_id or payment.confirmation_id)


def claim_ref(v: Expense) -> lifecycle.ClaimRef:
    return lifecycle.ClaimRef(v.id, v.date, v.patient, v.provider_id)


def visit_facts(visit: Visit) -> lifecycle.VisitFacts:
    return lifecycle.VisitFacts(
        date=visit.date,
        patient=visit.patient,
        all_claims_in=visit.all_claims_in,
        no_claim_expected=visit.no_claim_expected,
        claims=tuple(lifecycle.claim_status(facts(c)) for c in visit.claims),
        provider_ids=frozenset(c.provider_id for c in visit.claims),
    )


async def all_visit_facts(
    session: AsyncSession, entity_id: uuid.UUID
) -> dict[uuid.UUID, lifecycle.VisitFacts]:
    return {v.id: visit_facts(v) for v in await repo.visits(session, entity_id)}


def deadlines(all_plans: list[plans.Plan], v: Expense) -> lifecycle.Deadlines:
    plan = plans.confirmed_for(all_plans, v.patient, v.date)
    windows = {d.kind: d.window_days for d in plan.deadlines} if plan else {}
    return lifecycle.Deadlines(
        claim_filing_limit=windows.get("claim_filing_limit"),
        internal_appeal=windows.get("internal_appeal"),
    )


def visit_out(
    v: Expense,
    all_plans: list[plans.Plan],
    visits: dict[uuid.UUID, lifecycle.VisitFacts] | None = None,
) -> dtos.ExpenseOut:
    """The expense with its lifecycle. Pass the Entity's visits to suggest one
    for a claim that has none."""
    stage = lifecycle.lifecycle(facts(v), deadlines(all_plans, v), today())
    suggested = (
        lifecycle.suggest_visits(claim_ref(v), visits)
        if visits and v.visit_id is None
        else []
    )
    return dtos.ExpenseOut.model_validate(
        {
            **{c: getattr(v, c) for c in dtos.ExpenseOut.model_fields if hasattr(v, c)},
            "claim": v.claim
            and dtos.ClaimIn.model_validate(v.claim, from_attributes=True),
            "lifecycle": dtos.LifecycleOut.model_validate(stage, from_attributes=True),
            "payments": [
                dtos.AllocationOut(
                    payment_id=a.payment_id,
                    date=a.payment.date,
                    amount=a.amount,
                    payment_method=cast("dtos.PaymentMethod", a.payment.payment_method),
                    proven=proven(a.payment),
                )
                for a in v.allocations
            ],
            "suggested_visit_ids": suggested,
            "service_lines": [
                billing_codes.service_line_out(s) for s in v.service_lines
            ],
            "code_flags": billing_codes.claim_flags(v.service_lines),
        },
        from_attributes=True,
    )


async def expense_reply(session: AsyncSession, expense: Expense) -> dtos.ExpenseOut:
    await session.refresh(
        expense,
        ["documents", "reimbursements", "claim", "service_lines", "allocations"],
    )
    visits = (
        await all_visit_facts(session, expense.entity_id)
        if expense.visit_id is None
        else None
    )
    return visit_out(expense, await plans.plans_of(session, expense.entity_id), visits)


async def list_visits(
    session: AsyncSession, user: User, entity_id: uuid.UUID, claim_number: str = ""
) -> list[dtos.ExpenseOut]:
    entity = await entity_for(session, user, entity_id)
    all_plans = await plans.plans_of(session, entity.id)
    expenses = await repo.expenses(session, entity.id, claim_number)
    visits = (
        await all_visit_facts(session, entity.id)
        if any(v.visit_id is None for v in expenses)
        else None
    )
    return [visit_out(v, all_plans, visits) for v in expenses]


async def linkable_visit(
    session: AsyncSession, entity_id: uuid.UUID, visit_id: uuid.UUID, patient: str
) -> Visit:
    visit = await repo.visit(session, entity_id, visit_id)
    if visit is None:
        raise NotFoundError()
    if visit.patient != patient:
        raise RejectionError(
            "visit_patient_mismatch",
            "A visit is one person's care; pick a visit for the same patient.",
        )
    visit.started_from_document = False  # a person picked it
    return visit


async def build_expense(
    session: AsyncSession,
    entity: Entity,
    data: dtos.ExpenseIn,
    link: Literal["new", "match"],
) -> Expense:
    """Adds a new expense for `data`, linked to `data.visit_id` when given.

    Otherwise "new" starts a visit for it, as when a person logs it. "match", for
    a document, links the one visit with the same patient and date; when a visit
    a person logged or chose is close, it waits in Needs a visit with it
    suggested, and otherwise it starts a visit. A visit another document started
    makes no claim wait, so the result does not depend on confirm order.
    """
    provider = await repo.provider_named(session, entity.id, data.provider)
    expense = Expense(
        entity_id=entity.id,
        provider_record=provider,
        **data.model_dump(exclude={"visit_id", "provider"}),
    )
    if data.visit_id:
        expense.visit = await linkable_visit(
            session, entity.id, data.visit_id, data.patient
        )
    else:
        rows = await repo.visits(session, entity.id) if link == "match" else []
        visits = {v.id: visit_facts(v) for v in rows}
        chosen = {v.id: visits[v.id] for v in rows if not v.started_from_document}
        ref = lifecycle.ClaimRef(None, data.date, data.patient, provider.id)
        matched = lifecycle.confident_visit(ref, visits)
        if matched is not None:
            expense.visit = await repo.visit(session, entity.id, matched)
        elif not lifecycle.suggest_visits(ref, chosen):
            expense.visit = Visit(
                entity_id=entity.id,
                date=data.date,
                patient=data.patient,
                summary=f"{data.type} at {provider.name}"[:200],
                started_from_document=link == "match",
            )
    session.add(expense)
    await session.flush()
    return expense


async def _visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, expense_id: uuid.UUID
) -> Expense:
    entity = await entity_for(session, user, entity_id)
    found = await repo.expense(session, entity.id, expense_id, lock=True)
    if found is None:
        raise NotFoundError()
    return found


async def create_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, data: dtos.ExpenseIn
) -> dtos.ExpenseOut:
    entity = await entity_for(session, user, entity_id)
    expense = await build_expense(session, entity, data, "new")
    await session.commit()
    return await expense_reply(session, expense)


async def update_visit(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    data: dtos.ExpenseIn,
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    reimbursed = sum(r.amount for r in expense.reimbursements)
    check_visit_amounts(data.payment_method, data.amount_paid, reimbursed)
    # Optional fields left out keep their value, so an older form cannot wipe
    # what an EOB filled in (allowed_amount, deductible applied, category).
    values = data.model_dump(exclude_unset=True)
    if (name := values.pop("provider", None)) and name != expense.provider:
        expense.provider_record = await repo.provider_named(
            session, expense.entity_id, name
        )
    linked = values.pop("visit_id", expense.visit_id)
    for key, value in values.items():
        setattr(expense, key, value)
    # Set the key, not the relationship, so the old visit needn't load.
    expense.visit_id = (
        linked
        and (
            await linkable_visit(session, expense.entity_id, linked, expense.patient)
        ).id
    )
    await session.commit()
    return await expense_reply(session, expense)


async def delete_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, expense_id: uuid.UUID
) -> None:
    expense = await _visit(session, user, entity_id, expense_id)
    await session.delete(expense)
    await session.commit()


async def add_reimbursement(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    data: dtos.ReimbursementIn,
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    reimbursed = sum(r.amount for r in expense.reimbursements)
    check_reimbursement(
        expense.payment_method, expense.amount_paid, reimbursed, data.amount
    )
    expense.reimbursements.append(Reimbursement(**data.model_dump()))
    await session.commit()
    return await expense_reply(session, expense)


async def delete_reimbursement(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    reimbursement_id: uuid.UUID,
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    found = next((r for r in expense.reimbursements if r.id == reimbursement_id), None)
    if found is None:
        raise NotFoundError()
    expense.reimbursements.remove(found)
    await session.commit()
    return await expense_reply(session, expense)


async def set_claim(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    data: dtos.ClaimIn,
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    if expense.claim is None:
        expense.claim = Claim(**data.model_dump())
    else:
        for key, value in data.model_dump().items():
            setattr(expense.claim, key, value)
    await session.commit()
    return await expense_reply(session, expense)


async def clear_claim(
    session: AsyncSession, user: User, entity_id: uuid.UUID, expense_id: uuid.UUID
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    expense.claim = None
    await session.commit()
    return await expense_reply(session, expense)


async def onboarding(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> dtos.OnboardingOut:
    entity = await entity_for(session, user, entity_id)
    return dtos.OnboardingOut(
        plan=any(
            p.status == "confirmed" for p in await plans.plans_of(session, entity.id)
        ),
        people=entity.people != ["Me"],
        providers=bool(await repo.providers(session, entity.id)),
        model_key=await session.get(ModelKey, user.id) is not None,
    )


def _person_taken(entity: Entity, name: str) -> None:
    if name.casefold() in (p.casefold() for p in entity.people):
        raise RejectionError(
            "person_exists", "This Entity already has a person with that name.", 409
        )


async def add_person(
    session: AsyncSession, user: User, entity_id: uuid.UUID, name: str
) -> list[str]:
    entity = await entity_for(session, user, entity_id)
    name = name.strip()
    _person_taken(entity, name)
    entity.people = [*entity.people, name]
    await session.commit()
    return entity.people


async def rename_person(
    session: AsyncSession, user: User, entity_id: uuid.UUID, old: str, new: str
) -> list[str]:
    """Renames the person everywhere: the Entity, its expenses and its plans."""
    entity = await entity_for(session, user, entity_id)
    new = new.strip()
    if old not in entity.people:
        raise NotFoundError()
    if new != old:
        _person_taken(entity, new)
    entity.people = [new if p == old else p for p in entity.people]
    for model in (Expense, Visit, CheckinAnswer):
        await session.execute(
            update(model)
            .where(model.entity_id == entity.id, model.patient == old)
            .values(patient=new)
            # The Entity's entry for `people` says it: a person was renamed.
            .execution_options(audit="covered")
        )
    for plan in await session.scalars(select(Plan).where(Plan.entity_id == entity.id)):
        if old in plan.covered_members:
            plan.covered_members = [
                new if p == old else p for p in plan.covered_members
            ]
    await session.commit()
    return entity.people


async def remove_person(
    session: AsyncSession, user: User, entity_id: uuid.UUID, name: str
) -> list[str]:
    """Removes a person no expense or plan names; rename instead to keep records."""
    entity = await entity_for(session, user, entity_id)
    if name not in entity.people:
        raise NotFoundError()
    used = await session.scalar(
        select(Expense.id).where(
            Expense.entity_id == entity.id, Expense.patient == name
        )
    ) or await session.scalar(
        select(Visit.id).where(Visit.entity_id == entity.id, Visit.patient == name)
    )
    plans_of = await session.scalars(select(Plan).where(Plan.entity_id == entity.id))
    if used or any(name in p.covered_members for p in plans_of):
        raise RejectionError(
            "person_in_use",
            "Expenses, visits or plans name this person. Rename them instead.",
            409,
        )
    entity.people = [p for p in entity.people if p != name]
    await session.execute(
        delete(CheckinAnswer)
        .where(CheckinAnswer.entity_id == entity.id, CheckinAnswer.patient == name)
        # The Entity's entry for `people` says it: a person was removed.
        .execution_options(audit="covered")
    )
    await session.commit()
    return entity.people


async def list_members(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.MemberOut]:
    entity = await entity_for(session, user, entity_id)
    return [
        dtos.MemberOut(user_id=u.id, email=u.email, role=role)
        for u, role in await repo.members(session, entity)
    ]


async def add_member(
    session: AsyncSession, user: User, entity_id: uuid.UUID, email: str
) -> list[dtos.MemberOut]:
    entity = await entity_for(session, user, entity_id)
    if entity.owner_id != user.id:
        raise ForbiddenError("Only the Entity's owner can add members.")
    member = await repo.user_by_email(session, email)
    if member is None:
        # Until real sign-in exists, a User record is just its email.
        member = User(email=email.lower())
        session.add(member)
        await session.flush()
    if (
        member.id != entity.owner_id
        and await session.get(EntityMember, (entity.id, member.id)) is None
    ):
        session.add(EntityMember(entity_id=entity.id, user_id=member.id))
    await session.commit()
    return await list_members(session, user, entity_id)


async def remove_member(
    session: AsyncSession, user: User, entity_id: uuid.UUID, member_id: uuid.UUID
) -> None:
    """The owner removes a member, or a member leaves."""
    entity = await entity_for(session, user, entity_id)
    if entity.owner_id != user.id and member_id != user.id:
        raise ForbiddenError("Only the Entity's owner can remove other members.")
    membership = await session.get(EntityMember, (entity.id, member_id))
    if membership is None:
        raise NotFoundError()
    await session.delete(membership)
    await session.commit()
