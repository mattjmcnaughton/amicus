"""Agent keys and agent settings: what outside agents connect with."""

import asyncio

from amicus.config import settings
from amicus.db import async_session
from amicus.seed import seed_id
from amicus.services import agent_keys

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER

SETTINGS = f"/api/entities/{HOUSEHOLD}/agent-settings"
KEYS = f"/api/entities/{HOUSEHOLD}/agent-keys"
JORDANS_OWN = seed_id("e-jordan")


def authenticate(key: str, allowed=(JORDAN, CASEY)):
    config = settings.model_copy(update={"oidc_allowed_emails": list(allowed)})

    async def run():
        async with async_session() as session:
            return await agent_keys.authenticate(session, key, config)

    return asyncio.run(run())


def test_settings_default_to_summaries_and_ask_first_and_only_the_owner_changes_them(
    client,
):
    assert client.get(SETTINGS).json() == {
        "outside_access": "summaries",
        "outside_mode": "ask_first",
    }
    full = {"outside_access": "full", "outside_mode": "apply_directly"}
    client.act_as(CASEY)  # a member, not the owner
    assert client.put(SETTINGS, json=full).status_code == 403
    client.act_as(JORDAN)
    assert client.put(SETTINGS, json=full).json() == full
    assert client.get(SETTINGS).json() == full
    client.act_as(OUTSIDER)
    assert client.get(SETTINGS).status_code == 404


def test_a_key_is_shown_once_and_binds_its_user_and_entity(client):
    created = client.post(KEYS, json={"name": "Amp on my laptop"})
    assert created.status_code == 201
    body = created.json()
    key = body["key"]
    assert key.startswith("amk_") and body["hint"] == key[-4:]
    listed = client.get(KEYS).json()
    assert [k["name"] for k in listed] == ["Amp on my laptop"]
    assert "key" not in listed[0]
    # Another Entity's list doesn't show it.
    assert client.get(f"/api/entities/{JORDANS_OWN}/agent-keys").json() == []

    found = authenticate(key)
    assert found is not None
    row, user, entity = found
    assert (user.email, entity.id) == (JORDAN, HOUSEHOLD)
    assert row.last_used_at is not None


def test_keys_stop_working_when_revoked_off_the_allowlist_or_off_the_entity(client):
    key = client.post(KEYS, json={"name": "Claude Code"}).json()
    assert authenticate(key["key"]) is not None
    assert authenticate(key["key"], allowed=(CASEY,)) is None
    assert authenticate(key["key"] + "x") is None
    assert authenticate("sk-or-" + key["key"]) is None

    # Casey's key stops when Casey leaves the Entity.
    client.act_as(CASEY)
    caseys = client.post(KEYS, json={"name": "Casey's agent"}).json()
    assert authenticate(caseys["key"]) is not None
    casey_id = next(
        m["user_id"]
        for m in client.get(f"/api/entities/{HOUSEHOLD}/members").json()
        if m["email"] == CASEY
    )
    left = client.delete(f"/api/entities/{HOUSEHOLD}/members/{casey_id}")
    assert left.status_code == 204
    assert authenticate(caseys["key"]) is None

    client.act_as(JORDAN)
    assert client.delete(f"{KEYS}/{key['id']}").status_code == 204
    assert authenticate(key["key"]) is None
    assert client.get(KEYS).json() == []
    assert client.delete(f"{KEYS}/{key['id']}").status_code == 404


def test_only_people_who_reach_the_entity_make_or_revoke_its_keys(client):
    key = client.post(KEYS, json={"name": "Amp"}).json()
    client.act_as(OUTSIDER)
    assert client.post(KEYS, json={"name": "Mine"}).status_code == 404
    assert client.delete(f"{KEYS}/{key['id']}").status_code == 404
    client.act_as(CASEY)  # a member can't revoke Jordan's key either
    assert client.delete(f"{KEYS}/{key['id']}").status_code == 404
    client.act_as(JORDAN)
    assert authenticate(key["key"]) is not None
    assert client.post(KEYS, json={"name": "   "}).status_code == 422
