"""outside agents

Adds what outside agents (MCP) authenticate with, agent keys and OAuth
connections (digests only, one Entity each), and each Entity's access setting
and write mode for them.

Revision ID: 0006
Revises: 0005
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entities",
        sa.Column(
            "outside_access",
            sa.String(length=16),
            server_default="summaries",
            nullable=False,
        ),
    )
    op.add_column(
        "entities",
        sa.Column(
            "outside_mode",
            sa.String(length=16),
            server_default="ask_first",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "outside_access_allowed",
        "entities",
        "outside_access IN ('summaries', 'full')",
    )
    op.create_check_constraint(
        "outside_mode_allowed",
        "entities",
        "outside_mode IN ('read_only', 'ask_first', 'apply_directly')",
    )
    op.create_table(
        "agent_keys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("key_digest", sa.String(length=64), nullable=False),
        sa.Column("hint", sa.String(length=4), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("client_id", sa.Text(), nullable=True),
        sa.Column("client_host", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refresh_digest", sa.String(length=64), nullable=True),
        sa.Column("previous_refresh_digest", sa.String(length=64), nullable=True),
        sa.Column("refresh_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "num_nonnulls(client_id, client_host, expires_at, refresh_digest,"
            " refresh_expires_at) IN (0, 5)"
            " AND (client_id IS NOT NULL OR previous_refresh_digest IS NULL)",
            name="agent_keys_connection",
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key_digest"),
        sa.UniqueConstraint("previous_refresh_digest"),
        sa.UniqueConstraint("refresh_digest"),
    )
    op.create_index("ix_agent_keys_user_id", "agent_keys", ["user_id"])
    op.create_index("ix_agent_keys_entity_id", "agent_keys", ["entity_id"])


def downgrade() -> None:
    op.drop_index("ix_agent_keys_entity_id", table_name="agent_keys")
    op.drop_index("ix_agent_keys_user_id", table_name="agent_keys")
    op.drop_table("agent_keys")
    op.drop_constraint("outside_mode_allowed", "entities", type_="check")
    op.drop_constraint("outside_access_allowed", "entities", type_="check")
    op.drop_column("entities", "outside_mode")
    op.drop_column("entities", "outside_access")
