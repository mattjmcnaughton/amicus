"""industry-standard terms

Renames fields to the terms of the CMS uniform glossary, EOBs and IRS
Publications 969 and 502: visits become expenses, billed/allowed become billed
and allowed amounts, insurance paid becomes plan paid, you paid becomes amount
paid, and network splits into network status and coverage. Adds patient
responsibility. Existing rows, proposals and provenance keep their values.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

EXPENSE_COLUMNS = {
    "person": "patient",
    "billed": "billed_amount",
    "allowed": "allowed_amount",
    "insurance_paid": "plan_paid",
    "you_paid": "amount_paid",
    "paid_with": "payment_method",
    "network": "network_status",
}
PLAN_COLUMNS = {
    "hsa_eligible": "hdhp",
    "year_start": "coverage_period_start",
    "year_end": "coverage_period_end",
    "covered_people": "covered_members",
}
COST_SHARE_COLUMNS = {
    "copay": "copayment",
    "prior_auth": "preauthorization",
    "not_covered": "excluded",
}
# Keys of proposal payloads and of provenance, which name the fields above.
JSON_KEYS = {**EXPENSE_COLUMNS, **PLAN_COLUMNS, **COST_SHARE_COLUMNS}
VALUES = [
    ("accumulators", "kind", "oop_max", "oop_limit"),
    ("plan_deadlines", "kind", "claim_filing", "claim_filing_limit"),
    ("plans", "oon_basis", "usual_customary", "ucr"),
    ("plans", "coverage_tier", "self", "self_only"),
    ("proposals", "kind", "visit_new", "expense_new"),
    ("proposals", "kind", "visit_update", "expense_update"),
]
CHECKS = {
    "expenses": [
        ("network_status_allowed", "network_status IN ('in', 'out')"),
        ("coverage_allowed", "coverage IN ('covered', 'self_pay', 'excluded')"),
        (
            "payment_method_allowed",
            "payment_method IN ('card', 'cash', 'hsa', 'fsa', 'insurance')",
        ),
        ("amounts_nonnegative", "billed_amount >= 0 AND amount_paid >= 0"),
        ("plan_paid_nonnegative", "plan_paid IS NULL OR plan_paid >= 0"),
    ],
    "accumulators": [("kind_allowed", "kind IN ('deductible', 'oop_limit')")],
    "plan_deadlines": [
        (
            "kind_allowed",
            "kind IN ('claim_filing_limit', 'internal_appeal', 'external_review')",
        )
    ],
    "plans": [
        (
            "oon_basis_allowed",
            "oon_basis IN ('medicare_pct', 'ucr', 'plan_allowed', 'none', 'unknown')",
        )
    ],
    "proposals": [
        ("kind_allowed", "kind IN ('expense_new', 'expense_update', 'plan')")
    ],
}
OLD_CHECKS = {
    "visits": [
        ("network_allowed", "network IN ('in', 'out', 'self_pay', 'not_covered')"),
        (
            "paid_with_allowed",
            "paid_with IN ('card', 'cash', 'hsa', 'fsa', 'insurance')",
        ),
        ("amounts_nonnegative", "billed >= 0 AND you_paid >= 0"),
        (
            "insurance_paid_nonnegative",
            "insurance_paid IS NULL OR insurance_paid >= 0",
        ),
    ],
    "accumulators": [("kind_allowed", "kind IN ('deductible', 'oop_max')")],
    "plan_deadlines": [
        (
            "kind_allowed",
            "kind IN ('claim_filing', 'internal_appeal', 'external_review')",
        )
    ],
    "plans": [
        (
            "oon_basis_allowed",
            "oon_basis IN ('medicare_pct', 'usual_customary', 'plan_allowed', "
            "'none', 'unknown')",
        )
    ],
    "proposals": [("kind_allowed", "kind IN ('visit_new', 'visit_update', 'plan')")],
}
FK_TABLES = ("documents", "reimbursements", "proposals")
JSON_COLUMNS = [
    ("proposals", "payload"),
    ("proposals", "provenance"),
    ("plans", "provenance"),
    ("accumulators", "provenance"),
    ("cost_shares", "provenance"),
    ("plan_deadlines", "provenance"),
]


def _drop_checks(checks: dict) -> None:
    for table, rows in checks.items():
        for name, _ in rows:
            op.drop_constraint(name, table, type_="check")


def _create_checks(checks: dict) -> None:
    for table, rows in checks.items():
        for name, sql in rows:
            op.create_check_constraint(name, table, sql)


def _rename_json_keys(mapping: dict[str, str]) -> None:
    for table, column in JSON_COLUMNS:
        for old, new in mapping.items():
            op.execute(
                f"UPDATE {table} SET {column} = ({column} - '{old}') "
                f"|| jsonb_build_object('{new}', {column} -> '{old}') "
                f"WHERE {column} ? '{old}'"
            )


def _rename_values(forward: bool) -> None:
    for table, column, old, new in VALUES:
        a, b = (old, new) if forward else (new, old)
        op.execute(f"UPDATE {table} SET {column} = '{b}' WHERE {column} = '{a}'")


def upgrade() -> None:
    _drop_checks(OLD_CHECKS)
    op.rename_table("visits", "expenses")
    op.execute("ALTER INDEX ix_visits_entity_id RENAME TO ix_expenses_entity_id")
    op.execute("ALTER TABLE expenses RENAME CONSTRAINT visits_pkey TO expenses_pkey")
    op.execute(
        "ALTER TABLE expenses RENAME CONSTRAINT visits_entity_id_fkey "
        "TO expenses_entity_id_fkey"
    )
    for old, new in EXPENSE_COLUMNS.items():
        op.alter_column("expenses", old, new_column_name=new)
    op.add_column(
        "expenses",
        sa.Column("coverage", sa.String(20), nullable=False, server_default="covered"),
    )
    op.add_column("expenses", sa.Column("patient_responsibility", sa.Integer()))
    op.alter_column("expenses", "network_status", nullable=True)
    # Self-pay and not-covered were network values; they are coverage, and no
    # network applies to them.
    op.execute(
        "UPDATE expenses SET coverage = CASE network_status "
        "WHEN 'self_pay' THEN 'self_pay' ELSE 'excluded' END, network_status = NULL "
        "WHERE network_status IN ('self_pay', 'not_covered')"
    )
    op.alter_column("expenses", "coverage", server_default=None)
    for table in FK_TABLES:
        op.alter_column(table, "visit_id", new_column_name="expense_id")
        op.execute(
            f"ALTER TABLE {table} RENAME CONSTRAINT {table}_visit_id_fkey "
            f"TO {table}_expense_id_fkey"
        )
    op.execute("ALTER INDEX ix_documents_visit_id RENAME TO ix_documents_expense_id")
    op.execute(
        "ALTER INDEX ix_reimbursements_visit_id RENAME TO ix_reimbursements_expense_id"
    )
    for old, new in PLAN_COLUMNS.items():
        op.alter_column("plans", old, new_column_name=new)
    for old, new in COST_SHARE_COLUMNS.items():
        op.alter_column("cost_shares", old, new_column_name=new)
    _rename_values(forward=True)
    _rename_json_keys(JSON_KEYS)
    op.execute(
        "UPDATE proposals SET payload = (payload - 'network_status') "
        "|| jsonb_build_object('coverage', CASE payload ->> 'network_status' "
        "WHEN 'self_pay' THEN 'self_pay' ELSE 'excluded' END) "
        "WHERE payload ->> 'network_status' IN ('self_pay', 'not_covered')"
    )
    _create_checks(CHECKS)


def downgrade() -> None:
    _drop_checks(CHECKS)
    op.execute(
        "UPDATE proposals SET payload = (payload - 'coverage') "
        "|| jsonb_build_object('network_status', CASE payload ->> 'coverage' "
        "WHEN 'self_pay' THEN 'self_pay' ELSE 'not_covered' END) "
        "WHERE payload ->> 'coverage' IN ('self_pay', 'excluded')"
    )
    _rename_json_keys({new: old for old, new in JSON_KEYS.items()})
    _rename_values(forward=False)
    for old, new in COST_SHARE_COLUMNS.items():
        op.alter_column("cost_shares", new, new_column_name=old)
    for old, new in PLAN_COLUMNS.items():
        op.alter_column("plans", new, new_column_name=old)
    op.execute(
        "ALTER INDEX ix_reimbursements_expense_id RENAME TO ix_reimbursements_visit_id"
    )
    op.execute("ALTER INDEX ix_documents_expense_id RENAME TO ix_documents_visit_id")
    for table in FK_TABLES:
        op.execute(
            f"ALTER TABLE {table} RENAME CONSTRAINT {table}_expense_id_fkey "
            f"TO {table}_visit_id_fkey"
        )
        op.alter_column(table, "expense_id", new_column_name="visit_id")
    op.execute(
        "UPDATE expenses SET network_status = CASE coverage "
        "WHEN 'self_pay' THEN 'self_pay' ELSE 'not_covered' END "
        "WHERE coverage IN ('self_pay', 'excluded')"
    )
    op.execute("UPDATE expenses SET network_status = 'in' WHERE network_status IS NULL")
    op.alter_column("expenses", "network_status", nullable=False)
    op.drop_column("expenses", "patient_responsibility")
    op.drop_column("expenses", "coverage")
    for old, new in EXPENSE_COLUMNS.items():
        op.alter_column("expenses", new, new_column_name=old)
    op.execute(
        "ALTER TABLE expenses RENAME CONSTRAINT expenses_entity_id_fkey "
        "TO visits_entity_id_fkey"
    )
    op.execute("ALTER TABLE expenses RENAME CONSTRAINT expenses_pkey TO visits_pkey")
    op.execute("ALTER INDEX ix_expenses_entity_id RENAME TO ix_visits_entity_id")
    op.rename_table("expenses", "visits")
    _create_checks(OLD_CHECKS)
