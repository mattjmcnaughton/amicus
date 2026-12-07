"""What the model returns when it reads a document. Amounts are integer cents.

Every extracted value carries evidence: the page, the quoted text it came from
and a confidence. Anything the document does not state stays null (unknown),
never zero.
"""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

from amicus.dtos import Category, DocumentType

Tier = Literal["in", "out", "preferred"]


class Evidence(BaseModel):
    page: int | None = Field(default=None, description="1-based page number")
    quote: str = Field(default="", max_length=500, description="Exact text quoted")
    confidence: float = Field(default=0.5, ge=0, le=1)


Evidenced = dict[str, Evidence]


class ExtractedReimbursement(BaseModel):
    source: Literal["hsa", "fsa", "insurance"]
    amount: int = Field(gt=0)
    pending: bool = True


class ExtractedVisit(BaseModel):
    date: dt.date | None = None
    person: str | None = Field(default=None, description="First name of the patient")
    provider: str | None = None
    type: str | None = Field(default=None, description="Short kind of visit")
    category: Category | None = None
    network: Literal["in", "out", "self_pay", "not_covered"] | None = None
    billed: int | None = None
    allowed: int | None = None
    insurance_paid: int | None = None
    deductible_applied: int | None = None
    you_paid: int | None = None
    paid_with: Literal["card", "cash", "hsa", "fsa", "insurance"] | None = None
    reimbursement: ExtractedReimbursement | None = Field(
        default=None, description="Money the plan paid to the member, if any"
    )
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedAccumulator(BaseModel):
    tier: Tier
    kind: Literal["deductible", "oop_max"]
    scope: Literal["individual", "family"]
    amount: int | None = None
    family_rule: Literal["embedded", "aggregate"] | None = None
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedCostShare(BaseModel):
    tier: Tier
    category: Category
    copay: int | None = None
    coinsurance_pct: int | None = Field(default=None, ge=0, le=100)
    deductible_applies: bool | None = None
    prior_auth: bool | None = None
    not_covered: bool = False
    note: str = ""
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedDeadline(BaseModel):
    kind: Literal["claim_filing", "internal_appeal", "external_review"]
    window_days: int | None = None
    note: str = ""
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedPlan(BaseModel):
    payer: str | None = None
    name: str | None = None
    plan_type: Literal["hmo", "ppo", "epo", "pos", "other"] | None = None
    hsa_eligible: bool | None = None
    coverage_tier: Literal["self", "self_plus_one", "family"] | None = None
    year_start: dt.date | None = None
    year_end: dt.date | None = None
    covered_people: list[str] = Field(default_factory=list, description="First names")
    group_number: str | None = None
    oon_basis: (
        Literal["medicare_pct", "usual_customary", "plan_allowed", "none", "unknown"]
        | None
    ) = None
    oon_basis_pct: int | None = None
    balance_billing_note: str | None = None
    evidence: Evidenced = Field(default_factory=dict)
    accumulators: list[ExtractedAccumulator] = Field(default_factory=list)
    cost_shares: list[ExtractedCostShare] = Field(default_factory=list)
    deadlines: list[ExtractedDeadline] = Field(default_factory=list)


class Extraction(BaseModel):
    document_type: DocumentType
    summary: str = Field(
        max_length=1500, description="Plain-language explanation of the document"
    )
    visit: ExtractedVisit | None = None
    plan: ExtractedPlan | None = None
