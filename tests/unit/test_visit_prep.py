"""The prep before an upcoming visit, from in-memory plans and claims (synthetic)."""

import datetime as dt
import uuid

from amicus.models import Accumulator, CostShare, Expense, Plan, Provider
from amicus.services import visit_prep

TODAY = dt.date(2026, 12, 30)
WILLOWBROOK = Provider(id=uuid.uuid4(), name="Willowbrook Dermatology")


def plan(plan_type="ppo", start=dt.date(2026, 1, 1), end=dt.date(2026, 12, 31)):
    return Plan(
        id=uuid.uuid4(),
        status="confirmed",
        payer="Example Mutual Health",
        name="Example PPO",
        plan_type=plan_type,
        coverage_period_start=start,
        coverage_period_end=end,
        covered_members=["Robin", "Casey"],
        accumulators=[
            Accumulator(tier="in", kind="deductible", scope="individual",
                        amount=200000),
            Accumulator(tier="in", kind="oop_limit", scope="individual",
                        amount=600000),
        ],
        cost_shares=[
            CostShare(tier="in", category="specialist", copayment=5000,
                      deductible_applies=False, excluded=False),
            CostShare(tier="out", category="specialist", coinsurance_pct=40,
                      deductible_applies=True, excluded=False),
            CostShare(tier="in", category="imaging", coinsurance_pct=20,
                      deductible_applies=True, preauthorization=True, excluded=False),
            CostShare(tier="in", category="preventive", copayment=0,
                      deductible_applies=False, excluded=False),
        ],
    )  # fmt: skip


def claim(on, network="in", deductible_applied=None):
    return Expense(
        provider_id=WILLOWBROOK.id,
        date=on,
        patient="Robin",
        network_status=network,
        coverage="covered",
        billed_amount=30000,
        plan_paid=10000,
        amount_paid=0,
        allowed_amount=None,
        deductible_applied=deductible_applied,
        patient_responsibility=None,
    )


def prep(category, plans, expenses=(), on=dt.date(2026, 12, 31), **kw):
    return visit_prep.build(
        patient="Robin",
        on=on,
        today=TODAY,
        provider=kw.pop("provider", WILLOWBROOK),
        category=category,
        self_pay=kw.pop("self_pay", False),
        price=None,
        all_plans=list(plans),
        expenses=list(expenses),
    )


def section(p, id_):
    return next((s for s in p.sections if s.id == id_), None)


def test_in_network_specialist_copay_is_an_estimate_with_no_referral_on_a_ppo():
    p = prep("specialist", [plan()], [claim(dt.date(2026, 11, 24))])
    assert p.network == "in"
    assert section(p, "network").status == "ok"
    assert p.estimate_total == 5000
    assert section(p, "cost").headline == "About $50.00, from your plan's cost sharing."
    assert section(p, "referral").status == "ok"
    assert section(p, "authorization").status == "unknown"  # the SBC doesn't say


def test_out_of_network_uses_the_out_tier_and_the_deductible_left():
    p = prep(
        "specialist",
        [plan()],
        [claim(dt.date(2026, 11, 24), network="out", deductible_applied=8000)],
    )
    assert p.network == "out"
    assert section(p, "network").status == "act"
    # 40% after the deductible, with no price: depends on the price. The $80
    # counted toward the out-of-network deductible doesn't touch the in-network one.
    assert p.estimate_total is None
    assert (
        p.deductible_remaining is None
    )  # the plan states no out-of-network deductible
    assert "40% of the allowed amount" in section(p, "cost").headline


def test_network_from_an_earlier_plan_year_is_not_trusted():
    last_year = plan(start=dt.date(2025, 1, 1), end=dt.date(2025, 12, 31))
    p = prep("specialist", [last_year, plan()], [claim(dt.date(2025, 6, 2))])
    assert p.network == "unknown"
    assert "earlier plan or plan year" in section(p, "network").headline


def test_sbc_prior_authorization_flag_and_the_deductible_first():
    p = prep(
        "imaging", [plan()], [claim(dt.date(2026, 11, 24), deductible_applied=8000)]
    )
    auth = section(p, "authorization")
    assert auth.status == "act"
    assert auth.headline == "Your SBC says an imaging scan needs prior authorization."
    assert any("Amicus can't see it" in d for d in auth.details)
    assert p.deductible_remaining == 192000
    assert section(p, "cost").headline.startswith("It depends on the price")


def test_hmo_specialist_needs_a_referral_and_asks_for_it():
    p = prep("specialist", [plan("hmo")])
    assert section(p, "referral").status == "act"
    assert any("referral" in q for q in p.ask_provider)
    assert any("referral" in q for q in p.ask_insurer)


def test_emergency_care_never_needs_prior_authorization():
    p = prep("emergency_room", [plan("hmo")])
    assert section(p, "authorization").status == "ok"
    assert section(p, "referral") is None
    assert not any("prior authorization" in q for q in p.ask_provider)


def test_a_visit_after_the_plan_year_ends_says_the_deductible_may_start_over():
    p = prep("specialist", [plan()], on=dt.date(2027, 1, 8))
    cost = section(p, "cost")
    assert cost.headline == "No confirmed plan covers Robin on Jan 8, 2027."
    assert "start over" in cost.details[0]
    assert any("Good Faith Estimate" in q for q in p.ask_provider)
    assert p.ask_insurer == []


def test_self_pay_asks_for_a_good_faith_estimate():
    p = prep("specialist", [plan()], self_pay=True)
    assert "Good Faith Estimate" in section(p, "cost").headline
    assert any("Good Faith Estimate" in q for q in p.ask_provider)
    assert section(p, "referral") is None


def test_preventive_in_network_is_no_cost():
    p = prep("preventive", [plan()], [claim(dt.date(2026, 11, 24))])
    preventive = section(p, "preventive")
    assert preventive.status == "ok"
    assert "Your SBC agrees: no charge in network." in preventive.details
    assert "Will this be billed as a preventive visit?" in p.ask_provider


def test_without_a_provider_or_kind_of_care_it_says_what_to_add():
    p = prep(None, [plan()], provider=None)
    assert section(p, "network").headline.startswith("Add who this visit is with")
    assert section(p, "cost").headline.startswith("Add the kind of care")
