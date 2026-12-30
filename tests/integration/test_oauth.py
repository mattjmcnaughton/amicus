"""OAuth for hosted apps: authorize, consent, codes and refresh.

A fetcher of fixed documents stands in for the apps' metadata; the PKCE pairs
are real. Each security rule is a refusal here. Adapted from Praystill.
"""

import asyncio
import base64
import hashlib
import secrets
from urllib.parse import parse_qs, urlsplit

import pytest
from sqlalchemy import text

from amicus.config import settings
from amicus.db import async_session
from amicus.seed import seed_id
from amicus.services import agent_keys, oauth
from amicus.services.oauth_metadata import ClientRefusedError, get_metadata_fetcher

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER

ORIGIN = "https://amicus.example.test"
CLAUDE = "https://claude.example.test/oauth/client.json"
CALLBACK = "https://claude.example.test/callback"
CODE = "https://code.example.test/client.json"
LIAR = "https://liar.example.test/client.json"
DOCUMENTS = {
    CLAUDE: {"client_id": CLAUDE, "client_name": "Claude", "redirect_uris": [CALLBACK]},
    CODE: {
        "client_id": CODE,
        "client_name": "Claude Code",
        "redirect_uris": ["http://localhost/callback"],
    },
    # Published at one URL, but naming another app.
    LIAR: {"client_id": CLAUDE, "client_name": "Claude", "redirect_uris": [CALLBACK]},
}
VERIFIER = secrets.token_urlsafe(48)
CHALLENGE = (
    base64.urlsafe_b64encode(hashlib.sha256(VERIFIER.encode()).digest())
    .rstrip(b"=")
    .decode()
)
LEES_OWN = seed_id("e-lee")


class FakeFetcher:
    async def fetch(self, url: str) -> dict:
        if url not in DOCUMENTS:
            raise ClientRefusedError("client_not_found")
        return DOCUMENTS[url]


def sql(statement: str) -> None:
    async def run():
        async with async_session() as session:
            await session.execute(text(statement))
            await session.commit()

    asyncio.run(run())


def authenticate(token: str):
    async def run():
        async with async_session() as session:
            return await agent_keys.authenticate(session, token, settings)

    return asyncio.run(run())


@pytest.fixture
def app_client(client, monkeypatch):
    """Jordan's browser, with the public origin and allowlist of a deploy."""
    monkeypatch.setattr(settings, "browser_origin", ORIGIN)
    monkeypatch.setattr(settings, "oidc_allowed_emails", [JORDAN, CASEY])
    client.app.dependency_overrides[get_metadata_fetcher] = FakeFetcher
    client.follow_redirects = False
    return client


def authorize(client, **changes):
    query = {
        "response_type": "code",
        "client_id": CLAUDE,
        "redirect_uri": CALLBACK,
        "code_challenge": CHALLENGE,
        "code_challenge_method": "S256",
        "state": "a state&more",
        "scope": "mcp",
        "resource": f"{ORIGIN}/mcp",
        **changes,
    }
    response = client.get(
        "/oauth/authorize", params={k: v for k, v in query.items() if v is not None}
    )
    assert response.status_code == 303
    return response.headers["location"]


def started(client, **changes) -> str:
    """The consent request's API path."""
    location = authorize(client, **changes)
    assert location.startswith("/connect/") and "error" not in location
    return "/api/oauth/requests/" + location.removeprefix("/connect/")


def approved(client, entity=HOUSEHOLD, **changes) -> dict:
    """The query the app's redirect URI receives."""
    answer = client.post(
        started(client, **changes) + "/approve",
        json={"name": "Claude", "entity_id": str(entity)},
    )
    assert answer.status_code == 200, answer.text
    return parse_qs(urlsplit(answer.json()["redirect_to"]).query)


