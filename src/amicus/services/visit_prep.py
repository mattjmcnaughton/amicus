"""Before an upcoming visit: a short prep the Log and the chat tool both read.

It answers what a person should sort out before the visit, from what Amicus
holds: the provider's network status on its past claims, what the plan's cost
sharing and deductible progress suggest they'll owe (`plan_math`), whether the
SBC flags prior authorization and whether the plan type usually needs a
referral, whether it could be no-cost preventive care, and the questions to ask
the provider's office and the insurer.

Amicus can't see an insurer's prior authorization list, its live network
directory or claims still processing, so every section says what to confirm
and with whom. Nothing here writes.

Each section has a status: `ok` (nothing to do), `act` (something to do before
the visit), `unknown` (Amicus can't tell; confirm it) or `info`.
"""

import datetime as dt
import uuid
from dataclasses import dataclass, field
from typing import Literal

from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import Entity, Expense, Plan, Provider, User, Visit
from amicus.repositories import ledger as repo
from amicus.services import ledger, plan_math, plans
from amicus.services.errors import NotFoundError
from amicus.services.plans import CATEGORY_LABELS, plan_label

Status = Literal["ok", "act", "unknown", "info"]

# Care plans commonly put behind prior authorization even when the SBC is silent.
OFTEN_AUTHORIZED = {
    "imaging", "outpatient_surgery", "hospital_stay", "mental_health_inpatient",
    "rx_specialty",
}  # fmt: skip
# Care a referral can gate under an HMO or POS plan.
REFERRAL_CARE = {
    "specialist", "mental_health_outpatient", "mental_health_inpatient",
    "diagnostic_test", "imaging", "outpatient_surgery", "hospital_stay", "other",
}  # fmt: skip
REFERRAL_BY_PLAN: dict[str, tuple[Status, str]] = {
    "hmo": (
        "act",
        "HMO plans usually need a referral from your primary care provider "
        "first, or the plan may not pay.",
    ),
    "pos": (
        "act",
        "POS plans usually need a referral from your primary care provider for "
        "the in-network price.",
    ),
    "epo": ("unknown", "EPO plans usually don't need a referral, but some do."),
    "ppo": ("ok", "PPO plans usually don't need a referral."),
}
CANT_KNOW = [
    "Your insurer's prior authorization list, and whether a request was approved.",
    "Today's provider directory. Network status here comes from past claims.",
    "Claims still processing. Deductible progress counts only what's in the Log.",
    "The codes the office will bill, which decide the price.",
]


@dataclass
class Section:
    id: str
    title: str
    status: Status
    headline: str
    details: list[str] = field(default_factory=list)
    # The glossary term the title names, shown as a tip on it.
    term: str | None = None


@dataclass
class Prep:
    patient: str
    date: dt.date
    provider_id: uuid.UUID | None
    provider: str | None
    category: str | None
    plan_id: uuid.UUID | None
    plan: str | None
    plan_type: str | None
    self_pay: bool
    network: Literal["in", "out", "unknown"]
    # Cents; None when not known.
    estimate_total: int | None
    deductible_remaining: int | None
    oop_remaining: int | None
    sections: list[Section]
    ask_provider: list[str]
    ask_insurer: list[str]
    bring: list[str]
    cant_know: list[str]


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def _a(label: str) -> str:
    return ("an " if label[0] in "aeiou" else "a ") + label


