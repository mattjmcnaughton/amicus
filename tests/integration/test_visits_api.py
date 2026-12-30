"""Visits, providers and payments on real Postgres with the synthetic seed."""

import datetime as dt

import pytest

from amicus.seed import seed_id
from amicus.services import ledger

from .conftest import HOUSEHOLD

BASE = f"/api/entities/{HOUSEHOLD}"
DENTAL_VISIT = str(seed_id("vis-v02"))  # Casey, Nov 18
ANESTHESIA = str(seed_id("v12"))  # Casey's EOB from Nov 20, no visit yet
URGENT_CARE_VISIT = str(seed_id("vis-v04"))  # Robin's
DENTAL = str(seed_id("v02"))  # paid $186.00 by card, bill only


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 7))


def by_id(rows):
    return {r["id"]: r for r in rows}


def test_an_eob_unsure_of_its_visit_waits_with_suggestions_until_linked(client):
    expenses = by_id(client.get(f"{BASE}/expenses").json())
    assert expenses[ANESTHESIA]["visit_id"] is None
    assert expenses[ANESTHESIA]["suggested_visit_ids"] == [DENTAL_VISIT]
    visits = by_id(client.get(f"{BASE}/visits").json())
    assert visits[DENTAL_VISIT]["suggested_claim_ids"] == [ANESTHESIA]

    # A visit is one patient's care: Robin's visit can't take Casey's claim.
    edit = {k: v for k, v in expenses[ANESTHESIA].items() if k != "id"}
    wrong = client.put(
        f"{BASE}/expenses/{ANESTHESIA}", json={**edit, "visit_id": URGENT_CARE_VISIT}
    )
    assert wrong.json()["code"] == "visit_patient_mismatch"

    linked = client.put(
        f"{BASE}/expenses/{ANESTHESIA}", json={**edit, "visit_id": DENTAL_VISIT}
    ).json()
    assert (linked["visit_id"], linked["suggested_visit_ids"]) == (DENTAL_VISIT, [])
    visit = by_id(client.get(f"{BASE}/visits").json())[DENTAL_VISIT]
    assert set(visit["claim_ids"]) == {DENTAL, ANESTHESIA}
    assert visit["suggested_claim_ids"] == []


def test_a_visit_without_eobs_shows_no_eob_yet_until_claims_are_in(client):
    created = client.post(
        f"{BASE}/visits",
        json={"date": "2026-12-01", "patient": "Jordan", "summary": "Knee MRI"},
    )
    assert created.status_code == 201
    visit = created.json()
    assert (visit["status"], visit["claim_ids"]) == ("no_eob_yet", [])

    # Two providers bill for it; only one EOB has arrived.
    claim = {
        "visit_id": visit["id"],
        "date": "2026-12-01",
        "patient": "Jordan",
        "type": "Imaging",
        "billed_amount": 90000,
        "amount_paid": 0,
        "payment_method": "card",
    }
    facility = client.post(
        f"{BASE}/expenses",
        json={**claim, "provider": "Example Imaging Center", "plan_paid": 60000},
    ).json()
    client.post(
        f"{BASE}/expenses",
        json={**claim, "provider": "Example Radiology Group", "plan_paid": None},
    )
    visit = by_id(client.get(f"{BASE}/visits").json())[visit["id"]]
    assert visit["status"] == "waiting_for_eobs"
    assert visit["next_step"].startswith("1 of 2")

    # Deleting the visit keeps its claims, waiting in Needs a visit.
    assert client.delete(f"{BASE}/visits/{visit['id']}").status_code == 204
    kept = by_id(client.get(f"{BASE}/expenses").json())[facility["id"]]
    assert kept["visit_id"] is None


def test_an_upcoming_visit_waits_on_nothing_until_its_date(client, monkeypatch):
    created = client.post(
        f"{BASE}/visits",
        json={"date": "2026-12-21", "patient": "Robin", "summary": "Annual physical"},
    )
    assert created.status_code == 201
    visit = created.json()
    assert visit["status"] == "upcoming"
    assert "EOB" in visit["next_step"] and "No EOB" not in visit["next_step"]

    # The day after the appointment, its EOB is awaited like any visit's.
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 22))
    visit = by_id(client.get(f"{BASE}/visits").json())[visit["id"]]
    assert visit["status"] == "no_eob_yet"


def test_a_logged_expense_starts_its_own_visit_and_reuses_the_provider(client):
    new = client.post(
        f"{BASE}/expenses",
        json={
            "date": "2026-12-02",
            "patient": "Robin",
            "provider": "willowbrook dermatology",
            "type": "Specialist",
            "billed_amount": 20000,
            "plan_paid": None,
            "amount_paid": 0,
            "payment_method": "card",
        },
    ).json()
    assert new["visit_id"] is not None
    assert new["provider"] == "Willowbrook Dermatology"
    providers = {p["name"]: p for p in client.get(f"{BASE}/providers").json()}
    assert providers["Willowbrook Dermatology"]["claim_count"] == 2

    # Renaming the shared record renames it on every claim; deleting it can't.
    record = providers["Willowbrook Dermatology"]
    client.put(
        f"{BASE}/providers/{record['id']}",
        json={**record, "name": "Willowbrook Skin Clinic"},
    )
    assert by_id(client.get(f"{BASE}/expenses").json())[new["id"]]["provider"] == (
        "Willowbrook Skin Clinic"
    )
    assert client.delete(f"{BASE}/providers/{record['id']}").status_code == 409


