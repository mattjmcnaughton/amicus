"""API request and response models. Amounts are integer cents."""

import datetime as dt
import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

PaymentMethod = Literal["card", "cash", "hsa", "fsa", "insurance"]
NetworkStatus = Literal["in", "out"]
Coverage = Literal["covered", "self_pay", "excluded"]
DocumentType = Literal[
    "bill", "receipt", "eob", "sbc", "eoc", "appointment", "visit_summary", "other"
]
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
    """One provider's charge for a visit. `provider` is the provider's name: an
    Entity's provider record with that name is reused, or created."""

    # Which visit this claim belongs to. Leaving it out of a new expense starts
    # a new visit; null on an update unlinks it (Needs a visit).
    visit_id: uuid.UUID | None = None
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
    # Paid, confirmed: a receipt, or payments with proof, cover what was paid.
    proof: Literal["not_needed", "missing", "confirmed"]


def _code_text(value: Any) -> Any:
    return "".join(value.split()).upper() if isinstance(value, str) else value


def _icd_dot(value: Any) -> Any:
    """ICD-10-CM with its dot after the third character, as the index prints it."""
    if not isinstance(value, str):
        return value
    bare = _code_text(value).replace(".", "")
    return f"{bare[:3]}.{bare[3:]}" if len(bare) > 3 else bare


def _zero_pad(width: int):
    def pad(value: Any) -> Any:
        text = _code_text(value)
        if isinstance(text, str) and text.isdigit() and 0 < len(text) < width:
            return text.zfill(width)
        return text

    return pad


ModifierCode = Annotated[
    str, BeforeValidator(_code_text), StringConstraints(pattern=r"^[0-9A-Z]{2}$")
]
DiagnosisCode = Annotated[
    str,
    BeforeValidator(_icd_dot),
    StringConstraints(pattern=r"^[A-Z]\d[0-9A-Z](\.[0-9A-Z]{1,4})?$"),
]
RevenueCode = Annotated[
    str, BeforeValidator(_zero_pad(4)), StringConstraints(pattern=r"^(\d{4})?$")
]
PlaceOfService = Annotated[
    str, BeforeValidator(_zero_pad(2)), StringConstraints(pattern=r"^(\d{2})?$")
]


class ServiceLineIn(BaseModel):
    """A billable service inside a claim (X12 837 loop 2400, 835 loop 2110),
    with the codes the document printed for it."""

    # The procedure code: CPT or HCPCS Level II (or CDT), as printed.
    code: Annotated[str, BeforeValidator(_code_text)] = Field(default="", max_length=20)
    modifiers: list[ModifierCode] = Field(default_factory=list, max_length=4)
    # A facility claim's UB-04 revenue code, such as 0450 (emergency room).
    revenue_code: RevenueCode = ""
    # ICD-10-CM diagnosis codes, such as Z00.00.
    diagnosis_codes: list[DiagnosisCode] = Field(default_factory=list, max_length=12)
    # CMS place of service, such as 11 (office).
    place_of_service: PlaceOfService = ""
    description: str = Field(default="", max_length=200)
    date: dt.date | None = None
    units: int = Field(default=1, ge=1, le=999)
    billed_amount: int | None = OptionalCents
    allowed_amount: int | None = OptionalCents
    plan_paid: int | None = OptionalCents
    deductible_applied: int | None = OptionalCents
    copayment: int | None = OptionalCents
    coinsurance: int | None = OptionalCents
    patient_responsibility: int | None = OptionalCents


CodeKind = Literal["cpt", "hcpcs", "dental", "modifier", "revenue", "icd10cm", "pos"]


class CodeExplanationOut(BaseModel):
    """One billing code in plain language (services.billing_codes)."""

    code: str
    kind: CodeKind
    # "CPT", "Modifier", "ICD-10-CM" and so on.
    label: str
    title: str
    detail: str
    # What the code can mean for the charge and what to ask; may be empty.
    implication: str
    source: str


class ServiceLineOut(ServiceLineIn):
    # Each code on the line, explained, in the order the line lists them.
    explanations: list[CodeExplanationOut]
    # What the line's codes say together, such as a problem visit billed with
    # only a checkup diagnosis.
    flags: list[str]


class AllocationOut(BaseModel):
    """The part of a recorded payment that paid this expense."""

    payment_id: uuid.UUID
    date: date
    amount: int
    payment_method: PaymentMethod
    # Whether the payment has a receipt or a confirmation ID.
    proven: bool


