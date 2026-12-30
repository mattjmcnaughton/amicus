"""The read catalog that Amicus's chat and outside agents (MCP) share.

Each tool reads one Entity through the same rules as the API: statuses and next
steps from `lifecycle`, deductible and out-of-pocket progress and estimates from
`plan_math`. Nothing here writes.

- **Access.** A tool marked `summary` returns only figures Amicus computes
  (plan progress, totals, estimates) or term and code definitions, so it is allowed with
  Summaries access. Every other tool reads records and needs Full access. The
  catalog never checks access itself: each audience applies its own setting
  with `allowed` (chat's `chat_access`, MCP's `outside_access`).
- **Results** are JSON-ready dicts. Amounts are integer cents and None means not
  known yet, never zero. Every record carries `kind`, `id` and `label`, so a
  reply can cite it. `facts` are sentences Amicus computed, for a model to use
  instead of doing arithmetic.
- **Refusals** raise `RejectionError` with fixed text, never input values.
"""

import base64
import datetime as dt
import json
import re
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic_core import to_jsonable_python
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.dtos import CodeKind
from amicus.models import (
    Conversation,
    Document,
    Entity,
    Expense,
    Message,
    Plan,
    Proposal,
    Provider,
    User,
    Visit,
)
from amicus.repositories import ledger as repo
from amicus.services import (
    billing_codes,
    ledger,
    lifecycle,
    plan_math,
    plans,
    storage,
    visit_prep,
)
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.plans import CATEGORY_LABELS, plan_label

GLOSSARY = (
    Path(__file__).resolve().parents[1]
    / "web/frontend/src/features/glossary/terms.json"
)
Access = Literal["summaries", "full"]
Category = Literal[
    "preventive", "primary_care", "specialist", "mental_health_outpatient",
    "mental_health_inpatient", "urgent_care", "emergency_room", "ambulance",
    "diagnostic_test", "imaging", "outpatient_surgery", "hospital_stay",
    "rx_generic", "rx_preferred_brand", "rx_nonpreferred_brand", "rx_specialty",
    "other",
]  # fmt: skip
NOTHING_TO_DO = "Nothing to do."


@dataclass(frozen=True)
class ReadContext:
    """Who a tool reads for: the signed-in User or agent key's User, one Entity."""

    session: AsyncSession
    user: User
    entity: Entity


@dataclass(frozen=True)
class ReadTool:
    name: str
    description: str
    input: type[BaseModel]
    # Allowed with Summaries access: computed figures and definitions only.
    summary: bool
    run: Callable[[ReadContext, Any], Awaitable[dict[str, Any]]]


def allowed(tool: ReadTool, access: str) -> bool:
    return tool.summary or access == "full"


def money(cents: int | None) -> str:
    return "unknown" if cents is None else f"${cents / 100:,.2f}"


def _day(d: dt.date) -> str:
    return f"{d:%b} {d.day}, {d.year}"


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _person(entity: Entity, name: str | None) -> str | None:
    """The Entity's spelling of a person's name; refuses names it doesn't have."""
    if name is None:
        return None
    for person in entity.people:
        if person.lower() == name.strip().lower():
            return person
    raise RejectionError(
        "unknown_person", "That person isn't on this Entity. Read the people first."
    )


# --- Records ------------------------------------------------------------------


def claim_label(e: Expense) -> str:
    return f"{e.patient} · {e.provider} · {_day(e.date)}"


def visit_label(v: Visit) -> str:
    return f"{v.patient} · {v.summary} · {_day(v.date)}"


def claim_stage(e: Expense, all_plans: list[Plan]) -> lifecycle.Lifecycle:
    return lifecycle.lifecycle(
        ledger.facts(e), ledger.deadlines(all_plans, e), ledger.today()
    )


def claim_record(e: Expense, all_plans: list[Plan]) -> dict[str, Any]:
    """One claim (a provider's charge for a visit) with where it stands."""
    stage = claim_stage(e, all_plans)
    return {
        "kind": "claim",
        "id": str(e.id),
        "label": claim_label(e),
        "date": e.date.isoformat(),
        "patient": e.patient,
        "provider": e.provider,
        "visit_id": str(e.visit_id) if e.visit_id else None,
        "service": e.type,
        "category": e.category,
        "coverage": e.coverage,
        "network_status": e.network_status,
        "billed_amount": e.billed_amount,
        "allowed_amount": e.allowed_amount,
        "plan_paid": e.plan_paid,
        "deductible_applied": e.deductible_applied,
        "patient_responsibility": e.patient_responsibility,
        "amount_paid": e.amount_paid,
        "payment_method": e.payment_method,
        "reimbursed": sum(r.amount for r in e.reimbursements),
        "claim_number": e.claim.claim_number if e.claim else "",
        "claim_status": stage.claim,
        "payment_status": stage.payment,
        "reimbursement_status": stage.reimbursement,
        "proof": stage.proof,
        "owed": stage.owed,
        # Why owed is None, in words the reply can use.
        "owed_note": None
        if stage.owed is not None
        else (
            "Not known yet: submit the claim; the plan's EOB will then show what "
            "you owe."
            if stage.claim == "not_submitted"
            else "Not known yet: the plan's EOB will show what you owe."
        ),
        "status_amount": stage.amount,
        "next_step": stage.next_step,
        "due": stage.due.isoformat() if stage.due else None,
    }


