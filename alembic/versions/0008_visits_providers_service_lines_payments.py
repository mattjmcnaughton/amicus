"""Visits, providers, service lines and payments.

An expense becomes one provider's claim for a visit. Existing data is backfilled:
one provider record per Entity and provider name, and one visit per expense,
reusing the expense's ID so no mapping table is needed. A backfilled visit
counts as having all its claims when its one claim already has an EOB. Payments
start empty: an existing expense keeps its amount paid, and proof is recorded
from now on.

Revision ID: 0008
Revises: 0007
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

AMOUNT_COLUMNS = (
    "billed_amount",
    "allowed_amount",
    "plan_paid",
    "deductible_applied",
    "copayment",
    "coinsurance",
    "patient_responsibility",
)


def upgrade() -> None:
    op.create_table(
        "providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("npi", sa.String(length=10), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('facility', 'professional', 'lab', 'pharmacy', 'other')",
            name="kind_allowed",
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("entity_id", "name", name="providers_entity_name_key"),
    )
    op.create_index(op.f("ix_providers_entity_id"), "providers", ["entity_id"])
    op.create_table(
        "visits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("patient", sa.String(length=100), nullable=False),
        sa.Column("summary", sa.String(length=200), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "all_claims_in", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "no_claim_expected", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_visits_entity_id"), "visits", ["entity_id"])
    op.create_table(
        "service_lines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=20), nullable=False),
        sa.Column("description", sa.String(length=200), nullable=False),
        sa.Column("date", sa.Date(), nullable=True),
        sa.Column("units", sa.Integer(), nullable=False),
        *(sa.Column(c, sa.Integer(), nullable=True) for c in AMOUNT_COLUMNS),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_service_lines_expense_id"), "service_lines", ["expense_id"]
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("payment_method", sa.String(length=20), nullable=False),
        sa.Column("confirmation_id", sa.String(length=100), nullable=False),
        sa.Column("proof_document_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "payment_method IN ('card', 'cash', 'hsa', 'fsa', 'insurance')",
            name="payment_method_allowed",
        ),
        sa.CheckConstraint("amount > 0", name="payment_amount_positive"),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["proof_document_id"], ["documents.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_payments_entity_id"), "payments", ["entity_id"])
    op.create_table(
        "payment_allocations",
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("expense_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.CheckConstraint("amount > 0", name="allocation_amount_positive"),
        sa.ForeignKeyConstraint(["expense_id"], ["expenses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["payment_id"], ["payments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("payment_id", "expense_id"),
    )

    op.add_column("expenses", sa.Column("visit_id", sa.Uuid(), nullable=True))
    op.add_column("expenses", sa.Column("provider_id", sa.Uuid(), nullable=True))
    op.execute(
        """
        INSERT INTO providers (id, entity_id, name, kind, npi, note)
        SELECT gen_random_uuid(), entity_id, provider, 'professional', '', ''
        FROM (SELECT DISTINCT entity_id, provider FROM expenses) AS named
        """
    )
    op.execute(
        """
        UPDATE expenses SET provider_id = providers.id
        FROM providers
        WHERE providers.entity_id = expenses.entity_id
          AND providers.name = expenses.provider
        """
    )
    op.execute(
        """
        INSERT INTO visits
            (id, entity_id, date, patient, summary, note,
             all_claims_in, no_claim_expected)
        SELECT e.id, e.entity_id, e.date, e.patient,
               left(e.type || ' at ' || e.provider, 200), '',
               EXISTS (
                   SELECT 1 FROM documents d
                   WHERE d.expense_id = e.id AND d.type = 'eob'
               ) OR EXISTS (
                   SELECT 1 FROM claims c
                   WHERE c.expense_id = e.id AND c.status = 'processed'
               ),
               e.coverage <> 'covered'
        FROM expenses e
        """
    )
    op.execute("UPDATE expenses SET visit_id = id")
    op.alter_column("expenses", "provider_id", nullable=False)
    op.create_index(op.f("ix_expenses_provider_id"), "expenses", ["provider_id"])
    op.create_index(op.f("ix_expenses_visit_id"), "expenses", ["visit_id"])
    op.create_foreign_key(
        "expenses_visit_id_fkey",
        "expenses",
        "visits",
        ["visit_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "expenses_provider_id_fkey", "expenses", "providers", ["provider_id"], ["id"]
    )
    op.drop_column("expenses", "provider")


def downgrade() -> None:
    op.add_column(
        "expenses", sa.Column("provider", sa.String(length=200), nullable=True)
    )
    op.execute(
        """
        UPDATE expenses SET provider = providers.name
        FROM providers WHERE providers.id = expenses.provider_id
        """
    )
    op.alter_column("expenses", "provider", nullable=False)
    op.drop_constraint("expenses_provider_id_fkey", "expenses", type_="foreignkey")
    op.drop_constraint("expenses_visit_id_fkey", "expenses", type_="foreignkey")
    op.drop_index(op.f("ix_expenses_visit_id"), table_name="expenses")
    op.drop_index(op.f("ix_expenses_provider_id"), table_name="expenses")
    op.drop_column("expenses", "provider_id")
    op.drop_column("expenses", "visit_id")
    op.drop_table("payment_allocations")
    op.drop_index(op.f("ix_payments_entity_id"), table_name="payments")
    op.drop_table("payments")
    op.drop_index(op.f("ix_service_lines_expense_id"), table_name="service_lines")
    op.drop_table("service_lines")
    op.drop_index(op.f("ix_visits_entity_id"), table_name="visits")
    op.drop_table("visits")
    op.drop_index(op.f("ix_providers_entity_id"), table_name="providers")
    op.drop_table("providers")
