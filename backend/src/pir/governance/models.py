import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from pir.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class ProviderRegistrationModel(Base):
    __tablename__ = "provider_registrations"
    __table_args__ = (UniqueConstraint("provider", name="uq_provider_registrations_provider"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    health_status: Mapped[str] = mapped_column(String(32), default="healthy", index=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("health_status", "healthy")
        super().__init__(**kwargs)


class ProviderCapabilityModel(Base):
    __tablename__ = "provider_capabilities"
    __table_args__ = (
        Index(
            "uq_provider_capabilities_fixed_adapter",
            "registration_id",
            "platform",
            "capability",
            unique=True,
            sqlite_where=text("tool_id IS NULL"),
        ),
        Index(
            "uq_provider_capabilities_tool_backed",
            "registration_id",
            "tool_id",
            "platform",
            "capability",
            unique=True,
            sqlite_where=text("tool_id IS NOT NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    registration_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("provider_registrations.id"),
        index=True,
    )
    tool_id: Mapped[str | None] = mapped_column(String(256), nullable=True)
    platform: Mapped[str] = mapped_column(String(64), index=True)
    capability: Mapped[str] = mapped_column(String(128), index=True)
    estimated_cost_amount: Mapped[Decimal | None] = mapped_column(
        Numeric(20, 8),
        nullable=True,
    )
    estimated_cost_unit: Mapped[str | None] = mapped_column(String(32), nullable=True)
    requires_credentials: Mapped[bool] = mapped_column(Boolean, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class BudgetPolicyModel(Base):
    __tablename__ = "budget_policies"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
    )
    period: Mapped[str] = mapped_column(String(32), index=True)
    limit_amount: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    unit: Mapped[str] = mapped_column(String(32))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class CostReservationModel(Base):
    __tablename__ = "cost_reservations"
    __table_args__ = (
        UniqueConstraint(
            "idempotency_key",
            name="uq_cost_reservations_idempotency_key",
        ),
        Index(
            "uq_cost_reservations_tool_call_id",
            "tool_call_id",
            unique=True,
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
    )
    tool_call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tool_calls.id"),
    )
    idempotency_key: Mapped[str] = mapped_column(String(256))
    reserved_amount: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    settled_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 8), nullable=True)
    unit: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default="reserved", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    settled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("status", "reserved")
        super().__init__(**kwargs)