def explain_owed(e: Expense, stage: lifecycle.Lifecycle) -> list[str]:
    """Why the patient owes what they owe, step by step, in EOB terms."""
    lines = [f"The provider billed {money(e.billed_amount)}."]
    if e.coverage != "covered":
        what = "excluded service" if e.coverage == "excluded" else "self-pay expense"
        lines.append(
            f"This is a {what}: the plan pays nothing and it counts toward no "
            f"deductible or out-of-pocket limit, so you owe the billed amount."
        )
    elif e.allowed_amount is not None:
        above = e.billed_amount - e.allowed_amount
        lines.append(f"The plan's allowed amount is {money(e.allowed_amount)}.")
        if above > 0 and e.network_status == "out":
            lines.append(
                f"The other {money(above)} is above the allowed amount. An "
                "out-of-network provider may bill you for it (balance billing), "
                "and it counts toward no limit."
            )
        elif above > 0:
            lines.append(
                f"The other {money(above)} is the network discount: an in-network "
                "provider can't bill you for it."
            )
    else:
        lines.append("The allowed amount isn't known yet; it comes on the EOB.")
    if e.plan_paid is not None:
        lines.append(f"The plan paid {money(e.plan_paid)}.")
    if stage.owed is None:
        lines.append(
            "What you owe isn't known until the plan processes the claim and "
            "sends the EOB."
        )
    elif e.coverage == "covered":
        lines_ = e.service_lines
        deductible = e.deductible_applied
        if deductible is None and lines_:
            known = [s.deductible_applied for s in lines_]
            deductible = sum(x or 0 for x in known) if any(known) else None
        copayment = sum(s.copayment or 0 for s in lines_)
        coinsurance = sum(s.coinsurance or 0 for s in lines_)
        parts = []
        if deductible:
            parts.append(f"{money(deductible)} applied to your deductible")
        if copayment:
            parts.append(f"{money(copayment)} copayment")
        if coinsurance:
            parts.append(f"{money(coinsurance)} coinsurance")
        rest = stage.owed - (deductible or 0) - copayment - coinsurance
        if parts and rest > 0:
            parts.append(f"{money(rest)} the plan didn't break down")
        lines.append(
            f"You owe {money(stage.owed)}"
            + (": " + ", ".join(parts) + "." if parts else ".")
        )
    paid = f"You paid {money(e.amount_paid)}"
    reimbursed = sum(r.amount for r in e.reimbursements)
    if reimbursed:
        paid += f" and got {money(reimbursed)} back"
    lines.append(paid + f" ({e.payment_method}).")
    if stage.next_step != NOTHING_TO_DO:
        lines.append("Next step: " + stage.next_step)
    return lines


def visit_record(v: Visit, all_plans: list[Plan]) -> dict[str, Any]:
    facts = ledger.visit_facts(v)
    stage = lifecycle.visit_stage(facts, ledger.today())
    owed = [claim_stage(c, all_plans).owed for c in v.claims]
    billed = [c for c in facts.claims if c != "no_claim"]
    with_eob = sum(c in lifecycle.EOB_IN for c in billed)
    return {
        "kind": "visit",
        "id": str(v.id),
        "label": visit_label(v),
        "date": v.date.isoformat(),
        "patient": v.patient,
        "summary": v.summary,
        "status": stage.status,
        "next_step": stage.next_step,
        "claim_ids": [str(c.id) for c in v.claims],
        "claims_with_eob": with_eob,
        "claims_without_eob": len(billed) - with_eob,
        "eobs": (
            "no claim expected"
            if stage.status == "no_claim_expected"
            else "no claim logged yet"
            if not billed
            else f"{len(billed) - with_eob} of {len(billed)} claim(s) still without "
            "an EOB"
            if len(billed) > with_eob
            else f"all {len(billed)} claim(s) have their EOB"
            + ("" if stage.status == "complete" else "; another bill may still come")
        ),
        "billed_amount": sum(c.billed_amount for c in v.claims),
        "owed": sum(o for o in owed if o is not None),
        "claims_with_unknown_owed": sum(o is None for o in owed),
        "amount_paid": sum(c.amount_paid for c in v.claims),
        "reimbursed": sum(r.amount for c in v.claims for r in c.reimbursements),
    }


# --- Plans and figures (Summaries) ----------------------------------------------


class PersonArgs(Args):
    person: str | None = Field(
        default=None, description="One person on the Entity; omit for everyone."
    )


def _limit_line(person: str, limit: plan_math.Limit, p: plan_math.Progress) -> str:
    mine = p.people[person]
    what = "deductible" if limit.kind == "deductible" else "out-of-pocket limit"
    tier = "in-network" if limit.tier == "in" else "out-of-network"
    line = (
        f"{person} {tier} {what}: {money(mine.applied)} counted of "
        f"{money(limit.individual)} individual; {money(mine.remaining)} left"
        + (" (met)" if mine.met else "")
        + f". Family: {money(p.family_applied)} of {money(limit.family)}"
        + (f", {limit.family_rule}." if limit.family_rule else ".")
    )
    if mine.unknown_visits:
        line += (
            f" {mine.unknown_visits} expense(s) have no figure yet, so this may be low."
        )
    return line