def test_a_payment_with_proof_confirms_what_was_paid(client):
    assert by_id(client.get(f"{BASE}/expenses").json())[DENTAL]["lifecycle"][
        "proof"
    ] == ("missing")
    payment = {
        "date": "2026-11-20",
        "amount": 18600,
        "payment_method": "card",
        "allocations": [{"expense_id": DENTAL, "amount": 18600}],
    }
    too_much = {**payment, "allocations": [{"expense_id": DENTAL, "amount": 18601}]}
    rejected = client.post(f"{BASE}/payments", json=too_much).json()
    assert rejected["code"] == "allocations_exceed_payment"
    # A payment without a receipt or confirmation ID doesn't prove anything.
    client.post(f"{BASE}/payments", json=payment)
    dental = by_id(client.get(f"{BASE}/expenses").json())[DENTAL]
    assert (dental["lifecycle"]["proof"], len(dental["payments"])) == ("missing", 1)
    client.post(f"{BASE}/payments", json={**payment, "confirmation_id": "SYN-TXN-1"})
    dental = by_id(client.get(f"{BASE}/expenses").json())[DENTAL]
    assert dental["lifecycle"]["proof"] == "confirmed"


def test_claim_number_search_ignores_case_spaces_and_dashes(client):
    client.put(
        f"{BASE}/expenses/{DENTAL}/claim",
        json={"status": "processed", "claim_number": "EX-2026-77AB"},
    )
    found = client.get(f"{BASE}/expenses", params={"claim_number": "ex 202677ab"})
    assert [e["id"] for e in found.json()] == [DENTAL]
    assert client.get(f"{BASE}/expenses", params={"claim_number": "EX-9"}).json() == []


def test_where_document_claims_land_does_not_depend_on_confirm_order(client):
    """Two providers' claims five days apart, confirmed in either order, each
    start their own visit; a visit a person logged nearby makes both wait."""
    import asyncio

    from amicus import dtos
    from amicus.db import async_session
    from amicus.repositories import ledger as repo

    entity_id = seed_id("e-household")

    def claim(day: int, provider: str) -> dtos.ExpenseIn:
        return dtos.ExpenseIn.model_validate(
            {
                "date": f"2026-03-{day:02d}",
                "patient": "Robin",
                "provider": provider,
                "type": "Lab work",
                "billed_amount": 9000,
                "plan_paid": None,
                "amount_paid": 0,
                "payment_method": "card",
            }
        )

    async def confirm(order, logged_on=None) -> list[bool]:
        async with async_session() as session:
            user = await repo.user_by_email(session, "jordan@example.test")
            assert user is not None
            entity = await repo.reachable_entity(session, user.id, entity_id)
            assert entity is not None
            if logged_on:
                await ledger.build_expense(
                    session, entity, claim(logged_on, "Example Clinic"), "new"
                )
            made = {}
            for day, provider in order:
                made[day] = await ledger.build_expense(
                    session, entity, claim(day, provider), "match"
                )
            waits = [made[d].visit is None for d in (2, 7)]
            await session.rollback()
            return waits

    a, b = (2, "Example Lab"), (7, "Example Imaging")
    assert (
        asyncio.run(confirm([a, b])) == asyncio.run(confirm([b, a])) == [False, False]
    )
    assert (
        asyncio.run(confirm([a, b], 4))
        == asyncio.run(confirm([b, a], 4))
        == [True, True]
    )


def test_service_lines_keep_their_codes_and_explain_them(client):
    checkup = str(seed_id("v08"))  # Jordan's checkup, with a problem visit billed too
    claim = by_id(client.get(f"{BASE}/expenses").json())[checkup]
    visit, problem, _draw = claim["service_lines"]
    assert [e["code"] for e in problem["explanations"]] == [
        "99214",
        "25",
        "R10.9",
        "11",
    ]
    assert visit["explanations"][1]["title"] == (
        "Encounter for general adult medical examination without abnormal findings"
    )
    assert any("preventive visit and a problem visit" in f for f in claim["code_flags"])

    saved = client.put(
        f"{BASE}/expenses/{checkup}/service-lines",
        json=[
            {"code": "99214", "modifiers": ["25"], "diagnosis_codes": ["z0000"]},
            {"revenue_code": "510", "description": "Clinic facility fee"},
        ],
    ).json()
    first, fee = saved["service_lines"]
    assert first["diagnosis_codes"] == ["Z00.00"]
    assert any("billed as a preventive visit" in f for f in first["flags"])
    assert (fee["revenue_code"], fee["explanations"][0]["title"]) == (
        "0510",
        "Hospital clinic",
    )
    refused = client.put(
        f"{BASE}/expenses/{checkup}/service-lines", json=[{"modifiers": ["9999"]}]
    )
    assert refused.status_code == 422
