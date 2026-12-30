"""visits.started_from_document: a visit no person has chosen yet

A document's claim that matches no visit starts its own. Until a person edits
that visit or links a claim to it, it makes no other claim wait in Needs a
visit, so where claims land does not depend on the order they are confirmed
in. Existing visits count as chosen.

Revision ID: 0020
Revises: 0019
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "visits",
        sa.Column(
            "started_from_document",
            sa.Boolean(),
            nullable=False,
            server_default="false",
        ),
    )


def downgrade() -> None:
    op.drop_column("visits", "started_from_document")
