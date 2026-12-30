"""Chat: attach a document and confirm what the model proposes, or ask a question.

The model proposes; a person confirms. A document becomes an expense proposal (new
or an update to a logged expense) or a plan proposal, and nothing changes in the
Log or the plan until the person confirms. Questions go to the assistant, which
reads the Entity through the shared read tools under its chat access.
"""

import datetime as dt
import time
import uuid
from typing import Any

import structlog
from pydantic import ValidationError
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit, dtos
from amicus.models import (
    Claim,
    Conversation,
    Document,
    DocumentPage,
    Entity,
    Expense,
    Message,
    Payment,
    PaymentAllocation,
    Plan,
    Proposal,
    Provider,
    Reimbursement,
    ServiceLine,
    User,
)
from amicus.repositories import ledger as repo
from amicus.services import (
    assistant,
    keys,
    ledger,
    llm,
    pdf_pages,
    plans,
    storage,
    visits,
)
from amicus.services.errors import NotFoundError, RejectionError
from amicus.services.extraction_schema import ExtractedExpense
from amicus.services.rules import check_reimbursement, check_visit_amounts

log = structlog.get_logger()

# Fields an EOB or second document may update on a logged expense. What was
# paid and how stay as entered: an EOB's patient responsibility is what you
# owe, not a payment. A receipt records a payment instead (see confirm).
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
VISIT_DOCUMENTS = ("appointment", "visit_summary")
# What a person may correct on a visit proposal before confirming it.
VISIT_FIELDS = ("date", "patient", "summary", "note", "category", "provider")

# How a reply names a document whose summary came back empty.
DOCUMENT_NAMES = {
    "eob": "Explanation of Benefits",
    "bill": "bill",
    "receipt": "receipt",
    "sbc": "Summary of Benefits and Coverage",
    "eoc": "Evidence of Coverage",
    "appointment": "appointment confirmation",
    "visit_summary": "visit summary",
}

# What each field is called on the proposal card, for messages a person reads.
FIELD_LABELS = {
    "date": "Date of service",
    "patient": "Patient",
    "provider": "Provider",
    "type": "Service",
    "category": "Category",
    "network_status": "Network",
    "coverage": "Coverage",
    "billed_amount": "Billed amount",
    "allowed_amount": "Allowed amount",
    "plan_paid": "Plan paid",
    "deductible_applied": "Applied to deductible",
    "patient_responsibility": "Patient responsibility",
    "amount_paid": "Amount paid",
    "payment_method": "Payment method",
}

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
        "visit_id": str(p.visit_id) if p.visit_id else None,
        "document_id": str(p.document_id) if p.document_id else None,
        "payload": p.payload,
        "provenance": p.provenance,
        "duplicate": p.duplicate,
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
        .order_by(Message.created_at, Proposal.position)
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
    proposals: dict[uuid.UUID, list[dict]] = {}
    for p in await session.scalars(
        select(Proposal).where(Proposal.message_id.in_(ids)).order_by(Proposal.position)
    ):
        proposals.setdefault(p.message_id, []).append(proposal_out(p))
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
    extras = await assistant.annotate(session, entity, conversation.messages)
    return {
        "id": str(conversation.id),
        "title": conversation.title,
        "messages": [
            {
                **extras[m.id],
                "id": str(m.id),
                "role": m.role,
                "text": m.text,
                "thought_harder": m.thought_harder,
                # The queries this answer sent to the web, shown under it.
                "web_searches": (m.web_search or {}).get("queries", []),
                "document": _document_out(documents.get(m.document_id))
                if m.document_id
                else None,
                # Every proposal the reply made (an EOB's claims, in order);
                # `proposal` is the first, for clients that show one.
                "proposals": proposals.get(m.id, []),
                "proposal": proposals[m.id][0] if m.id in proposals else None,
            }
            for m in conversation.messages
        ],
    }


def _document_out(d: Document | None) -> dict | None:
    if d is None:
        return None
    return {"id": str(d.id), "type": d.type, "label": d.label, "pages": d.pages}


# --- Posting a message --------------------------------------------------------


MAX_FILES = 10


