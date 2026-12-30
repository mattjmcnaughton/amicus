"""Chat: attach a document and confirm what the model proposes, or ask a question.

The model proposes; a person confirms. A document becomes an expense proposal (new
or an update to a logged expense) or a plan proposal, and nothing changes in the
Log or the plan until the person confirms. Questions about cost are answered
from figures the app computes (plan_math); the model only phrases them.
"""

import datetime as dt
import re
import time
import uuid
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import dtos
from amicus.models import (
    Claim,
    Conversation,
    Document,
    Entity,
    Expense,
    Message,
    Proposal,
    Reimbursement,
    User,
)
from amicus.repositories import ledger as repo
from amicus.services import keys, ledger, llm, plan_math, plans, storage
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.extraction_schema import ExtractedExpense
from amicus.services.rules import check_reimbursement, check_visit_amounts

log = structlog.get_logger()

# Fields an EOB or second document may update on a logged expense. What was
# paid and how stay as entered: an EOB's patient responsibility is what you
# owe, not a payment.
UPDATABLE = (
    "billed_amount",
    "allowed_amount",
    "plan_paid",
    "deductible_applied",
    "patient_responsibility",
    "network_status",
    "coverage",
    "category",
)
EXPENSE_FIELDS = (
    "date", "patient", "provider", "type", "category", "network_status", "coverage",
    "billed_amount", "allowed_amount", "plan_paid", "deductible_applied",
    "patient_responsibility", "amount_paid", "payment_method",
)  # fmt: skip
CATEGORY_WORDS = (
    (r"specialist|dermatolog|cardiolog|allerg", "specialist"),
    (r"primary care|family doctor|\bpcp\b|sick visit", "primary_care"),
    (r"preventive|annual physical|check-?up|screening", "preventive"),
    (r"therap|counsel|psychiatr|mental", "mental_health_outpatient"),
    (r"urgent care", "urgent_care"),
    (r"emergency|\ber\b", "emergency_room"),
    (r"\bmri\b|\bct\b|\bpet\b|imaging", "imaging"),
    (r"x-?ray|blood work|\blab", "diagnostic_test"),
    (r"surgery", "outpatient_surgery"),
    (r"generic", "rx_generic"),
    (r"brand", "rx_preferred_brand"),
    (r"ambulance", "ambulance"),
    (r"hospital", "hospital_stay"),
)
CATEGORY_LABELS = {
    "primary_care": "primary care visit",
    "specialist": "specialist visit",
    "preventive": "preventive visit",
    "mental_health_outpatient": "outpatient mental health visit",
    "urgent_care": "urgent care visit",
    "emergency_room": "emergency room visit",
    "imaging": "imaging scan",
    "diagnostic_test": "diagnostic test",
    "outpatient_surgery": "outpatient surgery",
    "rx_generic": "generic prescription",
    "rx_preferred_brand": "preferred brand prescription",
    "ambulance": "ambulance ride",
    "hospital_stay": "hospital stay",
}


def today() -> dt.date:
    """Today's date; tests replace it to ask about a fixed plan year."""
    return dt.date.today()


def money(cents: int | None) -> str:
    return "unknown" if cents is None else f"${cents / 100:,.2f}"


# --- Conversations ----------------------------------------------------------


async def _conversation(
    session: AsyncSession, entity: Entity, user: User, conversation_id: uuid.UUID
) -> Conversation:
    found = await session.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.entity_id == entity.id,
            Conversation.user_id == user.id,
        )
    )
    if found is None:
        raise NotFoundError()
    return found


async def list_conversations(
    session: AsyncSession, entity: Entity, user: User
) -> list[dict]:
    rows = await session.scalars(
        select(Conversation)
        .where(Conversation.entity_id == entity.id, Conversation.user_id == user.id)
        .order_by(Conversation.created_at.desc())
    )
    return [{"id": str(c.id), "title": c.title} for c in rows]


async def create_conversation(
    session: AsyncSession, entity: Entity, user: User
) -> dict:
    conversation = Conversation(
        entity_id=entity.id, user_id=user.id, title="New conversation"
    )
    session.add(conversation)
    await session.commit()
    return {"id": str(conversation.id), "title": conversation.title}


def proposal_out(p: Proposal) -> dict:
    return {
        "id": str(p.id),
        "kind": p.kind,
        "status": p.status,
        "expense_id": str(p.expense_id) if p.expense_id else None,
        "plan_id": str(p.plan_id) if p.plan_id else None,
        "document_id": str(p.document_id) if p.document_id else None,
        "payload": p.payload,
        "provenance": p.provenance,
    }


