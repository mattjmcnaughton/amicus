"""Visits, reimbursements and Entity members for the signed-in User."""

import uuid
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import Entity, EntityMember, Reimbursement, User, Visit
from amicus.repositories import ledger as repo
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


def visit_out(v: Visit) -> dtos.VisitOut:
    return dtos.VisitOut.model_validate(v, from_attributes=True)


async def list_visits(
    session: AsyncSession, user: User, entity_id: uuid.UUID
) -> list[dtos.VisitOut]:
    entity = await entity_for(session, user, entity_id)
    return [visit_out(v) for v in await repo.visits(session, entity.id)]


async def _visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> Visit:
    entity = await entity_for(session, user, entity_id)
    found = await repo.visit(session, entity.id, visit_id, lock=True)
    if found is None:
        raise NotFoundError()
    return found


async def create_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, data: dtos.VisitIn
) -> dtos.VisitOut:
    entity = await entity_for(session, user, entity_id)
    visit = Visit(entity_id=entity.id, **data.model_dump())
    session.add(visit)
    await session.commit()
    await session.refresh(visit, ["documents", "reimbursements"])
    return visit_out(visit)


async def update_visit(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    visit_id: uuid.UUID,
    data: dtos.VisitIn,
) -> dtos.VisitOut:
    visit = await _visit(session, user, entity_id, visit_id)
    reimbursed = sum(r.amount for r in visit.reimbursements)
    check_visit_amounts(data.paid_with, data.you_paid, reimbursed)
    # Optional fields left out keep their value, so an older form cannot wipe
    # what an EOB filled in (allowed, deductible applied, category).
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(visit, key, value)
    await session.commit()
    await session.refresh(visit, ["documents", "reimbursements"])
    return visit_out(visit)


async def delete_visit(
    session: AsyncSession, user: User, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> None:
    visit = await _visit(session, user, entity_id, visit_id)
    await session.delete(visit)
    await session.commit()


async def add_reimbursement(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    visit_id: uuid.UUID,
    data: dtos.ReimbursementIn,
) -> dtos.VisitOut:
    visit = await _visit(session, user, entity_id, visit_id)
    reimbursed = sum(r.amount for r in visit.reimbursements)
    check_reimbursement(visit.paid_with, visit.you_paid, reimbursed, data.amount)
    visit.reimbursements.append(Reimbursement(**data.model_dump()))
    await session.commit()
    await session.refresh(visit, ["documents", "reimbursements"])
    return visit_out(visit)


async def delete_reimbursement(
    session: AsyncSession,
    user: User,
    entity_id: uuid.UUID,
    visit_id: uuid.UUID,
    reimbursement_id: uuid.UUID,
) -> dtos.VisitOut:
    visit = await _visit(session, user, entity_id, visit_id)
    found = next((r for r in visit.reimbursements if r.id == reimbursement_id), None)
    if found is None:
        raise NotFoundError()
    visit.reimbursements.remove(found)
    await session.commit()
    await session.refresh(visit, ["documents", "reimbursements"])
    return visit_out(visit)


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
