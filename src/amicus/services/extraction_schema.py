"""What the model returns when it reads a document. Amounts are integer cents.

Every extracted value carries evidence: the page, the quoted text it came from
and a confidence. Anything the document does not state stays null (unknown),
never zero.
"""

import datetime as dt
import re
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from amicus.dtos import (
    Category,
    DiagnosisCode,
    DocumentType,
    ModifierCode,
    PlaceOfService,
    RevenueCode,
)

Tier = Literal["in", "out", "preferred"]


def _lenient_date(value: Any) -> Any:
    """An ISO date, or a US one as an SBC prints it ("01/01/2026"); anything
    else is unknown, which is better than refusing the whole reading."""
    if value is None or isinstance(value, dt.date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


LenientDate = Annotated[dt.date | None, BeforeValidator(_lenient_date)]


class Evidence(BaseModel):
    page: int | None = Field(default=None, description="1-based page number")
    quote: str = Field(default="", max_length=500, description="Exact text quoted")
    confidence: float = Field(default=0.5, ge=0, le=1)


def _evidence_entries(value: Any) -> Any:
    """Keeps only well-formed {field: evidence} entries.

    A model sometimes returns one bare evidence object, or a string, instead of
    the map; losing that evidence is better than refusing the whole document.
    """
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items() if isinstance(v, (dict, Evidence))}


Evidenced = Annotated[dict[str, Evidence], BeforeValidator(_evidence_entries)]


class ExtractedReimbursement(BaseModel):
    source: Literal["hsa", "fsa", "insurance"]
    amount: int = Field(gt=0)
    pending: bool = True


class ExtractedClaim(BaseModel):
    """The claim an EOB reports on (CMS "Claim")."""

    claim_number: str | None = None
    status: Literal["processed", "denied"] = "processed"
    processed_on: dt.date | None = Field(
        default=None, description="The date the plan processed the claim"
    )
    denial_reason: str | None = None


def _valid(adapter: TypeAdapter) -> Any:
    """Keeps a code only when it has its code set's shape; a misread code is
    better dropped than refusing the whole reading."""

    def keep(value: Any) -> Any:
        try:
            return adapter.validate_python(value)
        except ValidationError:
            return None

    return keep


def _valid_list(adapter: TypeAdapter) -> Any:
    keep = _valid(adapter)

    def keep_all(value: Any) -> list:
        if isinstance(value, str):
            value = value.replace(";", ",").split(",")
        if not isinstance(value, list):
            return []
        return [c for c in (keep(v) for v in value) if c]

    return keep_all


class ExtractedServiceLine(BaseModel):
    """One billable service listed on an EOB or itemized bill (dtos.ServiceLineIn)."""

    code: str | None = Field(
        default=None,
        description="CPT or HCPCS procedure code exactly as printed, no modifiers",
    )
    modifiers: Annotated[
        list[str], BeforeValidator(_valid_list(TypeAdapter(ModifierCode)))
    ] = Field(
        default_factory=list,
        description="Two-character modifiers printed with it, such as 25 in 99213-25",
    )
    revenue_code: Annotated[
        str | None, BeforeValidator(_valid(TypeAdapter(RevenueCode)))
    ] = Field(default=None, description="A facility bill's revenue code (Rev, UB-04)")
    diagnosis_codes: Annotated[
        list[str], BeforeValidator(_valid_list(TypeAdapter(DiagnosisCode)))
    ] = Field(
        default_factory=list,
        description="ICD-10-CM diagnosis codes printed for this row or its claim",
    )
    place_of_service: Annotated[
        str | None, BeforeValidator(_valid(TypeAdapter(PlaceOfService)))
    ] = Field(default=None, description="Two-digit place of service (POS) code")
    description: str | None = None
    date: dt.date | None = Field(default=None, description="Date of service")
    units: int | None = None
    billed_amount: int | None = None
    allowed_amount: int | None = None
    plan_paid: int | None = None
    deductible_applied: int | None = None
    copayment: int | None = None
    coinsurance: int | None = Field(
        default=None, description="Coinsurance amount in cents, not a percentage"
    )
    patient_responsibility: int | None = None
    evidence: Evidenced = Field(default_factory=dict)

    @model_validator(mode="before")
    @classmethod
    def _split_codes(cls, data: Any) -> Any:
        """Reads "99213-25" as code 99213 with modifier 25, and a bare
        four-digit code as the revenue code it is."""
        if not isinstance(data, dict) or not isinstance(data.get("code"), str):
            return data
        data = dict(data)
        code, *mods = re.split(r"[-\s]+", data["code"].strip())
        if mods and re.fullmatch(r"\d{5}|\d{4}[FTU]|[A-Z]\d{4}", code.upper()):
            data["code"] = code
            data["modifiers"] = [*mods, *(data.get("modifiers") or [])]
        if re.fullmatch(r"\d{4}", data["code"]) and not data.get("revenue_code"):
            data["revenue_code"], data["code"] = data["code"], None
        return data


