"""Plans from extracted documents: propose, edit, confirm; and derived coverage.

A plan the model proposes is stored with status proposed and provenance on
every field. Only confirmed plans count: they cover named people on the Entity
for the plan year, and their deductible and out-of-pocket progress is derived
from logged visits.
"""

import datetime as dt
import uuid
from typing import Any

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.models import (
    Accumulator,
    CostShare,
    Entity,
    NetworkTier,
    Plan,
    PlanDeadline,
    Visit,
)
from amicus.services import plan_math
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.extraction_schema import (
    Evidenced,
    ExtractedAccumulator,
    ExtractedCostShare,
    ExtractedDeadline,
    ExtractedPlan,
)

PLAN_FIELDS = (
    "payer",
    "name",
    "plan_type",
    "hsa_eligible",
    "coverage_tier",
    "year_start",
    "year_end",
    "covered_people",
    "group_number",
    "oon_basis",
    "oon_basis_pct",
    "balance_billing_note",
)
CHILD = {
    "accumulator": (Accumulator, ExtractedAccumulator, ("amount", "family_rule")),
    "cost_share": (
        CostShare,
        ExtractedCostShare,
        (
            "copay",
            "coinsurance_pct",
            "deductible_applies",
            "prior_auth",
            "not_covered",
            "note",
        ),
    ),
    "deadline": (PlanDeadline, ExtractedDeadline, ("window_days", "note")),
}
TIER_LABELS = {"in": "In-network", "out": "Out-of-network", "preferred": "Preferred"}
UNKNOWN = (None, "", "unknown", [])


def _provenance(evidence: Evidenced, document_id: uuid.UUID | None) -> dict:
    return {
        name: {
            "document_id": str(document_id) if document_id else None,
            "page": e.page,
            "quote": e.quote,
            "confidence": e.confidence,
            "status": "proposed",
        }
        for name, e in evidence.items()
    }


async def plans_of(session: AsyncSession, entity_id: uuid.UUID) -> list[Plan]:
    rows = await session.scalars(
        select(Plan).where(Plan.entity_id == entity_id).order_by(Plan.year_start.desc())
    )
    return list(rows)


async def plan_of(
    session: AsyncSession, entity_id: uuid.UUID, plan_id: uuid.UUID
) -> Plan:
    plan = await session.scalar(
        select(Plan).where(Plan.entity_id == entity_id, Plan.id == plan_id)
    )
    if plan is None:
        raise NotFoundError()
    return plan


async def from_extraction(
    session: AsyncSession, entity: Entity, document_id: uuid.UUID, found: ExtractedPlan
) -> Plan:
    """Propose a plan, or merge a second document (an EOC after an SBC) into the
    matching one. Merged-in facts send the plan back to proposed for review."""
    plan = None
    for candidate in await plans_of(session, entity.id):
        if (found.group_number and candidate.group_number == found.group_number) or (
            found.name
            and candidate.name == found.name
            and candidate.payer == found.payer
        ):
            plan = candidate
            break
    if plan is None:
        plan = Plan(entity_id=entity.id, document_id=document_id, provenance={})
        session.add(plan)
    provenance = dict(plan.provenance or {})
    new = _provenance(found.evidence, document_id)
    for name in PLAN_FIELDS:
        value = getattr(found, name)
        current = getattr(plan, name, None)
        if value in UNKNOWN or (
            current not in UNKNOWN and not (name == "plan_type" and current == "other")
        ):
            continue
        setattr(plan, name, value)
        if name in new:
            provenance[name] = new[name]
    plan.provenance = provenance
    plan.status = "proposed"
    existing = {
        "accumulator": {(a.tier, a.kind, a.scope) for a in plan.accumulators},
        "cost_share": {(c.tier, c.category) for c in plan.cost_shares},
        "deadline": {d.kind for d in plan.deadlines},
    }
    for a in found.accumulators:
        if (a.tier, a.kind, a.scope) not in existing["accumulator"]:
            plan.accumulators.append(
                Accumulator(
                    **a.model_dump(exclude={"evidence"}),
                    provenance=_provenance(a.evidence, document_id),
                )
            )
    for c in found.cost_shares:
        if (c.tier, c.category) not in existing["cost_share"]:
            plan.cost_shares.append(
                CostShare(
                    **c.model_dump(exclude={"evidence"}),
                    provenance=_provenance(c.evidence, document_id),
                )
            )
    for d in found.deadlines:
        if d.kind not in existing["deadline"]:
            plan.deadlines.append(
                PlanDeadline(
                    **d.model_dump(exclude={"evidence"}),
                    provenance=_provenance(d.evidence, document_id),
                )
            )
    tiers = {t.key for t in plan.tiers}
    for key in sorted(
        {a.tier for a in plan.accumulators} | {c.tier for c in plan.cost_shares}
    ):
        if key not in tiers:
            plan.tiers.append(NetworkTier(key=key, label=TIER_LABELS[key]))
    await session.flush()
    return plan


