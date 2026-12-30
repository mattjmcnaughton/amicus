import datetime as dt
from dataclasses import replace

from amicus.services.lifecycle import (
    ClaimRef,
    Deadlines,
    ExpenseFacts,
    VisitFacts,
    confident_visit,
    lifecycle,
    suggest_claims,
    suggest_visits,
    visit_stage,
)

TODAY = dt.date(2026, 12, 29)
# A processed in-network specialist visit, paid by card, with a bill attached.
BASE = ExpenseFacts(
    date=dt.date(2026, 11, 2),
    coverage="covered",
    network_status="in",
    category="specialist",
    billed_amount=30000,
    allowed_amount=18000,
    plan_paid=12000,
    patient_responsibility=6000,
    amount_paid=6000,
    payment_method="card",
    qualified_medical_expense=True,
    document_types=frozenset({"bill"}),
    reimbursed=0,
    insurance_reimbursed=0,
    reimbursement_pending=False,
)
PLAN = Deadlines(claim_filing_limit=180, internal_appeal=180)


def stage(deadlines=PLAN, **changes):
    return lifecycle(replace(BASE, **changes), deadlines, TODAY)


def test_paid_and_documented_is_ready_to_reimburse_what_is_left():
    s = stage(reimbursed=2500)
    assert (s.claim, s.payment, s.reimbursement) == (
        "processed",
        "paid",
        "partly_received",
    )
    assert s.amount == 3500
    assert stage().reimbursement == "ready"


def test_proof_of_payment_needs_a_receipt_or_payments_with_proof_covering_it():
    assert stage().proof == "missing"  # a bill shows the service, not the payment
    assert stage(proven_paid=5999).proof == "missing"
    assert stage(proven_paid=6000).proof == "confirmed"
    assert stage(document_types=frozenset({"receipt"})).proof == "confirmed"
    assert stage(amount_paid=0).proof == "not_needed"


def test_balance_due_compares_patient_responsibility_with_amount_paid():
    s = stage(amount_paid=1000)
    assert (s.payment, s.amount) == ("balance_due", 5000)
    unpaid = stage(amount_paid=0)
    assert (unpaid.payment, unpaid.reimbursement) == (
        "balance_due",
        "eligible_once_paid",
    )
    assert unpaid.next_step == "Pay the $60.00 balance."


def test_owed_falls_back_to_allowed_minus_plan_paid_from_an_eob():
    s = stage(patient_responsibility=None, amount_paid=9000)
    # $180.00 allowed - $120.00 plan paid = $60.00 owed, so $30.00 overpaid.
    assert (s.owed, s.payment, s.amount) == (6000, "overpaid", 3000)


def test_an_insurance_check_to_the_member_counts_against_what_was_paid():
    s = stage(amount_paid=12000, reimbursed=6000, insurance_reimbursed=6000)
    assert s.payment == "paid"


def test_unprocessed_in_network_claim_waits_instead_of_looking_eligible():
    s = stage(plan_paid=None, patient_responsibility=None, amount_paid=0)
    assert (s.claim, s.payment, s.reimbursement) == (
        "submitted",
        "wait_for_eob",
        "insurance_first",
    )
    assert "30 days" in s.next_step  # Nov 02 to Dec 29 is past 30 days
    recent = stage(
        date=dt.date(2026, 12, 20), plan_paid=None, patient_responsibility=None
    )
    assert recent.next_step == "Wait for the EOB before paying."


def test_out_of_network_claim_is_due_by_the_claim_filing_limit():
    s = stage(network_status="out", plan_paid=None, patient_responsibility=None)
    assert s.claim == "not_submitted"
    assert s.due == dt.date(2027, 5, 1)  # Nov 02 + 180 days
    assert "May 01, 2027" in s.next_step
    assert stage(Deadlines(), network_status="out", plan_paid=None).due is None


def test_denied_claim_is_appealed_within_the_window_from_processing():
    s = stage(claim_status="denied", claim_processed_on=dt.date(2026, 12, 1))
    assert s.claim == "denied"
    assert s.due == dt.date(2027, 5, 30)