class ExtractedExpense(BaseModel):
    date: dt.date | None = None
    patient: str | None = Field(default=None, description="First name of the patient")
    provider: str | None = None
    provider_npi: str | None = Field(
        default=None, description="The provider's 10-digit NPI, only when printed"
    )
    provider_address: str | None = Field(
        default=None, description="The provider's address, only when printed"
    )
    type: str | None = Field(
        default=None,
        description=(
            "Short name of the care received, such as 'Office visit and flu"
            " shot'; never the document's kind, such as 'Itemized bill'"
        ),
    )
    category: Category | None = None
    network_status: Literal["in", "out"] | None = None
    coverage: Literal["covered", "self_pay", "excluded"] | None = None
    billed_amount: int | None = None
    allowed_amount: int | None = None
    plan_paid: int | None = None
    deductible_applied: int | None = None
    patient_responsibility: int | None = Field(
        default=None, description="What the plan says the patient owes"
    )
    amount_paid: int | None = None
    paid_on: dt.date | None = Field(
        default=None,
        description=(
            "Date the payment was made, as a receipt prints it; never the date"
            " of service. Null when the document does not say"
        ),
    )
    payment_method: Literal["card", "cash", "hsa", "fsa", "insurance"] | None = None
    reimbursement: ExtractedReimbursement | None = Field(
        default=None, description="Money the plan paid to the member, if any"
    )
    claim: ExtractedClaim | None = Field(
        default=None, description="From an EOB: the claim it reports on"
    )
    service_lines: list[ExtractedServiceLine] = Field(
        default_factory=list,
        description="Each service listed on an EOB or itemized bill, in order",
    )
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedAccumulator(BaseModel):
    tier: Tier
    kind: Literal["deductible", "oop_limit"]
    scope: Literal["individual", "family"]
    amount: int | None = None
    family_rule: Literal["embedded", "aggregate"] | None = None
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedCostShare(BaseModel):
    tier: Tier
    category: Category
    copayment: int | None = None
    coinsurance_pct: int | None = Field(default=None, ge=0, le=100)
    deductible_applies: bool | None = None
    preauthorization: bool | None = None
    excluded: bool = False
    note: str = ""
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedDeadline(BaseModel):
    kind: Literal["claim_filing_limit", "internal_appeal", "external_review"]
    window_days: int | None = None
    note: str = ""
    evidence: Evidenced = Field(default_factory=dict)


class ExtractedPlan(BaseModel):
    payer: str | None = None
    name: str | None = None
    plan_type: Literal["hmo", "ppo", "epo", "pos", "other"] | None = None
    hdhp: bool | None = None
    coverage_tier: Literal["self_only", "self_plus_one", "family"] | None = None
    coverage_period_start: LenientDate = None
    coverage_period_end: LenientDate = None
    covered_members: list[str] = Field(default_factory=list, description="First names")
    group_number: str | None = None
    oon_basis: (
        Literal["medicare_pct", "ucr", "plan_allowed", "none", "unknown"] | None
    ) = None
    oon_basis_pct: int | None = None
    balance_billing_note: str | None = None
    evidence: Evidenced = Field(default_factory=dict)
    accumulators: list[ExtractedAccumulator] = Field(default_factory=list)
    cost_shares: list[ExtractedCostShare] = Field(default_factory=list)
    deadlines: list[ExtractedDeadline] = Field(default_factory=list)


class ExtractedVisit(BaseModel):
    """From an appointment confirmation or a visit summary: the care itself."""

    date: dt.date | None = Field(default=None, description="Date of the visit")
    patient: str | None = Field(default=None, description="First name of the patient")
    provider: str | None = None
    provider_npi: str | None = Field(
        default=None, description="The provider's 10-digit NPI, only when printed"
    )
    provider_address: str | None = Field(
        default=None, description="The provider's address, only when printed"
    )
    summary: str | None = Field(
        default=None,
        description="Short name of the care, such as 'Annual physical'",
    )
    category: Category | None = None
    note: str | None = Field(
        default=None, description="Time, location or preparation, when printed"
    )
    evidence: Evidenced = Field(default_factory=dict)


class Extraction(BaseModel):
    document_type: DocumentType
    summary: str = Field(
        max_length=1500, description="Plain-language explanation of the document"
    )
    expenses: list[ExtractedExpense] = Field(
        default_factory=list,
        description="One entry per claim (EOB) or visit (bill, receipt), in order",
    )
    plan: ExtractedPlan | None = None
    visit: ExtractedVisit | None = Field(
        default=None,
        description="An appointment confirmation's or visit summary's visit",
    )

    @model_validator(mode="before")
    @classmethod
    def _one_expense(cls, data: Any) -> Any:
        """Reads the former single `expense` as a one-entry `expenses`."""
        if isinstance(data, dict) and "expense" in data:
            data = dict(data)
            one = data.pop("expense")
            if one is not None and not data.get("expenses"):
                data["expenses"] = [one]
        return data
