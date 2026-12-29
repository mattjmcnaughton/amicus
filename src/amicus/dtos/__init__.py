"""API request and response models. Amounts are integer cents."""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

PaymentMethod = Literal["card", "cash", "hsa", "fsa", "insurance"]
NetworkStatus = Literal["in", "out"]
Coverage = Literal["covered", "self_pay", "excluded"]
DocumentType = Literal["bill", "receipt", "eob", "sbc", "eoc", "other"]
Category = Literal[
    "preventive",
    "primary_care",
    "specialist",
    "mental_health_outpatient",
    "mental_health_inpatient",
    "urgent_care",
    "emergency_room",
    "ambulance",
    "diagnostic_test",
    "imaging",
    "outpatient_surgery",
    "hospital_stay",
    "rx_generic",
    "rx_preferred_brand",
    "rx_nonpreferred_brand",
    "rx_specialty",
    "other",
]
ReimbursementSource = Literal["hsa", "fsa", "insurance"]
Cents = Field(ge=0, le=100_000_000)
OptionalCents = Field(default=None, ge=0, le=100_000_000)


class DocumentOut(BaseModel):
    id: uuid.UUID
    type: DocumentType
    label: str


class ReimbursementIn(BaseModel):
    date: date
    source: ReimbursementSource
    amount: int = Field(gt=0, le=100_000_000)
    pending: bool = False


class ReimbursementOut(ReimbursementIn):
    id: uuid.UUID


class ExpenseIn(BaseModel):
    date: date
    patient: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=100)
    network_status: NetworkStatus | None = None
    coverage: Coverage = "covered"
    category: Category | None = None
    billed_amount: int = Cents
    allowed_amount: int | None = OptionalCents
    plan_paid: int | None = Cents
    deductible_applied: int | None = OptionalCents
    patient_responsibility: int | None = OptionalCents
    amount_paid: int = Cents
    payment_method: PaymentMethod
    qualified_medical_expense: bool = True
    note: str = Field(default="", max_length=2000)


ClaimStatus = Literal["not_submitted", "submitted", "processed", "denied", "appealed"]


class ClaimIn(BaseModel):
    """The request to the plan for this expense (CMS "Claim")."""

    status: ClaimStatus
    claim_number: str = Field(default="", max_length=50)
    filed_by: Literal["provider", "member"] = "provider"
    submitted_on: date | None = None
    processed_on: date | None = None
    denial_reason: str = Field(default="", max_length=2000)


class LifecycleOut(BaseModel):
    """Where the expense stands, computed by the server. See services/lifecycle.py."""

    claim: Literal[
        "no_claim", "not_submitted", "submitted", "processed", "denied", "appealed"
    ]
    payment: Literal[
        "wait_for_eob",
        "balance_due",
        "check_before_paying",
        "paid",
        "nothing_owed",
        "overpaid",
        "on_hold",
    ]
    reimbursement: Literal[
        "not_eligible",
        "insurance_first",
        "eligible_once_paid",
        "missing_document",
        "ready",
        "submitted",
        "partly_received",
        "received",
    ]
    owed: int | None
    amount: int | None
    next_step: str
    due: date | None


class ExpenseOut(ExpenseIn):
    id: uuid.UUID
    documents: list[DocumentOut]
    reimbursements: list[ReimbursementOut]
    claim: ClaimIn | None
    lifecycle: LifecycleOut


class EntityOut(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "member"]
    people: list[str]


class SessionOut(BaseModel):
    email: str
    entities: list[EntityOut]
    # Writes from a signed-in browser send this as X-CSRF-Token. None for the
    # development identity, which has no session cookie.
    csrf_token: str | None = None


class PersonIn(BaseModel):
    """A patient on the Entity: a name, not a login."""

    name: str = Field(min_length=1, max_length=100, pattern=r"\S")


class MemberIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Literal["owner", "member"]
