"""The MCP server at /mcp, reached the way outside agents reach it."""

from amicus.config import settings

from .conftest import CASEY, HOUSEHOLD, JORDAN

KEYS = f"/api/entities/{HOUSEHOLD}/agent-keys"
SETTINGS = f"/api/entities/{HOUSEHOLD}/agent-settings"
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