async def waiting_proposals(
    session: AsyncSession, entity: Entity, user: User
) -> list[dict]:
    """Proposals still waiting for a decision in the User's conversations."""
    rows = await session.execute(
        select(Proposal.id, Proposal.kind, Message.conversation_id)
        .join(Message, Message.id == Proposal.message_id)
        .join(Conversation, Conversation.id == Message.conversation_id)
        .where(
            Proposal.entity_id == entity.id,
            Proposal.status == "proposed",
            Conversation.user_id == user.id,
        )
        .order_by(Message.created_at)
    )
    return [
        {"id": str(pid), "kind": kind, "conversation_id": str(cid)}
        for pid, kind, cid in rows
    ]


async def conversation_out(
    session: AsyncSession, entity: Entity, user: User, conversation_id: uuid.UUID
) -> dict:
    conversation = await _conversation(session, entity, user, conversation_id)
    await session.refresh(conversation, ["messages"])
    ids = [m.id for m in conversation.messages]
    proposals = {
        p.message_id: p
        for p in await session.scalars(
            select(Proposal).where(Proposal.message_id.in_(ids))
        )
    }
    documents = {
        d.id: d
        for d in await session.scalars(
            select(Document).where(
                Document.id.in_(
                    [m.document_id for m in conversation.messages if m.document_id]
                )
            )
        )
    }
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "messages": [
            {
                "id": str(m.id),
                "role": m.role,
                "text": m.text,
                "document": _document_out(documents.get(m.document_id))
                if m.document_id
                else None,
                "proposal": proposal_out(proposals[m.id])
                if m.id in proposals
                else None,
            }
            for m in conversation.messages
        ],
    }


def _document_out(d: Document | None) -> dict | None:
    if d is None:
        return None
    return {"id": str(d.id), "type": d.type, "label": d.label, "pages": d.pages}


# --- Posting a message --------------------------------------------------------


async def post(
    session: AsyncSession,
    entity: Entity,
    user: User,
    conversation_id: uuid.UUID,
    text: str,
    upload: bytes | None,
) -> dict:
    conversation = await _conversation(session, entity, user, conversation_id)
    text = text.strip()[:4000]
    if not text and upload is None:
        raise RejectionError("empty_message", "Type a message or attach a file.")
    document = None
    if upload is not None:
        document = Document(
            id=uuid.uuid4(),
            entity_id=entity.id,
            type="other",
            label=f"doc-{uuid.uuid4().hex[:4].upper()}",
            uploaded_by=user.id,
        )
        session.add(document)
        await session.flush()
        stored = storage.save(session, document.id, upload)
        document.content_type = stored.content_type
        document.size_bytes = stored.size_bytes
        document.pages = stored.pages
        document.sha256 = stored.sha256
    if conversation.title == "New conversation":
        conversation.title = (text or "Document")[:60] if text else "Document"
    question = Message(
        conversation_id=conversation.id,
        role="user",
        text=text,
        document_id=document.id if document else None,
    )
    session.add(question)
    await session.flush()
    reply = Message(conversation_id=conversation.id, role="assistant", text="")
    session.add(reply)
    await session.flush()
    start = time.perf_counter()
    outcome = "answered"
    try:
        key = await keys.key_for(session, user)
        if document is not None and upload is not None:
            outcome = await _read_document(
                session, entity, document, upload, key, reply
            )
        else:
            reply.text = await llm.answer(
                key, text, await _facts(session, entity, text)
            )
    except RejectionError as error:
        outcome = error.code
        reply.text = error.message
    log.info(
        "chat_message",
        conversation_id=str(conversation.id),
        outcome=outcome,
        has_document=document is not None,
        ms=round((time.perf_counter() - start) * 1000),
    )
    await session.commit()
    return await conversation_out(session, entity, user, conversation.id)


async def _read_document(
    session: AsyncSession,
    entity: Entity,
    document: Document,
    data: bytes,
    key,
    reply: Message,
) -> str:
    assert document.content_type is not None
    extraction = await llm.extract(key, data, document.content_type)
    document.type = extraction.document_type
    document.label = f"{extraction.document_type}-{document.label[4:]}"
    reply.text = extraction.summary
    if extraction.plan is not None and extraction.document_type in ("sbc", "eoc"):
        plan = await plans.from_extraction(
            session, entity, document.id, extraction.plan
        )
        session.add(
            Proposal(
                entity_id=entity.id,
                message_id=reply.id,
                document_id=document.id,
                kind="plan",
                plan_id=plan.id,
                payload={},
                provenance={},
            )
        )
        reply.text += " Review the proposed plan, then confirm it."
        return "plan_proposed"
    if extraction.expense is not None:
        expense = await _match(session, entity, extraction.expense)
        found = extraction.expense
        payload = found.model_dump(mode="json", exclude={"evidence"}, exclude_none=True)
        session.add(
            Proposal(
                entity_id=entity.id,
                message_id=reply.id,
                document_id=document.id,
                kind="expense_update" if expense else "expense_new",
                expense_id=expense.id if expense else None,
                payload=payload,
                provenance=plans._provenance(found.evidence, document.id),
            )
        )
        reply.text += (
            f" It matches the {expense.date:%b %d} {expense.provider} expense "
            "in your Log."
            if expense
            else " Check the proposed expense before saving it."
        )
        return "visit_proposed"
    return "nothing_extracted"


