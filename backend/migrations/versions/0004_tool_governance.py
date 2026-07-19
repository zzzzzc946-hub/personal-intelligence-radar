"""tool governance persistence

Revision ID: 0004_tool_governance
Revises: 0003_public_trends
Create Date: 2026-07-19

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004_tool_governance"
down_revision: str | Sequence[str] | None = "0003_public_trends"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create provider registry, capability, budget, and reservation tables."""
    op.add_column(
        "tool_calls",
        sa.Column("tool_id", sa.String(length=256), nullable=True),
    )
    op.create_index(
        "ix_tool_calls_tool_id",
        "tool_calls",
        ["tool_id"],
        unique=False,
    )
    op.drop_index(
        "ix_cost_ledger_external_ledger_id",
        table_name="cost_ledger",
    )
    op.create_index(
        "uq_cost_ledger_external_id",
        "cost_ledger",
        ["external_ledger_id"],
        unique=True,
        sqlite_where=sa.text("external_ledger_id IS NOT NULL"),
    )
    op.create_table(
        "provider_registrations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("health_status", sa.String(length=32), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider",
            name="uq_provider_registrations_provider",
        ),
    )
    op.create_index(
        "ix_provider_registrations_provider",
        "provider_registrations",
        ["provider"],
        unique=False,
    )
    op.create_index(
        "ix_provider_registrations_health_status",
        "provider_registrations",
        ["health_status"],
        unique=False,
    )
    op.create_table(
        "provider_capabilities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("registration_id", sa.Uuid(), nullable=False),
        sa.Column("tool_id", sa.String(length=256), nullable=True),
        sa.Column("platform", sa.String(length=64), nullable=False),
        sa.Column("capability", sa.String(length=128), nullable=False),
        sa.Column("estimated_cost_amount", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("estimated_cost_unit", sa.String(length=32), nullable=True),
        sa.Column("requires_credentials", sa.Boolean(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["registration_id"],
            ["provider_registrations.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_provider_capabilities_registration_id",
        "provider_capabilities",
        ["registration_id"],
        unique=False,
    )
    op.create_index(
        "ix_provider_capabilities_platform",
        "provider_capabilities",
        ["platform"],
        unique=False,
    )
    op.create_index(
        "ix_provider_capabilities_capability",
        "provider_capabilities",
        ["capability"],
        unique=False,
    )
    op.create_index(
        "uq_provider_capabilities_fixed_adapter",
        "provider_capabilities",
        ["registration_id", "platform", "capability"],
        unique=True,
        sqlite_where=sa.text("tool_id IS NULL"),
    )
    op.create_index(
        "uq_provider_capabilities_tool_backed",
        "provider_capabilities",
        ["registration_id", "tool_id", "platform", "capability"],
        unique=True,
        sqlite_where=sa.text("tool_id IS NOT NULL"),
    )
    op.create_table(
        "budget_policies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("period", sa.String(length=32), nullable=False),
        sa.Column("limit_amount", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_budget_policies_workspace_id",
        "budget_policies",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_budget_policies_period",
        "budget_policies",
        ["period"],
        unique=False,
    )
    op.create_table(
        "cost_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("tool_call_id", sa.Uuid(), nullable=False),
        sa.Column("idempotency_key", sa.String(length=256), nullable=False),
        sa.Column("reserved_amount", sa.Numeric(precision=20, scale=8), nullable=False),
        sa.Column("settled_amount", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("unit", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["tool_call_id"], ["tool_calls.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_cost_reservations_idempotency_key",
        ),
    )
    op.create_index(
        "ix_cost_reservations_workspace_id",
        "cost_reservations",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "uq_cost_reservations_tool_call_id",
        "cost_reservations",
        ["tool_call_id"],
        unique=True,
    )
    op.create_index(
        "ix_cost_reservations_status",
        "cost_reservations",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Remove only tool governance tables."""
    op.drop_index("ix_cost_reservations_status", table_name="cost_reservations")
    op.drop_index("uq_cost_reservations_tool_call_id", table_name="cost_reservations")
    op.drop_index("ix_cost_reservations_workspace_id", table_name="cost_reservations")
    op.drop_table("cost_reservations")
    op.drop_index("ix_budget_policies_period", table_name="budget_policies")
    op.drop_index("ix_budget_policies_workspace_id", table_name="budget_policies")
    op.drop_table("budget_policies")
    op.drop_index("ix_provider_capabilities_capability", table_name="provider_capabilities")
    op.drop_index("ix_provider_capabilities_platform", table_name="provider_capabilities")
    op.drop_index(
        "uq_provider_capabilities_tool_backed",
        table_name="provider_capabilities",
        sqlite_where=sa.text("tool_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_provider_capabilities_fixed_adapter",
        table_name="provider_capabilities",
        sqlite_where=sa.text("tool_id IS NULL"),
    )
    op.drop_index(
        "ix_provider_capabilities_registration_id",
        table_name="provider_capabilities",
    )
    op.drop_table("provider_capabilities")
    op.drop_index(
        "ix_provider_registrations_health_status",
        table_name="provider_registrations",
    )
    op.drop_index(
        "ix_provider_registrations_provider",
        table_name="provider_registrations",
    )
    op.drop_table("provider_registrations")
    op.drop_index("ix_tool_calls_tool_id", table_name="tool_calls")
    op.drop_column("tool_calls", "tool_id")
    op.drop_index(
        "uq_cost_ledger_external_id",
        table_name="cost_ledger",
        sqlite_where=sa.text("external_ledger_id IS NOT NULL"),
    )
    op.create_index(
        "ix_cost_ledger_external_ledger_id",
        "cost_ledger",
        ["external_ledger_id"],
        unique=False,
    )
