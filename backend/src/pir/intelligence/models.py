import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from pir.db.base import Base


def utc_now() -> datetime:
    return datetime.now(UTC)


class CanonicalAccountModel(Base):
    __tablename__ = "canonical_accounts"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "platform",
            "canonical_key",
            name="uq_canonical_accounts_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(64), index=True)
    canonical_key: Mapped[str] = mapped_column(String(512), index=True)
    display_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    profile_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CanonicalContentModel(Base):
    __tablename__ = "canonical_contents"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "platform",
            "canonical_key",
            name="uq_canonical_contents_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    platform: Mapped[str] = mapped_column(String(64), index=True)
    canonical_key: Mapped[str] = mapped_column(String(512), index=True)
    content_type: Mapped[str] = mapped_column(String(64))
    author_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("canonical_accounts.id"), nullable=True, index=True
    )
    title: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_url: Mapped[str | None] = mapped_column(String(4096), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class IntelligenceEventModel(Base):
    __tablename__ = "intelligence_events"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "canonical_key",
            name="uq_intelligence_events_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    canonical_key: Mapped[str] = mapped_column(String(512), index=True)
    title: Mapped[str] = mapped_column(String(2048))
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    category: Mapped[str | None] = mapped_column(String(256), nullable=True)
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class EvidenceLinkModel(Base):
    __tablename__ = "evidence_links"
    __table_args__ = (
        UniqueConstraint(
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

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    entity_kind: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    raw_payload_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("raw_payloads.id"), index=True)
    candidate_kind: Mapped[str] = mapped_column(String(32))
    source_external_id: Mapped[str] = mapped_column(String(512))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    field_values_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("field_values_json", {})
        super().__init__(**kwargs)


class FieldConflictModel(Base):
    __tablename__ = "field_conflicts"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    entity_kind: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    field_name: Mapped[str] = mapped_column(String(128), index=True)
    values_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("values_json", [])
        super().__init__(**kwargs)


class RelevanceScoreModel(Base):
    __tablename__ = "relevance_scores"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "entity_kind",
            "entity_id",
            "profile_draft_id",
            "rules_version",
            name="uq_relevance_scores_identity",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    entity_kind: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    profile_draft_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("profile_drafts.id"), index=True)
    score: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    components_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    rules_version: Mapped[str] = mapped_column(String(64))
    scored_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    def __init__(self, **kwargs: Any) -> None:
        kwargs.setdefault("components_json", {})
        super().__init__(**kwargs)


class FeedbackRecordModel(Base):
    __tablename__ = "feedback_records"
    __table_args__ = (
        UniqueConstraint(
            "workspace_id",
            "idempotency_key",
            name="uq_feedback_records_idempotency",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspaces.id"), index=True)
    entity_kind: Mapped[str] = mapped_column(String(32), index=True)
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    idempotency_key: Mapped[str] = mapped_column(String(256))
    action: Mapped[str] = mapped_column(String(32), index=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