async def post(
    session: AsyncSession,
    entity: Entity,
    user: User,
    conversation_id: uuid.UUID,
    text: str,
    uploads: list[bytes] | None = None,
    think_harder: bool = False,
) -> dict:
    """Adds a message, with up to MAX_FILES documents, and the replies to it.

    A question gets one user message and one reply. Each attached file becomes
    its own Document, read on its own: the first file goes on the user message
    with the typed text, each further file on its own user message with no
    text, and every one is followed by the assistant reply carrying that
    document's proposals: one per claim an EOB lists, else at most one. So each
    message has at most one `document`, a reply has its `proposals` (and
    `proposal`, the first), and a several-file upload is a run of (document,
    reply) pairs. The response is conversation_out plus `proposals`: those this
    post made, in upload order. All files are checked before any is read; one
    refused file refuses the whole message. `think_harder` answers a question
    with the stronger model (settings.think_harder_model); documents are always
    read by the default model.
    """
    conversation = await _conversation(session, entity, user, conversation_id)
    text = text.strip()[:4000]
    uploads = uploads or []
    if not text and not uploads:
        raise RejectionError("empty_message", "Type a message or attach a file.")
    if len(uploads) > MAX_FILES:
        raise RejectionError(
            "too_many_files", f"Attach up to {MAX_FILES} files at a time."
        )
    documents: list[tuple[Document, bytes, bytes, list[str]]] = []
    for upload in uploads:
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
        # Each PDF page's own text layer, read locally, kept sealed.
        for page, page_text in enumerate(stored.page_texts, 1):
            session.add(
                DocumentPage(
                    document_id=document.id,
                    page=page,
                    text=page_text,
                    has_text=pdf_pages.has_text(page_text),
                )
            )
        documents.append((document, stored.data, upload, list(stored.page_texts)))
    if conversation.title == "New conversation":
        conversation.title = (text or "Document")[:60] if text else "Document"
    start = time.perf_counter()
    outcomes: list[str] = []
    replies: list[Message] = []
    for n, item in enumerate(documents or [None]):
        question = Message(
            conversation_id=conversation.id,
            role="user",
            text=text if n == 0 else "",
            document_id=item[0].id if item else None,
        )
        session.add(question)
        await session.flush()
        reply = Message(conversation_id=conversation.id, role="assistant", text="")
        session.add(reply)
        await session.flush()
        replies.append(reply)
        outcome = "answered"
        try:
            key = await keys.key_for(session, user)
            if item is not None:
                document, stored_data, original, texts = item
                # What the model reads from the document is chat's doing.
                async with audit.acting(session, audit.chat(user.id)):
                    outcome = await _read_document(
                        session,
                        entity,
                        document,
                        stored_data,
                        key,
                        reply,
                        original,
                        texts,
                    )
            else:
                answered = await assistant.answer(
                    session,
                    entity,
                    user,
                    [
                        m
                        for m in conversation.messages
                        if m.id not in (question.id, reply.id)
                    ],
                    text,
                    key,
                    think_harder=think_harder,
                )
                reply.thought_harder = think_harder
                reply.text = answered.text
                reply.citations = answered.citations
                reply.access_needed = answered.access_needed
                reply.web_search = answered.web
                async with audit.acting(session, audit.chat(user.id)):
                    for payload in answered.visits:
                        await propose_visit(session, entity, reply, payload, {})
        except RejectionError as error:
            outcome = error.code
            reply.text = error.message
        outcomes.append(outcome)
    log.info(
        "chat_message",
        conversation_id=str(conversation.id),
        outcome=outcomes[0] if len(outcomes) == 1 else "documents",
        outcomes=outcomes,
        has_document=bool(documents),
        documents=len(documents),
        think_harder=think_harder and not documents,
        ms=round((time.perf_counter() - start) * 1000),
    )
    await session.commit()
    out = await conversation_out(session, entity, user, conversation.id)
    reply_ids = {str(r.id) for r in replies}
    out["proposals"] = [
        p for m in out["messages"] if m["id"] in reply_ids for p in m["proposals"]
    ]
    return out


