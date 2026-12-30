"""Chat, document extraction and plans, through real uploads of the synthetic PDFs.

The stub model reads the generated fixtures, so nothing leaves the test.
"""

import asyncio
import datetime as dt
import json
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from amicus.db import async_session
from amicus.seed import seed_id
from amicus.services import ledger, llm

from .conftest import HOUSEHOLD, OUTSIDER

FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
ENTITY = f"/api/entities/{HOUSEHOLD}"
HARBORLINE = seed_id("v06")  # out of network, insurer's figures unknown


def conversation(client) -> str:
    return client.post(f"{ENTITY}/conversations").json()["id"]


def send(client, conversation_id, text="", pdf=None):
    files = (
        {"file": (pdf, (FIXTURES / pdf).read_bytes(), "application/pdf")}
        if pdf
        else None
    )
    response = client.post(
        f"{ENTITY}/conversations/{conversation_id}/messages",
        data={"text": text},
        files=files,
    )
    assert response.status_code == 200, response.json()
    return response.json()["messages"][-1]


def expense(client, expense_id):
    expenses = client.get(f"{ENTITY}/expenses").json()
    return next(v for v in expenses if v["id"] == str(expense_id))


def test_an_eob_updates_the_logged_visit_only_once_confirmed(client):
    c = conversation(client)
    reply = send(client, c, pdf="eob-harborline-counseling.pdf")
    proposal = reply["proposal"]
    assert proposal["kind"] == "expense_update"
    assert proposal["expense_id"] == str(HARBORLINE)
    assert proposal["provenance"]["allowed_amount"]["page"] == 1
    assert expense(client, HARBORLINE)["plan_paid"] is None  # not yet

    done = client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    assert done.status_code == 200
    assert done.json()["provenance"]["allowed_amount"]["status"] == "confirmed"
    after = expense(client, HARBORLINE)
    assert (after["allowed_amount"], after["plan_paid"]) == (15000, 9000)
    # What the EOB says Casey owes is recorded; what was paid stays as entered.
    assert (after["patient_responsibility"], after["amount_paid"]) == (9000, 18000)
    assert sorted(d["type"] for d in after["documents"]) == ["eob", "receipt"]
    assert [r["amount"] for r in after["reimbursements"]] == [9000]
    # The EOB means the plan processed the claim; the plan's check to Casey
    # brings the $180.00 paid down to the $90.00 owed.
    assert after["claim"]["status"] == "processed"
    assert after["claim"]["claim_number"] == "SYN-CLM-55021"
    stage = after["lifecycle"]
    assert (stage["claim"], stage["payment"], stage["owed"]) == (
        "processed",
        "paid",
        9000,
    )
    assert stage["reimbursement"] == "submitted"

    again = client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    assert again.status_code == 409


def test_a_discarded_receipt_saves_nothing(client):
    c = conversation(client)
    proposal = send(client, c, pdf="receipt-cedar-hollow-pharmacy.pdf")["proposal"]
    assert proposal["kind"] == "expense_new"
    waiting = client.get(f"{ENTITY}/proposals").json()
    assert waiting == [
        {"id": proposal["id"], "kind": "expense_new", "conversation_id": c}
    ]
    client.act_as("casey@example.test")  # a proposal stays in its own User's chat
    assert client.get(f"{ENTITY}/proposals").json() == []
    client.act_as("jordan@example.test")
    discard = client.post(f"{ENTITY}/proposals/{proposal['id']}/discard")
    assert discard.json()["status"] == "discarded"
    assert len(client.get(f"{ENTITY}/expenses").json()) == 12
    assert client.get(f"{ENTITY}/proposals").json() == []


def test_a_confirmed_receipt_with_an_edit_becomes_a_visit(client):
    c = conversation(client)
    proposal = send(client, c, pdf="receipt-cedar-hollow-pharmacy.pdf")["proposal"]
    done = client.post(
        f"{ENTITY}/proposals/{proposal['id']}/confirm",
        json={"edits": {"payment_method": "fsa"}},
    ).json()
    assert done["provenance"]["payment_method"]["status"] == "edited"
    created = expense(client, done["expense_id"])
    assert created["payment_method"] == "fsa"
    assert created["provider"] == proposal["payload"]["provider"]
    assert len(client.get(f"{ENTITY}/expenses").json()) == 13


