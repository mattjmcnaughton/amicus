"""SQLAlchemy models. Amounts are integer cents; None means not known yet."""

import json
import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from amicus.services import crypto


class SealedText(TypeDecorator[str]):
    """Text encrypted by the app (services/crypto.py) before it reaches Postgres.

    Text stored before encryption began reads as it is.
    """

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: object) -> str | None:
        return None if value is None else crypto.seal_text(value)

    def process_result_value(self, value: str | None, dialect: object) -> str | None:
        return None if value is None else crypto.open_text(value)


class SealedJSON(TypeDecorator[Any]):
    """JSON encrypted by the app, for provenance that quotes documents."""

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: Any, dialect: object) -> str | None:
        return None if value is None else crypto.seal_text(json.dumps(value))

    def process_result_value(self, value: str | None, dialect: object) -> Any:
        return None if value is None else json.loads(crypto.open_text(value))


PAYMENT_METHODS = ("card", "cash", "hsa", "fsa", "insurance")
NETWORK_STATUSES = ("in", "out")
# Covered by the plan, paid entirely by the patient, or an excluded service.
COVERAGES = ("covered", "self_pay", "excluded")
DOCUMENT_TYPES = (
    "bill", "receipt", "eob", "sbc", "eoc", "appointment", "visit_summary", "other"
)  # fmt: skip
REIMBURSEMENT_SOURCES = ("hsa", "fsa", "insurance")
# Service categories follow the rows of the standard Summary of Benefits and Coverage.
SERVICE_CATEGORIES = (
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
)
PLAN_TYPES = ("hmo", "ppo", "epo", "pos", "other")
TIERS = ("in", "out", "preferred")
OON_BASES = ("medicare_pct", "ucr", "plan_allowed", "none", "unknown")
DEADLINE_KINDS = ("claim_filing_limit", "internal_appeal", "external_review")
# A claim (CMS) is the request to the plan for payment. Adjudicated is "processed".
CLAIM_STATUSES = ("not_submitted", "submitted", "processed", "denied", "appealed")
CLAIM_FILERS = ("provider", "member")
# Outside agents: Summaries reads only computed figures; Full access reads all.
OUTSIDE_ACCESS = ("summaries", "full")
OUTSIDE_MODES = ("read_only", "ask_first", "apply_directly")
# Amicus's own chat: Summaries reads only computed figures; Full access reads all.
CHAT_ACCESS = ("summaries", "full")
PROVIDER_KINDS = ("facility", "professional", "lab", "pharmacy", "other")

# Provenance, per extracted field: {field: {document_id, page, quote, confidence,
# status}} with status one of proposed, confirmed, edited.
Provenance = dict[str, dict[str, Any]]