def redeem(client, code: str, verifier: str = VERIFIER, **changes):
    form = {
        "grant_type": "authorization_code",
        "code": code,
        "client_id": CLAUDE,
        "redirect_uri": CALLBACK,
        "code_verifier": verifier,
        **changes,
    }
    return client.post("/oauth/token", data=form)


def refresh(client, token: str):
    return client.post(
        "/oauth/token",
        data={
            "grant_type": "refresh_token",
            "refresh_token": token,
            "client_id": CLAUDE,
        },
    )


@pytest.fixture
def tokens(app_client) -> dict:
    code = approved(app_client)["code"][0]
    issued = redeem(app_client, code)
    assert issued.status_code == 200, issued.text
    return issued.json()


def test_an_app_can_discover_where_to_connect(app_client):
    resource = app_client.get("/.well-known/oauth-protected-resource/mcp").json()
    assert resource["resource"] == f"{ORIGIN}/mcp"
    assert resource["authorization_servers"] == [ORIGIN]
    server = app_client.get("/.well-known/oauth-authorization-server").json()
    assert server["token_endpoint"] == f"{ORIGIN}/oauth/token"
    assert server["code_challenge_methods_supported"] == ["S256"]
    assert server["client_id_metadata_document_supported"] is True


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"client_id": "https://unknown.example.test/c.json"}, "client_not_found"),
        ({"client_id": LIAR}, "client_not_found"),
        ({"redirect_uri": "https://evil.example.test/cb"}, "redirect_not_listed"),
        ({"code_challenge_method": "plain"}, "unsupported_request"),
        ({"resource": "https://elsewhere.example.test/mcp"}, "unsupported_request"),
        ({"scope": "mcp admin"}, "unsupported_request"),
    ],
)
def test_a_bad_request_never_goes_back_to_the_app(app_client, changes, code):
    assert authorize(app_client, **changes) == f"/connect/error?code={code}"


def test_a_loopback_app_may_use_any_port(app_client):
    path = started(
        app_client, client_id=CODE, redirect_uri="http://localhost:53111/callback"
    )
    shown = app_client.get(path).json()
    assert shown["client_name"] == "Claude Code"
    assert shown["loopback"] is True


def test_the_answer_returns_to_the_app_with_its_state(app_client):
    path = started(app_client)
    shown = app_client.get(path).json()
    assert shown == {
        "client_name": "Claude",
        "client_host": "claude.example.test",
        "redirect_host": "claude.example.test",
        "loopback": False,
        "email": JORDAN,
    }
    denied = app_client.post(path + "/deny").json()["redirect_to"]
    assert denied.startswith(CALLBACK + "?")
    query = parse_qs(urlsplit(denied).query)
    assert query == {
        "error": ["access_denied"],
        "state": ["a state&more"],
        "iss": [ORIGIN],
    }
    # Answered once: the first answer wins.
    again = app_client.post(
        path + "/approve", json={"name": "Claude", "entity_id": str(HOUSEHOLD)}
    )
    assert again.status_code == 409


def test_only_the_browser_that_started_a_request_can_answer(app_client):
    path = started(app_client)
    binding = app_client.cookies.get("oauth")
    app_client.cookies.clear()
    assert app_client.get(path).status_code == 403
    app_client.cookies.set("oauth", binding)
    # Another User in the same browser can't answer it once Jordan has.
    approve = {"name": "Claude", "entity_id": str(HOUSEHOLD)}
    assert app_client.post(path + "/approve", json=approve).status_code == 200
    app_client.act_as(CASEY)
    assert app_client.get(path).status_code == 403


def test_a_connection_reaches_only_an_entity_the_person_can(app_client):
    path = started(app_client)
    approve = {"name": "Claude", "entity_id": str(LEES_OWN)}  # Lee's, not Jordan's
    assert app_client.post(path + "/approve", json=approve).status_code == 404
    app_client.act_as(OUTSIDER)  # Lee reaches it, but not as Jordan's request
    approve["entity_id"] = str(HOUSEHOLD)
    assert app_client.post(path + "/approve", json=approve).status_code == 404