def test_sbc_and_eoc_make_one_plan_that_answers_cost_questions(client, monkeypatch):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 7))
    c = conversation(client)
    plan_id = send(client, c, pdf="sbc-example-mutual-ppo.pdf")["proposal"]["plan_id"]
    eoc = send(client, c, pdf="eoc-example-mutual-ppo.pdf")["proposal"]
    assert eoc["plan_id"] == plan_id  # the EOC filled in the same plan

    (plan,) = client.get(f"{ENTITY}/plans").json()
    assert plan["status"] == "proposed"
    assert plan["oon_basis"] == "medicare_pct"
    assert len(plan["deadlines"]) == 3
    # Unconfirmed plans never answer questions.
    reply = send(client, c, "How close is Robin to the deductible?")
    assert "No confirmed plan covers Robin" in reply["text"]

    assert client.post(f"{ENTITY}/plans/{plan_id}/confirm").status_code == 200
    # FSA dates are never extracted, only entered by hand.
    assert plan["fsa_run_out_date"] is None
    edited = client.patch(
        f"{ENTITY}/plans/{plan_id}",
        json={"target": "plan", "field": "fsa_run_out_date", "value": "2027-03-31"},
    )
    assert edited.json()["fsa_run_out_date"] == "2027-03-31"
    assert edited.json()["fsa_grace_period_end"] is None
    bad = client.patch(
        f"{ENTITY}/plans/{plan_id}",
        json={"target": "plan", "field": "fsa_run_out_date", "value": "soon"},
    )
    assert bad.json()["code"] == "invalid_value"
    # Robin's dermatology bill: $80.00 toward the deductible, once confirmed.
    bill = send(client, c, pdf="bill-willowbrook-dermatology.pdf")["proposal"]
    client.post(f"{ENTITY}/proposals/{bill['id']}/confirm", json={})

    (coverage,) = client.get(f"{ENTITY}/coverage").json()
    deductible = next(
        p
        for p in coverage["progress"]
        if (p["tier"], p["kind"]) == ("in", "deductible")
    )
    assert deductible["people"]["Robin"]["applied"] == 8000
    assert deductible["people"]["Robin"]["remaining"] == 192000

    reply = send(client, c, "How close is Robin to the deductible?")
    assert "$80.00 counted of $2,000.00" in reply["text"]
    assert "$1,920.00 left" in reply["text"]


def test_another_users_chat_documents_and_proposals_are_unreachable(client):
    c = conversation(client)
    reply = send(client, c, pdf="eob-harborline-counseling.pdf")
    document = reply["proposal"]["document_id"]
    proposal = reply["proposal"]["id"]
    assert client.get(f"{ENTITY}/documents/{document}/file").status_code == 200

    client.act_as(OUTSIDER)
    assert client.get(f"{ENTITY}/conversations/{c}").status_code == 404
    assert client.get(f"{ENTITY}/documents/{document}/file").status_code == 404
    confirm = client.post(f"{ENTITY}/proposals/{proposal}/confirm", json={})
    assert confirm.status_code == 404


def test_files_that_are_not_documents_are_refused(client):
    c = conversation(client)
    response = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        files={"file": ("notes.txt", b"plain text, not a document", "text/plain")},
    )
    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_file"


@pytest.fixture
def openrouter(monkeypatch):
    """A fake OpenRouter that records each request; no request leaves the test."""
    seen: list[httpx.Request] = []
    extraction = {
        "document_type": "receipt",
        "summary": "A pharmacy receipt.",
        "expense": {"patient": "Robin", "provider": "Example Parkway Pharmacy"},
    }

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        content = json.dumps(extraction)
        return httpx.Response(
            200, json={"choices": [{"message": {"content": content}}]}
        )

    monkeypatch.setattr(llm, "transport", httpx.MockTransport(handle))
    monkeypatch.setattr(llm.settings, "model", "example/model")
    return seen


def test_model_calls_use_the_users_key_on_zero_retention_endpoints(client, openrouter):
    key = "sk-or-v1-" + "0" * 40 + "abcd"  # privacy-scan: allow
    saved = client.put("/api/model-key", json={"key": key}).json()
    assert saved["hint"] == "abcd"
    assert key not in json.dumps(saved)

    send(client, conversation(client), pdf="receipt-cedar-hollow-pharmacy.pdf")
    call = openrouter[-1]
    body = json.loads(call.content)
    assert body["provider"] == {"zdr": True, "data_collection": "deny"}
    assert body["model"] == "example/model"
    assert call.headers["Authorization"] == f"Bearer {key}"

    client.delete("/api/model-key")
    reply = send(client, conversation(client), "How close is Robin to the deductible?")
    assert reply["proposal"] is None
    assert "OpenRouter key" in reply["text"]


def test_editing_a_visit_in_the_log_keeps_what_an_eob_filled_in(client):
    proposal = send(client, conversation(client), pdf="eob-harborline-counseling.pdf")
    client.post(f"{ENTITY}/proposals/{proposal['proposal']['id']}/confirm", json={})
    before = expense(client, HARBORLINE)
    form = {
        k: before[k] for k in ("date", "patient", "provider", "type", "network_status")
    }
    form |= {"billed_amount": 18000, "plan_paid": 9000, "amount_paid": 18000}
    edited = client.put(
        f"{ENTITY}/expenses/{HARBORLINE}",
        json={**form, "payment_method": "card", "note": "x"},
    )
    assert edited.status_code == 200
    assert (edited.json()["allowed_amount"], edited.json()["note"]) == (15000, "x")


def test_uploads_chat_text_and_quotes_are_sealed_in_the_database(client):
    pdf = (FIXTURES / "eob-harborline-counseling.pdf").read_bytes()
    reply = send(client, conversation(client), pdf="eob-harborline-counseling.pdf")
    document = reply["proposal"]["document_id"]
    assert client.get(f"{ENTITY}/documents/{document}/file").content == pdf

    async def raw():
        async with async_session() as session:
            return [
                (await session.execute(text(query))).scalars().all()
                for query in (
                    "SELECT ciphertext FROM document_files",
                    "SELECT text FROM messages WHERE text <> ''",
                    "SELECT provenance FROM proposals",
                )
            ]

    files, messages, provenance = asyncio.run(raw())
    assert len(files) == 1 and b"%PDF" not in files[0]
    assert b"Harborline" not in files[0]
    assert messages and all(m.startswith("enc:v1:") for m in messages)
    assert provenance and all(p.startswith("enc:v1:") for p in provenance)
