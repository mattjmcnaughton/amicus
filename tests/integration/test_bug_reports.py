"""Bug reports: admin-only, kept in Amicus, and free of page content.

All examples are synthetic.
"""

import re

import pytest

from amicus import dtos
from amicus.config import settings

from .conftest import CASEY, JORDAN

REPORTS = "/api/bug-reports"
CANARY = "canary-report-Willowbrook-Rr58"
CONTEXT = {
    "screen": "log",
    "build": "dev",
    "viewport": {"width": 390, "height": 844, "pixel_ratio": 3},
    "user_agent": "Mozilla/5.0 (synthetic test browser)",
    "api": [
        {
            "method": "PUT",
            "path": "/api/entities/:id/people/:value",
            "status": 422,
            "ms": 41,
        },
        {"method": "GET", "path": "/api/session", "status": None, "ms": 0},
    ],
    "errors": [{"name": "TypeError"}],
}


@pytest.fixture(autouse=True)
def jordan_is_admin(monkeypatch):
    monkeypatch.setattr(settings, "admin_emails", [JORDAN])


def report(note=CANARY, **context):
    return {"kind": "bug", "note": note, "context": {**CONTEXT, **context}}


def test_only_an_admin_has_reports_and_others_get_404_even_for_a_bad_body(client):
    assert client.get("/api/session").json()["admin"] is True
    client.act_as(CASEY)
    assert client.get("/api/session").json()["admin"] is False
    assert client.get(REPORTS).status_code == 404
    assert client.post(REPORTS, json=report()).status_code == 404
    assert client.post(REPORTS, json={"junk": 1}).status_code == 404
    patch = client.patch(f"{REPORTS}/{'0' * 8}-0000-0000-0000-{'0' * 12}", json={})
    assert patch.status_code == 404


def test_an_admin_files_lists_and_closes_their_own_reports(client, monkeypatch):
    first = client.post(REPORTS, json=report("Save button jumps"))
    assert first.status_code == 201
    second = client.post(REPORTS, json={**report("Add a dark mode"), "kind": "idea"})
    body = second.json()
    assert (body["status"], body["resolved_at"], body["context"]) == (
        "open",
        None,
        CONTEXT,
    )
    assert [r["note"] for r in client.get(REPORTS).json()] == [
        "Add a dark mode",
        "Save button jumps",
    ]

    done = client.patch(f"{REPORTS}/{body['id']}", json={"status": "done"}).json()
    assert done["status"] == "done" and done["resolved_at"] is not None
    reopened = client.patch(f"{REPORTS}/{body['id']}", json={"status": "open"})
    assert reopened.json()["resolved_at"] is None

    # Another admin neither lists nor changes Jordan's reports.
    monkeypatch.setattr(settings, "admin_emails", [JORDAN, CASEY])
    client.act_as(CASEY)
    assert client.get(REPORTS).json() == []
    stolen = client.patch(f"{REPORTS}/{body['id']}", json={"status": "wont_do"})
    assert stolen.status_code == 404

    # Leaving ADMIN_EMAILS takes effect on the next request.
    monkeypatch.setattr(settings, "admin_emails", [CASEY])
    client.act_as(JORDAN)
    assert client.get(REPORTS).status_code == 404


@pytest.mark.parametrize(
    "context",
    [
        # A patient's name in /people/{name}, also when it equals a route word.
        {"api": [{**CONTEXT["api"][0], "path": "/api/entities/:id/people/robin"}]},
        {"api": [{**CONTEXT["api"][0], "path": "/api/entities/:id/people/claim"}]},
        # A raw ID or a query string.
        {"api": [{**CONTEXT["api"][0], "path": f"/api/entities/{'a' * 8}"}]},
        {"api": [{**CONTEXT["api"][0], "path": "/api/session?code=EX-123"}]},
        # An error message instead of a class name.
        {"errors": [{"name": "Invalid amount 8765431"}]},
        # Page content in an extra field, or an unknown screen.
        {"page_text": "Willowbrook Dermatology $240.00"},
        {"screen": "Willowbrook"},
        {"build": "Robin Example"},
    ],
)
def test_context_outside_the_allowlist_is_refused_and_nothing_is_kept(client, context):
    refused = client.post(REPORTS, json=report(**context))
    assert refused.status_code == 422
    assert "Willowbrook" not in refused.text and "8765431" not in refused.text
    assert client.get(REPORTS).json() == []


def test_the_note_never_reaches_logs(client, capsys):
    assert client.post(REPORTS, json=report()).status_code == 201
    client.post(REPORTS, json=report(screen=CANARY))
    out = capsys.readouterr()
    assert CANARY not in out.out + out.err


def test_every_api_route_passes_with_its_values_replaced(client):
    """A new route word must join the allowlist, or its calls leave reports."""
    paths = client.app.openapi()["paths"]
    templates = [re.sub(r"\{[^}]+\}", ":id", p) for p in paths if p.startswith("/api/")]
    assert [p for p in templates if not re.match(dtos.REPORT_PATH, p)] == []