async def _read_document(
    session: AsyncSession,
    entity: Entity,
    document: Document,
    data: bytes,
    key,
    reply: Message,
    original: bytes,
    texts: list[str],
) -> str:
    assert document.content_type is not None
    known = await _confirmed_plan_from_same_file(session, document)
    if known is not None:
        # The same plan document again: nothing to read, so no model call.
        plan_id, kind = known
        document.type = kind
        document.label = f"{kind}-{document.label[4:]}"
        reply.text = "This plan is already confirmed."
        session.add(
            Proposal(
                entity_id=entity.id,
                message_id=reply.id,
                document_id=document.id,
                kind="plan",
                plan_id=plan_id,
                payload={},
                provenance={},
                status="confirmed",
            )
        )
        return "plan_already_confirmed"
    extraction = await llm.extract(
        key, data, document.content_type, original, texts or None
    )
    document.type = extraction.document_type
    document.label = f"{extraction.document_type}-{document.label[4:]}"
    # A model may leave the summary empty; the reply still says what it read.
    reply.text = extraction.summary.strip() or (
        f"I read this {DOCUMENT_NAMES.get(extraction.document_type, 'document')}."
    )
    # Documents name people as they print them ("Robin", "ROBIN EXAMPLE"); the
    # proposal uses the Entity's own names so it can be confirmed as read.
    if extraction.plan is not None:
        known = (_person(entity.people, n) for n in extraction.plan.covered_members)
        extraction.plan.covered_members = list(dict.fromkeys(filter(None, known)))
    for found in extraction.expenses:
        if found.patient:
            found.patient = _person(entity.people, found.patient) or found.patient
    if extraction.plan is not None and extraction.document_type in ("sbc", "eoc"):
        plan = await plans.from_extraction(
            session, entity, document.id, extraction.plan
        )
        unchanged = plan.status == "confirmed"
        session.add(
            Proposal(
                entity_id=entity.id,
                message_id=reply.id,
                document_id=document.id,
                kind="plan",
                plan_id=plan.id,
                payload={},
                provenance={},
                status="confirmed" if unchanged else "proposed",
            )
        )
        if unchanged:
            reply.text += " It adds nothing new to your confirmed plan."
            return "plan_unchanged"
        reply.text += " Review the proposed plan, then confirm it."
        return "plan_proposed"
    if extraction.visit is not None and extraction.document_type in VISIT_DOCUMENTS:
        found_visit = extraction.visit
        if found_visit.date or found_visit.patient or found_visit.provider:
            await propose_visit(
                session,
                entity,
                reply,
                found_visit.model_dump(
                    mode="json", exclude={"evidence"}, exclude_none=True
                ),
                plans._provenance(found_visit.evidence, document.id),
                document_id=document.id,
                duplicate=await _same_file(session, document),
            )
            reply.text += " Check the proposed visit before saving it."
            return "visit_new_proposed"
    # An entry with no date, person, provider or amount gives nothing to check
    # or confirm, only an empty card; a model may return one for a page it
    # could not read.
    extraction.expenses = [e for e in extraction.expenses if _has_facts(e)]
    if not extraction.expenses:
        if extraction.document_type not in ("sbc", "eoc", "other"):
            reply.text += (
                " I couldn't read any claim details from it, so nothing is proposed."
            )
        return "nothing_extracted"
    matched = []
    same_file = await _same_file(session, document)
    repeats = 0
    for position, found in enumerate(extraction.expenses):
        expense = await _match(session, entity, found)
        matched.append((found, expense))
        number = found.claim.claim_number if found.claim else None
        # The claim number first: it names this claim's own logged expense,
        # while the same file names whichever claim kept the first copy.
        duplicate = (
            await _same_claim_number(session, entity, number) if number else None
        ) or same_file
        repeats += duplicate is not None
        payload = _payload(found)
        if found.provider:
            payload |= await _provider_match(
                session, entity, found.provider, found.provider_npi
            )
        session.add(
            Proposal(
                entity_id=entity.id,
                message_id=reply.id,
                document_id=document.id,
                kind="expense_update" if expense else "expense_new",
                expense_id=expense.id if expense else None,
                payload=payload,
                provenance=_found_provenance(found, document.id),
                position=position,
                duplicate=duplicate,
            )
        )
    if repeats:
        reply.text += (
            " You may have imported this before; check before confirming."
            if repeats == len(matched)
            else f" {repeats} of its claims may already be in your Log."
        )
    if len(matched) == 1:
        expense = matched[0][1]
        reply.text += (
            f" It matches the {expense.date:%b %d} {expense.provider} expense "
            "in your Log."
            if expense
            else " Check the proposed expense before saving it."
        )
        return "visit_proposed"
    what = "EOB" if extraction.document_type == "eob" else "document"
    noun = "claims" if extraction.document_type == "eob" else "expenses"
    reply.text += (
        f" This {what} lists {len(matched)} {noun}; each has its own proposal."
    )
    updates = [(f, e) for f, e in matched if e is not None]
    for found, e in updates:
        number = found.claim.claim_number if found.claim else None
        reply.text += (
            f" {f'Claim {number}' if number else 'One'} matches the "
            f"{e.date:%b %d} {e.provider} expense in your Log."
        )
    if len(updates) < len(matched):
        reply.text += " Check each proposed expense before saving it."
    return "visits_proposed"


