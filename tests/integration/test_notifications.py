"""Notifications on real Postgres with the synthetic seed: Devices, preferences
and the tick's check-in sends.

The seed's Household (Jordan, Casey and Robin; Casey's User is a member) and
Jordan's own Entity both check in Saturday 9:00 New York. Robin has a visit on
Tue Dec 8, 2026, so Robin has answered the Dec 12 check-in. The clock is passed
in, so each tick is run by hand. Push endpoints and keys are synthetic, with
RFC 8291's published test keys.
"""

import asyncio
import datetime as dt
import json

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select

from amicus import seed
from amicus.app import create_app
from amicus.config import settings
from amicus.db import async_session
from amicus.models import Plan, PushDevice
from amicus.services import notifications, weekly_checkin
from amicus.services.push import PushResult
from tests.unit.test_notifications import AUTH, PRIVATE, PUBLIC

from .conftest import CASEY, HOUSEHOLD, OUTSIDER

ORIGIN = "https://amicus.example.test"
DEVICES = "/api/notifications/devices"
PREFERENCES = "/api/notifications/preferences"
CHECKIN = f"/api/entities/{HOUSEHOLD}/checkin/2026-12-12/people"
JORDANS_OWN = seed.seed_id("e-jordan")
PHONE = "https://web.push.apple.com/synthetic-phone"
LAPTOP = "https://fcm.googleapis.com/fcm/send/synthetic-laptop"
MEMBER = "https://updates.push.services.mozilla.com/synthetic-member"
DUE = "Weekly check-in: did anyone have an appointment or visit this week?"
# The Household's seeded expenses add their weekly counts to the check-in.
HOUSEHOLD_DUE = (
    f"{DUE} 2 bills are ready to pay. 6 expenses are ready to submit for reimbursement."
)


def utc(day: int, hour: int) -> dt.datetime:
    """December 2026 in UTC; New York is five hours behind."""
    return dt.datetime(2026, 12, day, hour, tzinfo=dt.UTC)


SATURDAY_8AM, SATURDAY_10AM, SATURDAY_11AM = utc(12, 13), utc(12, 15), utc(12, 16)
SUNDAY_10AM, MONDAY_8AM, MONDAY_10AM = utc(13, 15), utc(14, 13), utc(14, 15)


class Recorder:
    """Records each payload; answers with a fixed result per endpoint."""

    def __init__(self):
        self.sent: list[tuple[str, dict]] = []
        self.results: dict[str, PushResult] = {}

    async def send(self, device, notice):
        self.sent.append((device.endpoint, notice.payload(ORIGIN)))
        return self.results.get(device.endpoint, PushResult.DELIVERED)

    def bodies(self) -> list[str]:
        return [p["notification"]["body"] for _, p in self.sent]


def tick(now: dt.datetime, sender) -> dict[str, int]:
    return asyncio.run(notifications.send_due(async_session, now, sender))


def register(client, endpoint: str) -> str:
    response = client.post(
        DEVICES, json={"endpoint": endpoint, "keys": {"p256dh": PUBLIC, "auth": AUTH}}
    )
    assert response.status_code == 200, response.text
    return response.json()["id"]


def answer(client, monkeypatch, url: str) -> None:
    monkeypatch.setattr(weekly_checkin, "now", lambda: SATURDAY_10AM)
    assert client.put(url).status_code == 200


def test_config_is_404_without_a_vapid_key(client, monkeypatch):
    monkeypatch.setattr(settings, "vapid_private_key", SecretStr(""))
    off = client.get("/api/notifications/config")
    assert (off.status_code, off.json()["code"]) == (404, "push_not_configured")
    monkeypatch.setattr(settings, "vapid_private_key", SecretStr(PRIVATE))
    on = client.get("/api/notifications/config").json()
    assert on["public_key"].startswith("BP4z9KsN")


def test_preferences_default_on_and_are_per_user(client):
    assert client.get(PREFERENCES).json() == {
        "checkin_due": True,
        "checkin_reminder": True,
        "deadlines": True,
    }
    off = {"checkin_due": True, "checkin_reminder": False, "deadlines": True}
    assert client.put(PREFERENCES, json=off).json() == off
    assert client.get(PREFERENCES).json() == off
    assert client.put(PREFERENCES, json=off).json() == off  # unchanged: no entry
    log = client.get(f"/api/entities/{HOUSEHOLD}/activity").json()["entries"]
    assert [(e["action"], e["fields"]) for e in log] == [
        ("notification_preferences.updated", ["checkin_reminder"])
    ]
    assert client.put(PREFERENCES, json={"checkin_due": True}).status_code == 422
    client.act_as(CASEY)
    assert client.get(PREFERENCES).json()["checkin_reminder"] is True


