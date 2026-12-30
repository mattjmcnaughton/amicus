"""Chat, document extraction and plans, through real uploads of the synthetic PDFs.

The stub model reads the generated fixtures, so nothing leaves the test.
"""

import asyncio
import base64
import csv
import datetime as dt
import io
import json
import re
import zipfile
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest
from sqlalchemy import text

from amicus.db import async_session
from amicus.seed import seed_id
from amicus.services import ledger, llm

from .conftest import CASEY, HOUSEHOLD, OUTSIDER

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
    # What the receipt paid is a payment, proven by the receipt, so the claim
    # sheet's Payments section agrees with "Paid, confirmed".
    assert created["lifecycle"]["proof"] == "confirmed"
    assert [
        (p["amount"], p["payment_method"], p["proven"]) for p in created["payments"]
    ] == [(created["amount_paid"], "fsa", True)]


def test_a_receipt_for_a_logged_expense_records_the_payment_with_proof(
    client, monkeypatch
):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 7))
    logged = client.post(
        f"{ENTITY}/expenses",
        json={
            "date": "2026-12-01",
            "patient": "Jordan",
            "provider": "Cedar Hollow Pharmacy",
            "type": "Prescription",
            "billed_amount": 4800,
            "plan_paid": 3800,
            "patient_responsibility": 1000,
            "amount_paid": 0,
            "payment_method": "card",
        },
    ).json()
    assert logged["lifecycle"]["payment"] == "balance_due"
    proposal = send(
        client, conversation(client), pdf="receipt-cedar-hollow-pharmacy.pdf"
    )["proposal"]
    assert proposal["kind"] == "expense_update"
    assert proposal["payload"]["amount_paid"] == 1000
    done = client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    assert done.status_code == 200, done.json()

    after = expense(client, logged["id"])
    assert (after["amount_paid"], after["payment_method"]) == (1000, "cash")
    assert [(p["amount"], p["proven"]) for p in after["payments"]] == [(1000, True)]
    assert after["lifecycle"]["payment"] == "paid"
    assert after["lifecycle"]["proof"] == "confirmed"
    receipt = next(d for d in after["documents"] if d["type"] == "receipt")
    (payment,) = [
        p
        for p in client.get(f"{ENTITY}/payments").json()
        if p["proof_document_id"] == receipt["id"]
    ]
    assert payment["allocations"] == [{"expense_id": logged["id"], "amount": 1000}]
    # The receipt prints no payment date, so the day it was confirmed; never
    # its date of service.
    assert payment["date"] == "2026-12-07" != proposal["payload"]["date"]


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

    waiting = {p["kind"] for p in client.get(f"{ENTITY}/proposals").json()}
    assert "plan" in waiting
    assert client.post(f"{ENTITY}/plans/{plan_id}/confirm").status_code == 200
    # Confirming on the review screen decides the chat proposal too.
    assert client.get(f"{ENTITY}/proposals").json() == []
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


def test_an_sbc_proposes_the_entitys_own_names_and_a_repeat_changes_nothing(
    client, monkeypatch
):
    # People entered with full names, as a new account does; the SBC prints
    # "Jordan Example, Casey Example, Robin Example" and the model may answer
    # with first names only.
    for name in ("Jordan", "Robin"):
        renamed = client.put(
            f"{ENTITY}/people/{name}", json={"name": f"{name} Example"}
        )
        assert renamed.status_code == 200
    c = conversation(client)
    plan_id = send(client, c, pdf="sbc-example-mutual-ppo.pdf")["proposal"]["plan_id"]
    (plan,) = client.get(f"{ENTITY}/plans").json()
    assert sorted(plan["covered_members"]) == [
        "Casey",
        "Jordan Example",
        "Robin Example",
    ]
    assert client.post(f"{ENTITY}/plans/{plan_id}/confirm").status_code == 200

    # The same SBC file again is not read: the reply says so at once, links the
    # plan, and nothing waits.
    def no_model(*args, **kwargs):
        raise AssertionError("the model was asked to read a known plan file")

    monkeypatch.setattr(llm, "extract", no_model)
    again = send(client, c, pdf="sbc-example-mutual-ppo.pdf")
    assert again["text"] == "This plan is already confirmed."
    assert (again["proposal"]["status"], again["proposal"]["plan_id"]) == (
        "confirmed",
        plan_id,
    )
    (plan,) = client.get(f"{ENTITY}/plans").json()
    assert plan["status"] == "confirmed"
    assert client.get(f"{ENTITY}/proposals").json() == []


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


