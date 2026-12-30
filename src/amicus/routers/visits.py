"""Visits, providers, service lines and payments."""

import uuid

from fastapi import APIRouter, Response

from amicus import dtos
from amicus.auth import CurrentUser, Session
from amicus.services import visit_prep, visits

router = APIRouter(prefix="/api/entities/{entity_id}", tags=["visits"])


@router.get("/visits")
async def list_visits(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.VisitOut]:
    return await visits.list_visits(session, user, entity_id)


@router.post("/visits", status_code=201)
async def create_visit(
    entity_id: uuid.UUID, body: dtos.VisitIn, session: Session, user: CurrentUser
) -> dtos.VisitOut:
    return await visits.create_visit(session, user, entity_id, body)


@router.put("/visits/{visit_id}")
async def update_visit(
    entity_id: uuid.UUID,
    visit_id: uuid.UUID,
    body: dtos.VisitIn,
    session: Session,
    user: CurrentUser,
) -> dtos.VisitOut:
    return await visits.update_visit(session, user, entity_id, visit_id, body)


@router.delete("/visits/{visit_id}", status_code=204)
async def delete_visit(
    entity_id: uuid.UUID, visit_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    await visits.delete_visit(session, user, entity_id, visit_id)
    return Response(status_code=204)


@router.get("/visits/{visit_id}/prep")
async def prepare_for_visit(
    entity_id: uuid.UUID, visit_id: uuid.UUID, session: Session, user: CurrentUser
) -> dtos.VisitPrepOut:
    return await visit_prep.visit_prep(session, user, entity_id, visit_id)


@router.get("/providers")
async def list_providers(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.ProviderOut]:
    return await visits.list_providers(session, user, entity_id)


@router.post("/providers", status_code=201)
async def create_provider(
    entity_id: uuid.UUID, body: dtos.ProviderIn, session: Session, user: CurrentUser
) -> list[dtos.ProviderOut]:
    return await visits.create_provider(session, user, entity_id, body)


@router.put("/providers/{provider_id}")
async def update_provider(
    entity_id: uuid.UUID,
    provider_id: uuid.UUID,
    body: dtos.ProviderIn,
    session: Session,
    user: CurrentUser,
) -> list[dtos.ProviderOut]:
    return await visits.update_provider(session, user, entity_id, provider_id, body)


@router.delete("/providers/{provider_id}")
async def delete_provider(
    entity_id: uuid.UUID, provider_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.ProviderOut]:
    return await visits.delete_provider(session, user, entity_id, provider_id)


@router.put("/expenses/{expense_id}/service-lines")
async def set_service_lines(
    entity_id: uuid.UUID,
    expense_id: uuid.UUID,
    body: list[dtos.ServiceLineIn],
    session: Session,
    user: CurrentUser,
) -> dtos.ExpenseOut:
    return await visits.set_service_lines(session, user, entity_id, expense_id, body)


@router.get("/payments")
async def list_payments(
    entity_id: uuid.UUID, session: Session, user: CurrentUser
) -> list[dtos.PaymentOut]:
    return await visits.list_payments(session, user, entity_id)


@router.post("/payments", status_code=201)
async def record_payment(
    entity_id: uuid.UUID, body: dtos.PaymentIn, session: Session, user: CurrentUser
) -> dtos.PaymentOut:
    return await visits.record_payment(session, user, entity_id, body)


@router.delete("/payments/{payment_id}", status_code=204)
async def delete_payment(
    entity_id: uuid.UUID, payment_id: uuid.UUID, session: Session, user: CurrentUser
) -> Response:
    await visits.delete_payment(session, user, entity_id, payment_id)
    return Response(status_code=204)
