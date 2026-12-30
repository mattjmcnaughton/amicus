"""Chat, document extraction and plans, through real uploads of the synthetic PDFs.

The stub model reads the generated fixtures, so nothing leaves the test.
"""

import asyncio
import datetime as dt
import io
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
            expense=ExtractedExpense(
                date=dt.date(2026, 10, 30),
                patient="Jordan",
                provider="Fernwood Physical Therapy",
                allowed_amount=30000,
                service_lines=lines,
            ),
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
