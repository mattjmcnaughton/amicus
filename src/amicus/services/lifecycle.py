"""Where each expense and visit stands, plus the next step.

Pure functions, so the API, chat and agent tools all report the same statuses.
An expense is one provider's claim for a visit: its claim, payment, proof of
payment and reimbursement. A visit is one patient's care on one occasion: are
its EOBs in, and which unlinked claims may belong to it. Terms follow the CMS
uniform glossary and IRS Publications 969 and 502. Amounts are integer cents;
None means not known yet.
"""

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

ClaimStatus = Literal[
    "no_claim", "not_submitted", "submitted", "processed", "denied", "appealed"
]
PaymentStatus = Literal[
    "wait_for_eob",
    "balance_due",
    "check_before_paying",
    "paid",
    "nothing_owed",
    "overpaid",
    "on_hold",
]
ReimbursementStatus = Literal[
    "not_eligible",
    "insurance_first",
    "eligible_once_paid",
    "missing_document",
    "ready",
    "submitted",
    "partly_received",
    "received",
]

ProofStatus = Literal["not_needed", "missing", "confirmed"]
VisitStatus = Literal[
    "upcoming", "no_claim_expected", "no_eob_yet", "waiting_for_eobs", "complete"
]
# The plan has decided the claim, so its EOB exists.
EOB_IN = ("processed", "denied", "appealed")
# How far apart a claim's date of service and a visit's date may be to suggest a link.
SUGGEST_WITHIN_DAYS = 14

# A bill, receipt or EOB shows what the service was, which an HSA or FSA needs.
SUPPORTING_DOCUMENTS = {"bill", "receipt", "eob"}
CHECK_CLAIM_AFTER_DAYS = 30
# Another provider from a visit, such as a lab, usually bills within this long;
# after it, a visit whose claims all have EOBs counts as complete.
LATE_CLAIMS_DAYS = 60


@dataclass(frozen=True)
class ExpenseFacts:
    date: dt.date
    coverage: str
    network_status: str | None
    category: str | None
    billed_amount: int
    allowed_amount: int | None
    plan_paid: int | None
    patient_responsibility: int | None
    amount_paid: int
    payment_method: str
    qualified_medical_expense: bool
    document_types: frozenset[str]
    reimbursed: int
    # The part of `reimbursed` the plan paid to the member, which lowers net cost.
    insurance_reimbursed: int
    reimbursement_pending: bool
    claim_status: ClaimStatus | None = None
    claim_submitted_on: dt.date | None = None
    claim_processed_on: dt.date | None = None
    # What recorded payments with a receipt or confirmation ID cover.
    proven_paid: int = 0


@dataclass(frozen=True)
class Deadlines:
    """Windows in days from the covering plan, when it states them."""

    claim_filing_limit: int | None = None
    internal_appeal: int | None = None


@dataclass(frozen=True)
class Lifecycle:
    claim: ClaimStatus
    payment: PaymentStatus
    reimbursement: ReimbursementStatus
    # What the patient owes in total, when known.
    owed: int | None
    # Balance due, overpayment or amount left to reimburse, for the status shown.
    amount: int | None
    next_step: str
    due: dt.date | None
    proof: ProofStatus = "not_needed"


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def claim_status(f: ExpenseFacts) -> ClaimStatus:
    if f.coverage != "covered":
        return "no_claim"
    if f.claim_status:
        return f.claim_status
    # Without a claim record, infer it: an EOB or a plan paid figure means the
    # plan processed it; in-network providers file the claim themselves.
    if f.plan_paid is not None or "eob" in f.document_types:
        return "processed"
    if (f.category or "").startswith("rx_"):
        return "processed"  # pharmacies adjudicate at the counter
    return "not_submitted" if f.network_status == "out" else "submitted"


def owed(f: ExpenseFacts, claim: ClaimStatus) -> int | None:
    if f.patient_responsibility is not None:
        return f.patient_responsibility
    if claim == "no_claim":
        return f.billed_amount
    if (
        claim == "processed"
        and f.allowed_amount is not None
        and f.plan_paid is not None
    ):
        return max(0, f.allowed_amount - f.plan_paid)
    return None


