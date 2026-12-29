"""Expenses, reimbursements and Entity members."""

import uuid

from fastapi import APIRouter, Response

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import ledger

router = APIRouter(prefix="/api", tags=["ledger"])
ENTITY = "/entities/{entity_id}"
EXPENSE = ENTITY + "/expenses/{expense_id}"


@router.get("/session")
async def get_session_info(session: Session, user: CurrentUser) -> dtos.SessionOut:
    return await ledger.session_for(session, user)


@router.get(ENTITY + "/expenses")
async def list_visits(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.ExpenseOut]:
    return await ledger.list_visits(session, user, entity_id)


@router.post(ENTITY + "/expenses", status_code=201)
async def create_visit(
    entity_id: uuid.UUID, body: dtos.ExpenseIn, session: Session, user: CurrentUser
) -> dtos.ExpenseOut:
    return await ledger.create_visit(session, user, entity_id, body)


@router.put(EXPENSE)
async def update_visit(
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    body: dtos.ExpenseIn,
    session: Session,
    user: CurrentUser,
) -> dtos.ExpenseOut:
    return await ledger.update_visit(session, user, entity_id, expense_id, body)


@router.delete(EXPENSE, status_code=204)
async def delete_visit(
    entity_id: uuid.UUID, expense_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    await ledger.delete_visit(session, user, entity_id, expense_id)
    return Response(status_code=204)


@router.post(EXPENSE + "/reimbursements", status_code=201)
async def add_reimbursement(
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    body: dtos.ReimbursementIn,
    session: Session,
    user: CurrentUser,
) -> dtos.ExpenseOut:
    return await ledger.add_reimbursement(session, user, entity_id, expense_id, body)


@router.delete(EXPENSE + "/reimbursements/{reimbursement_id}")
async def delete_reimbursement(
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    reimbursement_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
) -> dtos.ExpenseOut:
    return await ledger.delete_reimbursement(
        session, user, entity_id, expense_id, reimbursement_id
    )


@router.put(EXPENSE + "/claim")
async def set_claim(
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    body: dtos.ClaimIn,
    session: Session,
    user: CurrentUser,
) -> dtos.ExpenseOut:
    return await ledger.set_claim(session, user, entity_id, expense_id, body)


@router.delete(EXPENSE + "/claim")
async def clear_claim(
    entity_id: uuid.UUID, expense_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.ExpenseOut:
    return await ledger.clear_claim(session, user, entity_id, expense_id)


@router.get(ENTITY + "/members")
async def list_members(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.MemberOut]:
    return await ledger.list_members(session, user, entity_id)


@router.post(ENTITY + "/members", status_code=201)
async def add_member(
    entity_id: uuid.UUID, body: dtos.MemberIn, session: Session, user: CurrentUser
) -> list[dtos.MemberOut]:
    return await ledger.add_member(session, user, entity_id, body.email)


@router.delete(ENTITY + "/members/{member_id}", status_code=204)
async def remove_member(
    entity_id: uuid.UUID, member_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    await ledger.remove_member(session, user, entity_id, member_id)
    return Response(status_code=204)
