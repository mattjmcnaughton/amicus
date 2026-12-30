"""The MCP server at /mcp, reached the way outside agents reach it."""

import base64
import io
import json
import uuid
from pathlib import Path

import pytest
from PIL import Image

from amicus.config import settings
from amicus.seed import seed_id

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER

KEYS = f"/api/entities/{HOUSEHOLD}/agent-keys"
SETTINGS = f"/api/entities/{HOUSEHOLD}/agent-settings"
FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
MCP_HEADERS = {"accept": "application/json, text/event-stream"}


def mcp(client, key: str | None, method: str, params: dict | None = None, **headers):
    auth = {"authorization": f"Bearer {key}"} if key else {}
    return client.post(
        "/mcp",
        headers={**MCP_HEADERS, **auth, **headers},
        json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}},
    )


def new_key(client) -> str:
    return client.post(KEYS, json={"name": "Amp"}).json()["key"]


def allow(monkeypatch):
    monkeypatch.setattr(settings, "oidc_allowed_emails", [JORDAN, CASEY])
    monkeypatch.setattr(settings, "browser_origin", "https://amicus.example.test")


def test_an_agent_lists_tools_and_reads_its_profile(client, monkeypatch):
    allow(monkeypatch)
    key = new_key(client)
    tools = mcp(client, key, "tools/list").json()["result"]["tools"]
    profile = next(t for t in tools if t["name"] == "read_profile")
    assert profile["annotations"]["readOnlyHint"] is True

    reply = mcp(client, key, "tools/call", {"name": "read_profile", "arguments": {}})
    result = reply.json()["result"]
    assert reply.headers["cache-control"] == "no-store"
    assert result["structuredContent"] == {
        "email": JORDAN,
        "entity": "Example Household",
        "people": None,  # Summaries: patients' names are records
        "outside_access": "summaries",
        "outside_mode": "ask_first",
    }

    full = {"outside_access": "full", "outside_mode": "read_only"}
    assert client.put(SETTINGS, json=full).status_code == 200
    reply = mcp(client, key, "tools/call", {"name": "read_profile", "arguments": {}})
    profile = reply.json()["result"]["structuredContent"]
    assert profile["people"] == ["Jordan", "Casey", "Robin"]
    assert profile["outside_mode"] == "read_only"


def test_without_a_live_key_the_answer_names_where_to_connect(client, monkeypatch):
    allow(monkeypatch)
    missing = mcp(client, None, "tools/list")
    assert missing.status_code == 401
    challenge = missing.headers["www-authenticate"]
    assert (
        'resource_metadata="https://amicus.example.test'
        '/.well-known/oauth-protected-resource/mcp"'
    ) in challenge
    assert "invalid_token" not in challenge

    key = new_key(client)
    key_id = client.get(KEYS).json()[0]["id"]
    assert mcp(client, key, "tools/list").status_code == 200
    assert client.delete(f"{KEYS}/{key_id}").status_code == 204
    revoked = mcp(client, key, "tools/list")
    assert revoked.status_code == 401
    assert 'error="invalid_token"' in revoked.headers["www-authenticate"]

    # Off the allowlist, a live key stops working too.
    other = new_key(client)
    monkeypatch.setattr(settings, "oidc_allowed_emails", [CASEY])
    assert mcp(client, other, "tools/list").status_code == 401


def test_a_browser_cannot_drive_it(client, monkeypatch):
    allow(monkeypatch)
    key = new_key(client)
    refused = mcp(client, key, "tools/list", origin="https://amicus.example.test")
    assert refused.status_code == 403


def test_unknown_tools_and_bad_arguments_never_echo_input(client, monkeypatch, capsys):
    allow(monkeypatch)
    key = new_key(client)
    canary = "canary-mcp-arg-Qx81"
    unknown = mcp(client, key, "tools/call", {"name": canary, "arguments": {}})
    bad = mcp(
        client,
        key,
        "tools/call",
        {"name": "read_profile", "arguments": {"note": canary}},
    )
    for reply in (unknown, bad):
        body = reply.json()
        assert canary not in reply.text
        assert body["result"]["isError"] is True
    assert "unknown_tool" in unknown.text and "validation_failed" in bad.text
    printed = capsys.readouterr()
    assert canary not in printed.out and canary not in printed.err
    assert key not in printed.out and key not in printed.err


# --- Writes -------------------------------------------------------------------