async def plan_progress(ctx: ReadContext, args: PersonArgs) -> dict[str, Any]:
    person = _person(ctx.entity, args.person)
    on = ledger.today()
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    expenses = await repo.expenses(ctx.session, ctx.entity.id)
    facts: list[str] = []
    records: dict[uuid.UUID, dict[str, Any]] = {}
    for name in [person] if person else list(ctx.entity.people):
        plan = plans.confirmed_for(all_plans, name, on)
        if plan is None:
            facts.append(
                f"No confirmed plan covers {name} today. Upload the plan's Summary "
                "of Benefits and Coverage in chat and confirm it."
            )
            continue
        if plan.id not in records:
            records[plan.id] = {
                "kind": "plan",
                "id": str(plan.id),
                "label": plan_label(plan),
                **plans.coverage_out(plan, expenses),
            }
            facts.append(
                f"Plan: {plan_label(plan)}, {plan.coverage_period_start} to "
                f"{plan.coverage_period_end}, covering "
                f"{', '.join(plan.covered_members)}."
            )
        visits = plans.plan_visits(plan, expenses)
        for limit in plans.limits(plan):
            progress = plan_math.progress(limit, plan.covered_members, visits)
            facts.append(_limit_line(name, limit, progress))
    return {"today": on.isoformat(), "plans": list(records.values()), "facts": facts}


class EstimateArgs(Args):
    category: Category = Field(description="The SBC row the care falls under.")
    network: Literal["in", "out"] = "in"
    price: int | None = Field(
        default=None, ge=0, le=100_000_000, description="The price in cents, if known."
    )
    person: str = Field(description="Who the care is for.")


async def estimate_cost(ctx: ReadContext, args: EstimateArgs) -> dict[str, Any]:
    """What the person would pay under their plan today, from plan_math."""
    person = _person(ctx.entity, args.person)
    assert person is not None
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    plan = plans.confirmed_for(all_plans, person, ledger.today())
    label = CATEGORY_LABELS.get(args.category, args.category.replace("_", " "))
    where = "in network" if args.network == "in" else "out of network"
    if plan is None:
        return {
            "estimate": None,
            "facts": [
                f"No confirmed plan covers {person} today, so there's no estimate."
            ],
        }
    record = {"kind": "plan", "id": str(plan.id), "label": plan_label(plan)}
    share = next(
        (
            c
            for c in plan.cost_shares
            if c.category == args.category and c.tier == args.network
        ),
        None,
    )
    if share is None:
        return {
            "plan": record,
            "estimate": None,
            "facts": [f"The plan's cost sharing for a {label} {where} is not known."],
        }
    expenses = plans.plan_visits(plan, await repo.expenses(ctx.session, ctx.entity.id))
    remaining = {
        limit.kind: plan_math.progress(limit, plan.covered_members, expenses)
        .people[person]
        .remaining
        for limit in plans.limits(plan)
        if limit.tier == args.network
    }
    e = plan_math.estimate(
        plan_math.Share(
            share.copayment,
            share.coinsurance_pct,
            share.deductible_applies,
            share.excluded,
        ),
        args.price,
        remaining.get("deductible"),
        remaining.get("oop_limit"),
    )
    if e.total is None:
        line = f"Estimate for {person}'s {label} {where}: needs the price. " + " ".join(
            e.notes
        )
    else:
        detail = []
        if e.deductible_part:
            detail.append(f"{money(e.deductible_part)} toward the deductible")
        if share.copayment is not None:
            detail.append(f"a {money(share.copayment)} copayment")
        elif share.coinsurance_pct is not None:
            detail.append(f"{share.coinsurance_pct}% coinsurance")
        line = (
            f"Estimate for {person}'s {label} {where}: about {money(e.total)} "
            f"({', '.join(detail) or 'no cost sharing'})."
            + (" Capped by the out-of-pocket limit." if e.capped_by_oop else "")
            + (" Preauthorization is required." if share.preauthorization else "")
            + (" " + " ".join(e.notes) if e.notes else "")
        )
    return {
        "plan": record,
        "estimate": {
            "total": e.total,
            "deductible_part": e.deductible_part,
            "cost_share_part": e.cost_share_part,
            "capped_by_oop": e.capped_by_oop,
            "copayment": share.copayment,
            "coinsurance_pct": share.coinsurance_pct,
            "deductible_applies": share.deductible_applies,
            "preauthorization": share.preauthorization,
            "notes": e.notes,
        },
        "facts": [line],
    }


class TotalsArgs(Args):
    person: str | None = Field(default=None, description="Omit for everyone.")
    start: dt.date | None = Field(
        default=None, description="First date of service; default January 1."
    )
    end: dt.date | None = Field(default=None, description="Last date; default today.")
    group_by: Literal["person", "category", "month", "none"] = "person"


def _totals(rows: list[tuple[Expense, lifecycle.Lifecycle]]) -> dict[str, Any]:
    share = [s.owed for _, s in rows]
    plan_paid = [e.plan_paid for e, _ in rows]
    paid = sum(e.amount_paid for e, _ in rows)
    reimbursed = sum(r.amount for e, _ in rows for r in e.reimbursements)
    return {
        "claims": len(rows),
        "visits": len({e.visit_id for e, _ in rows if e.visit_id}),
        "billed_amount": sum(e.billed_amount for e, _ in rows),
        "plan_paid": sum(x for x in plan_paid if x is not None),
        "claims_with_unknown_plan_paid": sum(x is None for x in plan_paid),
        # The patient's share whether paid or not; what is unpaid is balance_due.
        "patient_responsibility": sum(x for x in share if x is not None),
        "claims_with_unknown_patient_responsibility": sum(x is None for x in share),
        "amount_paid": paid,
        "reimbursed": reimbursed,
        "net_out_of_pocket": paid - reimbursed,
    }