async def _provider_match(
    session: AsyncSession, entity: Entity, name: str, npi: str | None
) -> dict:
    """The payload's provider as one of the Entity's own, for the card to show:
    `provider` becomes that record's name and `provider_match` says which it
    is and how it matched; with no match, `provider_match` is None (a new
    provider, made on confirm with the printed NPI and address)."""
    matched = await repo.matching_provider(session, entity.id, name, npi)
    if matched is None:
        return {"provider_match": None}
    provider, by = matched
    return {
        "provider": provider.name,
        "provider_match": {
            "provider_id": str(provider.id),
            "name": provider.name,
            "by": by,
        },
    }


async def propose_visit(
    session: AsyncSession,
    entity: Entity,
    reply: Message,
    payload: dict[str, Any],
    provenance: dict,
    *,
    document_id: uuid.UUID | None = None,
    duplicate: dict | None = None,
) -> Proposal:
    """Proposes a new visit (kind visit_new) on `reply`, saved once confirmed.

    `payload` holds VisitIn's fields (date, patient, summary, note, category)
    and optionally `provider`, `provider_id`, `provider_npi` and
    `provider_address`; only date and patient must be known to confirm. Used
    for appointment confirmations, visit summaries and typed requests in chat.
    """
    payload = dict(payload)
    if payload.get("patient"):
        payload["patient"] = (
            _person(entity.people, payload["patient"]) or payload["patient"]
        )
    if payload.get("provider") and not payload.get("provider_id"):
        payload |= await _provider_match(
            session, entity, payload["provider"], payload.get("provider_npi")
        )
    proposal = Proposal(
        entity_id=entity.id,
        message_id=reply.id,
        document_id=document_id,
        kind="visit_new",
        payload=payload,
        provenance=provenance,
        duplicate=duplicate,
    )
    session.add(proposal)
    await session.flush()
    return proposal


def _has_facts(found: ExtractedExpense) -> bool:
    return any(
        value is not None
        for value in (
            found.date,
            found.patient,
            found.provider,
            found.billed_amount,
            found.allowed_amount,
            found.plan_paid,
            found.patient_responsibility,
            found.amount_paid,
        )
    )


def _person(people: list[str], name: str) -> str | None:
    """The Entity's person a document's `name` means: the same name in any
    case, else the only person with that first name. None when unsure."""
    folded = " ".join(name.split()).casefold()
    if not folded:
        return None
    for p in people:
        if " ".join(p.split()).casefold() == folded:
            return p
    first = folded.split()[0]
    same = [p for p in people if p.split() and p.split()[0].casefold() == first]
    return same[0] if len(same) == 1 else None


def _payload(found: ExtractedExpense) -> dict:
    """The payload keeps the service lines (without evidence) for review."""
    payload = found.model_dump(
        mode="json",
        exclude={"evidence": True, "service_lines": {"__all__": {"evidence"}}},
        exclude_none=True,
    )
    if not payload.get("service_lines"):
        payload.pop("service_lines", None)
    return payload


def _found_provenance(found: ExtractedExpense, document_id: uuid.UUID) -> dict:
    provenance = plans._provenance(found.evidence, document_id)
    for n, line in enumerate(found.service_lines):
        for name, entry in plans._provenance(line.evidence, document_id).items():
            provenance[f"service_lines.{n}.{name}"] = entry
    return provenance