def test_a_connection_works_until_it_is_revoked(app_client, tokens):
    assert tokens["token_type"] == "Bearer" and tokens["scope"] == "mcp"
    assert tokens["access_token"].startswith("amo_")
    found = authenticate(tokens["access_token"])
    assert found is not None
    row, user, entity = found
    assert (user.email, entity.id, row.client_host) == (
        JORDAN,
        HOUSEHOLD,
        "claude.example.test",
    )
    listed = app_client.get(f"/api/entities/{HOUSEHOLD}/agent-keys").json()
    assert [(k["kind"], k["name"]) for k in listed] == [("connection", "Claude")]
    gone = app_client.delete(f"/api/entities/{HOUSEHOLD}/agent-keys/{listed[0]['id']}")
    assert gone.status_code == 204
    assert authenticate(tokens["access_token"]) is None
    assert refresh(app_client, tokens["refresh_token"]).status_code == 400


def test_an_access_token_expires_and_refreshing_replaces_it(app_client, tokens):
    sql("UPDATE agent_keys SET expires_at = now() - interval '1 second'")
    assert authenticate(tokens["access_token"]) is None
    renewed = refresh(app_client, tokens["refresh_token"])
    assert renewed.status_code == 200
    fresh = renewed.json()
    assert fresh["refresh_token"] != tokens["refresh_token"]
    assert authenticate(fresh["access_token"]) is not None


def test_a_replayed_refresh_token_ends_the_connection(app_client, tokens):
    fresh = refresh(app_client, tokens["refresh_token"]).json()
    # Past the race window, the replaced token is presented again: a leak.
    sql("UPDATE agent_keys SET expires_at = expires_at - interval '1 minute'")
    assert refresh(app_client, tokens["refresh_token"]).status_code == 400
    assert authenticate(fresh["access_token"]) is None
    assert refresh(app_client, fresh["refresh_token"]).status_code == 400
    log = [(e["action"], e["actor"]["type"]) for e in activity(app_client)]
    # Amicus revoked it; the person approved and made the connection.
    assert log[:3] == [
        ("agent_key.revoked", "system"),
        ("agent_key.created", "user"),
        ("connection.approved", "user"),
    ]


def activity(client) -> list[dict]:
    return client.get(f"/api/entities/{HOUSEHOLD}/activity").json()["entries"]


def test_a_replayed_code_ends_the_connection(app_client):
    code = approved(app_client)["code"][0]
    first = redeem(app_client, code).json()
    sql("UPDATE oauth_requests SET code_used_at = now() - interval '1 minute'")
    replay = redeem(app_client, code)
    assert replay.status_code == 400
    assert replay.json()["error"] == "invalid_grant"
    assert authenticate(first["access_token"]) is None


@pytest.mark.parametrize(
    "changes",
    [
        {"verifier": secrets.token_urlsafe(48)},
        {"client_id": CODE},
        {"redirect_uri": CALLBACK + "/other"},
    ],
)
def test_a_code_is_spent_by_a_wrong_redemption(app_client, changes):
    code = approved(app_client)["code"][0]
    assert redeem(app_client, code, **changes).status_code == 400
    assert redeem(app_client, code).status_code == 400


def test_leaving_the_allowlist_or_the_entity_ends_a_connection(
    app_client, tokens, monkeypatch
):
    monkeypatch.setattr(settings, "oidc_allowed_emails", [CASEY])
    assert authenticate(tokens["access_token"]) is None
    assert refresh(app_client, tokens["refresh_token"]).status_code == 400


def test_approvals_are_limited_each_hour(app_client, monkeypatch):
    monkeypatch.setattr(oauth, "APPROVALS_PER_HOUR", 1)
    approved(app_client)
    path = started(app_client)
    approve = {"name": "Claude", "entity_id": str(HOUSEHOLD)}
    assert app_client.post(path + "/approve", json=approve).status_code == 429
