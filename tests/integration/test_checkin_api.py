"""The weekly check-in on real Postgres with the synthetic seed.

The seed has Robin's visits on Tue Nov 24 and Tue Dec 8, 2026, and no others
in the weeks checked here. The Household check-in is Saturday 9:00 New York.
"""

import datetime as dt

import pytest

from amicus.services import weekly_checkin

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER

URL = f"/api/entities/{HOUSEHOLD}/checkin"


def at(monkeypatch, *args: int) -> None:
    moment = dt.datetime(*args, tzinfo=dt.UTC)
    monkeypatch.setattr(weekly_checkin, "now", lambda: moment)


def statuses(week: dict) -> dict[str, str]:
    return {p["name"]: p["status"] for p in week["people"]}


@pytest.fixture
def saturday(monkeypatch):
    at(monkeypatch, 2026, 12, 12, 15, 0)  # Sat Dec 12, 10:00 in New York


def test_a_visit_in_the_week_answers_for_that_person(client, saturday):
    overview = client.get(URL).json()
    current = overview["current"]
    assert (current["checkin_on"], current["week_start"], current["week_end"]) == (
        "2026-12-12",
        "2026-12-06",
        "2026-12-12",
    )
    assert current["state"] == "due"
    assert statuses(current) == {
        "Jordan": "not_answered",
        "Casey": "not_answered",
        "Robin": "visits_recorded",
    }
    assert [w["checkin_on"] for w in overview["earlier"][:3]] == [
        "2026-12-05",
        "2026-11-28",
        "2026-11-21",
    ]
    assert overview["earlier"][0]["state"] == "missed"
    assert statuses(overview["earlier"][1])["Robin"] == "visits_recorded"
    assert len(overview["earlier"]) == 7


def test_everyone_answering_finishes_the_week_and_clearing_reopens_it(client, saturday):
    client.put(f"{URL}/2026-12-12/people/Jordan")
    week = client.put(f"{URL}/2026-12-12/people/Casey").json()
    assert week["state"] == "done"
    assert client.put(f"{URL}/2026-12-12/people/Casey").json()["state"] == "done"

    client.act_as(CASEY)  # a member answers too
    reopened = client.delete(f"{URL}/2026-12-12/people/Casey").json()
    assert reopened["state"] == "due"
    assert statuses(reopened)["Casey"] == "not_answered"
    # A repeated answer writes nothing, so it logs nothing.
    log = client.get(f"/api/entities/{HOUSEHOLD}/activity").json()["entries"]
    assert [(e["action"], e["actor"]["name"]) for e in log[:3]] == [
        ("checkin_answer.cleared", CASEY),
        ("checkin_answer.answered", JORDAN),
        ("checkin_answer.answered", JORDAN),
    ]


def test_a_missed_week_can_be_answered_late(client, saturday):
    for name in ("Jordan", "Casey", "Robin"):
        client.put(f"{URL}/2026-12-05/people/{name}")
    assert client.get(URL).json()["earlier"][0]["state"] == "done"


def test_before_the_hour_last_week_is_current_and_overdue(client, monkeypatch):
    at(monkeypatch, 2026, 12, 12, 13, 0)  # 8:00 in New York
    current = client.get(URL).json()["current"]
    assert (current["checkin_on"], current["state"]) == ("2026-12-05", "overdue")
    assert client.put(f"{URL}/2026-12-12/people/Jordan").status_code == 422


def test_only_started_checkin_dates_and_people_on_the_entity(client, saturday):
    assert client.put(f"{URL}/2026-12-19/people/Jordan").json()["code"] == (
        "not_scheduled"
    )
    assert client.put(f"{URL}/2026-12-11/people/Jordan").status_code == 422
    assert client.put(f"{URL}/2026-12-12/people/Nobody").status_code == 404
    client.act_as(OUTSIDER)
    assert client.get(URL).status_code == 404
    assert client.put(f"{URL}/2026-12-12/people/Jordan").status_code == 404


def test_answers_follow_a_rename_and_go_with_a_removed_person(client, saturday):
    people = f"/api/entities/{HOUSEHOLD}/people"
    client.put(f"{URL}/2026-12-12/people/Jordan")
    client.put(f"{people}/Jordan", json={"name": "Jordan Example"})
    assert statuses(client.get(URL).json()["current"])["Jordan Example"] == (
        "no_visits"
    )

    client.post(people, json={"name": "Sam"})
    client.put(f"{URL}/2026-12-12/people/Sam")
    assert client.delete(f"{people}/Sam").status_code == 200
    client.post(people, json={"name": "Sam"})
    assert statuses(client.get(URL).json()["current"])["Sam"] == "not_answered"
