"""Load the synthetic seed into a development or test database.

    uv run python -m amicus.seed

Replaces every User, Entity and expense with `fixtures/synthetic/seed.json`, so it
refuses to run unless ENVIRONMENT is development or test.
"""

import asyncio
import json
import uuid
from datetime import date
from pathlib import Path

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.models import (
    Document,
    Entity,
    EntityMember,
    Expense,
    OAuthRequest,
    Reimbursement,
    User,
)

SEED = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic" / "seed.json"
NAMESPACE = uuid.UUID("5e1d0000-0000-4000-8000-00000000a11c")


def seed_id(key: str) -> uuid.UUID:
    """Stable IDs, so a reseed keeps the same URLs."""
    return uuid.uuid5(NAMESPACE, key)


async def load(session: AsyncSession, path: Path = SEED) -> None:
    if settings.environment not in ("development", "test"):
        raise RuntimeError("The synthetic seed loads only in development or test")
    data = json.loads(path.read_text())
    for model in (
        OAuthRequest,
        Reimbursement,
        Document,
        Expense,
        EntityMember,
        Entity,
        User,
    ):
        await session.execute(delete(model))
    for u in data["users"]:
        session.add(User(id=seed_id(u["id"]), email=u["email"]))
    await session.flush()
    for e in data["entities"]:
        session.add(
            Entity(
                id=seed_id(e["id"]),
                name=e["name"],
                owner_id=seed_id(e["owner"]),
                people=e["people"],
            )
        )
    await session.flush()
    for e in data["entities"]:
        for m in e["members"]:
            session.add(EntityMember(entity_id=seed_id(e["id"]), user_id=seed_id(m)))
    for v in data["expenses"]:
        session.add(
            Expense(
                id=seed_id(v["id"]),
                entity_id=seed_id(v["entity"]),
                date=date.fromisoformat(v["date"]),
                patient=v["patient"],
                provider=v["provider"],
                type=v["type"],
                network_status=v["network_status"],
                coverage=v.get("coverage", "covered"),
                billed_amount=v["billed_amount"],
                plan_paid=v["plan_paid"],
                amount_paid=v["amount_paid"],
                payment_method=v["payment_method"],
                documents=[
                    Document(
                        id=seed_id(d["id"]),
                        entity_id=seed_id(v["entity"]),
                        type=d["type"],
                        label=d["id"],
                    )
                    for d in v["documents"]
                ],
            )
        )
    await session.flush()
    for r in data["reimbursements"]:
        session.add(
            Reimbursement(
                id=seed_id(r["id"]),
                expense_id=seed_id(r["expense"]),
                date=date.fromisoformat(r["date"]),
                source=r["source"],
                amount=r["amount"],
            )
        )
    await session.commit()


async def main() -> None:
    from amicus.db import async_session

    async with async_session() as session:
        await load(session)
    print("seeded synthetic data")


if __name__ == "__main__":
    asyncio.run(main())