def _day(d: dt.date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


@dataclass(frozen=True)
class Seen:
    """A provider's network status on its latest claim that says one."""

    status: str
    on: dt.date
    this_plan: bool


def seen_network(
    provider_id: uuid.UUID | None, plan: Plan | None, expenses: list[Expense]
) -> Seen | None:
    rows = sorted(
        (
            e
            for e in expenses
            if e.provider_id == provider_id and e.network_status in ("in", "out")
        ),
        key=lambda e: e.date,
        reverse=True,
    )
    if not rows:
        return None

    def within(e: Expense) -> bool:
        return (
            plan is not None
            and plan.coverage_period_start is not None
            and plan.coverage_period_end is not None
            and plan.coverage_period_start <= e.date <= plan.coverage_period_end
        )

    latest = next((e for e in rows if within(e)), rows[0])
    return Seen(latest.network_status or "", latest.date, within(latest))


def _network(
    provider: str | None, seen: Seen | None, category: str | None, self_pay: bool
) -> Section:
    s = Section("network", "Network", "unknown", "", term="network")
    if category == "emergency_room":
        s.details.append(
            "Emergency care is covered at in-network cost sharing even out of "
            "network, under the No Surprises Act."
        )
    if self_pay:
        s.status = "info"
        s.headline = "You're paying yourself, so network status doesn't set the price."
        return s
    if provider is None:
        s.headline = "Add who this visit is with to check its network status."
        return s
    confirm = (
        "Networks change, often at the start of a plan year. Confirm with the "
        "office and the insurer before the visit."
    )
    if seen is None:
        s.headline = f"Not known yet: no claim from {provider} says."
        s.details.insert(0, "Check the insurer's provider directory or call them.")
        return s
    when = _day(seen.on)
    if not seen.this_plan:
        s.headline = (
            f"{provider} was {'in' if seen.status == 'in' else 'out of'} network "
            f"on a claim from {when}, under an earlier plan or plan year."
        )
        s.details.insert(0, confirm)
        return s
    if seen.status == "in":
        s.status = "ok"
        s.headline = f"{provider} was in network on its last claim, {when}."
        s.details.insert(0, confirm)
        return s
    s.status = "act"
    s.headline = f"{provider} was out of network on its last claim, {when}."
    s.details[:0] = [
        "Out of network you usually pay more, and the provider can bill you the "
        "difference between its charge and the plan's allowed amount (balance "
        "billing).",
        "Ask whether an in-network provider could do this instead.",
    ]
    return s


def _share_words(share) -> str:
    if share.copayment is not None:
        what = f"a {_money(share.copayment)} copayment"
        if share.copayment == 0:
            what = "no charge"
    elif share.coinsurance_pct is not None:
        what = f"{share.coinsurance_pct}% coinsurance"
        if share.coinsurance_pct == 0:
            what = "no charge"
    else:
        return "cost sharing the SBC doesn't give"
    if share.deductible_applies:
        return f"{what} after the deductible"
    if share.deductible_applies is False:
        return f"{what}; the deductible doesn't apply"
    return what


def _cost(
    patient: str,
    on: dt.date,
    category: str | None,
    tier: str,
    network_known: bool,
    plan: Plan | None,
    today_plan: Plan | None,
    expenses: list[Expense],
    self_pay: bool,
    price: int | None,
) -> tuple[Section, int | None, int | None, int | None]:
    s = Section("cost", "What you may owe", "unknown", "")
    if self_pay:
        s.status = "act"
        s.headline = (
            "You're paying yourself, so ask for the self-pay price and a Good "
            "Faith Estimate."
        )
        s.details.append(
            "Self-pay care usually doesn't count toward your deductible or "
            "out-of-pocket limit."
        )
        return s, None, None, None
    if plan is None:
        s.headline = f"No confirmed plan covers {patient} on {_day(on)}."
        end = today_plan.coverage_period_end if today_plan else None
        if today_plan is not None and end is not None:
            s.details.append(
                f"{plan_label(today_plan)} ends {_day(end)}. "
                "When a plan renews, its deductible and out-of-pocket limit "
                "usually start over. Upload the new Summary of Benefits and "
                "Coverage in chat for an estimate."
            )
        else:
            s.details.append(
                "Upload the plan's Summary of Benefits and Coverage in chat and "
                "confirm it. Without insurance, ask for a Good Faith Estimate."
            )
        return s, None, None, None
    if category is None:
        s.headline = "Add the kind of care to see your plan's cost sharing."
        return s, None, None, None
    label = _a(CATEGORY_LABELS.get(category, "visit"))
    share = next(
        (c for c in plan.cost_shares if c.category == category and c.tier == tier),
        None,
    )
    where = "in network" if tier == "in" else "out of network"
    if share is None:
        s.headline = f"Your SBC's cost sharing for {label} {where} isn't known."
        return s, None, None, None
    if share.excluded:
        s.status = "act"
        s.headline = f"Your SBC says {label} {where} isn't covered."
        s.details.append(
            "You'd pay the full price, and it wouldn't count toward your "
            "deductible. Ask the office for its self-pay price."
        )
        return s, None, None, None
    facts = plans.plan_visits(plan, expenses)
    remaining = {
        limit.kind: plan_math.progress(limit, plan.covered_members, facts)
        .people[patient]
        .remaining
        for limit in plans.limits(plan)
        if limit.tier == tier
    }
    deductible_left = remaining.get("deductible")
    oop_left = remaining.get("oop_limit")
    e = plan_math.estimate(
        plan_math.Share(
            share.copayment,
            share.coinsurance_pct,
            share.deductible_applies,
            share.excluded,
        ),
        price,
        deductible_left,
        oop_left,
    )
    lead = f"Your plan: {_share_words(share)} for {label} {where}"
    if not network_known:
        lead += ", if they're in network"
    s.details.append(lead + ".")
    if share.deductible_applies and deductible_left is not None:
        s.details.append(
            f"{patient} has {_money(deductible_left)} of the {where} deductible "
            "left, counting only claims in the Log."
            if deductible_left
            else f"{patient} has met the {where} deductible, from claims in the Log."
        )
    if e.total is not None:
        s.status = "info"
        s.headline = f"About {_money(e.total)}, from your plan's cost sharing."
        if e.capped_by_oop:
            s.details.append("That's capped by what's left of the out-of-pocket limit.")
    elif share.deductible_applies and deductible_left:
        s.headline = "It depends on the price: the deductible comes first."
        s.details.append(
            f"You'd pay the plan's allowed amount, up to {_money(deductible_left)}, "
            "before the plan shares the cost. Ask the office what it expects to "
            "charge and the insurer for the allowed amount."
        )
    elif share.coinsurance_pct is not None:
        s.headline = (
            f"{share.coinsurance_pct}% of the allowed amount, so it depends on "
            "the price."
        )
        s.details.append(
            "Ask the office what it expects to charge and the insurer for the "
            "allowed amount."
        )
    else:
        s.headline = "Amicus can't estimate this from your SBC."
    if tier == "out":
        s.details.append("Out of network, you may also get a balance bill.")
    if oop_left == 0:
        s.details.append(
            f"{patient} has met the {where} out-of-pocket limit, so covered care "
            "should cost nothing more this plan year."
        )
    return s, e.total, deductible_left, oop_left


def _authorization(
    category: str | None, tier: str, plan: Plan | None, self_pay: bool
) -> Section:
    s = Section(
        "authorization", "Prior authorization", "unknown", "", term="preauthorization"
    )
    if category == "emergency_room":
        s.status = "ok"
        s.headline = "Emergency care never needs prior authorization."
        return s
    if self_pay:
        s.status = "info"
        s.headline = "Paying yourself, the plan's prior authorization doesn't apply."
        return s
    label = (
        _a(CATEGORY_LABELS[category]) if category in CATEGORY_LABELS else "this care"
    )
    share = (
        next(
            (c for c in plan.cost_shares if c.category == category and c.tier == tier),
            None,
        )
        if plan is not None and category is not None
        else None
    )
    flagged = share.preauthorization if share is not None else None
    if category is None:
        s.headline = "Add the kind of care to check what your SBC says."
    elif plan is None:
        s.headline = "No confirmed plan to check."
    elif flagged:
        s.status = "act"
        s.headline = f"Your SBC says {label} needs prior authorization."
    elif flagged is False:
        s.headline = f"Your SBC doesn't flag prior authorization for {label}."
    else:
        s.headline = f"Your SBC doesn't say whether {label} needs prior authorization."
    if category in OFTEN_AUTHORIZED and not flagged:
        s.status = "act"
        s.details.append(f"Plans often require it for {label}, so check anyway.")
    if share is not None and share.note:
        s.details.append(f"Your SBC adds: {share.note}")
    s.details.append(
        "Your insurer's full list is longer than the SBC and goes by billing "
        "code, and Amicus can't see it. The office usually asks for approval; "
        "ask whether it has and for the reference number. Without a required "
        "approval, the plan can pay less or deny the claim."
    )
    if tier == "out" and plan is not None:
        s.details.append("Out of network, you may have to ask for approval yourself.")
    return s


def _referral(
    category: str | None, plan: Plan | None, self_pay: bool
) -> Section | None:
    if self_pay or category not in REFERRAL_CARE:
        return None
    s = Section("referral", "Referral", "unknown", "", term="referral")
    status, headline = REFERRAL_BY_PLAN.get(
        plan.plan_type if plan is not None else "",
        ("unknown", "Check whether your plan needs a referral for this."),
    )
    s.status, s.headline = status, headline
    s.details.append(
        "Your SBC answers “Do you need a referral to see a specialist?” "
        "near the top of its first page; Amicus doesn't read that answer yet."
    )
    if status == "act":
        s.details.append(
            "Ask your primary care provider's office to send it before the visit, "
            "and check the specialist received it."
        )
    if category == "specialist":
        s.details.append("You never need a referral for in-network OB-GYN care.")
    return s


def _preventive(category: str | None, tier: str, plan: Plan | None) -> Section | None:
    if category == "primary_care":
        return Section(
            "preventive",
            "Preventive care",
            "info",
            "If this is a routine check-up or screening, ask whether it can be "
            "billed as preventive care, which costs nothing in network.",
            term="preventive_care",
        )
    if category != "preventive":
        return None
    s = Section("preventive", "Preventive care", "ok", "", term="preventive_care")
    share = next(
        (
            c
            for c in (plan.cost_shares if plan is not None else [])
            if c.category == "preventive" and c.tier == tier
        ),
        None,
    )
    free = share is not None and 0 in (share.copayment, share.coinsurance_pct)
    if tier == "out":
        s.status = "act"
        s.headline = "Out of network, preventive care isn't free."
    else:
        s.headline = (
            "In network, the preventive services on the Preventive care page "
            "cost nothing, even before the deductible."
        )
        if free:
            s.details.append("Your SBC agrees: no charge in network.")
    s.details.append(
        "When you book, say it's a preventive visit. If you also bring up a new "
        "problem, the office may bill a separate problem visit with cost sharing; "
        "it often shows as modifier 25 on the bill."
    )
    return s


def build(
    *,
    patient: str,
    on: dt.date,
    today: dt.date,
    provider: Provider | None,
    category: str | None,
    self_pay: bool,
    price: int | None,
    all_plans: list[Plan],
    expenses: list[Expense],
) -> Prep:
    plan = plans.confirmed_for(all_plans, patient, on)
    today_plan = plans.confirmed_for(all_plans, patient, today)
    name = provider.name if provider is not None else None
    seen = seen_network(provider.id if provider else None, plan, expenses)
    network: Literal["in", "out", "unknown"] = (
        "in" if seen and seen.this_plan and seen.status == "in"
        else "out" if seen and seen.this_plan and seen.status == "out"
        else "unknown"
    )  # fmt: skip
    tier = "out" if network == "out" else "in"
    cost, total, deductible_left, oop_left = _cost(
        patient,
        on,
        category,
        tier,
        network != "unknown",
        plan,
        today_plan,
        expenses,
        self_pay,
        price,
    )
    referral = _referral(category, plan, self_pay)
    preventive = _preventive(category, tier, plan)
    sections = [
        _network(name, seen, category, self_pay),
        cost,
        _authorization(category, tier, plan, self_pay),
        *(x for x in (referral, preventive) if x is not None),
    ]
    insured = plan is not None and not self_pay
    who = name or "this provider"
    when = _day(on)
    ask_provider = []
    if insured:
        ask_provider.append(
            f"Are you in network with {plan_label(plan)} on {when}? Will anyone else "
            "bill for this visit, such as a lab, radiologist or anesthesiologist, "
            "and are they in network too?"
        )
    ask_provider.append(
        "Which CPT or HCPCS codes do you expect to bill, and with which diagnosis "
        "code? You'll need them to ask the insurer."
    )
    if insured and category != "emergency_room":
        ask_provider.append(
            "Does this need prior authorization? Have you asked for it, and what's "
            "the reference number?"
        )
    if referral is not None and referral.status == "act":
        ask_provider.append(
            "Have you received the referral from my primary care provider?"
        )
    if category == "preventive":
        ask_provider.append("Will this be billed as a preventive visit?")
    if not insured:
        ask_provider.append(
            "I'm paying myself. What's your self-pay price, and can you send me a "
            "Good Faith Estimate?"
        )
    elif cost.status == "unknown":
        ask_provider.append("What do you expect to charge for this?")
    ask_insurer = []
    if insured:
        ask_insurer = [
            f"Is {who} in network for my plan on {when}?",
            "Do these codes need prior authorization, and has it been approved?",
        ]
        if referral is not None and referral.status != "ok":
            ask_insurer.append("Do I need a referral, and is one on file?")
        ask_insurer.append(
            "What's the allowed amount for these codes, and how much of my "
            "deductible and out-of-pocket limit is left?"
        )
    bring = ["Your insurance card and a photo ID."]
    if insured and (
        referral is not None and referral.status == "act" or sections[2].status == "act"
    ):
        bring.append("Any referral or prior authorization reference numbers.")
    if not insured:
        bring.append("Your Good Faith Estimate, to compare with the bill.")
    bring += [
        "A list of current medications, and your questions for the provider.",
        "Your HSA or FSA card, if you'll pay with one.",
    ]
    return Prep(
        patient=patient,
        date=on,
        provider_id=provider.id if provider else None,
        provider=name,
        category=category,
        plan_id=plan.id if plan else None,
        plan=plan_label(plan) if plan else None,
        plan_type=plan.plan_type if plan else None,
        self_pay=self_pay,
        network=network,
        estimate_total=total,
        deductible_remaining=deductible_left,
        oop_remaining=oop_left,
        sections=sections,
        ask_provider=ask_provider,
        ask_insurer=ask_insurer,
        bring=bring,
        cant_know=CANT_KNOW,
    )


async def prepare(
    session: AsyncSession,
    entity: Entity,
    *,
    patient: str,
    on: dt.date,
    provider: Provider | None,
    category: str | None,
    self_pay: bool = False,
    price: int | None = None,
) -> Prep:
    return build(
        patient=patient,
        on=on,
        today=ledger.today(),
        provider=provider,
        category=category,
        self_pay=self_pay,
        price=price,
        all_plans=await plans.plans_of(session, entity.id),
        expenses=await repo.expenses(session, entity.id),
    )


async def for_visit(session: AsyncSession, entity: Entity, visit: Visit) -> Prep:
    """The prep for a logged visit, from its provider and kind of care."""
    provider = (
        next(
            (
                p
                for p in await repo.providers(session, entity.id)
                if p.id == visit.provider_id
            ),
            None,
        )
        if visit.provider_id
        else None
    )
    return await prepare(
        session,
        entity,
        patient=visit.patient,
        on=visit.date,
        provider=provider,
        category=visit.category,
        self_pay=visit.no_claim_expected,
    )


async def visit_prep(
    session: AsyncSession, user: User, entity_id: uuid.UUID, visit_id: uuid.UUID
) -> dtos.VisitPrepOut:
    entity = await ledger.entity_for(session, user, entity_id)
    visit = await repo.visit(session, entity.id, visit_id)
    if visit is None:
        raise NotFoundError()
    prep = await for_visit(session, entity, visit)
    return dtos.VisitPrepOut.model_validate(prep, from_attributes=True)
