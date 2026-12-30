"""document pages: each PDF page's own text layer, sealed; proposal order

``document_pages`` holds each page of an uploaded PDF: its text layer, read
locally and sealed by the app (``enc:v...``), and whether it has one. Pages
without a text layer are the only ones a model is sent as images. Rows go with
their document.

``proposals.position`` orders one reply's proposals, so an EOB listing several
claims shows them as the document lists them. Existing proposals get 0.

Revision ID: 0018
Revises: 0017
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "document_pages",
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("page", sa.Integer(), primary_key=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("has_text", sa.Boolean(), nullable=False),
    )
    op.add_column(
        "proposals",
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("proposals", "position")
    op.drop_table("document_pages")