class ExpenseOut(ExpenseIn):
    id: uuid.UUID
    provider_id: uuid.UUID
    documents: list[DocumentOut]
    reimbursements: list[ReimbursementOut]
    claim: ClaimIn | None
    lifecycle: LifecycleOut
    service_lines: list[ServiceLineOut]
    # What the codes across the claim say together, such as a duplicate line.
    code_flags: list[str]
    payments: list[AllocationOut]
    # For a claim without a visit: visits it may belong to, best match first.
    suggested_visit_ids: list[uuid.UUID]


ProviderKind = Literal["facility", "professional", "lab", "pharmacy", "other"]


class ProviderIn(BaseModel):
    """A care provider, shared by every claim from it."""

    name: str = Field(min_length=1, max_length=200, pattern=r"\S")
    kind: ProviderKind = "professional"
    npi: str = Field(default="", pattern=r"^(\d{10})?$")
    address: str = Field(default="", max_length=300)
    note: str = Field(default="", max_length=2000)


class ProviderOut(ProviderIn):
    id: uuid.UUID
    claim_count: int


class VisitIn(BaseModel):
    """One patient's care on one occasion (an encounter)."""

    date: date
    patient: str = Field(min_length=1, max_length=100)
    summary: str = Field(min_length=1, max_length=200)
    note: str = Field(default="", max_length=2000)
    # Who the care is with and what kind it is, when known.
    provider_id: uuid.UUID | None = None
    category: Category | None = None
    # Every claim for the visit has arrived.
    all_claims_in: bool = False
    # Nothing will be billed to the plan, such as a self-pay visit.
    no_claim_expected: bool = False


class VisitOut(VisitIn):
    id: uuid.UUID
    # The provider's name, when the visit names one.
    provider: str | None = None
    # Its claims: expenses linked to it, by date.
    claim_ids: list[uuid.UUID]
    status: Literal[
        "upcoming", "no_claim_expected", "no_eob_yet", "waiting_for_eobs", "complete"
    ]
    next_step: str
    # Claims without a visit that may belong to this one, best match first.
    suggested_claim_ids: list[uuid.UUID]


class AllocationIn(BaseModel):
    expense_id: uuid.UUID
    amount: int = Field(gt=0, le=100_000_000)


class PaymentIn(BaseModel):
    """Money that left your pocket, split across the expenses it paid."""

    date: date
    amount: int = Field(gt=0, le=100_000_000)
    payment_method: PaymentMethod
    # A transaction or confirmation ID from the card statement or HSA portal.
    confirmation_id: str = Field(default="", max_length=100)
    # A receipt image or PDF that proves the payment.
    proof_document_id: uuid.UUID | None = None
    allocations: list[AllocationIn] = Field(min_length=1, max_length=50)


class PaymentOut(PaymentIn):
    id: uuid.UUID


class CheckinScheduleIn(BaseModel):
    """When the weekly check-in is due: a weekday (Monday 0) and an hour, in
    the Entity's IANA time zone."""

    weekday: int = Field(ge=0, le=6)
    hour: int = Field(ge=0, le=23)
    time_zone: str = Field(min_length=1, max_length=64)


class CheckinPersonOut(BaseModel):
    name: str
    # A visit dated in the week answers for the person; else "No visits" or nothing.
    status: Literal["not_answered", "no_visits", "visits_recorded"]
    visit_ids: list[uuid.UUID]


class CheckinWeekOut(BaseModel):
    checkin_on: date
    # The dates of service the check-in asks about, inclusive.
    week_start: date
    week_end: date
    state: Literal["upcoming", "due", "overdue", "missed", "done"]
    people: list[CheckinPersonOut]


class CheckinOut(BaseModel):
    current: CheckinWeekOut
    # The seven check-ins before it, newest first.
    earlier: list[CheckinWeekOut]


class EntityOut(BaseModel):
    id: uuid.UUID
    name: str
    role: Literal["owner", "member"]
    people: list[str]
    checkin_schedule: CheckinScheduleIn


class SessionOut(BaseModel):
    email: str
    entities: list[EntityOut]
    # Writes from a signed-in browser send this as X-CSRF-Token. None for the
    # development identity, which has no session cookie.
    csrf_token: str | None = None
    # True only for ADMIN_EMAILS; the browser then shows Report bug.
    admin: bool = False