def test_export_holds_every_record_and_the_uploaded_file(client):
    pdf = "eob-harborline-counseling.pdf"
    reply = send(client, conversation(client), pdf=pdf)
    client.post(f"{ENTITY}/proposals/{reply['proposal']['id']}/confirm", json={})
    expenses = client.get(f"{ENTITY}/expenses").json()
    client.act_as(CASEY)  # a member, not the owner

    response = client.get(f"{ENTITY}/export")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.headers["content-disposition"].startswith("attachment;")
    archive = zipfile.ZipFile(io.BytesIO(response.content))
    records = json.loads(archive.read("records.json"))
    assert {e["id"] for e in records["expenses"]} == {e["id"] for e in expenses}
    rows = list(csv.DictReader(io.StringIO(archive.read("expenses.csv").decode())))
    harborline = next(r for r in rows if r["id"] == str(HARBORLINE))
    assert harborline["billed_amount"] == str(
        expense(client, HARBORLINE)["billed_amount"]
    )
    document_id = reply["proposal"]["document_id"]
    files = [n for n in archive.namelist() if n.startswith("documents/")]
    assert len(files) == 1
    assert files[0].startswith(f"documents/{document_id}-")
    assert files[0].endswith(".pdf")
    assert archive.read(files[0]) == (FIXTURES / pdf).read_bytes()

    client.act_as(OUTSIDER)
    assert client.get(f"{ENTITY}/export").status_code == 404


def test_a_repeat_import_warns_on_the_card_and_can_still_be_confirmed(client):
    pdf = "eob-harborline-counseling.pdf"
    first = send(client, conversation(client), pdf=pdf)["proposal"]
    assert first["duplicate"] is None
    client.post(f"{ENTITY}/proposals/{first['id']}/confirm", json={})

    again = send(client, conversation(client), pdf=pdf)
    repeat = again["proposal"]["duplicate"]
    # The claim number names its own logged expense, so it wins over the file.
    assert (repeat["reason"], repeat["expense_id"]) == (
        "same_claim_number",
        str(HARBORLINE),
    )
    assert dt.date.fromisoformat(repeat["date"])  # when it was first uploaded
    assert "imported this before" in again["text"]
    done = client.post(f"{ENTITY}/proposals/{again['proposal']['id']}/confirm", json={})
    assert done.status_code == 200, done.json()

    # Another file naming the same claim number (a copy saved from the portal).
    copy = (FIXTURES / pdf).read_bytes() + b"\n% saved again\n"
    response = client.post(
        f"{ENTITY}/conversations/{conversation(client)}/messages",
        data={"text": ""},
        files={"file": ("copy.pdf", copy, "application/pdf")},
    )
    duplicate = response.json()["proposals"][0]["duplicate"]
    assert duplicate["reason"] == "same_claim_number"
    assert duplicate["expense_id"] == str(HARBORLINE)


def test_each_claim_of_a_repeated_eob_links_its_own_logged_expense(client):
    def upload():
        response = client.post(
            f"{ENTITY}/conversations/{conversation(client)}/messages",
            data={"text": ""},
            files={
                "file": (MULTI_CLAIM_EOB, (FIXTURES / MULTI_CLAIM_EOB).read_bytes())
            },
        )
        return response.json()["proposals"]

    for p in upload():
        client.post(f"{ENTITY}/proposals/{p['id']}/confirm", json={})
    again = upload()
    assert len(again) == 3
    assert [p["duplicate"]["expense_id"] for p in again] == [
        p["expense_id"] for p in again
    ]
    assert len({p["expense_id"] for p in again}) == 3


def test_a_kept_upload_without_a_claim_number_repeats_by_file_until_dismissed(
    client,
):
    pdf = "receipt-cedar-hollow-pharmacy.pdf"
    first = send(client, conversation(client), pdf=pdf)["proposal"]
    second = send(client, conversation(client), pdf=pdf)["proposal"]
    assert second["duplicate"]["reason"] == "same_file"  # the first is still open
    for p in (first, second):
        client.post(f"{ENTITY}/proposals/{p['id']}/discard")
    assert send(client, conversation(client), pdf=pdf)["proposal"]["duplicate"] is None


