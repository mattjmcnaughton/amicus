"""The prep before an upcoming visit, through the API and chat, on synthetic data.

The plan is the synthetic Example Mutual PPO SBC, confirmed; Willowbrook
Dermatology was in network on Robin's seeded claim of Nov 24, 2026.
"""

import datetime as dt
from pathlib import Path

import pytest

from amicus.services import ledger

from .conftest import HOUSEHOLD

ENTITY = f"/api/entities/{HOUSEHOLD}"
FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"


@pytest.fixture(autouse=True)
def december(monkeypatch):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 7))


@pytest.fixture
def ppo(client):
    """The synthetic SBC uploaded in chat and confirmed."""
    c = client.post(f"{ENTITY}/conversations").json()["id"]
    sbc = (FIXTURES / "sbc-example-mutual-ppo.pdf").read_bytes()
    reply = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        data={"text": ""},
        files={"file": ("sbc.pdf", sbc, "application/pdf")},
    ).json()["messages"][-1]
    plan_id = reply["proposal"]["plan_id"]
    assert client.post(f"{ENTITY}/plans/{plan_id}/confirm").status_code == 200


def provider_id(client, name):
    providers = client.get(f"{ENTITY}/providers").json()
    return next(p["id"] for p in providers if p["name"] == name)


def visit(client, category, provider="Willowbrook Dermatology", day="2026-12-18"):
    created = client.post(
        f"{ENTITY}/visits",
        json={
            "date": day,
            "patient": "Robin",
            "summary": "Follow-up",
            "provider_id": provider_id(client, provider) if provider else None,
            "category": category,
        },
    )
    assert created.status_code == 201, created.json()
    return created.json()["id"]


def sections(prep):
    return {s["id"]: s for s in prep["sections"]}


def test_a_specialist_follow_up_in_network_on_the_ppo(client, ppo):
    prep = client.get(f"{ENTITY}/visits/{visit(client, 'specialist')}/prep").json()
    by = sections(prep)
    assert prep["network"] == "in"
    assert by["network"]["headline"] == (
        "Willowbrook Dermatology was in network on its last claim, Nov 24, 2026."
    )
    # The SBC's $50 specialist copayment, deductible not applying.
    assert prep["estimate_total"] == 5000
    assert by["referral"]["status"] == "ok"  # a PPO
    assert by["authorization"]["status"] == "unknown"
    assert any("CPT or HCPCS" in q for q in prep["ask_provider"])


def test_imaging_the_sbc_puts_behind_prior_authorization(client, ppo):
    prep = client.get(f"{ENTITY}/visits/{visit(client, 'imaging')}/prep").json()
    auth = sections(prep)["authorization"]
    assert auth["status"] == "act"
    assert auth["headline"] == (
        "Your SBC says an imaging scan needs prior authorization."
    )
    assert "Any referral or prior authorization reference numbers." in prep["bring"]


def test_a_visit_after_the_plan_year_and_another_entitys_visit(client, ppo):
    later = visit(client, "specialist", day="2027-01-08")
    prep = client.get(f"{ENTITY}/visits/{later}/prep").json()
    assert sections(prep)["cost"]["headline"] == (
        "No confirmed plan covers Robin on Jan 8, 2027."
    )
    client.act_as("lee@example.test")
    assert client.get(f"{ENTITY}/visits/{later}/prep").status_code == 404


def test_chat_walks_through_the_same_prep(client, ppo, monkeypatch):
    # After the seeded Dec 8 visit, so the imaging visit is the only upcoming one.
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 9))
    visit(client, "imaging", provider=None)
    client.put(f"{ENTITY}/chat-settings", json={"chat_access": "full"})
    c = client.post(f"{ENTITY}/conversations").json()["id"]
    reply = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        data={"text": "What should Robin sort out before the appointment?"},
    ).json()["messages"][-1]
    assert "Prior authorization (act): Your SBC says an imaging scan" in reply["text"]
    assert "Amicus can't know:" in reply["text"]
    assert "plan" in {c["kind"] for c in reply["citations"]}
