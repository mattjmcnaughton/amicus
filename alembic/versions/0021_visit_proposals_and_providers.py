"""visit proposals; a visit's provider and kind of care; a provider's address

``proposals`` may now propose a visit (kind ``visit_new``, from an appointment
confirmation, a visit summary or a typed request in chat); ``visit_id`` is the
visit a confirmed one made. ``visits.provider_id`` and ``visits.category`` say
who the care is with and what kind it is, known for an upcoming visit before
any claim. ``providers.address`` holds the address a bill or EOB prints.
Documents may be an ``appointment`` confirmation or a ``visit_summary``.

Revision ID: 0021
Revises: 0020
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_KINDS = "kind IN ('expense_new', 'expense_update', 'plan')"
NEW_KINDS = "kind IN ('expense_new', 'expense_update', 'plan', 'visit_new')"
OLD_TYPES = "type IN ('bill', 'receipt', 'eob', 'sbc', 'eoc', 'other')"
NEW_TYPES = (
    "type IN ('bill', 'receipt', 'eob', 'sbc', 'eoc', 'appointment',"
    " 'visit_summary', 'other')"
)


def upgrade() -> None:
    op.drop_constraint("kind_allowed", "proposals", type_="check")
    op.create_check_constraint("kind_allowed", "proposals", NEW_KINDS)
    op.drop_constraint("type_allowed", "documents", type_="check")
    op.create_check_constraint("type_allowed", "documents", NEW_TYPES)
    op.add_column(
        "proposals",
        sa.Column(
            "visit_id",
            sa.Uuid(),
            sa.ForeignKey(
                "visits.id", ondelete="SET NULL", name="proposals_visit_id_fkey"
            ),
            nullable=True,
        ),
    )
    op.add_column(
        "visits",
        sa.Column(
            "provider_id",
            sa.Uuid(),
            sa.ForeignKey(
                "providers.id", ondelete="SET NULL", name="visits_provider_id_fkey"
            ),
            nullable=True,
        ),
    )
    op.add_column("visits", sa.Column("category", sa.String(40), nullable=True))
    op.add_column(
        "providers",
        sa.Column("address", sa.String(300), nullable=False, server_default=""),
    )


def downgrade() -> None:
    op.drop_column("providers", "address")
    op.drop_column("visits", "category")
    op.drop_column("visits", "provider_id")
    op.drop_column("proposals", "visit_id")
    op.execute("DELETE FROM proposals WHERE kind = 'visit_new'")
    op.execute(
        "UPDATE documents SET type = 'other'"
        " WHERE type IN ('appointment', 'visit_summary')"
    )
    op.drop_constraint("type_allowed", "documents", type_="check")
    op.create_check_constraint("type_allowed", "documents", OLD_TYPES)
    op.drop_constraint("kind_allowed", "proposals", type_="check")
    op.create_check_constraint("kind_allowed", "proposals", OLD_KINDS)
