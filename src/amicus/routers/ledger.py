"""Expenses, reimbursements and Entity members."""

import uuid

from fastapi import APIRouter, Query, Request, Response

from amicus import dtos
from amicus.auth import CurrentUser, Session, session_token
from amicus.config import settings
from amicus.services import auth, export, ledger, spending

router = APIRouter(prefix="/api", tags=["ledger"])
ENTITY = "/entities/{entity_id}"
EXPENSE = ENTITY + "/expenses/{expense_id}"


@router.get("/session")
async def get_session_info(
    request: Request, response: Response, session: Session, user: CurrentUser
) -> dtos.SessionOut:
    response.headers["Cache-Control"] = "no-store"
    out = await ledger.session_for(session, user)
    out.admin = settings.is_admin(user.email)
    token = session_token(request)
    if token:
        out.csrf_token = auth.csrf_token(token, settings)
    return out


@router.get(ENTITY + "/expenses")
async def list_visits(
    entity_id: uuid.UUID, session: Session, user: CurrentUser, claim_number: str = ""
) -> list[dtos.ExpenseOut]:
    """Every expense, or only those whose claim number contains `claim_number`."""
    return await ledger.list_visits(session, user, entity_id, claim_number[:50])


@router.get(ENTITY + "/spending")
async def get_spending(
    entity_id: uuid.UUID,
    session: Session,
    user: CurrentUser,
    year: int | None = Query(default=None, ge=2000, le=2100),
) -> dtos.SpendingOut:
    """Spending by person and month for a year, beside national percentiles."""
    today = ledger.today()
    return await spending.spending_for(
        session, user, entity_id, year or today.year, today
    )


@router.get(ENTITY + "/export")
async def download_export(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    """A zip of every record and uploaded file, for the person's own machine."""
    entity = await ledger.entity_for(session, user, entity_id)
    return Response(
        await export.build(session, entity),
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="amicus-export-{ledger.today()}.zip"'
            ),
            "Cache-Control": "private, no-store",
        },
    )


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


@router.get(ENTITY + "/onboarding")
async def onboarding(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.OnboardingOut:
    """Setup steps done: plan (SBC upload) first, then people, providers, model key."""
    return await ledger.onboarding(session, user, entity_id)


@router.post(ENTITY + "/people", status_code=201)
async def add_person(
    entity_id: uuid.UUID, body: dtos.PersonIn, session: Session, user: CurrentUser
) -> list[str]:
    return await ledger.add_person(session, user, entity_id, body.name)


@router.put(ENTITY + "/people/{name}")
async def rename_person(
    entity_id: uuid.UUID,
    name: str,
    body: dtos.PersonIn,
    session: Session,
    user: CurrentUser,
) -> list[str]:
    return await ledger.rename_person(session, user, entity_id, name, body.name)


@router.delete(ENTITY + "/people/{name}")
async def remove_person(
    entity_id: uuid.UUID, name: str, session: Session, user: CurrentUser
) -> list[str]:
    return await ledger.remove_person(session, user, entity_id, name)


@router.put(ENTITY + "/checkin-schedule")
async def set_checkin_schedule(
    entity_id: uuid.UUID,
    body: dtos.CheckinScheduleIn,
    session: Session,
    user: CurrentUser,
) -> dtos.CheckinScheduleIn:
    return await ledger.set_checkin_schedule(session, user, entity_id, body)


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
