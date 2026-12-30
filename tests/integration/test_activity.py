"""The audit log: who or what changed which record, with IDs and field names only."""

import asyncio
import json

import pytest
from sqlalchemy import select, text, update
from sqlalchemy.exc import DBAPIError

from amicus import audit
from amicus.db import async_session
from amicus.models import AuditEvent, ModelKey, Provider, User, Visit
from amicus.seed import seed_id

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER
from .test_chat_api import conversation, send

ENTITY = f"/api/entities/{HOUSEHOLD}"
JORDANS_OWN = seed_id("e-jordan")
HARBORLINE = str(seed_id("v06"))
CANARY_NAME = "Canary Harborline Qz58"
CANARY_CODE = "SYN-CANARY-77"


def run(coro):
    return asyncio.run(coro)


async def stored(entity_id=None) -> list[AuditEvent]:
    async with async_session() as session:
        query = select(AuditEvent).order_by(AuditEvent.id)
        if entity_id is not None:
            query = query.where(AuditEvent.entity_id == entity_id)
        return list(await session.scalars(query))


def entries(client, entity=ENTITY) -> list[dict]:
    response = client.get(f"{entity}/activity")
    assert response.status_code == 200, response.json()
    return response.json()["entries"]


def only(found: list[dict], action: str) -> dict:
    matches = [e for e in found if e["action"] == action]
    assert len(matches) == 1, [e["action"] for e in found]
    return matches[0]


def test_chat_proposes_a_person_confirms_and_edits_show_fields_not_values(
    client, capsys
):
    reply = send(client, conversation(client), pdf="eob-harborline-counseling.pdf")
    proposal = reply["proposal"]
    client.post(f"{ENTITY}/proposals/{proposal['id']}/confirm", json={})
    client.act_as(CASEY)
    expense = next(
        e for e in client.get(f"{ENTITY}/expenses").json() if e["id"] == HARBORLINE
    )
    provider = next(
        p
        for p in client.get(f"{ENTITY}/providers").json()
        if p["name"] == expense["provider"]
    )
    renamed = client.put(
        f"{ENTITY}/providers/{provider['id']}", json={**provider, "name": CANARY_NAME}
    )
    assert renamed.status_code == 200
    client.put(
        f"{ENTITY}/expenses/{HARBORLINE}/service-lines",
        json=[{"code": CANARY_CODE, "billed_amount": 12345}, {"code": "SYN-2"}],
    )

    found = entries(client)
    proposed = only(found, "proposal.proposed")
    assert proposed["actor"] == {
        "type": "chat",
        "name": "Chat",
        "on_behalf_of": JORDAN,
        "connection_host": None,
    }
    assert only(found, "document.created")["actor"]["name"] == JORDAN
    confirmed = only(found, "proposal.confirmed")
    assert confirmed["actor"]["name"] == JORDAN
    # Confirming wrote the EOB's figures and its claim, in the same request.
    applied = next(
        e
        for e in found
        if e["action"] == "expense.updated" and e["group_id"] == confirmed["group_id"]
    )
    assert applied["target"]["id"] == HARBORLINE
    assert {"allowed_amount", "plan_paid", "claim"} <= set(applied["fields"])
    rename = only(found, "provider.updated")
    assert (rename["actor"]["name"], rename["fields"]) == (CASEY, ["name"])
    # Labels are read from the record now, not stored.
    assert rename["target"]["label"] == CANARY_NAME
    lines = [
        e
        for e in found
        if e["action"] == "expense.updated" and e["actor"]["name"] == CASEY
    ]
    assert [e["fields"] for e in lines] == [["service_lines"]]

    # Besides IDs and times, an entry has only these columns to hold anything.
    words = json.dumps(
        [(r.action, r.actor_type, r.target_type, r.fields) for r in run(stored())]
    )
    for value in (CANARY_NAME, CANARY_CODE, "12345", "15000", "Casey", "Harborline"):
        assert value not in words
    out = capsys.readouterr()
    assert CANARY_NAME not in out.out + out.err
    assert "audit" not in out.out + out.err


def test_keys_are_logged_and_a_persons_own_entries_stay_theirs(client):
    made = client.post(f"{ENTITY}/agent-keys", json={"name": "Desk agent"}).json()
    client.delete(f"{ENTITY}/agent-keys/{made['id']}")

    async def save_ai_key():
        async with async_session() as session:
            jordan = await session.scalar(select(User).where(User.email == JORDAN))
            assert jordan is not None
            audit.act_as(session, audit.person(jordan.id))
            session.add(ModelKey(user_id=jordan.id, ciphertext="x", hint="wxyz"))
            await session.commit()

    run(save_ai_key())

    found = entries(client)
    created, revoked = (
        only(found, "agent_key.created"),
        only(found, "agent_key.revoked"),
    )
    assert created["target"] == {
        "type": "agent_key",
        "id": made["id"],
        "label": "Desk agent",
    }
    assert revoked["actor"]["name"] == JORDAN
    assert only(found, "ai_key.saved")["fields"] == []
    assert "wxyz" not in json.dumps(found)

    client.act_as(CASEY)
    assert "ai_key.saved" not in [e["action"] for e in entries(client)]
    assert "agent_key.revoked" in [e["action"] for e in entries(client)]
    client.act_as(OUTSIDER)
    assert client.get(f"{ENTITY}/activity").status_code == 404


def test_entries_cannot_change_and_leave_only_with_their_entity(client):
    assert client.post(f"/api/entities/{JORDANS_OWN}/people", json={"name": "Robin"})
    assert [e.action for e in run(stored(JORDANS_OWN))] == ["entity.updated"]

    async def tamper(sql):
        async with async_session() as session:
            await session.execute(text(sql), {"id": JORDANS_OWN})
            await session.commit()

    for sql in (
        "UPDATE audit_events SET action = 'x' WHERE entity_id = :id",
        "DELETE FROM audit_events WHERE entity_id = :id",
    ):
        with pytest.raises(DBAPIError, match="append-only"):
            run(tamper(sql))
    run(tamper("DELETE FROM entities WHERE id = :id"))
    assert run(stored(JORDANS_OWN)) == []


def test_rolled_back_writes_leave_no_entry_and_bulk_writes_must_say_how(client):
    async def scenario():
        async with async_session() as session:
            session.add(Provider(entity_id=JORDANS_OWN, name="Rolled Back Clinic"))
            await session.flush()
            await session.rollback()
            try:
                async with session.begin_nested():
                    session.add(
                        Provider(entity_id=JORDANS_OWN, name="Savepoint Clinic")
                    )
                    await session.flush()
                    raise RuntimeError("undo the savepoint")
            except RuntimeError:
                pass
            kept = Provider(entity_id=JORDANS_OWN, name="Kept Clinic")
            session.add(kept)
            await session.commit()
            with pytest.raises(RuntimeError, match="execution_options"):
                await session.execute(update(Visit).values(note=""))
            return kept.id

    kept = run(scenario())
    rows = run(stored(JORDANS_OWN))
    assert [(r.action, r.target_id, r.actor_type) for r in rows] == [
        ("provider.created", kept, "system")
    ]