class OnboardingOut(BaseModel):
    """Which setup steps an Entity has done, in the order onboarding asks."""

    # A confirmed plan, usually from an uploaded benefits summary (SBC).
    plan: bool
    # People named beyond the starting "Me".
    people: bool
    providers: bool
    # The signed-in User's own OpenRouter key; the stub model needs none.
    model_key: bool


class PersonIn(BaseModel):
    """A patient on the Entity: a name, not a login."""

    name: str = Field(min_length=1, max_length=100, pattern=r"\S")


class MemberIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=320)


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    role: Literal["owner", "member"]


OutsideAccess = Literal["summaries", "full"]
OutsideMode = Literal["read_only", "ask_first", "apply_directly"]


class AgentSettings(BaseModel):
    """What outside agents (MCP) may read and how their writes take effect."""

    outside_access: OutsideAccess
    outside_mode: OutsideMode


class ChatSettings(BaseModel):
    """What Amicus's own chat may read (computed figures only, or every record)
    and whether it may search the web. A save that omits `web_search` keeps it."""

    chat_access: Literal["summaries", "full"]
    web_search: bool | None = None


class AgentKeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"\S")


class AgentKeyOut(BaseModel):
    id: uuid.UUID
    name: str
    # The last four characters; the key itself is shown only once.
    hint: str
    kind: Literal["key", "connection"]
    # For a connection, the host of the app that connected.
    client_host: str | None
    created_at: datetime
    last_used_at: datetime | None


class AgentKeyCreated(AgentKeyOut):
    key: str


class AccessRequestIn(BaseModel):
    """Asking to use Amicus, from the signed-out landing page."""

    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            to_lower=True,
            max_length=320,
            pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
        ),
    ]
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    # Hidden from people; a bot that fills it in is answered but not stored.
    website: str = Field("", max_length=200)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# Bug reports: admin-only notes about Amicus itself. The note is the only free
# text. Every other context field is a constant, a bounded number or a
# pattern-checked token, and each API path is replaced by its route template
# before anything is stored, so a stored context cannot carry amounts, names,
# providers, document text or identifiers even if a client tried to send them.
ReportKind = Literal["bug", "idea", "fix"]
ReportStatus = Literal["open", "done", "wont_do"]
_Pixels = Annotated[int, Field(strict=True, ge=0, le=20_000)]


class ReportApiCall(_Strict):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"]
    # The path as called, without a query string. It reaches only Amicus, which
    # keeps its route template (services/bug_reports) and drops the path itself.
    path: str = Field(max_length=500, pattern=r"^/api/[^?#\s]*$")
    # None when the request never reached the server.
    status: Annotated[int, Field(strict=True, ge=100, le=599)] | None
    ms: Annotated[int, Field(strict=True, ge=0, le=600_000)]


class ReportClientError(_Strict):
    # An exception's class name only: messages can quote what was rejected.
    name: Annotated[str, StringConstraints(pattern=r"^[A-Za-z][A-Za-z0-9_]{0,63}$")]


class ReportViewport(_Strict):
    width: _Pixels
    height: _Pixels
    pixel_ratio: float = Field(ge=0.25, le=8)


class ReportContext(_Strict):
    # A screen in the frontend's Shell.tsx. services/bug_reports keeps only
    # names it knows and stores "other" for the rest.
    screen: str = Field(max_length=40, pattern=r"^[a-z][a-z-]*$")
    build: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{7,40}$|^dev$")]
    viewport: ReportViewport
    # The browser's own product and platform string; no page content.
    user_agent: str = Field(max_length=300)
    api: list[ReportApiCall] = Field(max_length=20)
    errors: list[ReportClientError] = Field(max_length=10)


class ReportIn(_Strict):
    kind: ReportKind = "bug"
    note: str = Field(min_length=1, max_length=2000, pattern=r"\S")
    context: ReportContext


class ReportStatusIn(_Strict):
    status: ReportStatus


class ReportOut(BaseModel):
    id: uuid.UUID
    kind: ReportKind
    note: str
    # As stored when filed; read back as is so older reports stay readable.
    context: dict
    status: ReportStatus
    created_at: datetime
    resolved_at: datetime | None


class AgentWriteOut(BaseModel):
    """A change an outside agent asked for, as the person sees it to answer."""

    id: uuid.UUID
    tool: str
    # What it does, in words, such as "Add a claim".
    label: str
    # The name of the key or connected app that asked.
    agent: str
    arguments: dict[str, Any]
    status: Literal["open", "applied", "declined"]
    created_at: datetime


