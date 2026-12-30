"""chat tools: chat access, and the records an answer cites

Each Entity gets `chat_access` (summaries or full, default summaries): what
Amicus's chat may read through the shared read tools. Each message gets the
records its answer cited, as kind and id only, and whether Summaries access
refused a tool it needed.

Revision ID: 0015
Revises: 0013
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0015"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entities",
        sa.Column(
            "chat_access",
            sa.String(length=16),
            nullable=False,
            server_default="summaries",
        ),
    )
    op.create_check_constraint(
        "chat_access_allowed", "entities", "chat_access IN ('summaries', 'full')"
    )
    op.add_column(
        "messages",
        sa.Column(
            "citations",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "access_needed", sa.Boolean(), nullable=False, server_default="false"
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "access_needed")
    op.drop_column("messages", "citations")
    op.drop_constraint("chat_access_allowed", "entities", type_="check")
    op.drop_column("entities", "chat_access")
