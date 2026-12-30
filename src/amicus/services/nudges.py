"""Nudges from statuses Amicus already computes, as counts-only sentences.

Pure rules over each expense's lifecycle (services/lifecycle.py) and a plan's
FSA dates. Weekly counts ride along with the check-in notification; a deadline
is announced on the day it is exactly a window away (30, 14 and 3 days for
claims, 60, 30 and 7 for the FSA), so each item is announced once per window
without storing what was sent. A sentence carries a
count, the kind of item and a window only: never a name, provider, amount, date
or anything typed, because lock screens are readable by anyone nearby.
"""

import datetime as dt
from collections.abc import Hashable, Iterable
from dataclasses import dataclass
from typing import Literal

from amicus.services.lifecycle import CHECK_CLAIM_AFTER_DAYS, Lifecycle

DeadlineKind = Literal["claim_filing", "appeal", "fsa_run_out"]
CLAIM_WINDOWS = (30, 14, 3)
FSA_WINDOWS = (60, 30, 7)


@dataclass(frozen=True)
class Item:
    """One expense, as the nudges see it."""

    id: Hashable
    lifecycle: Lifecycle
    # When a submitted claim started waiting for its EOB.
    waiting_since: dt.date | None = None


@dataclass(frozen=True)
class WeeklyCounts:
    waiting_on_insurance: int = 0
    balance_due: int = 0
    check_before_paying: int = 0
    reimbursement_ready: int = 0


@dataclass(frozen=True)
class DeadlineHit:
    """An item whose deadline is a window away today."""

    key: tuple[Hashable, DeadlineKind, int]
    kind: DeadlineKind
    window: int


def weekly_counts(items: Iterable[Item], today: dt.date) -> WeeklyCounts:
    waiting = due = check = ready = 0
    for item in items:
        life = item.lifecycle
        if (
            life.claim == "submitted"
            and item.waiting_since is not None
            and (today - item.waiting_since).days > CHECK_CLAIM_AFTER_DAYS
        ):
            waiting += 1
        due += life.payment == "balance_due"
        check += life.payment == "check_before_paying"
        ready += life.reimbursement in ("ready", "partly_received", "missing_document")
    return WeeklyCounts(waiting, due, check, ready)


def _count(n: int, one: str, many: str) -> str:
    return f"1 {one}" if n == 1 else f"{n} {many}"


def weekly_sentences(counts: WeeklyCounts) -> list[str]:
    out = []
    if counts.waiting_on_insurance:
        n = counts.waiting_on_insurance
        verb = "has" if n == 1 else "have"
        out.append(
            f"{_count(n, 'claim', 'claims')} {verb} waited over "
            f"{CHECK_CLAIM_AFTER_DAYS} days for insurance."
        )
    if counts.balance_due:
        n = counts.balance_due
        out.append(f"{_count(n, 'bill is', 'bills are')} ready to pay.")
    if counts.check_before_paying:
        n = counts.check_before_paying
        out.append(f"{_count(n, 'bill needs', 'bills need')} a check before you pay.")
    if counts.reimbursement_ready:
        n = counts.reimbursement_ready
        out.append(
            f"{_count(n, 'expense is', 'expenses are')} ready to submit for "
            "reimbursement."
        )
    return out


def _window(days_left: int, windows: tuple[int, ...]) -> int | None:
    """The window the deadline reaches today, if any."""
    return days_left if days_left in windows else None


def claim_deadlines(items: Iterable[Item], today: dt.date) -> list[DeadlineHit]:
    """Claims to file and appeals to make whose deadline is a window away."""
    hits = []
    for item in items:
        life = item.lifecycle
        kind: DeadlineKind | None = (
            "claim_filing"
            if life.claim == "not_submitted"
            else "appeal"
            if life.claim == "denied"
            else None
        )
        if kind is None or life.due is None:
            continue
        window = _window((life.due - today).days, CLAIM_WINDOWS)
        if window is not None:
            hits.append(DeadlineHit((item.id, kind, window), kind, window))
    return hits


def fsa_deadline(
    plan_id: Hashable, run_out: dt.date | None, today: dt.date
) -> DeadlineHit | None:
    """A plan's FSA claims run-out date, on the days it is a window away."""
    if run_out is None:
        return None
    window = _window((run_out - today).days, FSA_WINDOWS)
    if window is None:
        return None
    return DeadlineHit((plan_id, "fsa_run_out", window), "fsa_run_out", window)


def deadline_sentences(hits: Iterable[DeadlineHit], ready_for_fsa: int) -> list[str]:
    """One sentence per kind, naming the tightest window among its hits."""
    by_kind: dict[DeadlineKind, list[DeadlineHit]] = {}
    for hit in hits:
        by_kind.setdefault(hit.kind, []).append(hit)
    out = []
    if claims := by_kind.get("claim_filing"):
        window = min(h.window for h in claims)
        verb = "must" if len(claims) == 1 else "must each"
        out.append(
            f"{_count(len(claims), 'claim', 'claims')} {verb} be filed within "
            f"{window} days."
        )
    if appeals := by_kind.get("appeal"):
        window = min(h.window for h in appeals)
        noun = _count(len(appeals), "appeal deadline is", "appeal deadlines are")
        out.append(f"{noun} within {window} days.")
    if fsa := by_kind.get("fsa_run_out"):
        window = min(h.window for h in fsa)
        sentence = f"FSA claims deadline is within {window} days."
        if ready_for_fsa:
            sentence += (
                f" {_count(ready_for_fsa, 'expense is', 'expenses are')} ready to"
                " submit."
            )
        out.append(sentence)
    return out