class SpendingSeriesOut(BaseModel):
    """One person's, or the family's, spending in each month of the year."""

    name: str
    out_of_pocket: list[int]
    total: list[int]
    # Roughly what share of people (or families this size) spent less in a year;
    # None when nothing was spent.
    out_of_pocket_rank: int | None
    total_rank: int | None


class DistributionOut(BaseModel):
    mean: int
    share_zero: float
    # Percentile (10 to 99) to the yearly amount at it.
    percentiles: dict[int, int]


class BenchmarkOut(BaseModel):
    label: str
    out_of_pocket: DistributionOut
    total: DistributionOut


class SpendingOut(BaseModel):
    year: int
    years: list[int]
    # Months of `year` that have started, so an average month leaves out the future.
    months_elapsed: int
    people: list[SpendingSeriesOut]
    family: SpendingSeriesOut | None
    person_benchmark: BenchmarkOut
    family_benchmark: BenchmarkOut | None
    # Covered expenses in the year with no plan paid figure yet: total undercounts them.
    waiting_for_eob: int
    source: str
    source_url: str
    source_year: int


class PushConfigOut(BaseModel):
    """The VAPID public key a browser subscribes with."""

    public_key: str


class NotificationPreferences(BaseModel):
    """What to push to the User's Devices, for every Entity they reach. Both are
    sent at each Entity's check-in hour, in its time zone."""

    checkin_due: bool
    checkin_reminder: bool
    # Claim filing and appeal deadlines 30, 14 and 3 days ahead; FSA 60, 30, 7.
    deadlines: bool


class SubscriptionKeys(BaseModel):
    p256dh: str = Field(min_length=1, max_length=120)
    auth: str = Field(min_length=1, max_length=60)


class DeviceIn(BaseModel):
    """The browser's PushSubscription.toJSON(); expirationTime is ignored."""

    endpoint: str = Field(min_length=1, max_length=2000)
    keys: SubscriptionKeys


class DeviceOut(BaseModel):
    id: uuid.UUID


# Delivered means the push service accepted it, not that the phone showed it.
PushOutcome = Literal["delivered", "gone", "error", "disabled"]


class PushTestOut(BaseModel):
    outcome: PushOutcome


class ActivityActor(BaseModel):
    type: Literal["user", "chat", "agent_key", "system"]
    # A person's email, a key's or connection's name, "Chat" or "Amicus".
    name: str
    # Chat: whose chat it was.
    on_behalf_of: str | None = None
    # An OAuth connection: the app's host, such as claude.ai.
    connection_host: str | None = None


class ActivityTarget(BaseModel):
    type: str
    id: uuid.UUID | None
    # What the record is called now; None once it is deleted.
    label: str | None


class ActivityEntry(BaseModel):
    id: int
    occurred_at: datetime
    # "<record>.<verb>": visit.created, expense.updated, proposal.confirmed,
    # agent_key.revoked, user.signed_in, entity.updated ...
    action: str
    actor: ActivityActor
    target: ActivityTarget
    # Names of the fields that changed, never their values.
    fields: list[str]
    # Shared by everything one request or tool call did.
    group_id: uuid.UUID


class ActivityPage(BaseModel):
    entries: list[ActivityEntry]
    # Pass as `before` for older entries; None at the start of the log.
    next_before: int | None


class PrepSectionOut(BaseModel):
    """One part of a visit's prep. Status: ok (nothing to do), act (do something
    before the visit), unknown (Amicus can't tell; confirm it) or info."""

    model_config = ConfigDict(from_attributes=True)

    id: Literal["network", "cost", "authorization", "referral", "preventive"]
    title: str
    status: Literal["ok", "act", "unknown", "info"]
    headline: str
    details: list[str]
    # The glossary term the title names, shown as a tip on it.
    term: str | None


class VisitPrepOut(BaseModel):
    """What to sort out before an upcoming visit (services/visit_prep.py)."""

    model_config = ConfigDict(from_attributes=True)

    patient: str
    date: date
    provider_id: uuid.UUID | None
    provider: str | None
    category: Category | None
    plan_id: uuid.UUID | None
    plan: str | None
    self_pay: bool
    network: Literal["in", "out", "unknown"]
    estimate_total: int | None
    deductible_remaining: int | None
    oop_remaining: int | None
    sections: list[PrepSectionOut]
    ask_provider: list[str]
    ask_insurer: list[str]
    bring: list[str]
    cant_know: list[str]