async def _confirmed_plan_from_same_file(
    session: AsyncSession, document: Document
) -> tuple[uuid.UUID, str] | None:
    """The confirmed plan an earlier upload of this same file made, and that
    document's type (sbc or eoc). None when the file is new to the plans."""
    found = await session.execute(
        select(Plan.id, Document.type)
        .join(Document, Document.id == Plan.document_id)
        .where(
            Plan.entity_id == document.entity_id,
            Plan.status == "confirmed",
            Document.sha256 == document.sha256,
            Document.id != document.id,
            Document.type.in_(("sbc", "eoc")),
        )
        .limit(1)
    )
    row = found.first()
    return (row[0], row[1]) if row else None


async def _same_file(session: AsyncSession, document: Document) -> dict | None:
    """The first earlier upload of the same file that something kept: a saved
    expense, or a proposal not dismissed. None for a new file."""
    earlier = await session.execute(
        select(Document.created_at, Document.expense_id)
        .where(
            Document.entity_id == document.entity_id,
            Document.sha256 == document.sha256,
            Document.id != document.id,
            or_(
                Document.expense_id.is_not(None),
                exists().where(
                    Proposal.document_id == Document.id,
                    Proposal.status != "discarded",
                ),
            ),
        )
        .order_by(Document.created_at)
        .limit(1)
    )
    row = earlier.first()
    if row is None:
        return None
    return {
        "reason": "same_file",
        "date": row.created_at.date().isoformat(),
        "expense_id": str(row.expense_id) if row.expense_id else None,
    }


