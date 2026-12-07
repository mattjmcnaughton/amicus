"""visits and reimbursements

Revision ID: 0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
    )
    op.create_table(
        "entities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=False),
        sa.Column("people", sa.ARRAY(sa.String(length=100)), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner_id"],
            ["users.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_table(
        "entity_members",
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("entity_id", "user_id"),
    )
    op.create_table(
        "visits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("person", sa.String(length=100), nullable=False),
        sa.Column("provider", sa.String(length=200), nullable=False),
        sa.Column("type", sa.String(length=100), nullable=False),
        sa.Column("network", sa.String(length=20), nullable=False),
        sa.Column("billed", sa.Integer(), nullable=False),
        sa.Column("insurance_paid", sa.Integer(), nullable=True),
        sa.Column("you_paid", sa.Integer(), nullable=False),
        sa.Column("paid_with", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "network IN ('in', 'out', 'self_pay', 'not_covered')",
            name="network_allowed",
        ),
        sa.CheckConstraint(
            "paid_with IN ('card', 'cash', 'hsa', 'fsa', 'insurance')",
            name="paid_with_allowed",
        ),
        sa.CheckConstraint("billed >= 0 AND you_paid >= 0", name="amounts_nonnegative"),
        sa.CheckConstraint(
            "insurance_paid IS NULL OR insurance_paid >= 0",
            name="insurance_paid_nonnegative",
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visits_entity_id"), "visits", ["entity_id"], unique=False)
    op.create_table(
        "documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.CheckConstraint("type IN ('bill', 'receipt', 'eob')", name="type_allowed"),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_documents_visit_id"), "documents", ["visit_id"], unique=False
    )
    op.create_table(
        "reimbursements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("pending", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "source IN ('hsa', 'fsa', 'insurance')", name="source_allowed"
        ),
        sa.CheckConstraint("amount > 0", name="amount_positive"),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_reimbursements_visit_id"), "reimbursements", ["visit_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_reimbursements_visit_id"), table_name="reimbursements")
    op.drop_table("reimbursements")
    op.drop_index(op.f("ix_documents_visit_id"), table_name="documents")
    op.drop_table("documents")
    op.drop_index(op.f("ix_visits_entity_id"), table_name="visits")
    op.drop_table("visits")
    op.drop_table("entity_members")
    op.drop_table("entities")
    op.drop_table("users")