DENTAL = str(seed_id("v02"))  # Casey's dental claim, paid $186.00 by card
WRITES = f"/api/entities/{HOUSEHOLD}/agent-writes"


def write(client, key: str, tool: str, request_id: str, **arguments):
    reply = mcp(
        client,
        key,
        "tools/call",
        {"name": tool, "arguments": {"request_id": request_id, **arguments}},
    ).json()["result"]
    if reply.get("isError"):
        return reply["content"][0]["text"]
    return reply["structuredContent"]


def logged(client) -> list[tuple[str, str, str]]:
    """The audit log, newest first: (action, who, what it is called)."""
    entries = client.get(f"/api/entities/{HOUSEHOLD}/activity").json()["entries"]
    return [(e["action"], e["actor"]["name"], e["target"]["label"]) for e in entries]


def reimbursed(client) -> int:
    claim = next(
        e
        for e in client.get(f"/api/entities/{HOUSEHOLD}/expenses").json()
        if e["id"] == DENTAL
    )
    return sum(r["amount"] for r in claim["reimbursements"])


def hsa(amount: int) -> dict:
    return {"date": "2026-12-01", "source": "hsa", "amount": amount}


def test_ask_first_waits_for_the_person_and_a_retry_writes_once(client, monkeypatch):
    allow(monkeypatch)
    key = new_key(client)
    rid = str(uuid.uuid4())
    asked = write(
        client, key, "add_reimbursement", rid, claim_id=DENTAL, reimbursement=hsa(5000)
    )
    assert asked["status"] == "open" and "result" not in asked
    assert reimbursed(client) == 0  # nothing saved yet

    again = write(
        client, key, "add_reimbursement", rid, claim_id=DENTAL, reimbursement=hsa(5000)
    )
    assert again == asked
    other = write(
        client, key, "add_reimbursement", rid, claim_id=DENTAL, reimbursement=hsa(1)
    )
    assert other.startswith("conflict:")

    waiting = client.get(WRITES).json()
    assert [(w["label"], w["agent"]) for w in waiting] == [
        ("Add a reimbursement", "Amp")
    ]
    applied = client.post(f"{WRITES}/{asked['write_id']}/apply")
    assert applied.json()["status"] == "applied"
    assert reimbursed(client) == 5000
    assert client.post(f"{WRITES}/{asked['write_id']}/apply").status_code == 409
    assert client.get(WRITES).json() == []

    change = mcp(
        client,
        key,
        "tools/call",
        {"name": "read_change", "arguments": {"write_id": asked["write_id"]}},
    )
    seen = change.json()["result"]["structuredContent"]
    assert seen["status"] == "applied" and "result" not in seen  # Summaries
    # The agent asked; the person applied it and made the record.
    assert logged(client)[:3] == [
        ("reimbursement.created", JORDAN, "HSA · Dec 1, 2026"),
        ("agent_write.applied", JORDAN, "Add a reimbursement"),
        ("agent_write.requested", "Amp", "Add a reimbursement"),
    ]


def test_a_change_the_rules_refuse_stays_open_until_declined(client, monkeypatch):
    allow(monkeypatch)
    key = new_key(client)
    too_much = write(
        client,
        key,
        "add_reimbursement",
        str(uuid.uuid4()),
        claim_id=DENTAL,
        reimbursement=hsa(18601),
    )
    path = f"{WRITES}/{too_much['write_id']}"
    refused = client.post(path + "/apply")
    assert refused.status_code == 422
    assert refused.json()["code"] == "reimbursement_exceeds_paid"
    assert [w["id"] for w in client.get(WRITES).json()] == [too_much["write_id"]]
    client.act_as(OUTSIDER)  # can't reach the Entity
    assert client.post(path + "/decline").status_code == 404
    client.act_as(CASEY)  # a member may answer
    assert client.post(path + "/decline").json()["status"] == "declined"
    assert client.get(WRITES).json() == []
    assert reimbursed(client) == 0