def test_a_document_read_with_missing_fields_never_says_none(client, monkeypatch):
    from amicus.services.extraction_schema import Extraction

    def upload(name: str) -> dict:
        response = client.post(
            f"{ENTITY}/conversations/{conversation(client)}/messages",
            data={"text": ""},
            files={"file": (name, (FIXTURES / name).read_bytes())},
        )
        assert response.status_code == 200, response.json()
        return response.json()

    # The stub cannot read a portal claims list: no empty card, and no None.
    portal = upload("portal-claims-list-example-mutual.png")
    assert portal["proposals"] == []
    assert "None" not in portal["messages"][-1]["text"]
    assert "nothing is proposed" in portal["messages"][-1]["text"]

    # A real model may leave the summary and some of a claim's fields empty.
    async def partly_read(*args, **kwargs):
        return Extraction.model_validate(
            {
                "document_type": "eob",
                "summary": "",
                "expenses": [{"patient_responsibility": 4200}, {}],
            }
        )

    monkeypatch.setattr(llm, "extract", partly_read)
    reply = upload("eob-harborline-counseling.pdf")
    text = reply["messages"][-1]["text"]
    assert text.startswith("I read this Explanation of Benefits.")
    assert "None" not in text
    (proposal,) = reply["proposals"]  # the empty entry makes no card
    assert proposal["payload"] == {"patient_responsibility": 4200}


def upload_image(client, name: str) -> dict:
    response = client.post(
        f"{ENTITY}/conversations/{conversation(client)}/messages",
        data={"text": ""},
        files={"file": (name, (FIXTURES / name).read_bytes())},
    )
    assert response.status_code == 200, response.json()
    return response.json()


def test_an_appointment_screenshot_proposes_an_upcoming_visit_with_its_provider(
    client, monkeypatch
):
    monkeypatch.setattr(ledger, "today", lambda: dt.date(2026, 12, 30))
    willowbrook = next(
        p for p in client.get(f"{ENTITY}/providers").json()
        if p["name"] == "Willowbrook Dermatology"
    )  # fmt: skip
    assert (willowbrook["npi"], willowbrook["address"]) == ("", "")

    (proposal,) = upload_image(client, "appointment-willowbrook-dermatology.png")[
        "proposals"
    ]
    assert proposal["kind"] == "visit_new"
    payload = proposal["payload"]
    assert (payload["date"], payload["patient"]) == ("2027-01-12", "Robin")
    # Printed as "WILLOWBROOK DERMATOLOGY, PC": the card names the existing record.
    assert payload["provider"] == "Willowbrook Dermatology"
    assert payload["provider_match"] == {
        "provider_id": willowbrook["id"],
        "name": "Willowbrook Dermatology",
        "by": "name",
    }

    done = client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    assert done.status_code == 200, done.json()
    visit = next(
        v for v in client.get(f"{ENTITY}/visits").json()
        if v["id"] == done.json()["visit_id"]
    )  # fmt: skip
    assert visit["status"] == "upcoming"
    assert (visit["provider_id"], visit["category"]) == (
        willowbrook["id"],
        "specialist",
    )
    assert visit["summary"] == "Annual skin check"
    providers = client.get(f"{ENTITY}/providers").json()
    assert [p["name"] for p in providers].count("Willowbrook Dermatology") == 1
    after = next(p for p in providers if p["id"] == willowbrook["id"])
    assert after["npi"] == "0000000042"
    assert after["address"].startswith("48 Example Parkway")


def test_an_eob_from_an_unknown_provider_proposes_a_new_one(client):
    (proposal,) = upload_image(client, "eob-screenshot-example-coast-oral-surgery.png")[
        "proposals"
    ]
    assert proposal["payload"]["provider"] == "Example Coast Oral Surgery"
    assert proposal["payload"]["provider_match"] is None
    done = client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    assert done.status_code == 200, done.json()
    names = [p["name"] for p in client.get(f"{ENTITY}/providers").json()]
    assert names.count("Example Coast Oral Surgery") == 1


def test_a_typed_visit_proposal_confirms_without_provenance_or_note(client):
    """The shape the assistant's typed "record a visit" path sends."""
    import asyncio

    from amicus.models import Entity, Message
    from amicus.services import chat

    c = conversation(client)

    async def propose() -> str:
        async with async_session() as session:
            entity = await session.get(Entity, HOUSEHOLD)
            assert entity is not None
            reply = Message(conversation_id=c, role="assistant", text="A card follows.")
            session.add(reply)
            await session.flush()
            made = await chat.propose_visit(
                session,
                entity,
                reply,
                {
                    "date": "2026-12-03",
                    "patient": "casey",
                    "provider": "Example Eye Care",
                },
                {},
            )
            await session.commit()
            return str(made.id)

    proposal_id = asyncio.run(propose())
    # The patient is the Entity's own name; a missing summary is made up.
    done = client.post(
        f"{ENTITY}/proposals/{proposal_id}/confirm",
        json={"edits": {"note": "Bring glasses"}},
    )
    assert done.status_code == 200, done.json()
    visit = next(
        v for v in client.get(f"{ENTITY}/visits").json()
        if v["id"] == done.json()["visit_id"]
    )  # fmt: skip
    assert (visit["patient"], visit["summary"], visit["note"]) == (
        "Casey",
        "Visit at Example Eye Care",
        "Bring glasses",
    )
    assert visit["provider"] == "Example Eye Care"
    assert visit["status"] == "no_eob_yet"


