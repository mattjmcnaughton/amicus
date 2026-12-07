"""documents, chat, proposals and plans

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "model_keys",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ciphertext", sa.Text(), nullable=False),
        sa.Column("hint", sa.String(length=4), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_conversations_entity_id"), "conversations", ["entity_id"], unique=False
    )
    op.create_index(
        op.f("ix_conversations_user_id"), "conversations", ["user_id"], unique=False
    )
    op.create_table(
        "messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("clock_timestamp()"),
            nullable=False,
        ),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="role_allowed"),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_messages_conversation_id"),
        "messages",
        ["conversation_id"],
        unique=False,
    )
    op.create_table(
        "plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("payer", sa.String(length=200), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("plan_type", sa.String(length=10), nullable=False),
        sa.Column("hsa_eligible", sa.Boolean(), nullable=True),
        sa.Column("coverage_tier", sa.String(length=20), nullable=True),
        sa.Column("year_start", sa.Date(), nullable=True),
        sa.Column("year_end", sa.Date(), nullable=True),
        sa.Column("covered_people", sa.ARRAY(sa.String(length=100)), nullable=False),
        sa.Column("group_number", sa.String(length=50), nullable=True),
        sa.Column("oon_basis", sa.String(length=20), nullable=False),
        sa.Column("oon_basis_pct", sa.Integer(), nullable=True),
        sa.Column("balance_billing_note", sa.Text(), nullable=False),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "oon_basis IN ("
            "'medicare_pct', 'usual_customary', 'plan_allowed', 'none', 'unknown')",
            name="oon_basis_allowed",
        ),
        sa.CheckConstraint(
            "plan_type IN ('hmo', 'ppo', 'epo', 'pos', 'other')",
            name="plan_type_allowed",
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'confirmed')", name="status_allowed"
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_plans_entity_id"), "plans", ["entity_id"], unique=False)
    op.create_table(
        "accumulators",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("tier", sa.String(length=10), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("scope", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=True),
        sa.Column("family_rule", sa.String(length=20), nullable=True),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "family_rule IS NULL OR family_rule IN ('embedded', 'aggregate')",
            name="family_rule_allowed",
        ),
        sa.CheckConstraint("kind IN ('deductible', 'oop_max')", name="kind_allowed"),
        sa.CheckConstraint("scope IN ('individual', 'family')", name="scope_allowed"),
        sa.CheckConstraint("tier IN ('in', 'out', 'preferred')", name="tier_allowed"),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_accumulators_plan_id"), "accumulators", ["plan_id"], unique=False
    )
    op.create_table(
        "cost_shares",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("tier", sa.String(length=10), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("copay", sa.Integer(), nullable=True),
        sa.Column("coinsurance_pct", sa.Integer(), nullable=True),
        sa.Column("deductible_applies", sa.Boolean(), nullable=True),
        sa.Column("prior_auth", sa.Boolean(), nullable=True),
        sa.Column("not_covered", sa.Boolean(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "category IN ("
            "'preventive', 'primary_care', 'specialist', 'mental_health_outpatient', "
            "'mental_health_inpatient', 'urgent_care', 'emergency_room', "
            "'ambulance', 'diagnostic_test', 'imaging', 'outpatient_surgery', "
            "'hospital_stay', 'rx_generic', 'rx_preferred_brand', "
            "'rx_nonpreferred_brand', 'rx_specialty', 'other')",
            name="category_allowed",
        ),
        sa.CheckConstraint("tier IN ('in', 'out', 'preferred')", name="tier_allowed"),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_cost_shares_plan_id"), "cost_shares", ["plan_id"], unique=False
    )
    op.create_table(
        "network_tiers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(length=10), nullable=False),
        sa.Column("label", sa.String(length=100), nullable=False),
        sa.CheckConstraint("key IN ('in', 'out', 'preferred')", name="key_allowed"),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_network_tiers_plan_id"), "network_tiers", ["plan_id"], unique=False
    )
    op.create_table(
        "plan_deadlines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("plan_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("window_days", sa.Integer(), nullable=True),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('claim_filing', 'internal_appeal', 'external_review')",
            name="kind_allowed",
        ),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_plan_deadlines_plan_id"), "plan_deadlines", ["plan_id"], unique=False
    )
    op.create_table(
        "proposals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("message_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("visit_id", sa.Uuid(), nullable=True),
        sa.Column("plan_id", sa.Uuid(), nullable=True),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "provenance", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('visit_new', 'visit_update', 'plan')", name="kind_allowed"
        ),
        sa.CheckConstraint(
            "status IN ('proposed', 'confirmed', 'discarded')", name="status_allowed"
        ),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["entity_id"], ["entities.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["message_id"], ["messages.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["plan_id"], ["plans.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["visit_id"], ["visits.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_proposals_entity_id"), "proposals", ["entity_id"], unique=False
    )
    op.create_index(
        op.f("ix_proposals_message_id"), "proposals", ["message_id"], unique=False
    )
    op.add_column("documents", sa.Column("entity_id", sa.Uuid(), nullable=True))
    op.execute(
        "UPDATE documents SET entity_id = visits.entity_id"
        " FROM visits WHERE documents.visit_id = visits.id"
    )
    op.alter_column("documents", "entity_id", nullable=False)
    op.drop_constraint("type_allowed", "documents", type_="check")
    op.create_check_constraint(
        "type_allowed",
        "documents",
        "type IN ('bill', 'receipt', 'eob', 'sbc', 'eoc', 'other')",
    )
    op.add_column(
        "documents", sa.Column("storage_key", sa.String(length=64), nullable=True)
    )
    op.add_column(
        "documents", sa.Column("content_type", sa.String(length=50), nullable=True)
    )
    op.add_column("documents", sa.Column("size_bytes", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("pages", sa.Integer(), nullable=True))
    op.add_column("documents", sa.Column("sha256", sa.String(length=64), nullable=True))
    op.add_column("documents", sa.Column("uploaded_by", sa.Uuid(), nullable=True))
    op.add_column(
        "documents",
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.alter_column("documents", "visit_id", existing_type=sa.UUID(), nullable=True)
    op.create_index(
        op.f("ix_documents_entity_id"), "documents", ["entity_id"], unique=False
    )
    op.create_foreign_key(
        "documents_uploaded_by_fkey", "documents", "users", ["uploaded_by"], ["id"]
    )
    op.create_foreign_key(
        "documents_entity_id_fkey",
        "documents",
        "entities",
        ["entity_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.add_column("visits", sa.Column("allowed", sa.Integer(), nullable=True))
    op.add_column(
        "visits", sa.Column("deductible_applied", sa.Integer(), nullable=True)
    )
    op.add_column("visits", sa.Column("category", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("visits", "category")
    op.drop_column("visits", "deductible_applied")
    op.drop_column("visits", "allowed")
    op.drop_constraint("documents_entity_id_fkey", "documents", type_="foreignkey")
    op.drop_constraint("documents_uploaded_by_fkey", "documents", type_="foreignkey")
    op.execute("DELETE FROM documents WHERE visit_id IS NULL")
    op.drop_constraint("type_allowed", "documents", type_="check")
    op.create_check_constraint(
        "type_allowed", "documents", "type IN ('bill', 'receipt', 'eob')"
    )
    op.drop_index(op.f("ix_documents_entity_id"), table_name="documents")
    op.alter_column("documents", "visit_id", existing_type=sa.UUID(), nullable=False)
    op.drop_column("documents", "created_at")
    op.drop_column("documents", "uploaded_by")
    op.drop_column("documents", "sha256")
    op.drop_column("documents", "pages")
    op.drop_column("documents", "size_bytes")
    op.drop_column("documents", "content_type")
    op.drop_column("documents", "storage_key")
    op.drop_column("documents", "entity_id")
    op.drop_index(op.f("ix_proposals_message_id"), table_name="proposals")
    op.drop_index(op.f("ix_proposals_entity_id"), table_name="proposals")
    op.drop_table("proposals")
    op.drop_index(op.f("ix_plan_deadlines_plan_id"), table_name="plan_deadlines")
    op.drop_table("plan_deadlines")
    op.drop_index(op.f("ix_network_tiers_plan_id"), table_name="network_tiers")
    op.drop_table("network_tiers")
    op.drop_index(op.f("ix_cost_shares_plan_id"), table_name="cost_shares")
    op.drop_table("cost_shares")
    op.drop_index(op.f("ix_accumulators_plan_id"), table_name="accumulators")
    op.drop_table("accumulators")
    op.drop_index(op.f("ix_plans_entity_id"), table_name="plans")
    op.drop_table("plans")
    op.drop_index(op.f("ix_messages_conversation_id"), table_name="messages")
    op.drop_table("messages")
    op.drop_index(op.f("ix_conversations_user_id"), table_name="conversations")
    op.drop_index(op.f("ix_conversations_entity_id"), table_name="conversations")
    op.drop_table("conversations")
    op.drop_table("model_keys")