def _one_of(column: str, values: tuple[str, ...]) -> CheckConstraint:
    listed = ", ".join(f"'{v}'" for v in values)
    return CheckConstraint(f"{column} IN ({listed})", name=f"{column}_allowed")


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("issuer", "subject", name="users_identity_key"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    # The OIDC identity that signs in as this User. Empty for a User added by
    # email who has not signed in yet; their first sign-in claims the record.
    issuer: Mapped[str | None] = mapped_column(String(512))
    subject: Mapped[str | None] = mapped_column(String(512))


class BrowserSession(Base):
    """A signed-in browser. Only the SHA-256 digest of its cookie is stored."""

    __tablename__ = "browser_sessions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LoginTransaction(Base):
    """One pending OIDC redirect: its state, cookie binding, nonce and verifier."""

    __tablename__ = "login_transactions"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    state_digest: Mapped[str] = mapped_column(String(64), unique=True)
    binding_digest: Mapped[str] = mapped_column(String(64))
    nonce: Mapped[str] = mapped_column(String(128))
    verifier: Mapped[str] = mapped_column(String(128))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Entity(Base):
    """A named set of records a User owns and may share with Entity members."""

    __tablename__ = "entities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    # The people expenses are for. Names on the Entity, not logins.
    people: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    # What outside agents (MCP) may do here; only the owner changes these.
    outside_access: Mapped[str] = mapped_column(
        String(16), default="summaries", server_default="summaries"
    )
    outside_mode: Mapped[str] = mapped_column(
        String(16), default="ask_first", server_default="ask_first"
    )
    # What Amicus's chat may read here, for everyone in the Entity; owner only.
    chat_access: Mapped[str] = mapped_column(
        String(16), default="summaries", server_default="summaries"
    )
    # Chat may search the web (Exa through OpenRouter); off until the owner
    # turns it on, since Exa may keep the queries.
    web_search: Mapped[bool] = mapped_column(default=False, server_default="false")
    # The weekly check-in: weekday (Monday 0) and hour in the Entity time zone.
    time_zone: Mapped[str] = mapped_column(
        String(64), default="America/New_York", server_default="America/New_York"
    )
    checkin_weekday: Mapped[int] = mapped_column(Integer, default=5, server_default="5")
    checkin_hour: Mapped[int] = mapped_column(Integer, default=9, server_default="9")

    __table_args__ = (
        _one_of("outside_access", OUTSIDE_ACCESS),
        _one_of("outside_mode", OUTSIDE_MODES),
        _one_of("chat_access", CHAT_ACCESS),
        CheckConstraint("checkin_weekday BETWEEN 0 AND 6", name="checkin_weekday"),
        CheckConstraint("checkin_hour BETWEEN 0 AND 23", name="checkin_hour"),
    )


class AgentKey(Base):
    """What an outside agent sends to /mcp, for one User and one Entity.

    Only SHA-256 digests are kept. A row with a ``client_id`` is a connection
    an app made through OAuth: ``key_digest`` is its current access token's,
    good until ``expires_at``, and refreshing rotates both tokens on this row.
    """

    __tablename__ = "agent_keys"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(client_id, client_host, expires_at, refresh_digest,"
            " refresh_expires_at) IN (0, 5)"
            " AND (client_id IS NOT NULL OR previous_refresh_digest IS NULL)",
            name="agent_keys_connection",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(64))
    key_digest: Mapped[str] = mapped_column(String(64), unique=True)
    hint: Mapped[str] = mapped_column(String(4))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The app that connected: its metadata document's URL, and that URL's host.
    client_id: Mapped[str | None] = mapped_column(Text)
    client_host: Mapped[str | None] = mapped_column(Text)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    # The refresh token the last refresh replaced: seeing it again means a leak.
    previous_refresh_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    refresh_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentWrite(Base):
    """One change an outside agent asked for over MCP, under a request ID it chose.

    In Apply directly it is applied at once; in Ask first it stays open until a
    person applies or declines it in Amicus. A retry with the same request ID
    returns this row instead of writing twice.
    """

    __tablename__ = "agent_writes"
    __table_args__ = (
        _one_of("status", ("open", "applied", "declined")),
        UniqueConstraint("agent_key_id", "request_id", name="agent_writes_request"),
        Index("ix_agent_writes_entity_status", "entity_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE")
    )
    agent_key_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("agent_keys.id", ondelete="CASCADE")
    )
    request_id: Mapped[uuid.UUID] = mapped_column()
    tool: Mapped[str] = mapped_column(String(40))
    arguments: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(16), default="open")
    # What the write returned once applied.
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The person who applied or declined it; none when applied directly.
    answered_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )


