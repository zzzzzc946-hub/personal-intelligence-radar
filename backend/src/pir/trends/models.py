import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pir.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class TrendSourceModel(Base):
    __tablename__ = "trend_sources"
    __table_args__ = (
        UniqueConstraint("workspace_id", "source_key", name="uq_trend_sources_workspace_key"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(64), index=True)
    source_key: Mapped[str] = mapped_column(String(256), index=True)
    source_kind: Mapped[str] = mapped_column(String(32))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("enabled", True)
        kwargs.setdefault("config_json", {})
        super().__init__(**kwargs)


class TrendObservationModel(Base):
    __tablename__ = "trend_observations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    trend_source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("trend_sources.id"),
        index=True,
    )
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )
    rank: Mapped[int | None] = mapped_column(Integer, nullable=True)
    title: Mapped[str] = mapped_column(Text)
    url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    source_item_id: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    raw_payload_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("raw_payloads.id"),
        nullable=True,
        index=True,
    )
    observation_hash: Mapped[str] = mapped_column(String(64), index=True)


class PublicEventModel(Base):
    __tablename__ = "public_events"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
    )
    external_key: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(1024))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    latest_rank: Mapped[int | None] = mapped_column(Integer, nullable=True)


class SidecarHealthModel(Base):
    __tablename__ = "sidecar_health"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32))
    version: Mapped[str | None] = mapped_column(String(128), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(128), nullable=True)
