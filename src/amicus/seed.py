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

from amicus import audit
from amicus.config import settings
from amicus.models import (
    Document,
    Entity,
    EntityMember,
    Expense,
    OAuthRequest,
    Payment,
    PaymentAllocation,
    Provider,
    Reimbursement,
    ServiceLine,
    User,
    Visit,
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
    audit.off(session)  # fixtures are not anyone's activity
    for model in (
        OAuthRequest,
        Reimbursement,
        Document,
        Payment,
        Expense,
        Visit,
        Provider,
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
    providers: dict[tuple[str, str], Provider] = {}
    for v in data["expenses"]:
        key = (v["entity"], v["provider"])
        if key not in providers:
            providers[key] = Provider(
                id=seed_id(f"{v['entity']}/{v['provider']}"),
                entity_id=seed_id(v["entity"]),
                name=v["provider"],
                kind=v.get("provider_kind", "professional"),
            )
            session.add(providers[key])
    # Each expense starts its own visit unless it names one or has "visit": null.
    for v in data["visits"] + [
        {
            "id": f"vis-{v['id']}",
            "entity": v["entity"],
            "date": v["date"],
            "patient": v["patient"],
            "summary": f"{v['type']} at {v['provider']}",
            "all_claims_in": any(d["type"] == "eob" for d in v["documents"]),
            "no_claim_expected": v.get("coverage", "covered") != "covered",
        }
        for v in data["expenses"]
        if "visit" not in v
    ]:
        session.add(
            Visit(
                id=seed_id(v["id"]),
                entity_id=seed_id(v["entity"]),
                date=date.fromisoformat(v["date"]),
                patient=v["patient"],
                summary=v["summary"],
                all_claims_in=v.get("all_claims_in", False),
                no_claim_expected=v.get("no_claim_expected", False),
            )
        )
    await session.flush()
    for v in data["expenses"]:
        visit = v.get("visit", f"vis-{v['id']}")
        session.add(
            Expense(
                id=seed_id(v["id"]),
                entity_id=seed_id(v["entity"]),
                visit_id=visit and seed_id(visit),
                provider_record=providers[(v["entity"], v["provider"])],
                date=date.fromisoformat(v["date"]),
                patient=v["patient"],
                type=v["type"],
                network_status=v["network_status"],
                coverage=v.get("coverage", "covered"),
                billed_amount=v["billed_amount"],
                allowed_amount=v.get("allowed_amount"),
                plan_paid=v["plan_paid"],
                patient_responsibility=v.get("patient_responsibility"),
                amount_paid=v["amount_paid"],
                payment_method=v["payment_method"],
                service_lines=[
                    ServiceLine(position=i, **line)
                    for i, line in enumerate(v.get("service_lines", []))
                ],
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
    for p in data["payments"]:
        session.add(
            Payment(
                id=seed_id(p["id"]),
                entity_id=seed_id(p["entity"]),
                date=date.fromisoformat(p["date"]),
                amount=p["amount"],
                payment_method=p["payment_method"],
                confirmation_id=p.get("confirmation_id", ""),
                allocations=[
                    PaymentAllocation(
                        expense_id=seed_id(a["expense"]), amount=a["amount"]
                    )
                    for a in p["allocations"]
                ],
            )
        )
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