class OAuthRequest(Base):
    """One app's request to connect, bound to the browser that started it.

    The browser holds the binding in a cookie; only its digest is stored, as is
    the code's. ``user_id`` is the person who answered, ``entity_id`` the
    Entity they let the app reach, and ``agent_key_id`` the connection its
    code made.
    """

    __tablename__ = "oauth_requests"
    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'approved', 'denied')"
            " AND (status = 'pending') = (user_id IS NULL)"
            " AND (status = 'approved') = (code_digest IS NOT NULL)"
            " AND (status = 'approved') = (entity_id IS NOT NULL)",
            name="oauth_requests_status",
        ),
        Index("ix_oauth_requests_user_answered", "user_id", "answered_at"),
        Index("ix_oauth_requests_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    client_id: Mapped[str] = mapped_column(Text)
    client_name: Mapped[str] = mapped_column(String(60))
    client_host: Mapped[str] = mapped_column(Text)
    redirect_uri: Mapped[str] = mapped_column(Text)
    # Every redirect URI the app lists is loopback: it runs on a computer.
    loopback: Mapped[bool] = mapped_column(Boolean)
    code_challenge: Mapped[str] = mapped_column(String(128))
    state: Mapped[str | None] = mapped_column(Text)
    binding_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), server_default="pending")
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE")
    )
    name: Mapped[str | None] = mapped_column(String(64))
    answered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_digest: Mapped[str | None] = mapped_column(String(64), unique=True)
    code_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    code_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    agent_key_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("agent_keys.id", ondelete="CASCADE")
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EntityMember(Base):
    __tablename__ = "entity_members"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class Provider(Base):
    """A care provider (CMS "Provider"), one record per Entity reused by every expense.

    Network status is not stored here: it depends on the plan and the date.
    """

    __tablename__ = "providers"
    __table_args__ = (
        _one_of("kind", PROVIDER_KINDS),
        UniqueConstraint("entity_id", "name", name="providers_entity_name_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="professional")
    npi: Mapped[str] = mapped_column(String(10), default="")
    # As a bill or EOB prints it, such as "12 Example Parkway, Springfield, ST".
    address: Mapped[str] = mapped_column(String(300), default="", server_default="")
    note: Mapped[str] = mapped_column(Text, default="")


class Visit(Base):
    """One patient's care on one occasion (an encounter). Holds that care's claims."""

    __tablename__ = "visits"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    patient: Mapped[str] = mapped_column(String(100))
    summary: Mapped[str] = mapped_column(String(200))
    note: Mapped[str] = mapped_column(Text, default="")
    # Who the care is with and what kind it is, when known (for an upcoming
    # visit, before any claim says so).
    provider_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("providers.id", ondelete="SET NULL", name="visits_provider_id_fkey")
    )
    category: Mapped[str | None] = mapped_column(String(40))
    provider_record: Mapped[Provider | None] = relationship(lazy="selectin")
    # Set when every claim for the visit has arrived, or none is expected.
    all_claims_in: Mapped[bool] = mapped_column(default=False, server_default="false")
    no_claim_expected: Mapped[bool] = mapped_column(
        default=False, server_default="false"
    )
    # Started on its own when a document's claim matched no visit. Until a person
    # edits it or links a claim to it, it makes no other claim wait (see
    # ledger.build_expense), so where claims land does not depend on the order
    # they are confirmed in.
    started_from_document: Mapped[bool] = mapped_column(
        default=False, server_default="false"
    )
    # Its claims: one expense per provider that billed for this care.
    claims: Mapped[list["Expense"]] = relationship(
        lazy="selectin", order_by="Expense.date", back_populates="visit"
    )


class CheckinAnswer(Base):
    """One person's "No visits" answer to a weekly check-in.

    A visit dated in the check-in's week also answers it, so only the answer
    that leaves no record is stored.
    """

    __tablename__ = "checkin_answers"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    checkin_on: Mapped[date] = mapped_column(Date, primary_key=True)
    patient: Mapped[str] = mapped_column(String(100), primary_key=True)
    answered_by: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    answered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Expense(Base):
    """One medical expense (IRS term), including self-paid ones.

    One provider's charge for a visit. When the plan is billed, its Claim record
    holds the claim's number and status, and its service lines the detail.

    Field names follow the CMS uniform glossary and EOB terms: billed amount,
    allowed amount, plan paid, patient responsibility (what the plan says you
    owe) and amount paid (what actually left your pocket).
    """

    __tablename__ = "expenses"
    __table_args__ = (
        _one_of("network_status", NETWORK_STATUSES),
        _one_of("coverage", COVERAGES),
        _one_of("payment_method", PAYMENT_METHODS),
        CheckConstraint(
            "billed_amount >= 0 AND amount_paid >= 0", name="amounts_nonnegative"
        ),
        CheckConstraint(
            "plan_paid IS NULL OR plan_paid >= 0",
            name="plan_paid_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    # None while an expense from an EOB waits for someone to pick its visit.
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="SET NULL", name="expenses_visit_id_fkey"),
        index=True,
    )
    provider_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("providers.id", name="expenses_provider_id_fkey"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    patient: Mapped[str] = mapped_column(String(100))
    type: Mapped[str] = mapped_column(String(100))
    # In or out of network; None when no network applies (self-pay, excluded).
    network_status: Mapped[str | None] = mapped_column(String(20))
    coverage: Mapped[str] = mapped_column(String(20), default="covered")
    billed_amount: Mapped[int] = mapped_column(Integer)
    plan_paid: Mapped[int | None] = mapped_column(Integer)
    amount_paid: Mapped[int] = mapped_column(Integer)
    payment_method: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")
    # Usually from an EOB; None means not known yet.
    allowed_amount: Mapped[int | None] = mapped_column(Integer)
    patient_responsibility: Mapped[int | None] = mapped_column(Integer)
    deductible_applied: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(40))
    # A qualified medical expense (IRS 502), which an HSA or FSA may reimburse.
    qualified_medical_expense: Mapped[bool] = mapped_column(
        default=True, server_default="true"
    )

    claim: Mapped["Claim | None"] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    provider_record: Mapped[Provider] = relationship(lazy="joined", innerjoin=True)
    visit: Mapped[Visit | None] = relationship(back_populates="claims")
    service_lines: Mapped[list["ServiceLine"]] = relationship(
        cascade="all, delete-orphan", order_by="ServiceLine.position", lazy="selectin"
    )
    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", order_by="Document.id", lazy="selectin"
    )
    reimbursements: Mapped[list["Reimbursement"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Reimbursement.date",
        lazy="selectin",
    )

    @property
    def provider(self) -> str:
        return self.provider_record.name


class ServiceLine(Base):
    """A billable service inside a claim (X12 837 loop 2400, 835 loop 2110)."""

    __tablename__ = "service_lines"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer, default=0)
    # The procedure code: CPT or HCPCS Level II (or CDT), as printed.
    code: Mapped[str] = mapped_column(String(20), default="")
    # Up to four two-character modifiers on the procedure code, such as 25.
    modifiers: Mapped[list[str]] = mapped_column(
        ARRAY(String(2)), default=list, server_default="{}"
    )
    # A facility claim's UB-04 revenue code, four digits such as 0450.
    revenue_code: Mapped[str] = mapped_column(String(4), default="", server_default="")
    # ICD-10-CM diagnosis codes the line was billed for, with their dot.
    diagnosis_codes: Mapped[list[str]] = mapped_column(
        ARRAY(String(8)), default=list, server_default="{}"
    )
    # CMS place of service, two digits such as 11 (office).
    place_of_service: Mapped[str] = mapped_column(
        String(2), default="", server_default=""
    )
    description: Mapped[str] = mapped_column(String(200), default="")
    date: Mapped[date | None] = mapped_column(Date, nullable=True)
    units: Mapped[int] = mapped_column(Integer, default=1)
    billed_amount: Mapped[int | None] = mapped_column(Integer)
    allowed_amount: Mapped[int | None] = mapped_column(Integer)
    plan_paid: Mapped[int | None] = mapped_column(Integer)
    deductible_applied: Mapped[int | None] = mapped_column(Integer)
    copayment: Mapped[int | None] = mapped_column(Integer)
    coinsurance: Mapped[int | None] = mapped_column(Integer)
    patient_responsibility: Mapped[int | None] = mapped_column(Integer)


