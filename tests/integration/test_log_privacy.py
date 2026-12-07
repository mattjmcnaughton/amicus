"""Health and financial values never reach server output or error responses.

Synthetic canaries go through every write path, including rejected and
malformed requests, and must not appear in anything the server prints.
"""

from pathlib import Path

from amicus.seed import seed_id

from .conftest import HOUSEHOLD

FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
VISITS = f"/api/entities/{HOUSEHOLD}/visits"
CANARY_PROVIDER = "Canary Willowbrook Zz91"
CANARY_PERSON = "Canary Person Qx47"
CANARY_NOTE = "canary-note-biopsy-Mm33"
CANARY_AMOUNT = 8765431
CANARIES = [CANARY_PROVIDER, CANARY_PERSON, CANARY_NOTE, str(CANARY_AMOUNT)]


def test_canaries_stay_out_of_logs_and_errors(client, capsys):
    visit = {
        "date": "2026-12-03",
        "person": CANARY_PERSON,
        "provider": CANARY_PROVIDER,
        "type": "Specialist",
        "network": "in",
        "billed": CANARY_AMOUNT,
        "insurance_paid": 0,
        "you_paid": CANARY_AMOUNT,
        "paid_with": "card",
        "note": CANARY_NOTE,
    }
    created = client.post(VISITS, json=visit)
    assert created.status_code == 201
    visit_id = created.json()["id"]
    responses = [
        client.put(f"{VISITS}/{visit_id}", json={**visit, "you_paid": CANARY_AMOUNT}),
        client.post(
            f"{VISITS}/{visit_id}/reimbursements",
            json={"date": "2026-12-04", "source": "hsa", "amount": CANARY_AMOUNT + 1},
        ),
        # Malformed: the validator would normally quote these values back.
        client.post(
            VISITS, json={**visit, "date": CANARY_NOTE, "paid_with": CANARY_PERSON}
        ),
        client.post(VISITS, json={**visit, "billed": -CANARY_AMOUNT}),
        client.post(
            f"{VISITS}/{seed_id('v04')}/reimbursements",
            json={"date": "2026-12-04", "source": "hsa", "amount": CANARY_AMOUNT},
        ),
        client.post(f"/api/entities/{HOUSEHOLD}/members", json={"email": CANARY_NOTE}),
        client.get("/api/session"),
        client.get(VISITS),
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
    output = printed.out + printed.err
    assert '"event": "chat_message"' in output
    # The document's provider, person and amounts, and what was typed.
    for value in ("Harborline", "Casey", "15000", "$150", CANARY_NOTE, CANARY_PERSON):
        assert value not in output, value
