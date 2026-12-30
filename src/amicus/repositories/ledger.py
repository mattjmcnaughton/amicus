"""Data access, always scoped to an Entity the caller can reach."""

import re
import uuid
from typing import Literal

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.models import (
    Claim,
    Entity,
    EntityMember,
    Expense,
    Payment,
    Provider,
    User,
    Visit,
)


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


async def expenses(
    session: AsyncSession, entity_id: uuid.UUID, claim_number: str = ""
) -> list[Expense]:
    query = (
        select(Expense)
        .join(Provider, Provider.id == Expense.provider_id)
        .where(Expense.entity_id == entity_id)
        .order_by(Expense.date.desc(), Provider.name)
    )
    if claim_number.strip():
        # Claim numbers are copied by hand, so ignore case, spaces and dashes.
        wanted = "".join(c for c in claim_number if c.isalnum()).lower()
        stored = func.lower(
            func.regexp_replace(Claim.claim_number, "[^A-Za-z0-9]", "", "g")
        )
        query = query.join(Claim, Claim.expense_id == Expense.id).where(
            stored.contains(wanted, autoescape=True)
        )
    return list(await session.scalars(query))


# Words a printed provider name adds that don't change who it is: legal forms,
# degrees and "the" ("WILLOWBROOK DERMATOLOGY, PC" is Willowbrook Dermatology).
_NAME_EXTRAS = {
    "the", "llc", "pllc", "pc", "pa", "inc", "ltd", "md", "do", "dds", "associates"
}  # fmt: skip
_NPI = re.compile(r"^\d{10}$")


def provider_key(name: str) -> str:
    """A provider name with case, punctuation and those extra words removed."""
    words = re.sub(r"[^a-z0-9]+", " ", name.casefold().replace(".", "")).split()
    return " ".join(w for w in words if w not in _NAME_EXTRAS)


async def matching_provider(
    session: AsyncSession, entity_id: uuid.UUID, name: str, npi: str | None = None
) -> tuple[Provider, Literal["npi", "name"]] | None:
    """The Entity's provider a document's `name` and `npi` mean: the one with
    that NPI, else the one with that name (ignoring case), else the only one
    whose name is the same once case, punctuation and legal suffixes go."""
    if npi and _NPI.match(npi):
        found = await session.scalar(
            select(Provider).where(Provider.entity_id == entity_id, Provider.npi == npi)
        )
        if found is not None:
            return found, "npi"
    name = " ".join(name.split())
    found = await session.scalar(
        select(Provider).where(
            Provider.entity_id == entity_id, func.lower(Provider.name) == name.lower()
        )
    )
    if found is not None:
        return found, "name"
    key = provider_key(name)
    same = [
        p for p in await providers(session, entity_id) if provider_key(p.name) == key
    ]
    return (same[0], "name") if key and len(same) == 1 else None


def add_details(provider: Provider, npi: str | None, address: str | None) -> None:
    """Fills an NPI or address the provider lacks; never replaces one."""
    if npi and _NPI.match(npi) and not provider.npi:
        provider.npi = npi
    if address and not provider.address:
        provider.address = " ".join(address.split())[:300]


async def provider_named(
    session: AsyncSession,
    entity_id: uuid.UUID,
    name: str,
    npi: str | None = None,
    address: str | None = None,
) -> Provider:
    """The Entity's provider `name` and `npi` mean (matching_provider), with any
    details it lacked filled in, or a new one."""
    matched = await matching_provider(session, entity_id, name, npi)
    if matched is not None:
        found = matched[0]
    else:
        found = Provider(
            entity_id=entity_id,
            name=" ".join(name.split()),
            kind="professional",
            npi="",
            address="",
        )
        session.add(found)
    add_details(found, npi, address)
    await session.flush()
    return found


async def providers(session: AsyncSession, entity_id: uuid.UUID) -> list[Provider]:
    rows = await session.scalars(
        select(Provider).where(Provider.entity_id == entity_id).order_by(Provider.name)
    )
    return list(rows)


async def claim_counts(session: AsyncSession, entity_id: uuid.UUID) -> dict:
    rows = await session.execute(
        select(Expense.provider_id, func.count())
        .where(Expense.entity_id == entity_id)
        .group_by(Expense.provider_id)
    )
    return dict(rows.tuples().all())


async def visits(session: AsyncSession, entity_id: uuid.UUID) -> list[Visit]:
    rows = await session.scalars(
        select(Visit)
        .where(Visit.entity_id == entity_id)
        .order_by(Visit.date.desc(), Visit.patient)
    )
    return list(rows)


async def visit(
    session: AsyncSession, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> Visit | None:
    return await session.scalar(
        select(Visit).where(Visit.entity_id == entity_id, Visit.id == visit_id)
    )


async def payments(session: AsyncSession, entity_id: uuid.UUID) -> list[Payment]:
    rows = await session.scalars(
        select(Payment)
        .where(Payment.entity_id == entity_id)
        .order_by(Payment.date.desc())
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
        query = query.with_for_update(of=Expense)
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
