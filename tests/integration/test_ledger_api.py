"""The Log API on real Postgres with the synthetic seed."""

from amicus.seed import seed_id

from .conftest import CASEY, HOUSEHOLD, JORDAN, OUTSIDER

EXPENSES = f"/api/entities/{HOUSEHOLD}/expenses"
FERNWOOD = seed_id("v03")  # paid $255.00, $140.00 already reimbursed
URGENT_CARE = seed_id("v04")  # paid from the HSA


def reimburse(client, expense_id, amount, source="hsa"):
    return client.post(
        f"{EXPENSES}/{expense_id}/reimbursements",
        json={"date": "2026-12-01", "source": source, "amount": amount},
    )


def test_session_and_seeded_log(client):
    session = client.get("/api/session").json()
    assert session["email"] == JORDAN
    assert {(e["name"], e["role"]) for e in session["entities"]} == {
        ("Example Household", "owner"),
        ("Jordan's own", "owner"),
    }
    expenses = client.get(EXPENSES).json()
    assert len(expenses) == 12
    harborline = next(v for v in expenses if v["provider"] == "Harborline Counseling")
    assert harborline["plan_paid"] is None  # not known yet, never zero


def test_reimbursements_are_capped_at_what_was_paid(client):
    over = reimburse(client, FERNWOOD, 11501)  # one cent over the $115.00 left
    assert over.status_code == 422
    assert over.json()["code"] == "reimbursement_exceeds_paid"

    ok = reimburse(client, FERNWOOD, 11500)
    assert ok.status_code == 201
    assert sum(r["amount"] for r in ok.json()["reimbursements"]) == 25500
    assert reimburse(client, FERNWOOD, 1).status_code == 422


def test_no_reimbursement_for_a_visit_paid_from_the_hsa(client):
    refused = reimburse(client, URGENT_CARE, 100)
    assert refused.status_code == 422
    assert refused.json()["code"] == "paid_from_account"


def test_editing_a_visit_keeps_reimbursements_valid(client):
    expense = next(v for v in client.get(EXPENSES).json() if v["id"] == str(FERNWOOD))
    body = {
        k: expense[k] for k in expense if k not in ("id", "documents", "reimbursements")
    }
    lowered = client.put(f"{EXPENSES}/{FERNWOOD}", json={**body, "amount_paid": 13999})
    assert lowered.status_code == 422
    assert client.put(
        f"{EXPENSES}/{FERNWOOD}", json={**body, "amount_paid": 14000}
    ).is_success


def test_add_and_delete_a_visit(client):
    created = client.post(
        EXPENSES,
        json={
            "date": "2026-12-02",
            "patient": "Robin",
            "provider": "Example Parkway Clinic",
            "type": "Primary care",
            "network_status": "out",
            "billed_amount": 12000,
            "plan_paid": None,
            "amount_paid": 12000,
            "payment_method": "card",
        },
    )
    assert created.status_code == 201
    assert created.json()["plan_paid"] is None
    assert len(client.get(EXPENSES).json()) == 13
    assert client.delete(f"{EXPENSES}/{created.json()['id']}").status_code == 204
    assert len(client.get(EXPENSES).json()) == 12


def test_members_share_the_log_and_others_cannot_reach_it(client):
    client.act_as(CASEY)
    assert len(client.get(EXPENSES).json()) == 12
    refused = client.post(
        f"/api/entities/{HOUSEHOLD}/members", json={"email": OUTSIDER}
    )
    assert refused.status_code == 403

    client.act_as(OUTSIDER)
    assert client.get(EXPENSES).status_code == 404
    assert reimburse(client, FERNWOOD, 100).status_code == 404
    assert client.delete(f"{EXPENSES}/{FERNWOOD}").status_code == 404
    own = client.get("/api/session").json()["entities"]
    assert [e["name"] for e in own] == ["Lee's own"]
    # An expense ID from another Entity is not found through the outsider's own Entity.
    lee = own[0]["id"]
    assert reimburse(client, FERNWOOD, 100).status_code == 404
    assert client.delete(f"/api/entities/{lee}/expenses/{FERNWOOD}").status_code == 404
    claim = {"status": "denied"}
    assert client.put(f"{EXPENSES}/{FERNWOOD}/claim", json=claim).status_code == 404
    lee_claim = f"/api/entities/{lee}/expenses/{FERNWOOD}/claim"
    assert client.put(lee_claim, json=claim).status_code == 404

    client.act_as(JORDAN)
    added = client.post(f"/api/entities/{HOUSEHOLD}/members", json={"email": OUTSIDER})
    assert [m["email"] for m in added.json()] == [JORDAN, CASEY, OUTSIDER]
    client.act_as(OUTSIDER)
    assert len(client.get(EXPENSES).json()) == 12

    # A member may leave; then the Entity is out of reach again.
    me = next(m for m in added.json() if m["email"] == OUTSIDER)["user_id"]
    left = client.delete(f"/api/entities/{HOUSEHOLD}/members/{me}")
    assert left.status_code == 204
    assert client.get(EXPENSES).status_code == 404


