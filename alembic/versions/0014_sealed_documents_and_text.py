"""Sealed documents and text.

Uploaded files move from disk into document_files, sealed with a per-file key
wrapped by the master key (services/crypto.py). Chat messages, conversation
titles and provenance become text columns that the app encrypts; rows written
before this read as they are, so no key is needed to migrate. Files uploaded to
disk before this lose their link: only orbs and the fake-data deploy had any.

Downgrade restores the column types; it fails on rows already sealed, which
need the app to decrypt them first.

Revision ID: 0014
Revises: 0011
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0014"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PROVENANCE_TABLES = (
    "proposals",
    "plans",
    "accumulators",
    "cost_shares",
    "plan_deadlines",
)


def upgrade() -> None:
    op.create_table(
        "document_files",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("key_version", sa.Integer(), nullable=False),
        sa.Column("wrapped_key", sa.LargeBinary(), nullable=False),
        sa.Column("ciphertext", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id"),
    )
    op.drop_column("documents", "storage_key")
    op.alter_column("conversations", "title", type_=sa.Text())
    for table in PROVENANCE_TABLES:
        op.alter_column(
            table,
            "provenance",
            type_=sa.Text(),
            postgresql_using="provenance::text",
        )


def downgrade() -> None:
    for table in PROVENANCE_TABLES:
        op.alter_column(
            table,
            "provenance",
            type_=postgresql.JSONB(),
            postgresql_using="provenance::jsonb",
        )
    op.alter_column("conversations", "title", type_=sa.String(length=200))
    op.add_column(
        "documents", sa.Column("storage_key", sa.String(length=64), nullable=True)
    )
    op.drop_table("document_files")
