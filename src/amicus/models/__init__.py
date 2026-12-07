"""SQLAlchemy models. Amounts are integer cents; None means not known yet."""

import uuid
from datetime import date

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

PAID_WITH = ("card", "cash", "hsa", "fsa", "insurance")
NETWORKS = ("in", "out", "self_pay", "not_covered")
DOCUMENT_TYPES = ("bill", "receipt", "eob")
REIMBURSEMENT_SOURCES = ("hsa", "fsa", "insurance")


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

    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", order_by="Document.id", lazy="selectin"
    )
    reimbursements: Mapped[list["Reimbursement"]] = relationship(
        cascade="all, delete-orphan",
        order_by="Reimbursement.date",
        lazy="selectin",
    )


class Document(Base):
    """Metadata for a bill, receipt or EOB. Files arrive with Slice 2."""

    __tablename__ = "documents"
    __table_args__ = (_one_of("type", DOCUMENT_TYPES),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    visit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("visits.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(20))
    label: Mapped[str] = mapped_column(String(100))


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
