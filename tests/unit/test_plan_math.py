from datetime import date

from amicus.services.plan_math import (
    ExpenseFacts,
    Limit,
    Share,
    covers,
    estimate,
    progress,
)


def expense(
    patient,
    network_status="in",
    amount_paid=0,
    paid=None,
    allowed_amount=None,
    deductible=None,
    coverage="covered",
):
    return ExpenseFacts(
        patient,
        date(2026, 3, 1),
        network_status,
        coverage,
        amount_paid,
        paid,
        allowed_amount,
        deductible,
    )


DEDUCTIBLE = Limit("in", "deductible", 200000, 400000, "embedded")


def test_embedded_deductible_counts_each_person_and_the_family():
    p = progress(
        DEDUCTIBLE,
        ["Jordan", "Casey"],
        [
            expense("Jordan", deductible=150000),
            expense("Jordan", deductible=60000),  # Jordan passes the individual amount
            expense("Casey", deductible=50000),
            expense("Casey"),  # no deductible figure: unknown, not zero
            expense("Casey", network_status="out", deductible=99999),  # other tier
            expense(
                "Casey", network_status=None, coverage="self_pay", deductible=99999
            ),  # counts nowhere
        ],
    )
    assert p.family_applied == 260000 and p.family_remaining == 140000
    assert p.people["Jordan"].met and p.people["Jordan"].remaining == 0
    assert (
        p.people["Casey"].remaining == 140000
    )  # individual 150000 left, family 140000
    assert p.people["Casey"].unknown_visits == 1
    assert p.family_unknown_visits == 1


def test_aggregate_deductible_counts_only_the_family_total():
    limit = Limit("in", "deductible", 200000, 400000, "aggregate")
    p = progress(limit, ["Jordan"], [expense("Jordan", deductible=250000)])
    assert not p.people["Jordan"].met
    assert p.people["Jordan"].remaining == 150000


def test_out_of_pocket_excludes_balance_billing_and_unknowns():
    limit = Limit("out", "oop_limit", 1000000, 2000000, None)
    p = progress(
        limit,
        ["Casey"],
        [
            # Billed 180, allowed 150, plan paid 90: 60 counts; the 30 over
            # allowed does not.
            expense("Casey", "out", amount_paid=18000, paid=9000, allowed_amount=15000),
            expense("Casey", "out", amount_paid=5000),  # not processed: unknown
        ],
    )
    assert p.people["Casey"].applied == 6000
    assert p.people["Casey"].unknown_visits == 1


def test_unknown_limit_leaves_remaining_unknown():
    p = progress(Limit("in", "deductible", None, None, None), ["Robin"], [])
    assert p.people["Robin"].remaining is None and not p.people["Robin"].met


def test_estimate_applies_deductible_then_coinsurance_then_cap():
    share = Share(copayment=None, coinsurance_pct=20, deductible_applies=True)
    e = estimate(share, 100000, deductible_remaining=30000, oop_remaining=None)
    assert (e.deductible_part, e.cost_share_part, e.total) == (30000, 14000, 44000)
    capped = estimate(share, 100000, deductible_remaining=30000, oop_remaining=40000)
    assert capped.total == 40000 and capped.capped_by_oop


def test_estimate_copay_without_deductible_needs_no_price():
    e = estimate(Share(5000, None, False), None, None, None)
    assert e.total == 5000
    assert estimate(Share(5000, None, False), 3000, None, None).total == 3000


def test_estimate_refuses_to_guess():
    assert estimate(Share(None, 40, True), None, 0, None).total is None
    assert estimate(Share(None, None, False), 10000, 0, None).total is None
    excluded = estimate(Share(None, None, None, excluded=True), 4800, 0, 0)
    assert excluded.total == 4800


def test_plan_covers_named_people_in_its_year():
    start, end = date(2026, 1, 1), date(2026, 12, 31)
    assert covers(["Jordan", "Robin"], start, end, "Robin", date(2026, 12, 31))
    assert not covers(["Jordan", "Robin"], start, end, "Casey", date(2026, 6, 1))
    assert not covers(["Jordan"], start, end, "Jordan", date(2027, 1, 1))
    assert not covers(["Jordan"], None, end, "Jordan", date(2026, 6, 1))