def test_files_that_are_not_documents_are_refused(client):
    c = conversation(client)
    response = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        files={"file": ("notes.txt", b"plain text, not a document", "text/plain")},
    )
    assert response.status_code == 415
    assert response.json()["code"] == "unsupported_file"


class Calls(list):
    """The requests the fake OpenRouter saw. A test may set `reply` to a function
    from a request body to the extraction to return."""

    reply: Callable[[dict], dict] | None = None


@pytest.fixture
def openrouter(monkeypatch):
    """A fake OpenRouter that records each request; no request leaves the test."""
    seen = Calls()
    # The former single `expense` shape, which still reads as one expense.
    extraction = {
        "document_type": "receipt",
        "summary": "A pharmacy receipt.",
        "expense": {"patient": "Robin", "provider": "Example Parkway Pharmacy"},
    }

    def handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        found = seen.reply(json.loads(request.content)) if seen.reply else extraction
        content = json.dumps(found)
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
    # OpenAI refuses this schema in strict mode, its default.
    assert body["response_format"]["json_schema"]["strict"] is False
    assert body["model"] == "example/model"
    assert call.headers["Authorization"] == f"Bearer {key}"

    client.delete("/api/model-key")
    reply = send(client, conversation(client), "How close is Robin to the deductible?")
    assert reply["proposal"] is None
    assert "OpenRouter key" in reply["text"]


def test_claude_reads_with_the_schema_in_its_prompt(client, openrouter, monkeypatch):
    # Claude's enforced schemas cut replies off mid-JSON on the evidence maps.
    monkeypatch.setattr(llm.settings, "model", "anthropic/example-model")
    key = "sk-or-v1-" + "0" * 40 + "abcd"  # privacy-scan: allow
    client.put("/api/model-key", json={"key": key})
    send(client, conversation(client), pdf="receipt-cedar-hollow-pharmacy.pdf")
    body = json.loads(openrouter[-1].content)
    assert body["response_format"] == {"type": "json_object"}
    assert '"service_lines"' in body["messages"][0]["content"]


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


# --- Screenshots, phone photos and several files at once -----------------------

EOB_SCREENSHOT = "eob-screenshot-example-coast-oral-surgery.png"
RECEIPT_PHOTO = "receipt-photo-cedar-hollow-pharmacy.jpg"
DENTAL_VISIT = str(seed_id("vis-v02"))  # Casey, Nov 18
ROBIN_ALLERGY_VISIT = str(seed_id("vis-robin-allergy"))  # Robin, Dec 8
PHYSICAL_THERAPY = seed_id("v03")  # Jordan, Oct 30, two service lines


def send_files(client, conversation_id, names, text=""):
    return client.post(
        f"{ENTITY}/conversations/{conversation_id}/messages",
        data={"text": text},
        files=[("files", (n, (FIXTURES / n).read_bytes())) for n in names],
    )


def test_two_screenshots_in_one_message_make_two_proposals(client):
    c = conversation(client)
    response = send_files(client, c, [EOB_SCREENSHOT, RECEIPT_PHOTO], "From my phone")
    assert response.status_code == 200, response.json()
    body = response.json()
    # Each file: a user message with its document, then the reply proposing it.
    roles = [(m["role"], m["text"]) for m in body["messages"]]
    assert [r for r, _ in roles] == ["user", "assistant", "user", "assistant"]
    assert (roles[0][1], roles[2][1]) == ("From my phone", "")
    eob, receipt = body["proposals"]
    assert body["messages"][1]["proposal"] == eob
    assert body["messages"][3]["proposal"] == receipt
    assert body["messages"][0]["document"]["id"] == eob["document_id"]
    assert body["messages"][2]["document"]["id"] == receipt["document_id"]
    assert eob["document_id"] != receipt["document_id"]
    assert (eob["kind"], receipt["kind"]) == ("expense_new", "expense_new")
    assert eob["payload"]["claim"]["claim_number"] == "EX-CLM-88314"
    assert [line["code"] for line in eob["payload"]["service_lines"]] == [
        "EX101",
        "EX102",
    ]
    assert "evidence" not in eob["payload"]["service_lines"][0]
    assert receipt["payload"]["provider"] == "Cedar Hollow Pharmacy"
    waiting = client.get(f"{ENTITY}/proposals").json()
    assert [w["id"] for w in waiting] == [eob["id"], receipt["id"]]