async def _match(
    session: AsyncSession, entity: Entity, found: ExtractedExpense
) -> Expense | None:
    if not (found.date and found.patient and found.provider):
        return None
    word = found.provider.split()[0].lower()
    for expense in await repo.expenses(session, entity.id):
        if (
            expense.date == found.date
            and expense.patient.lower() == found.patient.lower()
            and word in expense.provider.lower()
        ):
            return expense
    return None


# --- Confirming ---------------------------------------------------------------


async def _proposal(
    session: AsyncSession, entity: Entity, proposal_id: uuid.UUID
) -> Proposal:
    found = await session.scalar(
        select(Proposal).where(
            Proposal.id == proposal_id, Proposal.entity_id == entity.id
        )
    )
    if found is None:
        raise NotFoundError()
    if found.status != "proposed":
        raise RejectionError(
            "already_decided", "This proposal was already decided.", 409
        )
    return found


async def confirm(
    session: AsyncSession, entity: Entity, proposal_id: uuid.UUID, edits: dict[str, Any]
) -> dict:
    proposal = await _proposal(session, entity, proposal_id)
    if proposal.kind == "plan":
        raise RejectionError("confirm_plan", "Confirm a plan from its review screen.")
    edits = {k: v for k, v in edits.items() if k in EXPENSE_FIELDS}
    values = {**proposal.payload, **edits}
    reimbursement = values.pop("reimbursement", None)
    claim = values.pop("claim", None)
    document = (
        await session.get(Document, proposal.document_id)
        if proposal.document_id
        else None
    )
    if proposal.kind == "expense_new":
        try:
            data = dtos.ExpenseIn.model_validate(
                {k: values.get(k) for k in EXPENSE_FIELDS if k in values}
            )
        except ValidationError as error:
            missing = sorted({str(e["loc"][0]) for e in error.errors()})
            raise RejectionError(
                "proposal_incomplete", "Fill in before saving: " + ", ".join(missing)
            ) from None
        # Links the one visit with the same patient and date; with only near
        # matches it waits in Needs a visit, and with none it starts a visit.
        expense = await ledger.build_expense(session, entity, data, "match")
        await session.refresh(expense, ["documents", "reimbursements"])
    else:
        expense = (
            await repo.expense(session, entity.id, proposal.expense_id, lock=True)
            if proposal.expense_id
            else None
        )
        if expense is None:
            raise NotFoundError()
        for name in UPDATABLE:
            if values.get(name) is not None:
                setattr(expense, name, values[name])
        check_visit_amounts(
            expense.payment_method,
            expense.amount_paid,
            sum(r.amount for r in expense.reimbursements),
        )
    if reimbursement:
        check_reimbursement(
            expense.payment_method,
            expense.amount_paid,
            sum(r.amount for r in expense.reimbursements),
            reimbursement["amount"],
        )
        expense.reimbursements.append(
            Reimbursement(
                date=dt.date.today(),
                source=reimbursement["source"],
                amount=reimbursement["amount"],
                pending=reimbursement.get("pending", True),
            )
        )
    if document is not None:
        document.expense_id = expense.id
    if claim or (document is not None and document.type == "eob"):
        # An EOB means the plan processed (adjudicated) the claim.
        await session.refresh(expense, ["claim"])
        found = claim or {}
        record = expense.claim or Claim(status="processed")
        record.status = found.get("status", "processed")
        record.claim_number = found.get("claim_number") or record.claim_number or ""
        if found.get("processed_on"):
            record.processed_on = dt.date.fromisoformat(found["processed_on"])
        record.denial_reason = found.get("denial_reason") or ""
        expense.claim = record
    provenance = {}
    for name, entry in (proposal.provenance or {}).items():
        provenance[name] = {
            **entry,
            "status": "edited" if name in edits else "confirmed",
        }
    typed = {"document_id": None, "page": None, "quote": "", "confidence": 1.0}
    for name in edits:
        provenance.setdefault(name, {**typed, "status": "edited"})
    proposal.provenance = provenance
    proposal.payload = {**proposal.payload, **edits}
    proposal.status = "confirmed"
    proposal.expense_id = expense.id
    await session.commit()
    return proposal_out(proposal)


