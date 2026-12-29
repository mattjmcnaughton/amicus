"""oauth connections

How apps such as claude.ai connect to /mcp: one row per authorize request,
bound to the browser that started it, holding only digests of its binding
cookie and code. Approving names the Entity the connection may reach.

Revision ID: 0007
Revises: 0006
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "oauth_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Text(), nullable=False),
        sa.Column("client_name", sa.String(length=60), nullable=False),
        sa.Column("client_host", sa.Text(), nullable=False),
        sa.Column("redirect_uri", sa.Text(), nullable=False),
        sa.Column("loopback", sa.Boolean(), nullable=False),
        sa.Column("code_challenge", sa.String(length=128), nullable=False),
        sa.Column("state", sa.Text(), nullable=True),
        sa.Column("binding_digest", sa.String(length=64), nullable=False),
        sa.Column(
            "status", sa.String(length=16), server_default="pending", nullable=False
        ),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("entity_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=64), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("code_digest", sa.String(length=64), nullable=True),
        sa.Column("code_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("code_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("agent_key_id", sa.Uuid(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'approved', 'denied')"
            " AND (status = 'pending') = (user_id IS NULL)"
            " AND (status = 'approved') = (code_digest IS NOT NULL)"
            " AND (status = 'approved') = (entity_id IS NOT NULL)",
            name="oauth_requests_status",
        ),
        sa.ForeignKeyConstraint(
            ["agent_key_id"], ["agent_keys.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code_digest"),
    )
    op.create_index(
        "ix_oauth_requests_created_at", "oauth_requests", ["created_at"], unique=False
    )
    op.create_index(
        "ix_oauth_requests_user_answered",
        "oauth_requests",
        ["user_id", "answered_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_oauth_requests_user_answered", table_name="oauth_requests")
    op.drop_index("ix_oauth_requests_created_at", table_name="oauth_requests")
    op.drop_table("oauth_requests")
