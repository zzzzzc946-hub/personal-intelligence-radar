"""canonical intelligence persistence

Revision ID: 0007_intelligence_resolution
Revises: 0006_content_platforms
Create Date: 2026-07-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007_intelligence_resolution"
down_revision: str | Sequence[str] | None = "0006_content_platforms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "canonical_accounts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("canonical_key", sa.String(length=512), nullable=False),
        sa.Column("display_name", sa.String(length=512), nullable=True),
        sa.Column("profile_url", sa.String(length=2048), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "platform",
            "canonical_key",
            name="uq_canonical_accounts_identity",
        ),
    )
    op.create_index("ix_canonical_accounts_workspace_id", "canonical_accounts", ["workspace_id"])
    op.create_index("ix_canonical_accounts_platform", "canonical_accounts", ["platform"])
    op.create_index("ix_canonical_accounts_canonical_key", "canonical_accounts", ["canonical_key"])

    op.create_table(
        "canonical_contents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("canonical_key", sa.String(length=512), nullable=False),
        sa.Column("content_type", sa.String(length=64), nullable=False),
        sa.Column("author_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=2048), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_url", sa.String(length=4096), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["canonical_accounts.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "platform",
            "canonical_key",
            name="uq_canonical_contents_identity",
        ),
    )
    op.create_index("ix_canonical_contents_workspace_id", "canonical_contents", ["workspace_id"])
    op.create_index("ix_canonical_contents_platform", "canonical_contents", ["platform"])
    op.create_index("ix_canonical_contents_canonical_key", "canonical_contents", ["canonical_key"])
    op.create_index("ix_canonical_contents_author_id", "canonical_contents", ["author_id"])
    op.create_index("ix_canonical_contents_published_at", "canonical_contents", ["published_at"])

    op.create_table(
        "intelligence_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("canonical_key", sa.String(length=512), nullable=False),
        sa.Column("title", sa.String(length=2048), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=256), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "canonical_key",
            name="uq_intelligence_events_identity",
        ),
    )
    op.create_index("ix_intelligence_events_workspace_id", "intelligence_events", ["workspace_id"])
    op.create_index(
        "ix_intelligence_events_canonical_key", "intelligence_events", ["canonical_key"]
    )

    op.create_table(
        "evidence_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("raw_payload_id", sa.Uuid(), nullable=False),
        sa.Column("candidate_kind", sa.String(length=32), nullable=False),
        sa.Column("source_external_id", sa.String(length=512), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("field_values_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["raw_payload_id"], ["raw_payloads.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "entity_kind",
            "entity_id",
            "provider",
            "raw_payload_id",
            "candidate_kind",
            "source_external_id",
            name="uq_evidence_links_identity",
        ),
    )
    op.create_index("ix_evidence_links_workspace_id", "evidence_links", ["workspace_id"])
    op.create_index("ix_evidence_links_entity_kind", "evidence_links", ["entity_kind"])
    op.create_index("ix_evidence_links_entity_id", "evidence_links", ["entity_id"])
    op.create_index("ix_evidence_links_provider", "evidence_links", ["provider"])
    op.create_index("ix_evidence_links_raw_payload_id", "evidence_links", ["raw_payload_id"])
    op.create_index("ix_evidence_links_observed_at", "evidence_links", ["observed_at"])

    op.create_table(
        "field_conflicts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("field_name", sa.String(length=128), nullable=False),
        sa.Column("values_json", sa.JSON(), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_field_conflicts_workspace_id", "field_conflicts", ["workspace_id"])
    op.create_index("ix_field_conflicts_entity_kind", "field_conflicts", ["entity_kind"])
    op.create_index("ix_field_conflicts_entity_id", "field_conflicts", ["entity_id"])
    op.create_index("ix_field_conflicts_field_name", "field_conflicts", ["field_name"])

    op.create_table(
        "relevance_scores",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("profile_draft_id", sa.Uuid(), nullable=False),
        sa.Column("score", sa.Numeric(precision=5, scale=2), nullable=False),
        sa.Column("components_json", sa.JSON(), nullable=False),
        sa.Column("rules_version", sa.String(length=64), nullable=False),
        sa.Column("scored_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["profile_draft_id"], ["profile_drafts.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "entity_kind",
            "entity_id",
            "profile_draft_id",
            "rules_version",
            name="uq_relevance_scores_identity",
        ),
    )
    op.create_index("ix_relevance_scores_workspace_id", "relevance_scores", ["workspace_id"])
    op.create_index("ix_relevance_scores_entity_kind", "relevance_scores", ["entity_kind"])
    op.create_index("ix_relevance_scores_entity_id", "relevance_scores", ["entity_id"])
    op.create_index(
        "ix_relevance_scores_profile_draft_id", "relevance_scores", ["profile_draft_id"]
    )

    op.create_table(
        "feedback_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("entity_kind", sa.String(length=32), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=256), nullable=False),
        sa.Column("action", sa.String(length=32), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_feedback_records_idempotency",
        ),
    )
    op.create_index("ix_feedback_records_workspace_id", "feedback_records", ["workspace_id"])
    op.create_index("ix_feedback_records_entity_kind", "feedback_records", ["entity_kind"])
    op.create_index("ix_feedback_records_entity_id", "feedback_records", ["entity_id"])
    op.create_index("ix_feedback_records_action", "feedback_records", ["action"])


def downgrade() -> None:
    op.drop_index("ix_feedback_records_action", table_name="feedback_records")
    op.drop_index("ix_feedback_records_entity_id", table_name="feedback_records")
    op.drop_index("ix_feedback_records_entity_kind", table_name="feedback_records")
    op.drop_index("ix_feedback_records_workspace_id", table_name="feedback_records")
    op.drop_table("feedback_records")
    op.drop_index("ix_relevance_scores_profile_draft_id", table_name="relevance_scores")
    op.drop_index("ix_relevance_scores_entity_id", table_name="relevance_scores")
    op.drop_index("ix_relevance_scores_entity_kind", table_name="relevance_scores")
    op.drop_index("ix_relevance_scores_workspace_id", table_name="relevance_scores")
    op.drop_table("relevance_scores")
    op.drop_index("ix_field_conflicts_field_name", table_name="field_conflicts")
    op.drop_index("ix_field_conflicts_entity_id", table_name="field_conflicts")
    op.drop_index("ix_field_conflicts_entity_kind", table_name="field_conflicts")
    op.drop_index("ix_field_conflicts_workspace_id", table_name="field_conflicts")
    op.drop_table("field_conflicts")
    op.drop_index("ix_evidence_links_observed_at", table_name="evidence_links")
    op.drop_index("ix_evidence_links_raw_payload_id", table_name="evidence_links")
    op.drop_index("ix_evidence_links_provider", table_name="evidence_links")
    op.drop_index("ix_evidence_links_entity_id", table_name="evidence_links")
    op.drop_index("ix_evidence_links_entity_kind", table_name="evidence_links")
    op.drop_index("ix_evidence_links_workspace_id", table_name="evidence_links")
    op.drop_table("evidence_links")
    op.drop_index("ix_intelligence_events_canonical_key", table_name="intelligence_events")
    op.drop_index("ix_intelligence_events_workspace_id", table_name="intelligence_events")
    op.drop_table("intelligence_events")
    op.drop_index("ix_canonical_contents_published_at", table_name="canonical_contents")
    op.drop_index("ix_canonical_contents_author_id", table_name="canonical_contents")
    op.drop_index("ix_canonical_contents_canonical_key", table_name="canonical_contents")
    op.drop_index("ix_canonical_contents_platform", table_name="canonical_contents")
    op.drop_index("ix_canonical_contents_workspace_id", table_name="canonical_contents")
    op.drop_table("canonical_contents")
    op.drop_index("ix_canonical_accounts_canonical_key", table_name="canonical_accounts")
    op.drop_index("ix_canonical_accounts_platform", table_name="canonical_accounts")
    op.drop_index("ix_canonical_accounts_workspace_id", table_name="canonical_accounts")
    op.drop_table("canonical_accounts")