async def discard(
    session: AsyncSession, entity: Entity, proposal_id: uuid.UUID
) -> dict:
    proposal = await _proposal(session, entity, proposal_id)
    proposal.status = "discarded"
    if proposal.kind == "plan" and proposal.plan_id:
        plan = await session.get(plans.Plan, proposal.plan_id)
        if plan is not None and plan.status == "proposed":
            await session.delete(plan)
    await session.commit()
    return proposal_out(proposal)


# --- Questions ----------------------------------------------------------------


def _category(question: str) -> str | None:
    lowered = question.lower()
    for pattern, category in CATEGORY_WORDS:
        if re.search(pattern, lowered):
            return category
    return None


async def _facts(session: AsyncSession, entity: Entity, question: str) -> str:
    """The figures a reply may use, computed here so the model never does math."""
    lowered = question.lower()
    people = [
        p for p in entity.people if re.search(rf"\b{re.escape(p.lower())}\b", lowered)
    ]
    on = today()
    all_plans = await plans.plans_of(session, entity.id)
    expenses = await repo.expenses(session, entity.id)
    targets = people or list(entity.people)
    lines: list[str] = []
    shown: set[uuid.UUID] = set()
    for person in targets:
        plan = plans.confirmed_for(all_plans, person, on)
        if plan is None:
            lines.append(
                f"No confirmed plan covers {person} today. Upload the plan's "
                "Summary of Benefits and Coverage in chat and confirm it."
            )
            continue
        if plan.id not in shown:
            shown.add(plan.id)
            lines.append(
                f"Plan: {plan.payer} {plan.name}, "
                f"{plan.coverage_period_start} to {plan.coverage_period_end}, "
                f"covering {', '.join(plan.covered_members)}."
            )
        facts = plans.plan_visits(plan, expenses)
        remaining: dict[tuple[str, str], int | None] = {}
        for limit in plans.limits(plan):
            p = plan_math.progress(limit, plan.covered_members, facts)
            mine = p.people[person]
            remaining[(limit.tier, limit.kind)] = mine.remaining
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
                    f" {mine.unknown_visits} expense(s) have no figure yet,"
                    " so this may be low."
                )
            lines.append(line)
        category = _category(question)
        if category:
            tier = (
                "out"
                if "out of network" in lowered or "out-of-network" in lowered
                else "in"
            )
            share = next(
                (
                    c
                    for c in plan.cost_shares
                    if c.category == category and c.tier == tier
                ),
                None,
            )
            label = CATEGORY_LABELS.get(category, category.replace("_", " "))
            where = "in network" if tier == "in" else "out of network"
            if share is None:
                lines.append(
                    f"The plan's cost sharing for a {label} {where} is not known."
                )
            else:
                price = re.search(r"\$([\d,]+(?:\.\d\d)?)", question)
                amount = (
                    round(float(price.group(1).replace(",", "")) * 100)
                    if price
                    else None
                )
                e = plan_math.estimate(
                    plan_math.Share(
                        share.copayment,
                        share.coinsurance_pct,
                        share.deductible_applies,
                        share.excluded,
                    ),
                    amount,
                    remaining.get((tier, "deductible")),
                    remaining.get((tier, "oop_limit")),
                )
                if e.total is None:
                    lines.append(
                        f"Estimate for {person}'s {label} {where}: needs the price. "
                        + " ".join(e.notes)
                    )
                else:
                    detail = []
                    if e.deductible_part:
                        detail.append(
                            f"{money(e.deductible_part)} toward the deductible"
                        )
                    if share.copayment is not None:
                        detail.append(f"a {money(share.copayment)} copayment")
                    elif share.coinsurance_pct is not None:
                        detail.append(f"{share.coinsurance_pct}% coinsurance")
                    lines.append(
                        f"Estimate for {person}'s {label} {where}: "
                        f"about {money(e.total)} "
                        f"({', '.join(detail) or 'no cost sharing'})."
                        + (
                            " Capped by the out-of-pocket limit."
                            if e.capped_by_oop
                            else ""
                        )
                        + (
                            " Preauthorization is required."
                            if share.preauthorization
                            else ""
                        )
                        + (" " + " ".join(e.notes) if e.notes else "")
                    )
        if people:
            break
    return "\n".join(lines) or "There is nothing in Amicus yet to answer that."