def _mark(provenance: dict | None, field: str, status: str) -> dict:
    out = dict(provenance or {})
    entry = dict(
        out.get(field)
        or {"document_id": None, "page": None, "quote": "", "confidence": 1.0}
    )
    entry["status"] = status
    out[field] = entry
    return out


def _confirm_all(provenance: dict | None) -> dict:
    return {
        k: {
            **v,
            "status": "confirmed" if v.get("status") == "proposed" else v.get("status"),
        }
        for k, v in (provenance or {}).items()
    }


async def edit(
    session: AsyncSession,
    entity: Entity,
    plan_id: uuid.UUID,
    target: str,
    target_id: uuid.UUID | None,
    field: str,
    value: Any,
) -> Plan:
    plan = await plan_of(session, entity.id, plan_id)
    if target == "plan":
        if field not in PLAN_FIELDS:
            raise RejectionError("field_not_editable", "That field cannot be edited.")
        row, schema = plan, ExtractedPlan
    elif target in CHILD:
        model, schema, fields = CHILD[target]
        if field not in fields:
            raise RejectionError("field_not_editable", "That field cannot be edited.")
        rows = {"accumulator": plan.accumulators, "cost_share": plan.cost_shares,
                "deadline": plan.deadlines}[target]  # fmt: skip
        row = next((r for r in rows if r.id == target_id), None)
        if row is None or not isinstance(row, model):
            raise NotFoundError()
    else:
        raise RejectionError("field_not_editable", "That field cannot be edited.")
    try:
        annotation: Any = schema.model_fields[field].annotation
        coerced = TypeAdapter(annotation).validate_python(value)
    except ValidationError:
        raise RejectionError("invalid_value", "That value is not valid here.") from None
    if field == "covered_people":
        unknown = [p for p in coerced if p not in entity.people]
        if unknown:
            raise RejectionError(
                "unknown_people", "Covered people must be people on this Entity."
            )
    setattr(row, field, coerced)
    # Children carry one provenance entry for their figures; edits mark it.
    key = field if target == "plan" else next(iter(row.provenance or {}), field)
    row.provenance = _mark(row.provenance, key, "edited")
    await session.commit()
    return plan


async def confirm(session: AsyncSession, entity: Entity, plan_id: uuid.UUID) -> Plan:
    plan = await plan_of(session, entity.id, plan_id)
    missing = [
        label
        for label, ok in (
            ("plan year", plan.year_start and plan.year_end),
            ("people it covers", plan.covered_people),
        )
        if not ok
    ]
    if missing:
        raise RejectionError(
            "plan_incomplete",
            "Add the " + " and the ".join(missing) + " before confirming.",
        )
    if any(p not in entity.people for p in plan.covered_people):
        raise RejectionError(
            "unknown_people", "Covered people must be people on this Entity."
        )
    plan.status = "confirmed"
    plan.provenance = _confirm_all(plan.provenance)
    for row in (*plan.accumulators, *plan.cost_shares, *plan.deadlines):
        row.provenance = _confirm_all(row.provenance)
    await session.commit()
    return plan


