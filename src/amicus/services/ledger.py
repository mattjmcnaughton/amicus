"""Expenses, reimbursements and Entity members for the signed-in User."""

import datetime as dt
import uuid
from typing import Literal, cast

from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import Claim, Entity, EntityMember, Expense, Reimbursement, User
from amicus.repositories import ledger as repo
from amicus.services import lifecycle, plans
from amicus.services.errors import ForbiddenError, NotFoundError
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
            dtos.EntityOut(id=e.id, name=e.name, role=_role(e, user), people=e.people)
            for e in entities
        ],
    )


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
    )


def deadlines(all_plans: list[plans.Plan], v: Expense) -> lifecycle.Deadlines:
    plan = plans.confirmed_for(all_plans, v.patient, v.date)
    windows = {d.kind: d.window_days for d in plan.deadlines} if plan else {}
    return lifecycle.Deadlines(
        claim_filing_limit=windows.get("claim_filing_limit"),
        internal_appeal=windows.get("internal_appeal"),
    )


def visit_out(v: Expense, all_plans: list[plans.Plan]) -> dtos.ExpenseOut:
    stage = lifecycle.lifecycle(facts(v), deadlines(all_plans, v), today())
    return dtos.ExpenseOut.model_validate(
        {
            **{c: getattr(v, c) for c in dtos.ExpenseOut.model_fields if hasattr(v, c)},
            "claim": v.claim
            and dtos.ClaimIn.model_validate(v.claim, from_attributes=True),
            "lifecycle": dtos.LifecycleOut.model_validate(stage, from_attributes=True),
        },
        from_attributes=True,
    )


async def _out(session: AsyncSession, expense: Expense) -> dtos.ExpenseOut:
    await session.refresh(expense, ["documents", "reimbursements", "claim"])
    return visit_out(expense, await plans.plans_of(session, expense.entity_id))


async def list_visits(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.ExpenseOut]:
    entity = await entity_for(session, user, entity_id)
    all_plans = await plans.plans_of(session, entity.id)
    return [visit_out(v, all_plans) for v in await repo.expenses(session, entity.id)]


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
    expense = Expense(entity_id=entity.id, **data.model_dump())
    session.add(expense)
    await session.commit()
    return await _out(session, expense)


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
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(expense, key, value)
    await session.commit()
    return await _out(session, expense)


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
    return await _out(session, expense)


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
    return await _out(session, expense)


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
    return await _out(session, expense)


async def clear_claim(
    session: AsyncSession, user: User, entity_id: uuid.UUID, expense_id: uuid.UUID
) -> dtos.ExpenseOut:
    expense = await _visit(session, user, entity_id, expense_id)
    expense.claim = None
    await session.commit()
    return await _out(session, expense)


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