async def _same_claim_number(
    session: AsyncSession, entity: Entity, number: str
) -> dict | None:
    """The logged expense whose claim has this number, if any."""
    logged = await session.scalar(
        select(Expense)
        .join(Claim, Claim.expense_id == Expense.id)
        .where(Expense.entity_id == entity.id, Claim.claim_number == number.strip())
        .order_by(Expense.date)
        .limit(1)
    )
    if logged is None:
        return None
    return {
        "reason": "same_claim_number",
        "date": logged.date.isoformat(),
        "expense_id": str(logged.id),
    }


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
    if proposal.kind == "visit_new":
        return await _confirm_visit(session, entity, proposal, edits)
    # The review step may also correct the proposed service lines.
    edits = {
        k: v for k, v in edits.items() if k in EXPENSE_FIELDS or k == "service_lines"
    }
    values: dict[str, Any] = {**proposal.payload, **edits}
    reimbursement = values.pop("reimbursement", None)
    claim = values.pop("claim", None)
    lines = _service_lines(values.pop("service_lines", None) or [])
    document = (
        await session.get(Document, proposal.document_id)
        if proposal.document_id
        else None
    )
    if proposal.kind == "expense_new":
        if document is not None and document.type == "eob":
            # An EOB shows what the plan decided, not a payment: nothing is paid
            # yet unless the review says so. Recording a payment sets the method.
            values.setdefault("amount_paid", 0)
            values.setdefault("payment_method", "card")
        # What the plan paid may not be known yet, as on a bill or a receipt.
        values.setdefault("plan_paid", None)
        try:
            data = dtos.ExpenseIn.model_validate(
                {k: values.get(k) for k in EXPENSE_FIELDS if k in values}
            )
        except ValidationError as error:
            missing = {str(e["loc"][0]) for e in error.errors()}
            # Named as the card names them, in the card's order.
            labels = [FIELD_LABELS[f] for f in EXPENSE_FIELDS if f in missing]
            raise RejectionError(
                "proposal_incomplete",
                "Fill in before saving: " + ", ".join(labels) + ".",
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
    if lines:
        # A new expense gets the document's service lines; on a logged expense
        # they replace its own, and a document listing none leaves them as is.
        await session.refresh(expense, ["service_lines"])
        expense.service_lines = [
            ServiceLine(position=position, **line.model_dump())
            for position, line in enumerate(lines)
        ]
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
        if document.expense_id not in (None, expense.id):
            # An EOB listing several claims belongs to each claim's expense; a
            # document has one expense, so the next claim gets its own copy.
            document = await _copy_document(session, document)
        document.expense_id = expense.id
    if document is not None and document.type == "receipt":
        await _record_receipt_payment(session, entity, expense, document, values)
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
    # The provider's NPI and address, when printed, fill what its record lacks.
    repo.add_details(
        expense.provider_record,
        values.get("provider_npi"),
        values.get("provider_address"),
    )
    _mark_confirmed(proposal, edits)
    proposal.expense_id = expense.id
    await session.commit()
    return proposal_out(proposal)


def _mark_confirmed(proposal: Proposal, edits: dict[str, Any]) -> None:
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


async def _confirm_visit(
    session: AsyncSession, entity: Entity, proposal: Proposal, edits: dict[str, Any]
) -> dict:
    edits = {k: v for k, v in edits.items() if k in VISIT_FIELDS}
    values: dict[str, Any] = {**proposal.payload, **edits}
    # A provider typed over the proposed one is looked up again by its name.
    matched = (values.get("provider_match") or {}).get("provider_id")
    provider_id = None if "provider" in edits else values.get("provider_id") or matched
    provider = None
    if provider_id:
        provider = await session.get(Provider, uuid.UUID(str(provider_id)))
        if provider is None or provider.entity_id != entity.id:
            raise NotFoundError()
        repo.add_details(
            provider, values.get("provider_npi"), values.get("provider_address")
        )
    elif values.get("provider"):
        provider = await repo.provider_named(
            session,
            entity.id,
            values["provider"],
            values.get("provider_npi"),
            values.get("provider_address"),
        )
    summary = (values.get("summary") or "").strip() or (
        f"Visit at {provider.name}" if provider else "Visit"
    )
    try:
        data = dtos.VisitIn.model_validate(
            {
                "date": values.get("date"),
                "patient": values.get("patient"),
                "summary": summary[:200],
                "note": (values.get("note") or "")[:2000],
                "category": values.get("category"),
                "provider_id": provider.id if provider else None,
            }
        )
    except ValidationError as error:
        missing = sorted({str(e["loc"][0]) for e in error.errors()})
        raise RejectionError(
            "proposal_incomplete", "Fill in before saving: " + ", ".join(missing)
        ) from None
    visit = await visits.add_visit(session, entity, data)
    _mark_confirmed(proposal, edits)
    proposal.visit_id = visit.id
    await session.commit()
    return proposal_out(proposal)


async def _record_receipt_payment(
    session: AsyncSession,
    entity: Entity,
    expense: Expense,
    document: Document,
    values: dict[str, Any],
) -> None:
    """A confirmed receipt is a payment, with itself as proof, as the Log's
    Record payment would save it: for a new expense, for a logged one it pays
    more of, or for one whose amount paid was entered with no payment yet."""
    paid = values.get("amount_paid") or 0
    method = values.get("payment_method") or expense.payment_method
    if paid > expense.amount_paid:
        if expense.amount_paid == 0:
            expense.payment_method = method
        expense.amount_paid = paid
    await session.refresh(expense, ["allocations"])
    unrecorded = expense.amount_paid - sum(a.amount for a in expense.allocations)
    if unrecorded <= 0:
        return
    # The day the receipt says it was paid; the date of service is not it.
    printed = values.get("paid_on")
    paid_on = dt.date.fromisoformat(printed) if printed else ledger.today()
    expense.allocations.append(
        PaymentAllocation(
            amount=unrecorded,
            payment=Payment(
                entity_id=entity.id,
                date=paid_on,
                amount=unrecorded,
                payment_method=method,
                proof_document_id=document.id,
            ),
        )
    )


async def _copy_document(session: AsyncSession, document: Document) -> Document:
    copied = Document(
        id=uuid.uuid4(),
        entity_id=document.entity_id,
        type=document.type,
        label=document.label,
        content_type=document.content_type,
        size_bytes=document.size_bytes,
        pages=document.pages,
        sha256=document.sha256,
        uploaded_by=document.uploaded_by,
    )
    session.add(copied)
    await session.flush()
    if document.content_type is not None:  # seeded documents have no file
        await storage.copy(session, document.id, copied.id)
    return copied


def _service_lines(found: list) -> list[dtos.ServiceLineIn]:
    """The proposal's service lines as the Log stores them; unknowns get defaults."""
    try:
        return [
            dtos.ServiceLineIn.model_validate(
                {
                    **{k: v for k, v in line.items() if v is not None},
                    "code": (line.get("code") or "")[:20],
                    "modifiers": (line.get("modifiers") or [])[:4],
                    "diagnosis_codes": (line.get("diagnosis_codes") or [])[:12],
                    "description": (line.get("description") or "")[:200],
                }
            )
            for line in found
        ]
    except (ValidationError, AttributeError, TypeError):
        raise RejectionError(
            "proposal_incomplete", "Fix the service lines before saving."
        ) from None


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