def test_a_card_missing_values_names_them_in_words_and_saves_once_filled(client):
    body = send_files(client, conversation(client), [EOB_SCREENSHOT]).json()
    (card,) = body["proposals"]
    url = f"{ENTITY}/proposals/{card['id']}/confirm"

    # As if the date and the billed amount had not been read.
    refused = client.post(url, json={"edits": {"billed_amount": None, "date": None}})
    assert refused.status_code == 422
    # In a person's words and the card's order, never as field names.
    assert refused.json() == {
        "code": "proposal_incomplete",
        "message": "Fill in before saving: Date of service, Billed amount.",
    }
    assert client.get(f"{ENTITY}/proposals").json()[0]["id"] == card["id"]

    filled = {"billed_amount": 52000, "date": "2026-11-18"}
    done = client.post(url, json={"edits": filled})
    assert done.status_code == 200, done.json()
    assert expense(client, done.json()["expense_id"])["billed_amount"] == 52000


def test_a_confirmed_eob_screenshot_brings_its_service_lines_and_visit(client):
    body = send_files(client, conversation(client), [EOB_SCREENSHOT, RECEIPT_PHOTO])
    eob, receipt = body.json()["proposals"]

    # An EOB shows no payment, so it confirms as is with nothing paid yet.
    done = client.post(f"{ENTITY}/proposals/{eob['id']}/confirm", json={}).json()
    created = expense(client, done["expense_id"])
    assert (created["amount_paid"], created["lifecycle"]["payment"]) == (
        0,
        "balance_due",
    )
    # Casey's one visit on Nov 18 (the dental visit) is the same patient and date.
    assert created["visit_id"] == DENTAL_VISIT
    assert (created["billed_amount"], created["patient_responsibility"]) == (
        82000,
        13400,
    )
    assert created["claim"]["claim_number"] == "EX-CLM-88314"
    assert created["claim"]["processed_on"] == "2026-12-02"
    lines = created["service_lines"]
    assert [(s["code"], s["billed_amount"], s["plan_paid"]) for s in lines] == [
        ("EX101", 64000, 41600),
        ("EX102", 18000, 12000),
    ]
    assert lines[0]["date"] == "2026-11-18"

    # Robin's receipt is two days from her allergy visit: it waits in Needs a visit.
    done = client.post(f"{ENTITY}/proposals/{receipt['id']}/confirm", json={}).json()
    photo = expense(client, done["expense_id"])
    assert photo["visit_id"] is None
    assert photo["suggested_visit_ids"] == [ROBIN_ALLERGY_VISIT]
    assert (photo["amount_paid"], photo["payment_method"]) == (1200, "card")


def test_a_heic_photo_is_stored_as_a_jpeg_without_exif(client):
    from PIL import Image

    name = "receipt-photo-cedar-hollow-pharmacy.heic"
    reply = send_files(client, conversation(client), [name]).json()
    (proposal,) = reply["proposals"]
    assert proposal["payload"]["patient"] == "Robin"
    stored = client.get(f"{ENTITY}/documents/{proposal['document_id']}/file")
    assert stored.headers["content-type"] == "image/jpeg"
    image = Image.open(io.BytesIO(stored.content))
    assert image.format == "JPEG"
    assert dict(image.getexif()) == {}
    assert image.size == (480, 720)  # upright


def test_more_than_ten_files_are_refused(client):
    c = conversation(client)
    response = send_files(client, c, [RECEIPT_PHOTO] * 11)
    assert response.status_code == 422
    assert response.json()["code"] == "too_many_files"
    assert client.get(f"{ENTITY}/conversations/{c}").json()["messages"] == []
    # The single `file` field counts too.
    mixed = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        files=[("file", ("a.jpg", (FIXTURES / RECEIPT_PHOTO).read_bytes()))]
        + [("files", ("b.jpg", (FIXTURES / RECEIPT_PHOTO).read_bytes()))] * 10,
    )
    assert mixed.json()["code"] == "too_many_files"


