"""check-in schedule and FSA dates

Each Entity gets a time zone and the weekday and hour of its weekly check-in
(default Saturday 9:00 America/New_York). Plans get a health FSA's plan-year
end, grace-period end and claims run-out date, entered by hand.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FSA_DATES = ("fsa_plan_year_end", "fsa_grace_period_end", "fsa_run_out_date")


def upgrade() -> None:
    op.add_column(
        "entities",
        sa.Column(
            "time_zone",
            sa.String(length=64),
            server_default="America/New_York",
            nullable=False,
        ),
    )
    op.add_column(
        "entities",
        sa.Column("checkin_weekday", sa.Integer(), server_default="5", nullable=False),
    )
    op.add_column(
        "entities",
        sa.Column("checkin_hour", sa.Integer(), server_default="9", nullable=False),
    )
    op.create_check_constraint(
        "checkin_weekday", "entities", "checkin_weekday BETWEEN 0 AND 6"
    )
    op.create_check_constraint(
        "checkin_hour", "entities", "checkin_hour BETWEEN 0 AND 23"
    )
    for name in FSA_DATES:
        op.add_column("plans", sa.Column(name, sa.Date(), nullable=True))


def downgrade() -> None:
    for name in FSA_DATES:
        op.drop_column("plans", name)
    op.drop_constraint("checkin_hour", "entities", type_="check")
    op.drop_constraint("checkin_weekday", "entities", type_="check")
    for name in ("checkin_hour", "checkin_weekday", "time_zone"):
        op.drop_column("entities", name)
