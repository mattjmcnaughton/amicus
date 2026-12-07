"""Pure plan rules: which plan covers an expense, accumulator progress, cost estimates.

Amounts are integer cents. None means not known, never zero: an expense without
the figure a rule needs is counted as unknown, and a limit the plan does not
state leaves its remaining amount unknown.
"""

from dataclasses import dataclass, field
from datetime import date

NETWORK_TIER = {"in": "in", "out": "out"}


@dataclass(frozen=True)
class ExpenseFacts:
    patient: str
    date: date
    network_status: str | None
    coverage: str
    amount_paid: int
    plan_paid: int | None
    allowed_amount: int | None
    deductible_applied: int | None
    patient_responsibility: int | None = None


@dataclass(frozen=True)
class Limit:
    tier: str
    kind: str  # deductible or oop_limit
    individual: int | None
    family: int | None
    family_rule: str | None  # embedded, aggregate or unknown (None)


@dataclass
class PersonProgress:
    applied: int = 0
    unknown_visits: int = 0
    remaining: int | None = None
    met: bool = False


@dataclass
class Progress:
    tier: str
    kind: str
    individual: int | None
    family: int | None
    family_rule: str | None
    family_applied: int = 0
    family_unknown_visits: int = 0
    family_remaining: int | None = None
    people: dict[str, PersonProgress] = field(default_factory=dict)


def covers(
    covered: list[str], start: date | None, end: date | None, patient: str, on: date
) -> bool:
    if start is None or end is None:
        return False
    return patient in covered and start <= on <= end


def counted(expense: ExpenseFacts, kind: str) -> int | None:
    """What one expense adds to a deductible or out-of-pocket total; None if unknown."""
    if kind == "deductible":
        return expense.deductible_applied
    if expense.allowed_amount is not None and expense.plan_paid is not None:
        # Allowed minus plan paid: balance billing above the allowed amount is excluded.
        return max(0, expense.allowed_amount - expense.plan_paid)
    if expense.patient_responsibility is not None:
        return expense.patient_responsibility
    if expense.plan_paid is not None and expense.network_status == "in":
        return expense.amount_paid
    return None


def _remaining(amount: int | None, applied: int) -> int | None:
    return None if amount is None else max(0, amount - applied)


def progress(limit: Limit, people: list[str], expenses: list[ExpenseFacts]) -> Progress:
    """Progress for one limit from the expenses already filtered to this plan."""
    p = Progress(
        limit.tier, limit.kind, limit.individual, limit.family, limit.family_rule
    )
    for name in people:
        p.people[name] = PersonProgress()
    for v in expenses:
        if v.coverage != "covered":
            continue  # self-pay and excluded services count toward no limit
        if NETWORK_TIER.get(v.network_status) != limit.tier and not (
            limit.tier == "in" and v.network_status == "preferred"
        ):
            continue
        person = p.people.setdefault(v.patient, PersonProgress())
        amount = counted(v, limit.kind)
        if amount is None:
            person.unknown_visits += 1
            p.family_unknown_visits += 1
            continue
        person.applied += amount
        p.family_applied += amount
    p.family_remaining = _remaining(limit.family, p.family_applied)
    family_met = p.family_remaining == 0
    aggregate = limit.family_rule == "aggregate" or limit.individual is None
    for person in p.people.values():
        if aggregate:
            # Only the family total counts toward an aggregate limit.
            person.remaining = p.family_remaining
            person.met = family_met
            continue
        own = _remaining(limit.individual, person.applied)
        candidates = [r for r in (own, p.family_remaining) if r is not None]
        person.remaining = min(candidates) if candidates else None
        person.met = person.remaining == 0
    return p


@dataclass(frozen=True)
class Share:
    copayment: int | None
    coinsurance_pct: int | None
    deductible_applies: bool | None
    excluded: bool = False


@dataclass
class Estimate:
    total: int | None
    deductible_part: int = 0
    cost_share_part: int = 0
    capped_by_oop: bool = False
    notes: list[str] = field(default_factory=list)


def estimate(
    share: Share,
    amount: int | None,
    deductible_remaining: int | None,
    oop_remaining: int | None,
) -> Estimate:
    """What a person would pay for one service: deductible first when it applies,
    then the copayment or coinsurance, capped by the out-of-pocket limit left."""
    if share.excluded:
        return Estimate(
            total=amount,
            notes=["The plan does not cover this; it does not count toward limits."],
        )
    notes: list[str] = []
    deductible_part = 0
    if share.deductible_applies:
        if amount is None:
            return Estimate(
                None, notes=["The deductible applies, so the price is needed."]
            )
        if deductible_remaining is None:
            notes.append("Deductible progress is not known; assuming it is not met.")
            deductible_remaining = amount
        deductible_part = min(amount, deductible_remaining)
    elif share.deductible_applies is None:
        notes.append("The plan does not say whether the deductible applies.")
    rest = None if amount is None else amount - deductible_part
    if share.copayment is not None:
        share_part = share.copayment if rest is None else min(share.copayment, rest)
    elif share.coinsurance_pct is not None:
        if rest is None:
            return Estimate(
                None, notes=["Coinsurance applies, so the price is needed."]
            )
        share_part = round(rest * share.coinsurance_pct / 100)
    else:
        return Estimate(None, notes=["The plan's cost sharing for this is not known."])
    total = deductible_part + share_part
    capped = oop_remaining is not None and total > oop_remaining
    if capped:
        total = oop_remaining  # type: ignore[assignment]
    return Estimate(total, deductible_part, share_part, capped, notes)