def test_an_eob_with_service_lines_replaces_a_logged_expenses_lines(
    client, monkeypatch
):
    from amicus.services import stub_model
    from amicus.services.extraction_schema import (
        ExtractedExpense,
        ExtractedServiceLine,
        Extraction,
    )

    lines: list[ExtractedServiceLine] = []

    def read(data, content_type, original=None):
        return Extraction(
            document_type="eob",
            summary="An EOB.",
            expenses=[
                ExtractedExpense(
                    date=dt.date(2026, 10, 30),
                    patient="Jordan",
                    provider="Fernwood Physical Therapy",
                    allowed_amount=30000,
                    service_lines=lines,
                )
            ],
        )

    monkeypatch.setattr(stub_model, "extract", read)
    pdf = "eob-harborline-counseling.pdf"
    before = [s["code"] for s in expense(client, PHYSICAL_THERAPY)["service_lines"]]
    assert before == ["97110", "97140"]

    # An EOB listing no services leaves the logged lines as they are.
    proposal = send(client, conversation(client), pdf=pdf)["proposal"]
    assert proposal["kind"] == "expense_update"
    assert "service_lines" not in proposal["payload"]
    client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    kept = expense(client, PHYSICAL_THERAPY)
    assert [s["code"] for s in kept["service_lines"]] == before

    lines.append(
        ExtractedServiceLine(code="EX201", description="Synthetic exercise", units=3)
    )
    proposal = send(client, conversation(client), pdf=pdf)["proposal"]
    client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    replaced = expense(client, PHYSICAL_THERAPY)["service_lines"]
    assert [(s["code"], s["units"]) for s in replaced] == [("EX201", 3)]


# --- EOBs listing several claims, page text and long PDFs -------------------------

MULTI_CLAIM_EOB = "eob-multi-claim-example-mutual.pdf"


def test_an_eob_listing_three_claims_makes_a_proposal_for_each(client):
    c = conversation(client)
    response = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        files={"file": (MULTI_CLAIM_EOB, (FIXTURES / MULTI_CLAIM_EOB).read_bytes())},
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    reply = body["messages"][-1]
    assert "This EOB lists 3 claims" in reply["text"]
    allergy, xray, ortho = body["proposals"]
    assert reply["proposals"] == body["proposals"]
    assert reply["proposal"] == allergy  # the first, for clients that show one
    assert {p["document_id"] for p in body["proposals"]} == {
        body["messages"][0]["document"]["id"]
    }
    assert [p["kind"] for p in body["proposals"]] == ["expense_new"] * 3
    assert [p["payload"]["claim"]["claim_number"] for p in body["proposals"]] == [
        "EX-CLM-70101",
        "EX-CLM-70102",
        "EX-CLM-70103",
    ]
    assert [
        [line["code"] for line in p["payload"]["service_lines"]]
        for p in body["proposals"]
    ] == [["EX301", "EX302"], ["EX311", "EX312"], ["EX321", "EX322"]]
    # Each claim's evidence cites its own page.
    assert [p["provenance"]["claim"]["page"] for p in body["proposals"]] == [2, 3, 4]
    assert xray["provenance"]["service_lines.1.code"]["page"] == 3
    # The conversation shows them too, and they wait in document order.
    again = client.get(f"{ENTITY}/conversations/{c}").json()["messages"][-1]
    assert again["proposals"] == body["proposals"]
    waiting = client.get(f"{ENTITY}/proposals").json()
    assert [w["id"] for w in waiting] == [p["id"] for p in body["proposals"]]

    # Robin's claim lands on her Dec 8 allergy visit (same patient and date).
    done = client.post(f"{ENTITY}/proposals/{allergy['id']}/confirm", json={})
    assert done.status_code == 200, done.json()
    first = expense(client, done.json()["expense_id"])
    assert first["visit_id"] == ROBIN_ALLERGY_VISIT
    assert first["claim"]["claim_number"] == "EX-CLM-70101"
    assert [(s["code"], s["plan_paid"]) for s in first["service_lines"]] == [
        ("EX301", 11200),
        ("EX302", 15200),
    ]
    # Casey's Nov 22 X-ray is four days from her dental visit: Needs a visit.
    done = client.post(f"{ENTITY}/proposals/{xray['id']}/confirm", json={})
    second = expense(client, done.json()["expense_id"])
    assert second["visit_id"] is None
    assert second["suggested_visit_ids"] == [DENTAL_VISIT]
    assert second["claim"]["claim_number"] == "EX-CLM-70102"
    assert second["patient_responsibility"] == 17500
    # Casey's Dec 15 consultation is near no visit of hers: it starts one.
    done = client.post(f"{ENTITY}/proposals/{ortho['id']}/confirm", json={})
    third = expense(client, done.json()["expense_id"])
    assert third["visit_id"] not in (None, DENTAL_VISIT, ROBIN_ALLERGY_VISIT)
    assert third["claim"]["claim_number"] == "EX-CLM-70103"
    assert [s["code"] for s in third["service_lines"]] == ["EX321", "EX322"]
    assert third["network_status"] == "out"
    assert client.get(f"{ENTITY}/proposals").json() == []
    assert len(client.get(f"{ENTITY}/expenses").json()) == 15
    # Each claim keeps the EOB as its document, so none shows Missing document.
    for claim in (first, second, third):
        (document,) = expense(client, claim["id"])["documents"]
        assert document["type"] == "eob"
        file = client.get(f"{ENTITY}/documents/{document['id']}/file")
        assert file.content == (FIXTURES / MULTI_CLAIM_EOB).read_bytes()