def test_apply_directly_saves_at_once_and_read_only_refuses(client, monkeypatch):
    allow(monkeypatch)
    key = new_key(client)
    client.put(
        SETTINGS, json={"outside_access": "full", "outside_mode": "apply_directly"}
    )
    rid = str(uuid.uuid4())
    over = write(
        client, key, "add_reimbursement", rid, claim_id=DENTAL, reimbursement=hsa(18601)
    )
    assert over.startswith("reimbursement_exceeds_paid:")
    # Nothing was written, so the corrected change may reuse the request ID.
    done = write(
        client, key, "add_reimbursement", rid, claim_id=DENTAL, reimbursement=hsa(18600)
    )
    assert done["status"] == "applied"
    assert done["result"]["id"] == DENTAL  # Full access returns the record
    assert reimbursed(client) == 18600

    visit = write(
        client,
        key,
        "add_visit",
        str(uuid.uuid4()),
        visit={"date": "2026-12-02", "patient": "Robin", "summary": "Annual checkup"},
    )
    assert visit["result"]["status"] and visit["result"]["patient"] == "Robin"
    assert logged(client)[:3] == [
        ("agent_write.applied", "Amp", "Add a visit"),
        ("visit.created", "Amp", "Annual checkup · Robin · Dec 2, 2026"),
        ("agent_write.requested", "Amp", "Add a visit"),
    ]

    client.put(
        SETTINGS, json={"outside_access": "summaries", "outside_mode": "read_only"}
    )
    refused = write(
        client,
        key,
        "add_provider",
        str(uuid.uuid4()),
        provider={"name": "Example Parkway Clinic"},
    )
    assert refused.startswith("read_only:")
    assert client.get(WRITES).json() == []


# --- Reads --------------------------------------------------------------------


def read(client, key: str, tool: str, **arguments):
    reply = mcp(
        client, key, "tools/call", {"name": tool, "arguments": arguments}
    ).json()["result"]
    if reply.get("isError"):
        return reply["content"][0]["text"]
    return reply["structuredContent"]


def test_summaries_reads_figures_only_and_full_access_reads_records(
    client, monkeypatch
):
    allow(monkeypatch)
    key = new_key(client)
    totals = read(client, key, "spending_totals")
    assert isinstance(totals, dict)
    refused = read(client, key, "read_claim", id=DENTAL)
    assert refused.startswith("summaries_only:")
    assert read(client, key, "find_claims").startswith("summaries_only:")

    client.put(SETTINGS, json={"outside_access": "full", "outside_mode": "ask_first"})
    claim = read(client, key, "read_claim", id=DENTAL)["claim"]
    assert (claim["kind"], claim["id"]) == ("claim", DENTAL)
    assert "Lakeview Pediatric Dental" in claim["label"]


def screenshot(fmt: str) -> bytes:
    """A synthetic screenshot, drawn here: a grey card with a teal bar."""
    image = Image.new("RGB", (64, 40), "lightgrey")
    image.paste("teal", (4, 4, 60, 12))
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        pytest.param(
            (FIXTURES / "eob-harborline-counseling.pdf").read_bytes(),
            "application/pdf",
            id="pdf",
        ),
        pytest.param(screenshot("PNG"), "image/png", id="png"),
        pytest.param(screenshot("JPEG"), "image/jpeg", id="jpeg"),
    ],
)
def test_a_document_comes_back_with_its_file(client, monkeypatch, data, content_type):
    allow(monkeypatch)
    key = new_key(client)
    chat = client.post(f"/api/entities/{HOUSEHOLD}/conversations").json()["id"]
    sent = client.post(
        f"/api/entities/{HOUSEHOLD}/conversations/{chat}/messages",
        data={"text": ""},
        files={"file": ("upload", data, content_type)},
    )
    document = sent.json()["messages"][0]["document"]["id"]
    args = {"id": document, "include_file": True}
    assert read(client, key, "read_document", **args).startswith("summaries_only:")

    client.put(SETTINGS, json={"outside_access": "full", "outside_mode": "ask_first"})
    reply = mcp(
        client, key, "tools/call", {"name": "read_document", "arguments": args}
    ).json()["result"]
    assert reply["structuredContent"]["document"]["id"] == document
    assert "file" not in reply["structuredContent"]["document"]
    text_block, file_block = reply["content"]
    assert json.loads(text_block["text"]) == reply["structuredContent"]
    if content_type == "application/pdf":
        assert file_block["type"] == "resource"
        file_block = file_block["resource"]
        sent_back = file_block["blob"]
    else:
        assert file_block["type"] == "image"
        sent_back = file_block["data"]
    assert file_block["mimeType"] == content_type
    # The stored file: uploads of images are re-encoded without their metadata.
    stored = client.get(f"/api/entities/{HOUSEHOLD}/documents/{document}/file")
    assert base64.b64decode(sent_back) == stored.content
    if content_type == "application/pdf":
        assert stored.content == data
