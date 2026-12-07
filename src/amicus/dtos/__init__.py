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
    note: str = Field(default="", max_length=2000)


class ExpenseOut(ExpenseIn):
    id: uuid.UUID
    documents: list[DocumentOut]
    reimbursements: list[ReimbursementOut]


class EntityOut(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "member"]
    people: list[str]


class SessionOut(BaseModel):
    email: str
    entities: list[EntityOut]


class MemberIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Literal["owner", "member"]