class Payment(Base):
    """Money that left your pocket, with optional proof. May cover several expenses."""

    __tablename__ = "payments"
    __table_args__ = (
        _one_of("payment_method", PAYMENT_METHODS),
        CheckConstraint("amount > 0", name="payment_amount_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    amount: Mapped[int] = mapped_column(Integer)
    payment_method: Mapped[str] = mapped_column(String(20))
    # A transaction or confirmation ID from the card statement or HSA portal.
    confirmation_id: Mapped[str] = mapped_column(String(100), default="")
    # A receipt image or PDF proving the payment.
    proof_document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    allocations: Mapped[list["PaymentAllocation"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin", back_populates="payment"
    )


class PaymentAllocation(Base):
    """The part of a payment that paid one expense."""

    __tablename__ = "payment_allocations"
    __table_args__ = (CheckConstraint("amount > 0", name="allocation_amount_positive"),)

    payment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("payments.id", ondelete="CASCADE"), primary_key=True
    )
    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), primary_key=True
    )
    amount: Mapped[int] = mapped_column(Integer)
    payment: Mapped[Payment] = relationship(back_populates="allocations", lazy="joined")


class Document(Base):
    """A bill, receipt, EOB or plan document. Seeded documents have no file."""

    __tablename__ = "documents"
    __table_args__ = (_one_of("type", DOCUMENT_TYPES),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    expense_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(String(100))
    content_type: Mapped[str | None] = mapped_column(String(50))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    pages: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class DocumentFile(Base):
    """An uploaded file's bytes, sealed with its own key (services/crypto.py).

    Kept apart from documents so listing documents never loads file bytes.
    """

    __tablename__ = "document_files"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    # The master key version that wrapped the data key.
    key_version: Mapped[int] = mapped_column(Integer)
    wrapped_key: Mapped[bytes] = mapped_column(LargeBinary)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)


