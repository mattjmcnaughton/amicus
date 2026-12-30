"""Health and financial values never reach server output or error responses.

Synthetic canaries go through every write path, including rejected and
malformed requests, and must not appear in anything the server prints.
"""

import re
from pathlib import Path

from amicus.seed import seed_id

from .conftest import HOUSEHOLD

FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
EXPENSES = f"/api/entities/{HOUSEHOLD}/expenses"
CANARY_PROVIDER = "Canary Willowbrook Zz91"
CANARY_PERSON = "Canary Person Qx47"
CANARY_NOTE = "canary-note-biopsy-Mm33"
CANARY_AMOUNT = 8765431
CANARIES = [CANARY_PROVIDER, CANARY_PERSON, CANARY_NOTE, str(CANARY_AMOUNT)]


def test_canaries_stay_out_of_logs_and_errors(client, capsys):
    expense = {
        "date": "2026-12-03",
        "patient": CANARY_PERSON,
        "provider": CANARY_PROVIDER,
        "type": "Specialist",
        "network_status": "in",
        "billed_amount": CANARY_AMOUNT,
        "plan_paid": 0,
        "amount_paid": CANARY_AMOUNT,
        "payment_method": "card",
        "note": CANARY_NOTE,
    }
    created = client.post(EXPENSES, json=expense)
    assert created.status_code == 201
    expense_id = created.json()["id"]
    responses = [
        client.put(
            f"{EXPENSES}/{expense_id}", json={**expense, "amount_paid": CANARY_AMOUNT}
        ),
        client.post(
            f"{EXPENSES}/{expense_id}/reimbursements",
            json={"date": "2026-12-04", "source": "hsa", "amount": CANARY_AMOUNT + 1},
        ),
        # Malformed: the validator would normally quote these values back.
        client.post(
            EXPENSES,
            json={**expense, "date": CANARY_NOTE, "payment_method": CANARY_PERSON},
        ),
        client.post(EXPENSES, json={**expense, "billed_amount": -CANARY_AMOUNT}),
        client.post(
            f"{EXPENSES}/{seed_id('v04')}/reimbursements",
            json={"date": "2026-12-04", "source": "hsa", "amount": CANARY_AMOUNT},
        ),
        client.post(f"/api/entities/{HOUSEHOLD}/members", json={"email": CANARY_NOTE}),
        client.get("/api/session"),
        client.get(EXPENSES),
        client.get(f"/api/entities/{HOUSEHOLD}/export"),
    ]
    assert [r.status_code for r in responses[1:6]] == [422] * 5

    errors = "".join(r.text for r in responses[1:6])
    printed = capsys.readouterr()
    output = printed.out + printed.err
    assert '"event": "request"' in output  # logging is on and captured
    for canary in CANARIES:
        assert canary not in output, canary
        assert canary not in errors, canary


def test_chat_uploads_and_questions_stay_out_of_logs(client, capsys):
    entity = f"/api/entities/{HOUSEHOLD}"
    c = client.post(f"{entity}/conversations").json()["id"]
    messages = f"{entity}/conversations/{c}/messages"
    eob = (FIXTURES / "eob-harborline-counseling.pdf").read_bytes()
    replies = [
        client.post(
            messages,
            data={"text": CANARY_NOTE},
            files={"file": ("eob.pdf", eob, "application/pdf")},
        ),
        client.post(messages, data={"text": f"What will {CANARY_PERSON} owe?"}),
    ]
    assert [r.status_code for r in replies] == [200, 200]
    proposal = replies[0].json()["messages"][-1]["proposal"]
    client.post(f"{entity}/proposals/{proposal['id']}/confirm", json={})

    printed = capsys.readouterr()
    # Timestamps can carry digits such as ".150008Z", so they are left out.
    output = re.sub(r'"timestamp": "[^"]*"', "", printed.out + printed.err)
    assert '"event": "chat_message"' in output
    # The document's provider, person and amounts, and what was typed.
    for value in ("Harborline", "Casey", "15000", "$150", CANARY_NOTE, CANARY_PERSON):
        assert value not in output, value


def test_screenshot_and_photo_uploads_stay_out_of_logs(client, capsys):
    entity = f"/api/entities/{HOUSEHOLD}"
    c = client.post(f"{entity}/conversations").json()["id"]
    names = [
        "eob-screenshot-example-coast-oral-surgery.png",
        "receipt-photo-cedar-hollow-pharmacy.heic",
    ]
    reply = client.post(
        f"{entity}/conversations/{c}/messages",
        data={"text": CANARY_NOTE},
        files=[("files", (n, (FIXTURES / n).read_bytes())) for n in names],
    )
    assert reply.status_code == 200
    eob = reply.json()["proposals"][0]
    edits = {"amount_paid": 0, "payment_method": "card"}
    confirmed = client.post(
        f"{entity}/proposals/{eob['id']}/confirm", json={"edits": edits}
    )
    assert confirmed.status_code == 200

    printed = capsys.readouterr()
    output = printed.out + printed.err
    assert '"event": "chat_message"' in output
    # The documents' people, providers, claim number, codes and amounts.
    for value in (
        "Casey", "Robin", "Example Coast", "Cedar Hollow", "EX-CLM-88314",
        "EX101", "82000", "64000", "$820", "2026-11-18", CANARY_NOTE,
    ):  # fmt: skip
        assert value not in output, value


def test_multi_claim_eob_page_text_stays_out_of_logs(client, capsys):
    entity = f"/api/entities/{HOUSEHOLD}"
    c = client.post(f"{entity}/conversations").json()["id"]
    eob = (FIXTURES / "eob-multi-claim-example-mutual.pdf").read_bytes()
    reply = client.post(
        f"{entity}/conversations/{c}/messages",
        data={"text": CANARY_NOTE},
        files={"file": ("eob.pdf", eob, "application/pdf")},
    )
    assert reply.status_code == 200
    proposals = reply.json()["proposals"]
    assert len(proposals) == 3
    for proposal in proposals:
        client.post(f"{entity}/proposals/{proposal['id']}/confirm", json={})

    printed = capsys.readouterr()
    output = printed.out + printed.err
    assert '"event": "chat_message"' in output
    # The claims' people, providers, claim numbers, codes, dates and amounts.
    for value in (
        "Robin", "Casey", "Sunrise", "Juniper", "Brookside", "EX-CLM-7010",
        "EX301", "44500", "$445", "2026-12-08", "Page 2", CANARY_NOTE,
    ):  # fmt: skip
        assert value not in output, value
