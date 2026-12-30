import datetime as dt

from amicus.services.lifecycle import Lifecycle
from amicus.services.nudges import (
    Item,
    WeeklyCounts,
    claim_deadlines,
    deadline_sentences,
    fsa_deadline,
    weekly_counts,
    weekly_sentences,
)

TODAY = dt.date(2027, 1, 2)


def life(claim="processed", payment="paid", reimbursement="not_eligible", due=None):
    return Lifecycle(claim, payment, reimbursement, None, None, "", due)


def test_a_claim_waits_too_long_only_after_30_days():
    items = [
        Item(1, life("submitted", "wait_for_eob"), TODAY - dt.timedelta(days=31)),
        Item(2, life("submitted", "wait_for_eob"), TODAY - dt.timedelta(days=30)),
        Item(3, life(payment="balance_due")),
        Item(4, life(payment="check_before_paying")),
        Item(5, life(reimbursement="ready")),
        Item(6, life(reimbursement="missing_document")),
        Item(7, life(reimbursement="received")),
    ]
    assert weekly_counts(items, TODAY) == WeeklyCounts(1, 1, 1, 2)


def test_weekly_sentences_carry_counts_only():
    assert weekly_sentences(WeeklyCounts(2, 1, 0, 3)) == [
        "2 claims have waited over 30 days for insurance.",
        "1 bill is ready to pay.",
        "3 expenses are ready to submit for reimbursement.",
    ]
    assert weekly_sentences(WeeklyCounts()) == []


def test_a_deadline_is_announced_on_the_day_it_is_a_window_away():
    def filing(days):
        return life("not_submitted", "wait_for_eob", due=TODAY + dt.timedelta(days))

    items = [
        Item("a", filing(31)),
        Item("b", filing(30)),
        Item("c", filing(13)),  # between windows: wait for the 3-day notice
        Item("d", filing(3)),
        Item("e", filing(-1)),  # already past: nothing to warn about
        Item("f", life("denied", "on_hold", due=TODAY + dt.timedelta(days=14))),
        Item("g", life("submitted", "wait_for_eob", due=TODAY)),  # not a deadline
    ]
    assert [h.key for h in claim_deadlines(items, TODAY)] == [
        ("b", "claim_filing", 30),
        ("d", "claim_filing", 3),
        ("f", "appeal", 14),
    ]


def test_deadline_sentences_name_the_tightest_window_per_kind():
    items = [
        Item("c", life("not_submitted", due=TODAY + dt.timedelta(days=14))),
        Item("d", life("not_submitted", due=TODAY + dt.timedelta(days=3))),
        Item("f", life("denied", due=TODAY + dt.timedelta(days=30))),
    ]
    hits = claim_deadlines(items, TODAY)
    fsa = fsa_deadline("plan", TODAY + dt.timedelta(days=60), TODAY)
    assert fsa is not None
    assert deadline_sentences([*hits, fsa], ready_for_fsa=3) == [
        "2 claims must each be filed within 3 days.",
        "1 appeal deadline is within 30 days.",
        "FSA claims deadline is within 60 days. 3 expenses are ready to submit.",
    ]


def test_fsa_deadline_needs_a_run_out_date_a_window_away():
    assert fsa_deadline("p", None, TODAY) is None
    assert fsa_deadline("p", TODAY + dt.timedelta(days=45), TODAY) is None
    hit = fsa_deadline("p", TODAY + dt.timedelta(days=7), TODAY)
    assert hit is not None and hit.window == 7
