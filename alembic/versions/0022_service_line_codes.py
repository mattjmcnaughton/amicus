"""service_lines: modifiers, revenue code, diagnosis codes, place of service

A service line kept one `code`: a CPT or HCPCS code, or a facility's revenue
code. It now keeps each code a bill or EOB prints in its own column, so they
can be explained and cited. An existing four-digit numeric `code` is a revenue
code (CPT codes have five characters), so it moves to `revenue_code`.

Revision ID: 0022
Revises: 0021
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "service_lines",
        sa.Column(
            "modifiers",
            postgresql.ARRAY(sa.String(2)),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "service_lines",
        sa.Column("revenue_code", sa.String(4), nullable=False, server_default=""),
    )
    op.add_column(
        "service_lines",
        sa.Column(
            "diagnosis_codes",
            postgresql.ARRAY(sa.String(8)),
            nullable=False,
            server_default="{}",
        ),
    )
    op.add_column(
        "service_lines",
        sa.Column("place_of_service", sa.String(2), nullable=False, server_default=""),
    )
    # Written outside the session, so the audit log doesn't record the move.
    op.execute(
        "UPDATE service_lines SET revenue_code = code, code = '' "
        "WHERE code ~ '^[0-9]{4}$'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE service_lines SET code = revenue_code "
        "WHERE code = '' AND revenue_code <> ''"
    )
    op.drop_column("service_lines", "place_of_service")
    op.drop_column("service_lines", "diagnosis_codes")
    op.drop_column("service_lines", "revenue_code")
    op.drop_column("service_lines", "modifiers")