def test_each_pdf_pages_text_is_stored_sealed(client):
    send(client, conversation(client), pdf=MULTI_CLAIM_EOB)

    async def raw():
        async with async_session() as session:
            rows = await session.execute(
                text("SELECT page, text, has_text FROM document_pages ORDER BY page")
            )
            return rows.all()

    rows = asyncio.run(raw())
    assert [(page, has) for page, _text, has in rows] == [
        (1, True),
        (2, True),
        (3, True),
        (4, True),
    ]
    assert all(t.startswith("enc:v") for _p, t, _h in rows)
    assert not any("Sunrise" in t or "EX-CLM" in t for _p, t, _h in rows)


def _pdf(pages: list[list[str]]) -> bytes:
    """A synthetic PDF with these lines on each page; a page with none gets only
    a drawn box, like a scan without a text layer."""
    from reportlab.pdfgen.canvas import Canvas

    out = io.BytesIO()
    canvas = Canvas(out, invariant=1)
    for lines in pages:
        if not lines:
            canvas.rect(72, 72, 300, 400, fill=1)
        for n, line in enumerate(lines):
            canvas.drawString(72, 720 - 16 * n, line)
        canvas.showPage()
    canvas.save()
    return out.getvalue()


def _long_statement() -> bytes:
    """60 pages of a synthetic EOB statement: a claim every 10 pages, and claim
    EX-CLM-90002 runs across pages 20 and 21, where a chunk ends."""
    pages = [
        [f"Example Mutual Health statement, page {n}", "Synthetic filler text."]
        for n in range(1, 61)
    ]
    for page, number, code in (
        (5, "EX-CLM-90001", "EX401"),
        (20, "EX-CLM-90002", "EX402"),
        (21, "EX-CLM-90002", "EX403"),
        (35, "EX-CLM-90003", "EX404"),
        (55, "EX-CLM-90004", "EX405"),
    ):
        pages[page - 1] += [f"Claim number: {number}", f"{code} Synthetic service"]
    return _pdf(pages)


def _read_like_a_model(body: dict) -> dict:
    """What a model would find in the page text it was sent."""
    content = body["messages"][1]["content"]
    sent = "\n".join(part["text"] for part in content if part["type"] == "text")
    expenses: dict[str, dict] = {}
    for chunk in re.split(r"(?=^Page \d+:$)", sent, flags=re.M):
        page = re.match(r"Page (\d+):", chunk)
        claim = re.search(r"Claim number: (\S+)", chunk)
        if not (page and claim):
            continue
        n = int(page.group(1))
        code = re.search(r"(EX\d{3}) ", chunk)
        found = expenses.setdefault(
            claim.group(1),
            {
                "date": "2026-03-02",
                "patient": "Robin",
                "provider": "Example Statement Clinic",
                "claim": {"claim_number": claim.group(1)},
                "service_lines": [],
                # The real page, and one this chunk was never given.
                "evidence": {
                    "claim": {"page": n, "quote": claim.group(0)},
                    "provider": {"page": 999, "quote": "Example Statement Clinic"},
                },
            },
        )
        found["service_lines"].append(
            {"code": code.group(1) if code else None, "evidence": {"code": {"page": n}}}
        )
    return {
        "document_type": "eob",
        "summary": "A synthetic statement.",
        "expenses": list(expenses.values()),
    }