def payment_status(
    f: ExpenseFacts, claim: ClaimStatus, total: int | None
) -> tuple[PaymentStatus, int | None]:
    if claim in ("denied", "appealed") and f.amount_paid == 0:
        return "on_hold", None
    if total is None:
        return ("paid", f.amount_paid) if f.amount_paid else ("wait_for_eob", None)
    if f.amount_paid - f.insurance_reimbursed > total and claim == "processed":
        return "overpaid", f.amount_paid - f.insurance_reimbursed - total
    if f.amount_paid < total:
        if f.category == "preventive" and f.network_status == "in":
            return "check_before_paying", total - f.amount_paid
        return "balance_due", total - f.amount_paid
    if total == 0:
        return "nothing_owed", None
    return "paid", f.amount_paid


def reimbursement_status(
    f: ExpenseFacts, claim: ClaimStatus, payment: PaymentStatus
) -> tuple[ReimbursementStatus, int | None]:
    left = max(0, f.amount_paid - f.reimbursed)
    if f.payment_method in ("hsa", "fsa") or not f.qualified_medical_expense:
        return "not_eligible", None
    if f.reimbursed and left == 0:
        return ("submitted" if f.reimbursement_pending else "received"), f.reimbursed
    if f.reimbursed:
        return ("submitted" if f.reimbursement_pending else "partly_received"), left
    if claim in ("not_submitted", "submitted", "denied", "appealed"):
        return "insurance_first", None
    if f.amount_paid == 0:
        return (
            "eligible_once_paid" if payment == "balance_due" else "not_eligible"
        ), None
    if not f.document_types & SUPPORTING_DOCUMENTS:
        return "missing_document", left
    return "ready", left


def proof_status(f: ExpenseFacts) -> ProofStatus:
    """Whether what you paid is backed by a receipt or a payment's confirmation."""
    if f.amount_paid == 0:
        return "not_needed"
    if "receipt" in f.document_types or f.proven_paid >= f.amount_paid:
        return "confirmed"
    return "missing"


def _plus(start: dt.date | None, days: int | None) -> dt.date | None:
    return start + dt.timedelta(days=days) if start and days else None


def lifecycle(f: ExpenseFacts, deadlines: Deadlines, today: dt.date) -> Lifecycle:
    claim = claim_status(f)
    total = owed(f, claim)
    payment, pay_amount = payment_status(f, claim, total)
    reimbursement, left = reimbursement_status(f, claim, payment)
    amount = (
        pay_amount
        if payment in ("balance_due", "check_before_paying", "overpaid")
        else left
    )

    step, due = "Nothing to do.", None
    if claim == "denied":
        due = _plus(f.claim_processed_on, deadlines.internal_appeal)
        step = "Ask the plan why it was denied, then file an internal appeal" + (
            f" by {due:%b %d, %Y}." if due else "."
        )
    elif claim == "appealed":
        step = "Wait for the plan's appeal decision."
    elif claim == "not_submitted":
        due = _plus(f.date, deadlines.claim_filing_limit)
        step = "Submit a claim to the plan with the itemized bill or superbill" + (
            f" by {due:%b %d, %Y} (claim filing limit)." if due else "."
        )
    elif claim == "submitted":
        since = f.claim_submitted_on or f.date
        if (today - since).days > CHECK_CLAIM_AFTER_DAYS:
            step = "No EOB after 30 days. Check the claim's status with the plan."
        else:
            step = "Wait for the EOB before paying."
    elif payment == "check_before_paying":
        step = (
            f"In-network preventive care is usually $0, but {money(pay_amount or 0)} "
            "is due. Ask the provider about the coding before paying."
        )
    elif payment == "balance_due":
        step = f"Pay the {money(pay_amount or 0)} balance."
    elif payment == "overpaid":
        step = (
            f"You paid {money(pay_amount or 0)} more than you owe. "
            "Ask the provider for a refund."
        )
    elif payment == "wait_for_eob":
        step = "Wait for the EOB before paying."
    elif reimbursement == "missing_document":
        step = (
            "Upload an itemized receipt, bill or EOB; "
            "a card slip doesn't show the service."
        )
    elif reimbursement in ("ready", "partly_received"):
        step = (
            f"Reimburse {money(left or 0)}: an HSA distribution can be now or later, "
            "while an FSA reimbursement must be filed before the plan's deadline."
        )
    elif reimbursement == "submitted":
        step = "Record the reimbursement when it arrives."
    return Lifecycle(
        claim, payment, reimbursement, total, amount, step, due, proof_status(f)
    )


