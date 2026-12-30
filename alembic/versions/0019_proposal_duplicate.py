"""proposals.duplicate: the earlier import a proposal may repeat

Set when an upload matches a file already stored on the Entity, or names a
claim number already in its Log. The proposal card warns; confirming still
works. Holds a reason, a date and an expense ID, never a value or a name.

Revision ID: 0019
Revises: 0018
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("proposals", sa.Column("duplicate", JSONB(), nullable=True))


def downgrade() -> None:
    op.drop_column("proposals", "duplicate")
