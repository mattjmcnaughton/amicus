"""messages.web_search: what an answer searched on the web, sealed

The queries an assistant reply sent to Exa through OpenRouter and the pages it
cited, as {queries, sources}, sealed by the app like the message text. Web
citations hold only a number into it, so plain columns never show what was
looked up.

Revision ID: 0024
Revises: 0023
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("web_search", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "web_search")