def test_devices_belong_to_the_browser_user(client):
    # Known push services and valid keys only.
    keys = {"p256dh": PUBLIC, "auth": AUTH}
    for endpoint in ("https://evil.example/push", "https://127.0.0.1/x"):
        bad = client.post(DEVICES, json={"endpoint": endpoint, "keys": keys})
        assert (bad.status_code, bad.json()["code"]) == (
            422,
            "push_endpoint_not_allowed",
        )
    bad_keys = {"endpoint": PHONE, "keys": {"p256dh": "AAAA", "auth": AUTH}}
    assert client.post(DEVICES, json=bad_keys).json()["code"] == "push_keys_invalid"
    phone = register(client, PHONE)
    assert register(client, PHONE) == phone  # an upsert on the endpoint

    # Another User can neither remove nor test it.
    client.act_as(OUTSIDER)
    assert client.delete(f"{DEVICES}/{phone}").status_code == 404
    assert client.post(f"{DEVICES}/{phone}/test").status_code == 404

    # An agent key reaches only /mcp: the REST API answers 401 to it.
    client.act_as("jordan@example.test")
    key = client.post(
        f"/api/entities/{HOUSEHOLD}/agent-keys", json={"name": "Synthetic agent"}
    ).json()["key"]
    agent = TestClient(create_app(), headers={"Authorization": f"Bearer {key}"})
    assert agent.post(DEVICES, json={"endpoint": LAPTOP, "keys": keys}).status_code == (
        401
    )
    assert agent.post(f"{DEVICES}/{phone}/test").status_code == 401

    assert client.delete(f"{DEVICES}/{phone}").status_code == 204
    assert client.delete(f"{DEVICES}/{phone}").status_code == 404


def test_checkin_day_sends_once_from_the_hour(client):
    register(client, PHONE)
    client.act_as(CASEY)
    register(client, MEMBER)
    sender = Recorder()

    assert tick(SATURDAY_8AM, sender)["notified"] == 0
    # Jordan hears about the Household and their own Entity; Casey, a member,
    # about the Household.
    assert tick(SATURDAY_10AM, sender) == {
        "notified": 3,
        "delivered": 3,
        "not_delivered": 0,
    }
    sent = sorted(
        (e, p["notification"]["navigate"], p["notification"]["body"])
        for e, p in sender.sent
    )
    assert sent == sorted(
        [
            (PHONE, f"{ORIGIN}/?checkin=1&e={HOUSEHOLD}", HOUSEHOLD_DUE),
            (PHONE, f"{ORIGIN}/?checkin=1&e={JORDANS_OWN}", DUE),
            (MEMBER, f"{ORIGIN}/?checkin=1", HOUSEHOLD_DUE),
        ]
    )
    # Later ticks that day, and the next day, send nothing again.
    assert tick(SATURDAY_11AM, sender)["notified"] == 0
    assert tick(SUNDAY_10AM, sender)["notified"] == 0
    assert len(sender.sent) == 3


def _fsa_plan(run_out: dt.date) -> None:
    async def add():
        async with async_session() as session:
            session.add(
                Plan(
                    entity_id=HOUSEHOLD,
                    status="confirmed",
                    name="Synthetic Example Mutual PPO",
                    coverage_period_start=dt.date(2026, 1, 1),
                    coverage_period_end=dt.date(2026, 12, 31),
                    covered_members=["Jordan", "Casey", "Robin"],
                    provenance={},
                    fsa_run_out_date=run_out,
                )
            )
            await session.commit()

    asyncio.run(add())


def test_a_deadline_a_window_away_is_pushed_once_with_counts_only(client):
    register(client, PHONE)
    _fsa_plan(dt.date(2027, 1, 11))  # 30 days after Sat Dec 12
    sender = Recorder()
    assert tick(SATURDAY_8AM, sender)["notified"] == 0  # before the hour
    tick(SATURDAY_10AM, sender)
    deadlines = [
        p["notification"]
        for _, p in sender.sent
        if p["notification"]["tag"].startswith("deadlines")
    ]
    assert [n["body"] for n in deadlines] == [
        "FSA claims deadline is within 30 days. 6 expenses are ready to submit."
    ]
    assert deadlines[0]["navigate"] == f"{ORIGIN}/?e={HOUSEHOLD}"
    tick(SATURDAY_11AM, sender)
    tick(SUNDAY_10AM, sender)  # 29 days left: not a window
    assert (
        sum(p["notification"]["tag"].startswith("deadlines") for _, p in sender.sent)
        == 1
    )
    off = {"checkin_due": True, "checkin_reminder": True, "deadlines": False}
    client.put(PREFERENCES, json=off)
    _fsa_plan(dt.date(2027, 1, 13))  # 30 days after Monday Dec 14
    tick(MONDAY_10AM, sender)
    assert (
        sum(p["notification"]["tag"].startswith("deadlines") for _, p in sender.sent)
        == 1
    )


def test_a_kind_turned_off_is_not_sent(client):
    register(client, PHONE)
    off = {"checkin_due": False, "checkin_reminder": True, "deadlines": False}
    assert client.put(PREFERENCES, json=off).status_code == 200
    assert tick(SATURDAY_10AM, Recorder())["notified"] == 0