def test_signed_out_requests_are_refused(client):
    client.act_as("nobody@example.test")
    response = client.get("/api/session")
    assert response.status_code == 401
    assert response.json()["code"] == "not_signed_in"


def test_health_checks(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").json() == {"status": "ready"}


def test_a_recorded_denial_puts_the_claim_on_hold_until_appealed(client):
    sunrise = seed_id("v09")  # in-network, no documents
    before = next(v for v in client.get(EXPENSES).json() if v["id"] == str(sunrise))
    assert before["claim"] is None
    assert before["lifecycle"]["claim"] == "processed"  # inferred from plan paid

    denied = client.put(
        f"{EXPENSES}/{sunrise}/claim",
        json={
            "status": "denied",
            "claim_number": "SYN-CLM-00917",
            "processed_on": "2026-07-01",
        },
    ).json()
    assert denied["claim"]["claim_number"] == "SYN-CLM-00917"
    assert denied["lifecycle"]["claim"] == "denied"
    assert denied["lifecycle"]["reimbursement"] == "insurance_first"
    assert "appeal" in denied["lifecycle"]["next_step"]

    cleared = client.delete(f"{EXPENSES}/{sunrise}/claim").json()
    assert cleared["claim"] is None
    assert cleared["lifecycle"]["reimbursement"] == "missing_document"


def test_renaming_a_person_follows_their_expenses_and_removing_needs_none(client):
    people = f"/api/entities/{HOUSEHOLD}/people"
    assert client.post(people, json={"name": "robin"}).status_code == 409
    assert client.post(people, json={"name": "Sam"}).json() == [
        "Jordan",
        "Casey",
        "Robin",
        "Sam",
    ]
    renamed = client.put(f"{people}/Robin", json={"name": "Robin Example"})
    assert renamed.json() == ["Jordan", "Casey", "Robin Example", "Sam"]
    patients = {v["patient"] for v in client.get(EXPENSES).json()}
    assert "Robin" not in patients and "Robin Example" in patients

    in_use = client.delete(f"{people}/Robin Example")
    assert in_use.status_code == 409
    assert client.delete(f"{people}/Sam").json() == ["Jordan", "Casey", "Robin Example"]
    assert client.delete(f"{people}/Nobody").status_code == 404


def test_owner_sets_the_checkin_schedule_and_members_read_it(client):
    url = f"/api/entities/{HOUSEHOLD}/checkin-schedule"

    def household():
        entities = client.get("/api/session").json()["entities"]
        return next(e for e in entities if e["id"] == str(HOUSEHOLD))

    assert household()["checkin_schedule"] == {
        "weekday": 5,
        "hour": 9,
        "time_zone": "America/New_York",
    }
    sunday_evening = {"weekday": 6, "hour": 18, "time_zone": "America/Los_Angeles"}
    assert client.put(url, json=sunday_evening).json() == sunday_evening
    bad_zone = client.put(url, json={**sunday_evening, "time_zone": "Mars/Olympus"})
    assert bad_zone.status_code == 422
    assert bad_zone.json()["code"] == "invalid_time_zone"
    assert client.put(url, json={**sunday_evening, "hour": 24}).status_code == 422

    client.act_as(CASEY)
    assert household()["checkin_schedule"] == sunday_evening
    assert client.put(url, json={**sunday_evening, "hour": 7}).status_code == 403
    client.act_as(OUTSIDER)
    assert client.put(url, json=sunday_evening).status_code == 404


def test_onboarding_reports_which_setup_steps_are_done(client):
    steps = client.get(f"/api/entities/{HOUSEHOLD}/onboarding").json()
    # The seed has people and providers, but no plan and no model key.
    assert steps == {
        "plan": False,
        "people": True,
        "providers": True,
        "model_key": False,
    }
    client.act_as(OUTSIDER)
    assert client.get(f"/api/entities/{HOUSEHOLD}/onboarding").status_code == 404


def test_spending_by_person_and_month_with_national_ranks(client):
    spending = client.get(f"/api/entities/{HOUSEHOLD}/spending?year=2026").json()
    people = {p["name"]: p for p in spending["people"]}
    # Jordan: $255.00 + $212.30 + $272.00 + $95.00; HSA money counts as his own.
    assert sum(people["Jordan"]["out_of_pocket"]) == 83430
    assert people["Jordan"]["out_of_pocket"][8] == 21230  # September
    assert sum(people["Jordan"]["total"]) == 83430 + 16500 + 22600
    assert sum(spending["family"]["out_of_pocket"]) == 83430 + 44600 + 20420
    assert spending["family_benchmark"]["label"] == "families of 3"
    assert 0 < people["Jordan"]["out_of_pocket_rank"] < 99
    assert spending["waiting_for_eob"] == 1  # Casey's September claim

    empty = client.get(f"/api/entities/{HOUSEHOLD}/spending?year=2019").json()
    assert empty["family"]["out_of_pocket_rank"] is None
    assert 2026 in empty["years"]


def test_spending_is_only_for_the_entitys_users(client):
    client.act_as(OUTSIDER)
    assert client.get(f"/api/entities/{HOUSEHOLD}/spending").status_code == 404
