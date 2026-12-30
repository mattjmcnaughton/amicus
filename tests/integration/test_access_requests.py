"""Request access from the signed-out landing page, on real Postgres."""

import asyncio

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from amicus.app import create_app
from amicus.config import settings
from amicus.db import async_session
from amicus.models import AccessRequest
from amicus.services import access_requests
from amicus.services.errors import NotFoundError

URL = "/api/access-requests"
CANARY_EMAIL = "canary-robin-Kq52@example.test"
CANARY_NOTE = "canary-note-allergist-Wp18"


async def _clear() -> None:
    async with async_session() as session, session.begin():
        await session.execute(delete(AccessRequest))


async def _rows() -> list[AccessRequest]:
    async with async_session() as session:
        return await access_requests.listed(session)


@pytest.fixture
def visitor():
    """A browser with no session: the form must work signed out."""
    asyncio.run(_clear())
    with TestClient(create_app()) as c:
        yield c


def test_signed_out_visitor_requests_access(visitor):
    first = visitor.post(URL, json={"email": " Robin@Example.test ", "note": "Hi"})
    again = visitor.post(URL, json={"email": "robin@example.test", "note": "Again"})
    bot = visitor.post(URL, json={"email": "bot@example.test", "website": "x"})

    # The same answer every time, so the form never reveals who is listed.
    assert [r.status_code for r in (first, again, bot)] == [202] * 3
    assert first.json() == again.json() == bot.json() == {"requested": True}
    rows = asyncio.run(_rows())
    assert [(r.email, r.note, r.status) for r in rows] == [
        ("robin@example.test", "Hi", "pending")
    ]


def test_bad_email_and_long_note_are_refused(visitor):
    assert visitor.post(URL, json={"email": "not-an-email"}).status_code == 422
    long_note = {"email": "casey@example.test", "note": "x" * 501}
    assert visitor.post(URL, json=long_note).status_code == 422
    assert asyncio.run(_rows()) == []


def test_requests_past_the_hourly_limit_are_refused(visitor, monkeypatch):
    monkeypatch.setattr(settings, "access_requests_per_hour", 2)
    codes = [
        visitor.post(URL, json={"email": f"p{n}@example.test"}).status_code
        for n in range(3)
    ]
    assert codes == [202, 202, 429]
    assert len(asyncio.run(_rows())) == 2


def test_operator_approves_or_declines(visitor):
    visitor.post(URL, json={"email": "robin@example.test"})
    visitor.post(URL, json={"email": "casey@example.test"})

    async def answer() -> None:
        async with async_session() as session:
            await access_requests.decide(session, "Robin@example.test", "approved")
            await access_requests.decide(session, "casey@example.test", "declined")
            with pytest.raises(NotFoundError):
                await access_requests.decide(session, "lee@example.test", "approved")

    asyncio.run(answer())
    rows = {r.email: r for r in asyncio.run(_rows())}
    assert rows["robin@example.test"].status == "approved"
    assert rows["casey@example.test"].status == "declined"
    assert all(r.decided_at is not None for r in rows.values())


def test_email_and_note_stay_out_of_logs_and_errors(visitor, capsys):
    replies = [
        visitor.post(URL, json={"email": CANARY_EMAIL, "note": CANARY_NOTE}),
        visitor.post(URL, json={"email": CANARY_NOTE, "note": CANARY_EMAIL}),
    ]
    assert [r.status_code for r in replies] == [202, 422]
    printed = capsys.readouterr()
    output = printed.out + printed.err + replies[1].text
    assert '"event": "access_requested"' in output
    for canary in (CANARY_EMAIL, CANARY_NOTE):
        assert canary not in output, canary
