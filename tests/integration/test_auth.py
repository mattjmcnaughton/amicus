"""Sign-in, sessions and CSRF on real Postgres, with a fake OIDC issuer.

The fake issuer's `code` names which identity signs in.
"""

import asyncio
import uuid
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import text

from amicus.app import create_app
from amicus.config import settings
from amicus.db import async_session
from amicus.routers import auth as auth_router

from .conftest import HOUSEHOLD, _reseed

ISSUER = "https://issuer.example.test/"
ORIGIN = "https://amicus.example.test"


def identity(sub: str, email: str, verified: bool = True) -> dict:
    return {"iss": ISSUER, "sub": sub, "email": email, "email_verified": verified}


class FakeOIDC:
    identities = {
        "jordan": identity("auth0|jordan", "Jordan@Example.test"),
        "jordan-again": identity("auth0|jordan-2", "jordan@example.test"),
        "robin": identity("auth0|robin", "robin@example.test"),
        "stranger": identity("auth0|stranger", "stranger@example.test"),
        "unverified": identity("auth0|unverified", "jordan@example.test", False),
    }

    def configured(self) -> None:
        pass

    async def authorization_url(self, state: str, nonce: str, verifier: str) -> str:
        return f"{ISSUER}authorize?state={state}"

    async def identity(self, code: str, nonce: str, verifier: str) -> dict:
        return self.identities[code]


@pytest.fixture
def sign_in(monkeypatch):
    asyncio.run(_reseed())
    for name, value in {
        "browser_origin": ORIGIN,
        "browser_csrf_secret": SecretStr("x" * 32),
        "oidc_issuer": ISSUER,
        "oidc_client_id": "client",
        # Mixed case on purpose: matching ignores it on both sides.
        "oidc_allowed_emails": ["jordan@example.test", "robin@example.test"],
    }.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(auth_router, "provider", FakeOIDC())
    app = create_app()

    def _sign_in(code: str, expect: int = 303) -> TestClient:
        client = TestClient(app, base_url=ORIGIN, follow_redirects=False)
        login = client.get("/api/auth/login")
        state = parse_qs(urlsplit(login.headers["location"]).query)["state"][0]
        done = client.get(f"/api/auth/callback?state={state}&code={code}")
        assert done.status_code == expect
        client.done = done  # ty: ignore[missing-attribute]
        return client

    return _sign_in


def test_an_allowlisted_verified_email_signs_in_as_its_user(sign_in):
    client = sign_in("jordan")
    session = client.get("/api/session").json()
    # The seeded Jordan had no sign-in yet, so the first one claims that User.
    assert session["email"] == "jordan@example.test"
    assert str(HOUSEHOLD) in [e["id"] for e in session["entities"]]
    assert session["csrf_token"]


def test_unlisted_and_unverified_emails_get_no_session(sign_in):
    for code in ("stranger", "unverified"):
        client = sign_in(code)
        assert client.done.headers["location"] == "/?refused=1"
        assert "session" not in client.cookies
        assert client.get("/api/session").status_code == 401


def test_a_second_identity_cannot_take_over_a_claimed_email(sign_in):
    sign_in("jordan")
    taken = sign_in("jordan-again", expect=409)
    assert "session" not in taken.cookies


def test_a_new_user_gets_their_own_empty_entity(sign_in):
    session = sign_in("robin").get("/api/session").json()
    assert [(e["name"], e["role"]) for e in session["entities"]] == [
        ("My health expenses", "owner")
    ]


def test_login_state_is_single_use(sign_in):
    client = sign_in("jordan")
    start = client.get("/api/auth/login")
    state = parse_qs(urlsplit(start.headers["location"]).query)["state"][0]
    assert (
        client.get(f"/api/auth/callback?state={state}&code=jordan").status_code == 303
    )
    replay = client.get(f"/api/auth/callback?state={state}&code=jordan")
    assert replay.status_code == 401


def test_writes_need_the_origin_and_csrf_token(sign_in):
    client = sign_in("jordan")
    csrf = client.get("/api/session").json()["csrf_token"]
    path = f"/api/entities/{HOUSEHOLD}/conversations"
    assert client.post(path).status_code == 403
    assert client.post(path, headers={"x-csrf-token": csrf}).status_code == 403
    ok = client.post(path, headers={"origin": ORIGIN, "x-csrf-token": csrf})
    assert ok.status_code == 201


def test_logout_ends_the_session(sign_in):
    client = sign_in("jordan")
    csrf = client.get("/api/session").json()["csrf_token"]
    out = client.post(
        "/api/auth/logout", headers={"origin": ORIGIN, "x-csrf-token": csrf}
    )
    assert out.status_code == 200
    client.cookies.clear()
    assert client.get("/api/session").status_code == 401
    assert asyncio.run(_audit_log()) == [
        ("user.signed_in", "user"),
        ("user.signed_out", "user"),
    ]


async def _audit_log() -> list[tuple[str, str]]:
    async with async_session() as session:
        rows = await session.execute(
            text("SELECT action, actor_type FROM audit_events ORDER BY id")
        )
        return [tuple(r) for r in rows]


def test_a_session_ends_when_its_email_leaves_the_allowlist(sign_in, monkeypatch):
    client = sign_in("jordan")
    monkeypatch.setattr(settings, "oidc_allowed_emails", ["robin@example.test"])
    assert client.get("/api/session").status_code == 401


# Request access is the landing page's form, for people who cannot sign in yet.
PUBLIC = {
    "/healthz",
    "/readyz",
    "/api/auth/login",
    "/api/auth/callback",
    "/api/access-requests",
}


def test_every_operation_but_health_and_sign_in_needs_a_session():
    """A public deployment has no gate in front, so the app itself must refuse."""
    asyncio.run(_reseed())
    app = create_app()
    client = TestClient(app)
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if path in PUBLIC:
            continue
        concrete = path
        while "{" in concrete:
            start, end = concrete.index("{"), concrete.index("}")
            concrete = concrete[:start] + str(uuid.uuid4()) + concrete[end + 1 :]
        for method in operations:
            response = client.request(method.upper(), concrete)
            assert response.status_code == 401, (method, path)
            checked += 1
    assert checked > 20
