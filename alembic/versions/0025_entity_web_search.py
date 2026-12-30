"""entities.web_search: chat may search the web, off until the owner turns it on

Exa, OpenRouter's search engine, may keep queries (OpenRouter's zero-data
retention covers inference only), so search is opt-in per Entity.

Revision ID: 0025
Revises: 0024
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "entities",
        sa.Column("web_search", sa.Boolean(), nullable=False, server_default="false"),
    )


def downgrade() -> None:
    op.drop_column("entities", "web_search")