def _money_to_move(rows: list[tuple[Expense, lifecycle.Lifecycle]]) -> dict[str, Any]:
    """What there is to pay and to reimburse now, as the Log's totals show it."""
    due = [s.amount or 0 for _, s in rows if s.payment == "balance_due"]
    ready = [
        s.amount or 0
        for _, s in rows
        if s.reimbursement in ("ready", "partly_received")
    ]
    return {
        "balance_due": sum(due),
        "claims_with_balance_due": len(due),
        "ready_to_reimburse": sum(ready),
        "claims_ready_to_reimburse": len(ready),
    }


def _money_to_move_line(name: str, m: dict[str, Any]) -> str:
    return (
        f"{name}, right now across all dates: {money(m['balance_due'])} still to pay "
        f"on {m['claims_with_balance_due']} claim(s); "
        f"{money(m['ready_to_reimburse'])} paid out of pocket and ready to reimburse "
        f"(from an HSA, FSA or HRA) on {m['claims_ready_to_reimburse']} claim(s)."
    )


def _totals_line(name: str, t: dict[str, Any]) -> str:
    line = (
        f"{name}: {t['claims']} claim(s) from {t['visits']} visit(s); billed "
        f"{money(t['billed_amount'])}; plan paid {money(t['plan_paid'])}"
    )
    if t["claims_with_unknown_plan_paid"]:
        line += f" ({t['claims_with_unknown_plan_paid']} not known yet)"
    line += (
        f"; your share (patient responsibility, paid or not) "
        f"{money(t['patient_responsibility'])}"
    )
    if t["claims_with_unknown_patient_responsibility"]:
        line += f" ({t['claims_with_unknown_patient_responsibility']} not known yet)"
    return line + (
        f"; you paid {money(t['amount_paid'])}, got {money(t['reimbursed'])} back, "
        f"so {money(t['net_out_of_pocket'])} net out of pocket."
    )


async def spending_totals(ctx: ReadContext, args: TotalsArgs) -> dict[str, Any]:
    """What care cost over a period, from the Log: billed, plan paid, the patient's
    share, paid. Also what there is to pay and to reimburse now, over all dates."""
    person = _person(ctx.entity, args.person)
    today = ledger.today()
    start = args.start or dt.date(today.year, 1, 1)
    end = args.end or today
    if end < start:
        raise RejectionError("invalid_range", "The end date is before the start.")
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    everyone = [
        (e, claim_stage(e, all_plans))
        for e in await repo.expenses(ctx.session, ctx.entity.id)
        if person is None or e.patient == person
    ]
    rows = [r for r in everyone if start <= r[0].date <= end]
    now = _money_to_move(everyone)
    groups: dict[str, list] = {}
    for row in rows:
        e = row[0]
        key = {
            "person": e.patient,
            "category": e.category or "uncategorized",
            "month": f"{e.date:%Y-%m}",
            "none": "all",
        }[args.group_by]
        groups.setdefault(key, []).append(row)
    period = f"{start.isoformat()} to {end.isoformat()}"
    total = _totals(rows)
    facts = [
        _money_to_move_line(person or "Everyone", now),
        _totals_line(f"{person or 'Everyone'}, {period}", total),
    ]
    if len(groups) > 1:
        facts += [_totals_line(k, _totals(v)) for k, v in sorted(groups.items())]
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "right_now": now,
        "total": total,
        "groups": {k: _totals(v) for k, v in sorted(groups.items())},
        "facts": facts,
    }