def test_a_long_pdf_goes_to_the_model_as_page_text_in_chunks(client, openrouter):
    key = "sk-or-v1-" + "0" * 40 + "wxyz"  # privacy-scan: allow
    client.put("/api/model-key", json={"key": key})
    openrouter.reply = _read_like_a_model
    pdf = _long_statement()
    response = client.post(
        f"{ENTITY}/conversations/{conversation(client)}/messages",
        files={"file": ("statement.pdf", pdf, "application/pdf")},
    )
    assert response.status_code == 200, response.json()

    calls = [
        json.loads(r.content)
        for r in openrouter
        if r.url.path.endswith("/chat/completions")
    ]
    assert len(calls) == 6  # 60 pages, 10 a chunk

    def first_page(body: dict) -> int:
        sent = body["messages"][1]["content"][0]["text"]
        found = re.search(r"pages (\d+)-", sent)
        assert found
        return int(found.group(1))

    calls.sort(key=first_page)  # chunks are read in parallel
    for n, body in enumerate(calls):
        assert body["provider"] == {"zdr": True, "data_collection": "deny"}
        assert body["model"] == "example/model"
        assert "plugins" not in body  # no PDF is sent
        content = body["messages"][1]["content"]
        assert [part["type"] for part in content] == ["text"]
        sent = content[0]["text"]
        assert f"pages {10 * n + 1}-{10 * n + 10} of a 60-page document" in sent
        assert f"Page {10 * n + 1}:\nExample Mutual Health statement" in sent
        assert f"Page {10 * n + 11}:" not in sent
    assert "Page 20:" in calls[1]["messages"][1]["content"][0]["text"]
    assert "%PDF" not in json.dumps(calls)

    proposals = response.json()["proposals"]
    # One proposal per claim: the claim split across two chunks is one.
    assert [p["payload"]["claim"]["claim_number"] for p in proposals] == [
        "EX-CLM-90001",
        "EX-CLM-90002",
        "EX-CLM-90003",
        "EX-CLM-90004",
    ]
    split = proposals[1]
    assert [s["code"] for s in split["payload"]["service_lines"]] == [
        "EX402",
        "EX403",
    ]
    assert split["provenance"]["claim"]["page"] == 20
    assert split["provenance"]["service_lines.1.code"]["page"] == 21
    assert [p["provenance"]["claim"]["page"] for p in proposals] == [5, 20, 35, 55]
    # A page the model was never given is not trusted as evidence.
    assert all(p["provenance"]["provider"]["page"] is None for p in proposals)


def test_only_pages_without_text_go_to_the_model_as_a_pdf(client, openrouter):
    from pypdf import PdfReader

    client.put("/api/model-key", json={"key": "sk-or-v1-" + "0" * 44})
    pdf = _pdf(
        [
            ["Synthetic page one text for Amicus tests"],
            [],
            ["Synthetic page three text here"],
        ]
    )
    send_pdf = client.post(
        f"{ENTITY}/conversations/{conversation(client)}/messages",
        files={"file": ("scan.pdf", pdf, "application/pdf")},
    )
    assert send_pdf.status_code == 200, send_pdf.json()
    body = json.loads(openrouter[-1].content)
    assert body["provider"] == {"zdr": True, "data_collection": "deny"}
    assert body["plugins"] == [{"id": "file-parser", "pdf": {"engine": "native"}}]
    words, attached = body["messages"][1]["content"]
    assert "Page 1:\nSynthetic page one" in words["text"]
    assert "Page 3:\nSynthetic page three" in words["text"]
    assert "Page 2:" not in words["text"]
    assert "document pages 2, in that order" in words["text"]
    data = attached["file"]["file_data"].removeprefix("data:application/pdf;base64,")
    assert len(PdfReader(io.BytesIO(base64.b64decode(data))).pages) == 1


def test_a_pdf_over_the_page_limit_is_refused(client):
    c = conversation(client)
    response = client.post(
        f"{ENTITY}/conversations/{c}/messages",
        files={"file": ("long.pdf", _pdf([[]] * 301), "application/pdf")},
    )
    assert response.status_code == 413
    assert response.json()["code"] == "too_many_pages"
    assert client.get(f"{ENTITY}/conversations/{c}").json()["messages"] == []


def test_an_unusable_reply_is_retried_and_stray_evidence_is_dropped(client, openrouter):
    key = "sk-or-v1-" + "0" * 40 + "wxyz"  # privacy-scan: allow
    client.put("/api/model-key", json={"key": key})
    replies = iter(
        [
            {"summary": "not an extraction"},  # missing document_type
            {
                "document_type": "receipt",
                "summary": "A pharmacy receipt.",
                "expenses": [{"patient": "Robin", "provider": "Example Pharmacy"}],
                # One bare evidence object instead of {field: evidence}, as a
                # real model returned for a plan deadline on a long EOB.
                "plan": {
                    "deadlines": [
                        {
                            "kind": "internal_appeal",
                            "window_days": 180,
                            "evidence": {
                                "page": 41,
                                "quote": "Appeal",
                                "confidence": 1,
                            },
                        }
                    ]
                },
            },
        ]
    )
    openrouter.reply = lambda body: next(replies)
    reply = send(client, conversation(client), pdf="receipt-cedar-hollow-pharmacy.pdf")
    assert reply["proposal"]["payload"]["provider"] == "Example Pharmacy"
    calls = [r for r in openrouter if r.url.path.endswith("/chat/completions")]
    assert len(calls) == 2