def test_preventive_care_with_a_charge_is_checked_before_paying():
    s = stage(category="preventive", amount_paid=0, patient_responsibility=4500)
    assert (s.payment, s.amount) == ("check_before_paying", 4500)
    out = stage(
        category="preventive",
        network_status="out",
        amount_paid=0,
        patient_responsibility=4500,
    )
    assert out.payment == "balance_due"


def test_self_pay_has_no_claim_and_owes_the_billed_amount():
    s = stage(
        coverage="self_pay",
        network_status=None,
        plan_paid=None,
        allowed_amount=None,
        patient_responsibility=None,
        amount_paid=30000,
        document_types=frozenset(),
    )
    assert (s.claim, s.payment, s.reimbursement) == (
        "no_claim",
        "paid",
        "missing_document",
    )


def test_not_eligible_when_paid_from_an_account_or_not_qualified():
    assert stage(payment_method="fsa").reimbursement == "not_eligible"
    assert stage(qualified_medical_expense=False).reimbursement == "not_eligible"
    assert stage(payment_method="fsa").next_step == "Nothing to do."


def test_pending_reimbursement_is_submitted_until_received():
    pending = stage(reimbursed=6000, reimbursement_pending=True)
    assert pending.reimbursement == "submitted"
    assert stage(reimbursed=6000).reimbursement == "received"


# --- Visits -------------------------------------------------------------------

VISIT = VisitFacts(
    date=dt.date(2026, 12, 1),
    patient="Robin",
    all_claims_in=False,
    no_claim_expected=False,
    claims=(),
)


def test_a_visit_without_claims_has_no_eob_yet_and_says_to_follow_up_late():
    assert visit_stage(VISIT, TODAY).status == "no_eob_yet"
    late = visit_stage(VISIT, dt.date(2027, 1, 5))
    assert "Check the claim's status" in late.next_step
    unfiled = visit_stage(replace(VISIT, claims=("not_submitted",)), TODAY)
    assert (unfiled.status, unfiled.next_step.startswith("File")) == (
        "no_eob_yet",
        True,
    )


def test_a_visit_waits_while_any_claim_lacks_an_eob_or_more_may_come():
    partial = visit_stage(replace(VISIT, claims=("processed", "submitted")), TODAY)
    assert partial.status == "waiting_for_eobs"
    assert partial.next_step.startswith("1 of 2")
    # Every claim decided, but another provider may still bill for 60 days.
    decided = replace(VISIT, claims=("processed", "denied"))
    assert visit_stage(decided, TODAY).status == "waiting_for_eobs"
    assert visit_stage(decided, dt.date(2027, 1, 31)).status == "complete"
    assert visit_stage(replace(decided, all_claims_in=True), TODAY).status == "complete"
    # Self-pay claims only, or marked: nothing to wait for.
    assert visit_stage(replace(VISIT, claims=("no_claim",)), TODAY).status == (
        "no_claim_expected"
    )


def test_suggested_visits_are_same_patient_nearest_first_new_provider_preferred():
    claim = ClaimRef("eob", dt.date(2026, 12, 3), "Robin", "lab")
    visits = {
        "same-day-lab-billed": replace(
            VISIT, date=dt.date(2026, 12, 3), provider_ids=frozenset({"lab"})
        ),
        "two-days-off": VISIT,
        "ten-days-off": replace(VISIT, date=dt.date(2026, 11, 23)),
        "other-patient": replace(VISIT, patient="Casey", date=dt.date(2026, 12, 3)),
        "too-far": replace(VISIT, date=dt.date(2026, 11, 18)),
    }
    assert suggest_visits(claim, visits) == [
        "two-days-off",
        "ten-days-off",
        "same-day-lab-billed",
    ]
    assert suggest_claims(VISIT, [claim]) == ["eob"]
    assert confident_visit(claim, visits) == "same-day-lab-billed"
    twins = {**visits, "twin": replace(VISIT, date=dt.date(2026, 12, 3))}
    assert confident_visit(claim, twins) is None