class DocumentPage(Base):
    """One PDF page's own text layer, read locally (services/pdf_pages.py), sealed.

    `has_text` is false for a page without a text layer (a scan or photo), which
    is the only kind a model is sent as an image.
    """

    __tablename__ = "document_pages"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page: Mapped[int] = mapped_column(Integer, primary_key=True)  # 1-based
    text: Mapped[str] = mapped_column(SealedText)
    has_text: Mapped[bool] = mapped_column(Boolean)


class Claim(Base):
    """The request to the plan for an expense (CMS "Claim"). One per expense for now."""

    __tablename__ = "claims"
    __table_args__ = (
        _one_of("status", CLAIM_STATUSES),
        _one_of("filed_by", CLAIM_FILERS),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(20))
    claim_number: Mapped[str] = mapped_column(String(50), default="")
    filed_by: Mapped[str] = mapped_column(String(20), default="provider")
    submitted_on: Mapped[date | None] = mapped_column(Date)
    processed_on: Mapped[date | None] = mapped_column(Date)
    denial_reason: Mapped[str] = mapped_column(Text, default="")


class Reimbursement(Base):
    """Money paid back for an expense: a separate record linked to it."""

    __tablename__ = "reimbursements"
    __table_args__ = (
        _one_of("source", REIMBURSEMENT_SOURCES),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    expense_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("expenses.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    source: Mapped[str] = mapped_column(String(20))
    amount: Mapped[int] = mapped_column(Integer)
    pending: Mapped[bool] = mapped_column(default=False)


class ModelKey(Base):
    """A User's own OpenRouter key: Fernet ciphertext, and its last four characters."""

    __tablename__ = "model_keys"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    ciphertext: Mapped[str] = mapped_column(Text)
    hint: Mapped[str] = mapped_column(String(4))


class Conversation(Base):
    """One person's chat in an Entity. Each person keeps their own."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(SealedText)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    messages: Mapped[list["Message"]] = relationship(
        cascade="all, delete-orphan", order_by="Message.created_at", lazy="selectin"
    )


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (_one_of("role", ("user", "assistant")),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(10))
    text: Mapped[str] = mapped_column(SealedText)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    # The records an answer cites, in order: [{kind, id}]. Labels and next steps
    # are read from the records when the conversation loads, so they stay current.
    citations: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    # The answer needed a record-level tool that Summaries access refused.
    access_needed: Mapped[bool] = mapped_column(default=False, server_default="false")
    # The answer came from the stronger, costlier model ("Think harder").
    thought_harder: Mapped[bool] = mapped_column(default=False, server_default="false")
    # What the answer searched on the web and the pages it cited, sealed:
    # {queries: [str], sources: [{url, title}], off: bool}; web citations number
    # into sources. off: a search was wanted while web search was off.
    web_search: Mapped[dict[str, Any] | None] = mapped_column(SealedJSON)
    # clock_timestamp, not now(): a question and its reply share a transaction,
    # and now() would give both the same time and no reliable order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Proposal(Base):
    """An expense or plan the model proposed from a document; saved once confirmed."""

    __tablename__ = "proposals"
    __table_args__ = (
        _one_of("kind", ("expense_new", "expense_update", "plan", "visit_new")),
        _one_of("status", ("proposed", "confirmed", "discarded")),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    expense_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("expenses.id", ondelete="SET NULL")
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL")
    )
    # The visit a confirmed visit_new proposal made.
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="SET NULL", name="proposals_visit_id_fkey")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    provenance: Mapped[Provenance] = mapped_column(SealedJSON, default=dict)
    # Order among one reply's proposals: an EOB's claims, as the document lists them.
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # An earlier import this may repeat, to warn about (never to refuse):
    # {reason: same_file | same_claim_number, date, expense_id}. IDs and dates only.
    duplicate: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class Plan(Base):
    """A health plan on an Entity, covering named people. Counts only once confirmed."""

    __tablename__ = "plans"
    __table_args__ = (
        _one_of("status", ("proposed", "confirmed")),
        _one_of("plan_type", PLAN_TYPES),
        _one_of("oon_basis", OON_BASES),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(20), default="proposed")
    payer: Mapped[str] = mapped_column(String(200), default="")
    name: Mapped[str] = mapped_column(String(200), default="")
    plan_type: Mapped[str] = mapped_column(String(10), default="other")
    hdhp: Mapped[bool | None] = mapped_column()
    coverage_tier: Mapped[str | None] = mapped_column(String(20))
    coverage_period_start: Mapped[date | None] = mapped_column(Date)
    coverage_period_end: Mapped[date | None] = mapped_column(Date)
    covered_members: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    group_number: Mapped[str | None] = mapped_column(String(50))
    oon_basis: Mapped[str] = mapped_column(String(20), default="unknown")
    oon_basis_pct: Mapped[int | None] = mapped_column(Integer)
    balance_billing_note: Mapped[str] = mapped_column(Text, default="")
    # A health FSA's dates (IRS 969), entered by hand: the plan year's end, the
    # grace period's end for new expenses, and the run-out date for filing claims.
    fsa_plan_year_end: Mapped[date | None] = mapped_column(Date)
    fsa_grace_period_end: Mapped[date | None] = mapped_column(Date)
    fsa_run_out_date: Mapped[date | None] = mapped_column(Date)
    provenance: Mapped[Provenance] = mapped_column(SealedJSON, default=dict)

    accumulators: Mapped[list["Accumulator"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    cost_shares: Mapped[list["CostShare"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    deadlines: Mapped[list["PlanDeadline"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )
    tiers: Mapped[list["NetworkTier"]] = relationship(
        cascade="all, delete-orphan", lazy="selectin"
    )


class NetworkTier(Base):
    __tablename__ = "network_tiers"
    __table_args__ = (_one_of("key", TIERS),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    key: Mapped[str] = mapped_column(String(10))
    label: Mapped[str] = mapped_column(String(100))


class Accumulator(Base):
    """A deductible or out-of-pocket limit. Progress is derived, never stored."""

    __tablename__ = "accumulators"
    __table_args__ = (
        _one_of("tier", TIERS),
        _one_of("kind", ("deductible", "oop_limit")),
        _one_of("scope", ("individual", "family")),
        CheckConstraint(
            "family_rule IS NULL OR family_rule IN ('embedded', 'aggregate')",
            name="family_rule_allowed",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    tier: Mapped[str] = mapped_column(String(10))
    kind: Mapped[str] = mapped_column(String(20))
    scope: Mapped[str] = mapped_column(String(20))
    amount: Mapped[int | None] = mapped_column(Integer)
    family_rule: Mapped[str | None] = mapped_column(String(20))
    provenance: Mapped[Provenance] = mapped_column(SealedJSON, default=dict)


class CostShare(Base):
    """What a person pays for one service category in one network tier."""

    __tablename__ = "cost_shares"
    __table_args__ = (
        _one_of("tier", TIERS),
        _one_of("category", SERVICE_CATEGORIES),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    tier: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(40))
    copayment: Mapped[int | None] = mapped_column(Integer)
    coinsurance_pct: Mapped[int | None] = mapped_column(Integer)
    deductible_applies: Mapped[bool | None] = mapped_column()
    preauthorization: Mapped[bool | None] = mapped_column()
    excluded: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[Provenance] = mapped_column(SealedJSON, default=dict)


class PlanDeadline(Base):
    __tablename__ = "plan_deadlines"
    __table_args__ = (_one_of("kind", DEADLINE_KINDS),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("plans.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    window_days: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[Provenance] = mapped_column(SealedJSON, default=dict)


PUSH_OUTCOMES = ("pending", "delivered", "gone", "error", "disabled")


class PushDevice(Base):
    """A browser's Web Push subscription, registered by a signed-in User.

    The endpoint and keys are a capability to push to that browser: never
    logged or returned. A Device belongs to whoever registered it last.
    """

    __tablename__ = "push_devices"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(String(2000), unique=True)
    p256dh: Mapped[str] = mapped_column(String(120))
    auth: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    registered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class NotificationPreference(Base):
    """What a User wants pushed, for every Entity they reach. A missing row reads
    as everything on. The hour is each Entity's check-in hour."""

    __tablename__ = "notification_preferences"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    checkin_due: Mapped[bool] = mapped_column(default=True, server_default="true")
    checkin_reminder: Mapped[bool] = mapped_column(default=True, server_default="true")
    deadlines: Mapped[bool] = mapped_column(default=True, server_default="true")


class NotificationSend(Base):
    """One kind sent to one User about one Entity on one local date.

    Inserted before delivery, so a retried, overlapping or crashed tick never
    sends a kind twice that day; a crash after the claim loses that notice
    instead. `kind` is not constrained, so new kinds need no migration.
    """

    __tablename__ = "notification_sends"
    __table_args__ = (_one_of("outcome", PUSH_OUTCOMES),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    kind: Mapped[str] = mapped_column(String(30), primary_key=True)
    local_date: Mapped[date] = mapped_column(Date, primary_key=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    outcome: Mapped[str] = mapped_column(
        String(10), default="pending", server_default="pending"
    )


ACCESS_REQUEST_STATUSES = ("pending", "approved", "declined")


class AccessRequest(Base):
    """An email left on the signed-out landing page, asking to use Amicus.

    Not a User and outside every Entity: admission is still the OIDC allowlist.
    The operator reads and answers these with `python -m amicus.access_requests`.
    """

    __tablename__ = "access_requests"
    __table_args__ = (_one_of("status", ACCESS_REQUEST_STATUSES),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    # Lowercased by the API; one row per address.
    email: Mapped[str] = mapped_column(String(320), unique=True)
    note: Mapped[str] = mapped_column(String(500), default="", server_default="")
    status: Mapped[str] = mapped_column(
        String(10), default="pending", server_default="pending"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


REPORT_KINDS = ("bug", "idea", "fix")
REPORT_STATUSES = ("open", "done", "wont_do")


class BugReport(Base):
    """An admin's note about Amicus itself, kept only in Amicus.

    Not health data and outside every Entity. The note is the only free text;
    ``context`` holds only diagnostics the API checked against fixed patterns.
    """

    __tablename__ = "bug_reports"
    __table_args__ = (
        _one_of("kind", REPORT_KINDS),
        _one_of("status", REPORT_STATUSES),
        CheckConstraint(
            "(status = 'open') = (resolved_at IS NULL)", name="bug_reports_resolved"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(4))
    note: Mapped[str] = mapped_column(String(2000))
    context: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(7), server_default="open")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditEvent(Base):
    """One entry in the audit log (``amicus/audit.py``): IDs, never values.

    An entry belongs to an Entity, or to one person for their own sign-ins and
    AI key, and goes when that Entity or person does. Records it names may be
    gone; ``target_id`` then points at nothing. Triggers refuse UPDATE, and
    DELETE while its Entity or person still exists.
    """

    __tablename__ = "audit_events"
    __table_args__ = (
        CheckConstraint(
            "num_nonnulls(entity_id, user_id) = 1", name="audit_events_one_scope"
        ),
        Index("ix_audit_events_entity", "entity_id", "id"),
        Index("ix_audit_events_user", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    entity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE")
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE")
    )
    # user, chat (id: whose chat), agent_key (an MCP key or OAuth connection), system
    actor_type: Mapped[str] = mapped_column(String(16))
    actor_id: Mapped[uuid.UUID | None] = mapped_column()
    action: Mapped[str] = mapped_column(String(48))
    target_type: Mapped[str] = mapped_column(String(32))
    target_id: Mapped[uuid.UUID | None] = mapped_column()
    # Names of the columns that changed; never their values.
    fields: Mapped[list[str]] = mapped_column(ARRAY(String(64)), default=list)
    # Shared by everything one request or tool call did.
    group_id: Mapped[uuid.UUID] = mapped_column()
