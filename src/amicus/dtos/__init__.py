"""API request and response models. Amounts are integer cents."""

import uuid
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

PaidWith = Literal["card", "cash", "hsa", "fsa", "insurance"]
Network = Literal["in", "out", "self_pay", "not_covered"]
DocumentType = Literal["bill", "receipt", "eob"]
ReimbursementSource = Literal["hsa", "fsa", "insurance"]
Cents = Field(ge=0, le=100_000_000)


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


class VisitIn(BaseModel):
    date: date
    person: str = Field(min_length=1, max_length=100)
    provider: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=100)
    network: Network
    billed: int = Cents
    insurance_paid: int | None = Cents
    you_paid: int = Cents
    paid_with: PaidWith
    note: str = Field(default="", max_length=2000)


class VisitOut(VisitIn):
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
