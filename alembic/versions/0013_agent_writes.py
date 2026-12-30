"""agent writes

Each change an outside agent asks for over MCP, under a request ID it chose:
applied at once in Apply directly, or open until a person answers it in Ask
first.

Revision ID: 0013
Revises: 0014
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0013"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "agent_writes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("agent_key_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("tool", sa.String(length=40), nullable=False),
        sa.Column("arguments", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("answered_by", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "status IN ('open', 'applied', 'declined')", name="status_allowed"
        ),
        sa.ForeignKeyConstraint(
            ["agent_key_id"], ["agent_keys.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["answered_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("agent_key_id", "request_id", name="agent_writes_request"),
    )
    op.create_index(
        "ix_agent_writes_entity_status",
        "agent_writes",
        ["entity_id", "status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_writes_entity_status", table_name="agent_writes")
    op.drop_table("agent_writes")
