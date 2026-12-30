"""messages.thought_harder: the answer came from the stronger chat model

Set on an assistant reply when the person switched on "Think harder", so the
conversation keeps showing which answers cost more. A flag, never a value.

Revision ID: 0023
Revises: 0022
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "thought_harder", sa.Boolean(), nullable=False, server_default="false"
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "thought_harder")
