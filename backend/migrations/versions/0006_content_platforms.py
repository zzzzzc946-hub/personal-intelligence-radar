"""content platform persistence

Revision ID: 0006_content_platforms
Revises: 0005_operations
Create Date: 2026-07-20

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006_content_platforms"
down_revision: str | Sequence[str] | None = "0005_operations"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "platform_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("capability", sa.String(length=128), nullable=False),
        sa.Column("source_kind", sa.String(length=32), nullable=False),
        sa.Column("source_key", sa.String(length=512), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "workspace_id",
            "provider",
            "platform",
            "capability",
            "source_kind",
            "source_key",
            name="uq_platform_sources_identity",
        ),
    )
    op.create_index("ix_platform_sources_workspace_id", "platform_sources", ["workspace_id"])
    op.create_index("ix_platform_sources_provider", "platform_sources", ["provider"])
    op.create_index("ix_platform_sources_platform", "platform_sources", ["platform"])
    op.create_index("ix_platform_sources_capability", "platform_sources", ["capability"])
    op.create_index("ix_platform_sources_source_key", "platform_sources", ["source_key"])

    op.create_table(
        "platform_observations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("raw_payload_id", sa.Uuid(), nullable=False),
        sa.Column("candidate_kind", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=512), nullable=True),
        sa.Column("observation_hash", sa.String(length=64), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("candidate_json", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(["raw_payload_id"], ["raw_payloads.id"]),
        sa.ForeignKeyConstraint(["source_id"], ["platform_sources.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "source_id",
            "observation_hash",
            name="uq_platform_observations_source_hash",
        ),
    )
    op.create_index("ix_platform_observations_source_id", "platform_observations", ["source_id"])
    op.create_index(
        "ix_platform_observations_raw_payload_id",
        "platform_observations",
        ["raw_payload_id"],
    )
    op.create_index(
        "ix_platform_observations_candidate_kind",
        "platform_observations",
        ["candidate_kind"],
    )
    op.create_index(
        "ix_platform_observations_external_id",
        "platform_observations",
        ["external_id"],
    )
    op.create_index(
        "ix_platform_observations_observation_hash",
        "platform_observations",
        ["observation_hash"],
    )
    op.create_index(
        "ix_platform_observations_observed_at",
        "platform_observations",
        ["observed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_platform_observations_observed_at", table_name="platform_observations")
    op.drop_index("ix_platform_observations_observation_hash", table_name="platform_observations")
    op.drop_index("ix_platform_observations_external_id", table_name="platform_observations")
    op.drop_index("ix_platform_observations_candidate_kind", table_name="platform_observations")
    op.drop_index("ix_platform_observations_raw_payload_id", table_name="platform_observations")
    op.drop_index("ix_platform_observations_source_id", table_name="platform_observations")
    op.drop_table("platform_observations")
    op.drop_index("ix_platform_sources_source_key", table_name="platform_sources")
    op.drop_index("ix_platform_sources_capability", table_name="platform_sources")
    op.drop_index("ix_platform_sources_platform", table_name="platform_sources")
    op.drop_index("ix_platform_sources_provider", table_name="platform_sources")
    op.drop_index("ix_platform_sources_workspace_id", table_name="platform_sources")
    op.drop_table("platform_sources")