def test_reminder_only_while_someone_is_unanswered(client, monkeypatch):
    register(client, PHONE)
    # Jordan answers in both Entities; Casey still needs to in the Household.
    answer(client, monkeypatch, f"{CHECKIN}/Jordan")
    answer(
        client,
        monkeypatch,
        f"/api/entities/{JORDANS_OWN}/checkin/2026-12-12/people/Jordan",
    )
    client.act_as(CASEY)
    register(client, MEMBER)
    sender = Recorder()

    assert tick(MONDAY_8AM, sender)["notified"] == 0
    assert tick(MONDAY_10AM, sender)["notified"] == 2
    assert sorted(sender.sent, key=str) == sorted(
        [
            (
                endpoint,
                {
                    "web_push": 8030,
                    "notification": {
                        "title": "Amicus",
                        "body": "Weekly check-in: 1 person still needs an answer.",
                        "navigate": link,
                        "tag": f"checkin-{HOUSEHOLD}-2026-12-12",
                        "lang": "en",
                    },
                },
            )
            for endpoint, link in (
                (PHONE, f"{ORIGIN}/?checkin=1&e={HOUSEHOLD}"),
                (MEMBER, f"{ORIGIN}/?checkin=1"),
            )
        ],
        key=str,
    )
    assert tick(MONDAY_10AM, sender)["notified"] == 0


def test_no_reminder_once_everyone_has_answered(client, monkeypatch):
    register(client, PHONE)
    for name in ("Jordan", "Casey"):
        answer(client, monkeypatch, f"{CHECKIN}/{name}")
    sender = Recorder()
    assert tick(MONDAY_10AM, sender)["notified"] == 1  # Jordan's own Entity only
    assert sender.sent[0][1]["notification"]["navigate"].endswith(str(JORDANS_OWN))


def test_a_gone_device_is_removed(client):
    phone, laptop = register(client, PHONE), register(client, LAPTOP)
    sender = Recorder()
    sender.results[LAPTOP] = PushResult.GONE
    assert tick(SATURDAY_10AM, sender)["delivered"] == 2

    async def left():
        async with async_session() as session:
            return list(await session.scalars(select(PushDevice.id)))

    assert [str(d) for d in asyncio.run(left())] == [phone]
    assert client.post(f"{DEVICES}/{laptop}/test").status_code == 404


def test_recorded_payloads_carry_no_names_providers_or_amounts(
    client, monkeypatch, tmp_path
):
    record = tmp_path / "push.jsonl"
    monkeypatch.setattr(settings, "push_record_file", str(record))
    monkeypatch.setattr(settings, "browser_origin", "http://127.0.0.1:8000")
    phone = register(client, PHONE)
    client.act_as(CASEY)
    register(client, MEMBER)

    # Sends from the tick and from "Send a test", through the configured sender.
    assert tick(SATURDAY_10AM, None)["notified"] == 3
    answer(client, monkeypatch, f"{CHECKIN}/Casey")
    # Jordan still needs to answer in both Entities.
    assert tick(MONDAY_10AM, None)["notified"] == 3
    client.act_as("jordan@example.test")
    assert client.post(f"{DEVICES}/{phone}/test").json() == {"outcome": "delivered"}

    lines = [json.loads(line) for line in record.read_text().splitlines()]
    assert len(lines) == 7
    payloads = [line["payload"]["notification"] for line in lines]
    assert {p["body"] for p in payloads} == {
        DUE,
        HOUSEHOLD_DUE,
        "Weekly check-in: 1 person still needs an answer.",
        "Notifications are on for this device.",
    }
    assert {p["title"] for p in payloads} == {"Amicus"}

    data = json.loads(seed.SEED.read_text())
    names = {u["name"] for u in data["users"]} | {u["email"] for u in data["users"]}
    for entity in data["entities"]:
        names |= {entity["name"], *entity["people"]}
    names |= {e["provider"] for e in data["expenses"]}
    everything = record.read_text()
    for name in names:
        assert name not in everything, name
    amounts = {
        e[field]
        for e in data["expenses"]
        for field in ("billed_amount", "plan_paid", "amount_paid")
        if e.get(field)
    }
    text = " ".join(p["title"] + " " + p["body"] for p in payloads)
    for cents in amounts:
        for shown in (str(cents), f"{cents / 100:.2f}", f"{cents // 100:,}"):
            assert shown not in text, shown
    assert "$" not in text
    # The dates of service never appear either.
    assert "2026" not in text and "Dec" not in text


def test_a_recording_file_needs_a_loopback_origin(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "push_record_file", str(tmp_path / "push.jsonl"))
    monkeypatch.setattr(settings, "browser_origin", ORIGIN)
    with pytest.raises(ValueError):
        notifications.sender_for(settings)