@dataclass(frozen=True)
class VisitFacts:
    date: dt.date
    patient: str
    all_claims_in: bool
    no_claim_expected: bool
    # The claim status of each expense linked to the visit.
    claims: tuple[ClaimStatus, ...]
    provider_ids: frozenset[object] = frozenset()


@dataclass(frozen=True)
class VisitStage:
    status: VisitStatus
    next_step: str


def visit_stage(v: VisitFacts, today: dt.date) -> VisitStage:
    """Whether a visit's EOBs are in. A visit may have no claim yet, or only some."""
    billed = [c for c in v.claims if c != "no_claim"]
    if v.no_claim_expected or (v.claims and not billed):
        return VisitStage("no_claim_expected", "Nothing to do.")
    if not v.claims and v.date > today:
        # An appointment ahead: no claim can exist yet, so nothing waits on one.
        return VisitStage(
            "upcoming",
            "After the visit, add the bill, receipt or EOB when it comes.",
        )
    pending = [c for c in billed if c not in EOB_IN]
    if not billed or len(pending) == len(billed):
        if "not_submitted" in pending:
            step = "File the claim with the plan; it sends an EOB once it decides."
        elif (today - v.date).days > CHECK_CLAIM_AFTER_DAYS:
            step = (
                "No EOB 30 days after the visit. Check the claim's status with the "
                "plan, link an EOB from Needs a visit, or mark that no claim is "
                "expected."
            )
        else:
            step = "Upload the EOB when the plan sends it, usually within 30 days."
        return VisitStage("no_eob_yet", step)
    if pending:
        return VisitStage(
            "waiting_for_eobs",
            f"{len(pending)} of {len(billed)} claims still wait for an EOB.",
        )
    if not v.all_claims_in and (today - v.date).days <= LATE_CLAIMS_DAYS:
        return VisitStage(
            "waiting_for_eobs",
            "Another provider from this visit, such as a lab or anesthesiologist, "
            "may still bill. Mark All claims in when nothing more is coming.",
        )
    return VisitStage("complete", "Nothing to do.")


@dataclass(frozen=True)
class ClaimRef:
    """An expense, for matching it with visits."""

    id: object
    date: dt.date
    patient: str
    provider_id: object


def _match_score(v: VisitFacts, c: ClaimRef) -> tuple | None:
    gap = abs((v.date - c.date).days)
    if v.patient != c.patient or gap > SUGGEST_WITHIN_DAYS:
        return None
    return (c.provider_id in v.provider_ids, gap)


def suggest_visits[K](
    claim: ClaimRef, visits: Mapping[K, VisitFacts], limit: int = 3
) -> list[K]:
    """Visits an unlinked claim may belong to: same patient, nearest date first.

    A visit where the same provider already billed ranks lower, since one
    provider usually sends one claim per visit.
    """
    scored = [
        (score, vid)
        for vid, v in visits.items()
        if (score := _match_score(v, claim)) is not None
    ]
    return [vid for _, vid in sorted(scored, key=lambda s: s[0])[:limit]]


def suggest_claims(
    visit: VisitFacts, unlinked: list[ClaimRef], limit: int = 3
) -> list[object]:
    """Unlinked claims that may belong to a visit, nearest date first."""
    scored = [
        (score, c.id) for c in unlinked if (score := _match_score(visit, c)) is not None
    ]
    return [cid for _, cid in sorted(scored, key=lambda s: s[0])[:limit]]


def confident_visit[K](claim: ClaimRef, visits: Mapping[K, VisitFacts]) -> K | None:
    """The one visit a new claim surely belongs to: same patient and date, or None."""
    same_day = [
        vid
        for vid, v in visits.items()
        if v.patient == claim.patient and v.date == claim.date
    ]
    return same_day[0] if len(same_day) == 1 else None
