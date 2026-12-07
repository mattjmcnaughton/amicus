"""Data access, always scoped to an Entity the caller can reach."""

import uuid
from typing import Literal

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.models import Entity, EntityMember, Expense, User


async def user_by_email(session: AsyncSession, email: str) -> User | None:
    return await session.scalar(select(User).where(User.email == email.lower()))


async def reachable_entities(session: AsyncSession, user_id: uuid.UUID) -> list[Entity]:
    member_of = select(EntityMember.entity_id).where(EntityMember.user_id == user_id)
    rows = await session.scalars(
        select(Entity)
        .where(or_(Entity.owner_id == user_id, Entity.id.in_(member_of)))
        .order_by(Entity.name)
    )
    return list(rows)


async def reachable_entity(
    session: AsyncSession, user_id: uuid.UUID, entity_id: uuid.UUID
) -> Entity | None:
    member_of = select(EntityMember.entity_id).where(EntityMember.user_id == user_id)
    return await session.scalar(
        select(Entity).where(
            Entity.id == entity_id,
            or_(Entity.owner_id == user_id, Entity.id.in_(member_of)),
        )
    )


async def expenses(session: AsyncSession, entity_id: uuid.UUID) -> list[Expense]:
    rows = await session.scalars(
        select(Expense)
        .where(Expense.entity_id == entity_id)
        .order_by(Expense.date.desc(), Expense.provider)
    )
    return list(rows)


async def expense(
    session: AsyncSession, entity_id: uuid.UUID, expense_id: uuid.UUID, lock=False
) -> Expense | None:
    query = select(Expense).where(
        Expense.entity_id == entity_id, Expense.id == expense_id
    )
    if lock:
        # Serialises reimbursements on one expense so two writes can't pass the cap.
        query = query.with_for_update()
    return await session.scalar(query)


async def members(
    session: AsyncSession, entity: Entity
) -> list[tuple[User, Literal["owner", "member"]]]:
    owner = await session.get_one(User, entity.owner_id)
    rows = await session.scalars(
        select(User)
        .join(EntityMember, EntityMember.user_id == User.id)
        .where(EntityMember.entity_id == entity.id)
        .order_by(User.email)
    )
    listed: list[tuple[User, Literal["owner", "member"]]] = [(owner, "owner")]
    return listed + [(u, "member") for u in rows]
