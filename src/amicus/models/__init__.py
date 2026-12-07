"""SQLAlchemy models. Amounts are integer cents; None means not known yet."""

import uuid
from datetime import date, datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PAID_WITH = ("card", "cash", "hsa", "fsa", "insurance")
NETWORKS = ("in", "out", "self_pay", "not_covered")
DOCUMENT_TYPES = ("bill", "receipt", "eob", "sbc", "eoc", "other")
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
OON_BASES = ("medicare_pct", "usual_customary", "plan_allowed", "none", "unknown")
DEADLINE_KINDS = ("claim_filing", "internal_appeal", "external_review")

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

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True)


class Entity(Base):
    """A named set of records a User owns and may share with Entity members."""

    __tablename__ = "entities"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    # The people visits are for. Names on the Entity, not logins.
    people: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)


class EntityMember(Base):
    __tablename__ = "entity_members"

    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )


class Visit(Base):
    """One visit or health expense, including self-paid ones."""

    __tablename__ = "visits"
    __table_args__ = (
        _one_of("network", NETWORKS),
        _one_of("paid_with", PAID_WITH),
        CheckConstraint("billed >= 0 AND you_paid >= 0", name="amounts_nonnegative"),
        CheckConstraint(
            "insurance_paid IS NULL OR insurance_paid >= 0",
            name="insurance_paid_nonnegative",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    date: Mapped[date] = mapped_column(Date)
    person: Mapped[str] = mapped_column(String(100))
    provider: Mapped[str] = mapped_column(String(200))
    type: Mapped[str] = mapped_column(String(100))
    network: Mapped[str] = mapped_column(String(20))
    billed: Mapped[int] = mapped_column(Integer)
    insurance_paid: Mapped[int | None] = mapped_column(Integer)
    you_paid: Mapped[int] = mapped_column(Integer)
    paid_with: Mapped[str] = mapped_column(String(20))
    note: Mapped[str] = mapped_column(Text, default="")
    # Usually from an EOB; None means not known yet.
    allowed: Mapped[int | None] = mapped_column(Integer)
    deductible_applied: Mapped[int | None] = mapped_column(Integer)
    category: Mapped[str | None] = mapped_column(String(40))

    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", order_by="Document.id", lazy="selectin"
    )
    reimbursements: Mapped[list["Reimbursement"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Reimbursement.date",
        lazy="selectin",
    )


class Document(Base):
    """A bill, receipt, EOB or plan document. Seeded documents have no file."""

    __tablename__ = "documents"
    __table_args__ = (_one_of("type", DOCUMENT_TYPES),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    entity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("entities.id", ondelete="CASCADE"), index=True
    )
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(String(100))
    # The stored file's generated name under UPLOAD_DIR; never the uploaded name.
    storage_key: Mapped[str | None] = mapped_column(String(64))
    content_type: Mapped[str | None] = mapped_column(String(50))
    size_bytes: Mapped[int | None] = mapped_column(Integer)
    pages: Mapped[int | None] = mapped_column(Integer)
    sha256: Mapped[str | None] = mapped_column(String(64))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Reimbursement(Base):
    """Money paid back for a visit: a separate record linked to it."""

    __tablename__ = "reimbursements"
    __table_args__ = (
        _one_of("source", REIMBURSEMENT_SOURCES),
        CheckConstraint("amount > 0", name="amount_positive"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    visit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("visits.id", ondelete="CASCADE"), index=True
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
    title: Mapped[str] = mapped_column(String(200))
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
    text: Mapped[str] = mapped_column(Text)
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL")
    )
    # clock_timestamp, not now(): a question and its reply share a transaction,
    # and now() would give both the same time and no reliable order.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.clock_timestamp()
    )


class Proposal(Base):
    """A visit the model proposed from a document. Nothing is saved until confirmed."""

    __tablename__ = "proposals"
    __table_args__ = (
        _one_of("kind", ("visit_new", "visit_update", "plan")),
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
    visit_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("visits.id", ondelete="SET NULL")
    )
    plan_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL")
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    provenance: Mapped[Provenance] = mapped_column(JSONB, default=dict)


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
    hsa_eligible: Mapped[bool | None] = mapped_column()
    coverage_tier: Mapped[str | None] = mapped_column(String(20))
    year_start: Mapped[date | None] = mapped_column(Date)
    year_end: Mapped[date | None] = mapped_column(Date)
    covered_people: Mapped[list[str]] = mapped_column(ARRAY(String(100)), default=list)
    group_number: Mapped[str | None] = mapped_column(String(50))
    oon_basis: Mapped[str] = mapped_column(String(20), default="unknown")
    oon_basis_pct: Mapped[int | None] = mapped_column(Integer)
    balance_billing_note: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[Provenance] = mapped_column(JSONB, default=dict)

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
    """A deductible or out-of-pocket maximum. Progress is derived, never stored."""

    __tablename__ = "accumulators"
    __table_args__ = (
        _one_of("tier", TIERS),
        _one_of("kind", ("deductible", "oop_max")),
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
    provenance: Mapped[Provenance] = mapped_column(JSONB, default=dict)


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
    copay: Mapped[int | None] = mapped_column(Integer)
    coinsurance_pct: Mapped[int | None] = mapped_column(Integer)
    deductible_applies: Mapped[bool | None] = mapped_column()
    prior_auth: Mapped[bool | None] = mapped_column()
    not_covered: Mapped[bool] = mapped_column(default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    provenance: Mapped[Provenance] = mapped_column(JSONB, default=dict)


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
    provenance: Mapped[Provenance] = mapped_column(JSONB, default=dict)