async def discard(session: AsyncSession, entity: Entity, plan_id: uuid.UUID) -> None:
    plan = await plan_of(session, entity.id, plan_id)
    await session.delete(plan)
    await session.commit()


def plan_out(plan: Plan) -> dict:
    def row(r, fields: tuple[str, ...]) -> dict:
        return {
            "id": str(r.id),
            **{f: getattr(r, f) for f in fields},
            "provenance": r.provenance,
        }

    return {
        "id": str(plan.id),
        "status": plan.status,
        "document_id": str(plan.document_id) if plan.document_id else None,
        **{f: getattr(plan, f) for f in PLAN_FIELDS},
        "provenance": plan.provenance,
        "tiers": [{"key": t.key, "label": t.label} for t in plan.tiers],
        "accumulators": [
            row(a, ("tier", "kind", "scope", "amount", "family_rule"))
            for a in sorted(plan.accumulators, key=lambda a: (a.tier, a.kind, a.scope))
        ],
        "cost_shares": [
            row(
                c,
                (
                    "tier",
                    "category",
                    "copay",
                    "coinsurance_pct",
                    "deductible_applies",
                    "prior_auth",
                    "not_covered",
                    "note",
                ),
            )  # fmt: skip
            for c in plan.cost_shares
        ],
        "deadlines": [row(d, ("kind", "window_days", "note")) for d in plan.deadlines],
    }


# --- Derived coverage -------------------------------------------------------


def _facts(v: Visit) -> plan_math.VisitFacts:
    return plan_math.VisitFacts(
        v.person,
        v.date,
        v.network,
        v.you_paid,
        v.insurance_paid,
        v.allowed,
        v.deductible_applied,
    )


def limits(plan: Plan) -> list[plan_math.Limit]:
    out = []
    for tier in ("in", "out"):
        for kind in ("deductible", "oop_max"):
            rows = {
                a.scope: a
                for a in plan.accumulators
                if a.tier == tier and a.kind == kind
            }
            if not rows:
                continue
            fam = rows.get("family")
            out.append(
                plan_math.Limit(
                    tier,
                    kind,
                    rows["individual"].amount if "individual" in rows else None,
                    fam.amount if fam else None,
                    fam.family_rule if fam else None,
                )
            )
    return out


def plan_visits(plan: Plan, visits: list[Visit]) -> list[plan_math.VisitFacts]:
    return [
        _facts(v)
        for v in visits
        if plan_math.covers(
            plan.covered_people, plan.year_start, plan.year_end, v.person, v.date
        )
    ]


def coverage_out(plan: Plan, visits: list[Visit]) -> dict:
    facts = plan_visits(plan, visits)
    return {
        "plan_id": str(plan.id),
        "name": plan.name,
        "payer": plan.payer,
        "year_start": plan.year_start,
        "year_end": plan.year_end,
        "covered_people": plan.covered_people,
        "progress": [
            {
                "tier": p.tier,
                "kind": p.kind,
                "individual": p.individual,
                "family": p.family,
                "family_rule": p.family_rule,
                "family_applied": p.family_applied,
                "family_remaining": p.family_remaining,
                "family_unknown_visits": p.family_unknown_visits,
                "people": {
                    name: vars(person)
                    for name, person in p.people.items()
                    if name in plan.covered_people
                },
            }
            for p in (
                plan_math.progress(limit, plan.covered_people, facts)
                for limit in limits(plan)
            )
        ],
    }


def confirmed_for(plans: list[Plan], person: str, on: dt.date) -> Plan | None:
    for plan in plans:
        if plan.status == "confirmed" and plan_math.covers(
            plan.covered_people, plan.year_start, plan.year_end, person, on
        ):
            return plan
    return None
