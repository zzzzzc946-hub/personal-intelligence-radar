import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pir.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class PlatformSourceModel(Base):
    __tablename__ = "platform_sources"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "provider",
            "platform",
            "capability",
            "source_kind",
            "source_key",
            name="uq_platform_sources_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspaces.id"),
        index=True,
    )
    provider: Mapped[str] = mapped_column(String(64), index=True)
    platform: Mapped[str] = mapped_column(String(64), index=True)
    capability: Mapped[str] = mapped_column(String(128), index=True)
    source_kind: Mapped[str] = mapped_column(String(32))
    source_key: Mapped[str] = mapped_column(String(512), index=True)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("config_json", {})
        kwargs.setdefault("enabled", True)
        super().__init__(**kwargs)


class PlatformObservationModel(Base):
    __tablename__ = "platform_observations"
    __table_args__ = (
        UniqueConstraint(
            "source_id",
            "observation_hash",
            name="uq_platform_observations_source_hash",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_sources.id"),
        index=True,
    )
    raw_payload_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("raw_payloads.id"),
        index=True,
    )
    candidate_kind: Mapped[str] = mapped_column(String(32), index=True)
    external_id: Mapped[str | None] = mapped_column(String(512), nullable=True, index=True)
    observation_hash: Mapped[str] = mapped_column(String(64), index=True)
    observed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        index=True,
    )
    candidate_json: Mapped[dict[str, Any]] = mapped_column(JSON)
