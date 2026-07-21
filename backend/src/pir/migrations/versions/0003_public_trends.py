"""public trend persistence

Revision ID: 0003_public_trends
Revises: 0002_knowledge_profile
Create Date: 2026-07-18

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_public_trends"
down_revision: str | Sequence[str] | None = "0002_knowledge_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create public trend source, observation, event, and health tables."""
    op.create_table(
        "trend_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("source_key", sa.String(length=256), nullable=False),
        sa.Column("source_kind", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "source_key",
            name="uq_trend_sources_workspace_key",
        ),
    )
    op.create_index(
        "ix_trend_sources_workspace_id",
        "trend_sources",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_trend_sources_provider",
        "trend_sources",
        ["provider"],
        unique=False,
    )
    op.create_index(
        "ix_trend_sources_source_key",
        "trend_sources",
        ["source_key"],
        unique=False,
    )
    op.create_table(
        "trend_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("trend_source_id", sa.Uuid(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=True),
        sa.Column("source_item_id", sa.String(length=512), nullable=True),
        sa.Column("raw_payload_id", sa.Uuid(), nullable=True),
        sa.Column("observation_hash", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["raw_payload_id"], ["raw_payloads.id"]),
        sa.ForeignKeyConstraint(["trend_source_id"], ["trend_sources.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_trend_observations_trend_source_id",
        "trend_observations",
        ["trend_source_id"],
        unique=False,
    )
    op.create_index(
        "ix_trend_observations_observed_at",
        "trend_observations",
        ["observed_at"],
        unique=False,
    )
    op.create_index(
        "ix_trend_observations_source_item_id",
        "trend_observations",
        ["source_item_id"],
        unique=False,
    )
    op.create_index(
        "ix_trend_observations_raw_payload_id",
        "trend_observations",
        ["raw_payload_id"],
        unique=False,
    )
    op.create_index(
        "ix_trend_observations_observation_hash",
        "trend_observations",
        ["observation_hash"],
        unique=False,
    )
    op.create_table(
        "public_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("external_key", sa.String(length=512), nullable=True),
        sa.Column("title", sa.String(length=1024), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("latest_rank", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_public_events_workspace_id",
        "public_events",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_public_events_external_key",
        "public_events",
        ["external_key"],
        unique=False,
    )
    op.create_table(
        "sidecar_health",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("version", sa.String(length=128), nullable=True),
        sa.Column("error_code", sa.String(length=128), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_sidecar_health_provider",
        "sidecar_health",
        ["provider"],
        unique=False,
    )
    op.create_index(
        "ix_sidecar_health_checked_at",
        "sidecar_health",
        ["checked_at"],
        unique=False,
    )


def downgrade() -> None:
    """Remove only the public trend tables."""
    op.drop_index("ix_sidecar_health_checked_at", table_name="sidecar_health")
    op.drop_index("ix_sidecar_health_provider", table_name="sidecar_health")
    op.drop_table("sidecar_health")
    op.drop_index("ix_public_events_external_key", table_name="public_events")
    op.drop_index("ix_public_events_workspace_id", table_name="public_events")
    op.drop_table("public_events")
    op.drop_index(
        "ix_trend_observations_observation_hash",
        table_name="trend_observations",
    )
    op.drop_index(
        "ix_trend_observations_raw_payload_id",
        table_name="trend_observations",
    )
    op.drop_index(
        "ix_trend_observations_source_item_id",
        table_name="trend_observations",
    )
    op.drop_index("ix_trend_observations_observed_at", table_name="trend_observations")
    op.drop_index(
        "ix_trend_observations_trend_source_id",
        table_name="trend_observations",
    )
    op.drop_table("trend_observations")
    op.drop_index("ix_trend_sources_source_key", table_name="trend_sources")
    op.drop_index("ix_trend_sources_provider", table_name="trend_sources")
    op.drop_index("ix_trend_sources_workspace_id", table_name="trend_sources")
    op.drop_table("trend_sources")
