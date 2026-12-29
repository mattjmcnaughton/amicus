"""Where each expense stands: claim, payment and reimbursement, plus the next step.

Pure functions over one expense, so the API, chat and agent tools all report the
same statuses. Terms follow the CMS uniform glossary and IRS Publications 969
and 502. Amounts are integer cents; None means not known yet.
"""

import datetime as dt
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

# A bill, receipt or EOB shows what the service was, which an HSA or FSA needs.
SUPPORTING_DOCUMENTS = {"bill", "receipt", "eob"}
CHECK_CLAIM_AFTER_DAYS = 30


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
    return Lifecycle(claim, payment, reimbursement, total, amount, step, due)