@cache
def _glossary(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {"sources": {}, "terms": {}}


def _key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def term_record(term_id: str) -> dict[str, Any] | None:
    data = _glossary(GLOSSARY)
    term = data.get("terms", {}).get(term_id)
    if term is None:
        return None
    source = data.get("sources", {}).get(term.get("source"), {})
    return {
        "kind": "term",
        "id": term_id,
        "label": term["name"],
        "short": term.get("short", ""),
        "more": term.get("more", ""),
        "source": source.get("label", ""),
        "source_url": source.get("url", ""),
        "related": term.get("related", []),
        "href": f"/glossary#{term_id}",
    }


class TermArgs(Args):
    term: str = Field(
        min_length=1, max_length=80, description="Such as coinsurance or EOB."
    )


async def explain_term(_: ReadContext, args: TermArgs) -> dict[str, Any]:
    """A health insurance or tax term, defined as Amicus's glossary defines it."""
    wanted = _key(args.term)
    terms = _glossary(GLOSSARY).get("terms", {})
    for term_id, term in terms.items():
        names = [term_id, term.get("name", ""), *term.get("aka", [])]
        if wanted in {_key(n) for n in names} or wanted.rstrip("s") in {
            _key(n) for n in names
        }:
            return {"term": term_record(term_id)}
    return {"term": None, "known_terms": sorted(terms)}


class CodeArgs(Args):
    code: str = Field(
        min_length=2,
        max_length=12,
        description="As printed, such as 99214, J1100, 25, 0450, Z00.00 or 11.",
    )
    kind: CodeKind | None = Field(
        default=None,
        description=(
            "cpt or hcpcs (procedure), dental, modifier, revenue, icd10cm "
            "(diagnosis) or pos (place of service). Omit to get every kind "
            "the code could be."
        ),
    )


async def explain_billing_code(_: ReadContext, args: CodeArgs) -> dict[str, Any]:
    """A billing code in plain language, with what it can mean for a charge."""
    found = billing_codes.explain(args.code, args.kind)
    return {
        "codes": [e.record() for e in found],
        "note": (
            "Ask the provider to check a code against the visit notes and "
            "correct errors. Never suggest picking a code to get coverage."
        ),
    }


# --- Records (Full access) ----------------------------------------------------

PaymentStatus = Literal[
    "wait_for_eob", "balance_due", "check_before_paying", "paid", "nothing_owed",
    "overpaid", "on_hold",
]  # fmt: skip
ReimbursementStatus = Literal[
    "not_eligible", "insurance_first", "eligible_once_paid", "missing_document",
    "ready", "submitted", "partly_received", "received",
]  # fmt: skip
ClaimStatus = Literal[
    "no_claim", "not_submitted", "submitted", "processed", "denied", "appealed"
]


SUMMED_STATUSES = {
    "balance_due": "Still to pay:",
    "check_before_paying": "Billed but worth checking before paying:",
    "overpaid": "Paid more than owed:",
    "ready": "Ready to reimburse:",
    "partly_received": "Left to reimburse:",
    "missing_document": "Waiting on a document to reimburse:",
}


class FindClaimsArgs(Args):
    person: str | None = None
    provider: str | None = Field(
        default=None, max_length=200, description="Part of the provider's name."
    )
    start: dt.date | None = Field(default=None, description="First date of service.")
    end: dt.date | None = Field(default=None, description="Last date of service.")
    claim_number: str | None = Field(default=None, max_length=50)
    claim_status: ClaimStatus | None = None
    payment_status: PaymentStatus | None = None
    reimbursement_status: ReimbursementStatus | None = None
    owed: int | None = Field(
        default=None, ge=0, le=100_000_000, description="What the patient owes, cents."
    )
    needs_action: bool = Field(
        default=False, description="Only claims whose next step isn't Nothing to do."
    )
    to_reimburse: bool = Field(
        default=False,
        description=(
            "Only claims with money paid out of pocket left to reimburse "
            "(reimbursement_status ready or partly_received), with their total."
        ),
    )
    limit: int = Field(default=25, ge=1, le=100)


async def find_claims(ctx: ReadContext, args: FindClaimsArgs) -> dict[str, Any]:
    """Claims in the Log, newest first, with where each stands and its next step."""
    person = _person(ctx.entity, args.person)
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    expenses = await repo.expenses(ctx.session, ctx.entity.id, args.claim_number or "")
    provider = (args.provider or "").strip().lower()
    found = []
    for e in expenses:
        if person and e.patient != person:
            continue
        if provider and provider not in e.provider.lower():
            continue
        if (args.start and e.date < args.start) or (args.end and e.date > args.end):
            continue
        record = claim_record(e, all_plans)
        if any(
            wanted is not None and record[field] != wanted
            for field, wanted in (
                ("claim_status", args.claim_status),
                ("payment_status", args.payment_status),
                ("reimbursement_status", args.reimbursement_status),
                ("owed", args.owed),
            )
        ):
            continue
        if args.needs_action and record["next_step"] == NOTHING_TO_DO:
            continue
        if args.to_reimburse and record["reimbursement_status"] not in (
            "ready",
            "partly_received",
        ):
            continue
        found.append(record)
    out: dict[str, Any] = {"matched": len(found), "claims": found[: args.limit]}
    # status_amount means one thing within one status, so it sums only then.
    status = args.payment_status or args.reimbursement_status
    if args.to_reimburse and not status:
        status = "partly_received"  # same wording: what is left to reimburse
    if status in SUMMED_STATUSES:
        out["total_status_amount"] = sum(c["status_amount"] or 0 for c in found)
        out["facts"] = [
            f"{SUMMED_STATUSES[status]} {money(out['total_status_amount'])} in "
            f"total over {len(found)} claim(s)."
        ]
    return out


class IdArgs(Args):
    id: uuid.UUID


async def read_claim(ctx: ReadContext, args: IdArgs) -> dict[str, Any]:
    """One claim in full, with why the patient owes what they owe."""
    e = await repo.expense(ctx.session, ctx.entity.id, args.id)
    if e is None:
        raise NotFoundError()
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    stage = claim_stage(e, all_plans)
    claim = e.claim
    suggested = []
    if e.visit_id is None:
        visits = {v.id: v for v in await repo.visits(ctx.session, ctx.entity.id)}
        facts = {vid: ledger.visit_facts(v) for vid, v in visits.items()}
        suggested = [
            visit_record(visits[vid], all_plans)
            for vid in lifecycle.suggest_visits(ledger.claim_ref(e), facts)
        ]
    return {
        "claim": {
            **claim_record(e, all_plans),
            # Not linked to a visit yet: Amicus's best matches, nearest date first.
            "suggested_visits": suggested,
            "note": e.note,
            "qualified_medical_expense": e.qualified_medical_expense,
            "filed_by": claim.filed_by if claim else None,
            "submitted_on": claim.submitted_on if claim else None,
            "processed_on": claim.processed_on if claim else None,
            "denial_reason": claim.denial_reason if claim else "",
            "service_lines": [
                {
                    "code": s.code,
                    "modifiers": s.modifiers,
                    "revenue_code": s.revenue_code,
                    "diagnosis_codes": s.diagnosis_codes,
                    "place_of_service": s.place_of_service,
                    "description": s.description,
                    "date": s.date,
                    "units": s.units,
                    "billed_amount": s.billed_amount,
                    "allowed_amount": s.allowed_amount,
                    "plan_paid": s.plan_paid,
                    "deductible_applied": s.deductible_applied,
                    "copayment": s.copayment,
                    "coinsurance": s.coinsurance,
                    "patient_responsibility": s.patient_responsibility,
                    # Each code in plain language, and what it can mean for the
                    # charge; CPT codes by range, since CPT text is licensed.
                    "codes": [x.record() for x in billing_codes.explain_line(s)],
                    "code_flags": billing_codes.line_flags(s),
                }
                for s in e.service_lines
            ],
            "code_flags": billing_codes.claim_flags(e.service_lines),
            "payments": [
                {
                    "date": a.payment.date,
                    "amount": a.amount,
                    "payment_method": a.payment.payment_method,
                    "proven": ledger.proven(a.payment),
                }
                for a in e.allocations
            ],
            "reimbursements": [
                {
                    "date": r.date,
                    "source": r.source,
                    "amount": r.amount,
                    "pending": r.pending,
                }
                for r in e.reimbursements
            ],
            "documents": [
                {"id": str(d.id), "type": d.type, "label": d.label, "pages": d.pages}
                for d in e.documents
            ],
        },
        "facts": explain_owed(e, stage),
    }


class FindVisitsArgs(Args):
    person: str | None = None
    start: dt.date | None = None
    end: dt.date | None = None
    status: (
        Literal[
            "upcoming",
            "no_claim_expected",
            "no_eob_yet",
            "waiting_for_eobs",
            "complete",
        ]
        | None
    ) = Field(
        default=None,
        description=(
            "upcoming: a future appointment with no claim yet. "
            "no_eob_yet: no claim has its EOB. waiting_for_eobs: some claims still "
            "lack an EOB, or all have one but another bill may still come until "
            "the visit is marked All claims in."
        ),
    )
    missing_eob: bool = Field(
        default=False, description="Only visits with a claim that has no EOB yet."
    )
    limit: int = Field(default=25, ge=1, le=100)


async def find_visits(ctx: ReadContext, args: FindVisitsArgs) -> dict[str, Any]:
    """Visits (one patient's care on one occasion) with their claims' totals."""
    person = _person(ctx.entity, args.person)
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    found = []
    for v in await repo.visits(ctx.session, ctx.entity.id):
        if person and v.patient != person:
            continue
        if (args.start and v.date < args.start) or (args.end and v.date > args.end):
            continue
        record = visit_record(v, all_plans)
        if args.status and record["status"] != args.status:
            continue
        if args.missing_eob and not (
            record["claims_without_eob"] or record["status"] == "no_eob_yet"
        ):
            continue
        found.append(record)
    out: dict[str, Any] = {"matched": len(found), "visits": found[: args.limit]}
    if args.status in ("no_eob_yet", "waiting_for_eobs") and not args.missing_eob:
        out["note"] = (
            "This status alone leaves out visits missing an EOB under the other "
            "status. For every visit still missing an EOB, search with missing_eob."
        )
    return out


async def read_visit(ctx: ReadContext, args: IdArgs) -> dict[str, Any]:
    """One visit with each of its claims."""
    v = await repo.visit(ctx.session, ctx.entity.id, args.id)
    if v is None:
        raise NotFoundError()
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    return {
        "visit": {
            **visit_record(v, all_plans),
            "note": v.note,
            "claims": [claim_record(c, all_plans) for c in v.claims],
        }
    }


class PlanArgs(Args):
    id: uuid.UUID | None = Field(
        default=None, description="Omit for every plan on the Entity."
    )


async def read_plans(ctx: ReadContext, args: PlanArgs) -> dict[str, Any]:
    """Plans with their cost sharing, limits, deadlines and FSA dates."""
    found = await plans.plans_of(ctx.session, ctx.entity.id)
    if args.id is not None:
        found = [p for p in found if p.id == args.id]
        if not found:
            raise NotFoundError()

    def strip(value: Any) -> Any:  # provenance quotes add nothing to an answer
        if isinstance(value, dict):
            return {k: strip(v) for k, v in value.items() if k != "provenance"}
        if isinstance(value, list):
            return [strip(v) for v in value]
        return value

    return {
        "plans": [
            {"kind": "plan", "label": plan_label(p), **strip(plans.plan_out(p))}
            for p in found
        ]
    }


class DocumentArgs(Args):
    id: uuid.UUID
    include_file: bool = Field(
        default=False, description="Also return the file itself, base64-encoded."
    )


async def read_document(ctx: ReadContext, args: DocumentArgs) -> dict[str, Any]:
    """A bill, receipt, EOB or plan document: what it is, which claim it backs,
    what was read from it (with quotes and pages), and optionally the file."""
    document = await ctx.session.scalar(
        select(Document).where(
            Document.id == args.id, Document.entity_id == ctx.entity.id
        )
    )
    if document is None:
        raise NotFoundError()
    proposals = await ctx.session.scalars(
        select(Proposal)
        .where(Proposal.document_id == document.id)
        .order_by(Proposal.id)
    )
    out: dict[str, Any] = {
        "kind": "document",
        "id": str(document.id),
        "label": document.label,
        "type": document.type,
        "content_type": document.content_type,
        "pages": document.pages,
        "size_bytes": document.size_bytes,
        "uploaded_on": document.created_at.date(),
        "claim_id": str(document.expense_id) if document.expense_id else None,
        "read_from_it": [
            {
                "proposal_id": str(p.id),
                "kind": p.kind,
                "status": p.status,
                "values": p.payload,
                "evidence": {
                    name: {"page": e.get("page"), "quote": e.get("quote")}
                    for name, e in (p.provenance or {}).items()
                },
            }
            for p in proposals
        ],
    }
    if args.include_file:
        if document.size_bytes is None or document.content_type is None:
            raise RejectionError("no_file", "This document has no stored file.")
        if document.size_bytes > settings.max_upload_bytes:
            raise RejectionError("file_too_large", "The file is too large to send.")
        data = await storage.read(ctx.session, document.id)
        out["file"] = {
            "content_type": document.content_type,
            "base64": base64.b64encode(data).decode(),
        }
    return {"document": out}


class ProposalsArgs(Args):
    status: Literal["proposed", "confirmed", "discarded"] = Field(
        default="proposed", description="proposed means waiting for the person."
    )
    limit: int = Field(default=20, ge=1, le=50)


async def list_proposals(ctx: ReadContext, args: ProposalsArgs) -> dict[str, Any]:
    """What Amicus read from uploaded documents, in the User's own conversations:
    by default the proposals still waiting for them to confirm, newest first."""
    rows = list(
        await ctx.session.execute(
            select(Proposal, Document)
            .join(Message, Message.id == Proposal.message_id)
            .join(Conversation, Conversation.id == Message.conversation_id)
            .outerjoin(Document, Document.id == Proposal.document_id)
            .where(
                Proposal.entity_id == ctx.entity.id,
                Proposal.status == args.status,
                Conversation.user_id == ctx.user.id,
            )
            .order_by(Message.created_at.desc())
        )
    )
    all_plans = await plans.plans_of(ctx.session, ctx.entity.id)
    out = []
    for proposal, document in rows[: args.limit]:
        claim = (
            await repo.expense(ctx.session, ctx.entity.id, proposal.expense_id)
            if proposal.expense_id
            else None
        )
        out.append(
            {
                "proposal_id": str(proposal.id),
                "proposal_kind": proposal.kind,
                "status": proposal.status,
                "values": proposal.payload,
                "document": {
                    "kind": "document",
                    "id": str(document.id),
                    "label": document.label,
                    "type": document.type,
                }
                if document
                else None,
                # For an update: the logged claim as it stands before confirming.
                "claim": claim_record(claim, all_plans) if claim else None,
            }
        )
    return {"matched": len(rows), "proposals": out}


async def list_providers(ctx: ReadContext, _: Args) -> dict[str, Any]:
    counts = await repo.claim_counts(ctx.session, ctx.entity.id)
    return {
        "providers": [
            {
                "kind": "provider",
                "id": str(p.id),
                "label": p.name,
                "provider_kind": p.kind,
                "claims": counts.get(p.id, 0),
            }
            for p in await repo.providers(ctx.session, ctx.entity.id)
        ]
    }


class PrepArgs(Args):
    visit_id: uuid.UUID | None = Field(
        default=None, description="A logged visit; omit to prepare for one not logged."
    )
    person: str | None = Field(default=None, description="Without visit_id: who.")
    date: dt.date | None = Field(default=None, description="Without visit_id: when.")
    provider: str | None = Field(
        default=None, max_length=200, description="Who the visit is with, by name."
    )
    category: Category | None = Field(
        default=None, description="The SBC row the care falls under."
    )
    price: int | None = Field(
        default=None, ge=0, le=100_000_000, description="The price in cents, if known."
    )
    self_pay: bool = Field(default=False, description="Paying without insurance.")


def _prep_facts(prep: visit_prep.Prep) -> list[str]:
    lines = [
        f"{s.title} ({s.status}): {' '.join([s.headline, *s.details])}"
        for s in prep.sections
    ]
    lines.append("Ask the provider's office: " + " | ".join(prep.ask_provider))
    if prep.ask_insurer:
        lines.append("Ask the insurer: " + " | ".join(prep.ask_insurer))
    lines.append("Bring: " + " | ".join(prep.bring))
    lines.append("Amicus can't know: " + " | ".join(prep.cant_know))
    return lines


async def prepare_for_visit(ctx: ReadContext, args: PrepArgs) -> dict[str, Any]:
    """The prep the Log shows for an upcoming visit, from services/visit_prep."""
    visit = None
    if args.visit_id is not None:
        visit = await repo.visit(ctx.session, ctx.entity.id, args.visit_id)
        if visit is None:
            raise NotFoundError()
    person = visit.patient if visit else _person(ctx.entity, args.person)
    on = visit.date if visit else args.date
    if person is None or on is None:
        raise RejectionError("visit_needed", "Give a visit_id, or a person and a date.")
    providers = await repo.providers(ctx.session, ctx.entity.id)
    provider = None
    if args.provider:
        provider = next(
            (p for p in providers if p.name.lower() == args.provider.strip().lower()),
            # Not on file: no claim can say its network status.
            Provider(name=args.provider.strip()),
        )
    elif visit is not None and visit.provider_id is not None:
        provider = next((p for p in providers if p.id == visit.provider_id), None)
    prep = await visit_prep.prepare(
        ctx.session,
        ctx.entity,
        patient=person,
        on=on,
        provider=provider,
        category=args.category or (visit.category if visit else None),
        self_pay=args.self_pay or (visit.no_claim_expected if visit else False),
        price=args.price,
    )
    return {
        "visit": (
            {"kind": "visit", "id": str(visit.id), "label": visit_label(visit)}
            if visit
            else None
        ),
        "plan": (
            {"kind": "plan", "id": str(prep.plan_id), "label": prep.plan}
            if prep.plan_id
            else None
        ),
        "provider": (
            {"kind": "provider", "id": str(provider.id), "label": provider.name}
            if provider is not None and provider.id is not None
            else None
        ),
        "category": prep.category,
        "network": prep.network,
        "estimate_total": prep.estimate_total,
        "deductible_remaining": prep.deductible_remaining,
        "oop_remaining": prep.oop_remaining,
        "facts": _prep_facts(prep),
    }


READ_TOOLS = [
    ReadTool(
        "plan_progress",
        "Deductible and out-of-pocket limit progress for each person under the plan "
        "covering them today, computed by Amicus. Use it for 'have I hit my "
        "deductible?' or 'how much is left?'.",
        PersonArgs,
        True,
        plan_progress,
    ),
    ReadTool(
        "estimate_cost",
        "What one service would cost a person under their plan today: deductible "
        "first when it applies, then the copayment or coinsurance, capped by the "
        "out-of-pocket limit. Computed by Amicus.",
        EstimateArgs,
        True,
        estimate_cost,
    ),
    ReadTool(
        "spending_totals",
        "Totals over a period from the Log (billed, plan paid, the patient's share, "
        "paid, reimbursed, net out of pocket), by person, category or month. "
        "Defaults to this calendar year. Use it for 'what did X's care cost this "
        "year?'. right_now gives, over all dates, the balance still to pay and what "
        "was paid out of pocket and is ready to reimburse: use it for 'what do I "
        "owe?' and 'what can I reimburse from my HSA?'.",
        TotalsArgs,
        True,
        spending_totals,
    ),
    ReadTool(
        "explain_term",
        "Defines a health insurance, EOB or HSA/FSA term from Amicus's glossary "
        "(CMS uniform glossary, IRS 969 and 502).",
        TermArgs,
        True,
        explain_term,
    ),
    ReadTool(
        "explain_billing_code",
        "Explains a billing code from a bill or EOB in plain language: CPT or "
        "HCPCS procedure codes, modifiers, revenue codes, ICD-10-CM diagnosis "
        "codes and place of service, with what each can mean for the charge "
        "and what to ask. CPT codes are explained by range, since CPT "
        "descriptions are licensed by the AMA.",
        CodeArgs,
        True,
        explain_billing_code,
    ),
    ReadTool(
        "find_claims",
        "Search claims (one provider's charge for a visit) by person, provider, "
        "dates, claim number, statuses or amount owed. Each has its claim, payment "
        "and reimbursement status and its next step. With payment_status "
        "balance_due or to_reimburse, it also returns their total, as the Log "
        "shows it.",
        FindClaimsArgs,
        False,
        find_claims,
    ),
    ReadTool(
        "read_claim",
        "One claim in full: service lines, payments, reimbursements, documents, and "
        "a step-by-step explanation of what the patient owes and why.",
        IdArgs,
        False,
        read_claim,
    ),
    ReadTool(
        "find_visits",
        "Search visits (one patient's care on one occasion), with how many of "
        "their claims have an EOB and their claims' totals. For 'which visits "
        "wait for an EOB', use missing_eob; waiting_for_eobs also covers visits "
        "whose EOBs are all in but aren't marked All claims in.",
        FindVisitsArgs,
        False,
        find_visits,
    ),
    ReadTool(
        "read_visit", "One visit with each of its claims.", IdArgs, False, read_visit
    ),
    ReadTool(
        "read_plans",
        "The Entity's plans: cost sharing per service, deductibles and "
        "out-of-pocket limits, filing and appeal deadlines, FSA dates.",
        PlanArgs,
        False,
        read_plans,
    ),
    ReadTool(
        "read_document",
        "One document (bill, receipt, EOB, SBC or EOC): its type, pages, the claim "
        "it backs, and the values read from it with their quotes and pages. "
        "include_file also returns the file.",
        DocumentArgs,
        False,
        read_document,
    ),
    ReadTool(
        "list_proposals",
        "What Amicus read from documents uploaded in chat (bills, receipts, EOBs, "
        "screenshots), by default those still waiting for the person to confirm, "
        "with the logged claim an update would change.",
        ProposalsArgs,
        False,
        list_proposals,
    ),
    ReadTool(
        "list_providers",
        "The providers on the Entity with how many claims each has.",
        Args,
        False,
        list_providers,
    ),
    ReadTool(
        "prepare_for_visit",
        "Before an upcoming visit: the provider's network status from past claims, "
        "what the plan's cost sharing and deductible progress suggest the person "
        "will owe, whether the SBC flags prior authorization, whether the plan "
        "type usually needs a referral, whether it may be no-cost preventive care, "
        "questions for the provider's office and the insurer, what to bring, and "
        "what Amicus can't know. Pass a visit_id, or a person and date for a visit "
        "not logged yet.",
        PrepArgs,
        False,
        prepare_for_visit,
    ),
]
BY_NAME = {t.name: t for t in READ_TOOLS}


async def call(tool: ReadTool, ctx: ReadContext, arguments: dict[str, Any]) -> Any:
    """Run one tool: validate its arguments (raising pydantic's ValidationError)
    and return its result as JSON-ready values, dates as ISO strings."""
    result = await tool.run(ctx, tool.input.model_validate(arguments))
    return to_jsonable_python(result)
