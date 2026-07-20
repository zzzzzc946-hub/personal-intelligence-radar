import ipaddress
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import UtcDatetime
from pir.core.settings import Settings
from pir.intelligence.feedback import record_feedback
from pir.intelligence.models import (
    CanonicalAccountModel,
    CanonicalContentModel,
    EvidenceLinkModel,
    FeedbackRecordModel,
    FieldConflictModel,
    IntelligenceEventModel,
    RelevanceScoreModel,
)
from pir.intelligence.scoring import SCORING_RULES_VERSION, score_entity
from pir.knowledge.models import ProfileDraftModel

EntityKind = Literal["account", "content", "event"]


def require_loopback_intelligence(request: Request) -> None:
    settings = cast(Settings, request.app.state.settings)
    host = settings.app_host.strip().lower()
    if host == "localhost":
        bind_is_loopback = True
    else:
        try:
            bind_is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            bind_is_loopback = False
    client_host = request.client.host if request.client is not None else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not bind_is_loopback or not client_is_loopback:
        raise HTTPException(status_code=403, detail="intelligence mutation requires loopback bind")


router = APIRouter(prefix="/intelligence", tags=["intelligence"])
session_dependency = Depends(get_session)


class RadarItemResponse(BaseModel):
    entity_kind: EntityKind
    entity_id: uuid.UUID
    title: str
    summary: str | None
    score: Decimal
    score_components: dict[str, Any]
    provenance_count: int
    conflict_count: int
    feedback_state: list[str]
    last_seen_at: UtcDatetime


class EntityDetailResponse(RadarItemResponse):
    fields: dict[str, Any]


class EvidenceResponse(BaseModel):
    id: uuid.UUID
    provider: str
    raw_payload_id: uuid.UUID
    candidate_kind: str
    source_external_id: str
    observed_at: UtcDatetime
    field_values: dict[str, Any]


class ConflictResponse(BaseModel):
    id: uuid.UUID
    field_name: str
    values: list[dict[str, Any]]
    detected_at: UtcDatetime
    resolved_at: UtcDatetime | None


class FeedbackRequest(BaseModel):
    workspace_id: uuid.UUID
    profile_draft_id: uuid.UUID
    idempotency_key: str = Field(min_length=1, max_length=256)
    action: Literal["relevant", "not_relevant", "saved", "dismissed"]
    reason: str | None = Field(default=None, max_length=4000)


class FeedbackResponse(BaseModel):
    operation_id: uuid.UUID
    created: bool
    feedback_state: list[str]
    score: Decimal
    score_components: dict[str, Any]
    output_location: str


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _as_optional_utc(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None


def _load_entity(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
) -> CanonicalAccountModel | CanonicalContentModel | IntelligenceEventModel:
    if entity_kind == "account":
        account = session.scalar(
            select(CanonicalAccountModel).where(
                CanonicalAccountModel.id == entity_id,
                CanonicalAccountModel.workspace_id == workspace_id,
            )
        )
        if account is None:
            raise HTTPException(status_code=404, detail="intelligence entity not found")
        return account
    if entity_kind == "content":
        content = session.scalar(
            select(CanonicalContentModel).where(
                CanonicalContentModel.id == entity_id,
                CanonicalContentModel.workspace_id == workspace_id,
            )
        )
        if content is None:
            raise HTTPException(status_code=404, detail="intelligence entity not found")
        return content
    event = session.scalar(
        select(IntelligenceEventModel).where(
            IntelligenceEventModel.id == entity_id,
            IntelligenceEventModel.workspace_id == workspace_id,
        )
    )
    if event is None:
        raise HTTPException(status_code=404, detail="intelligence entity not found")
    return event


def _entity_title_summary(
    entity: CanonicalAccountModel | CanonicalContentModel | IntelligenceEventModel,
) -> tuple[str, str | None]:
    if isinstance(entity, IntelligenceEventModel):
        return entity.title, entity.summary
    if isinstance(entity, CanonicalContentModel):
        return entity.title or entity.canonical_key, entity.description
    return entity.display_name or entity.canonical_key, entity.profile_url


def _entity_fields(
    entity: CanonicalAccountModel | CanonicalContentModel | IntelligenceEventModel,
) -> dict[str, Any]:
    if isinstance(entity, IntelligenceEventModel):
        return {
            "title": entity.title,
            "summary": entity.summary,
            "category": entity.category,
            "first_seen_at": _as_utc(entity.first_seen_at),
            "last_seen_at": _as_utc(entity.last_seen_at),
        }
    if isinstance(entity, CanonicalContentModel):
        return {
            "platform": entity.platform,
            "content_type": entity.content_type,
            "author_id": entity.author_id,
            "title": entity.title,
            "description": entity.description,
            "source_url": entity.source_url,
            "published_at": _as_optional_utc(entity.published_at),
            "first_seen_at": _as_utc(entity.first_seen_at),
            "last_seen_at": _as_utc(entity.last_seen_at),
        }
    return {
        "platform": entity.platform,
        "display_name": entity.display_name,
        "profile_url": entity.profile_url,
        "first_seen_at": _as_utc(entity.first_seen_at),
        "last_seen_at": _as_utc(entity.last_seen_at),
    }


def _feedback_state(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
) -> list[str]:
    return sorted(
        set(
            session.scalars(
                select(FeedbackRecordModel.action).where(
                    FeedbackRecordModel.workspace_id == workspace_id,
                    FeedbackRecordModel.entity_kind == entity_kind,
                    FeedbackRecordModel.entity_id == entity_id,
                )
            )
        )
    )


def _counts(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
) -> tuple[int, int]:
    provenance_count = session.scalar(
        select(func.count())
        .select_from(EvidenceLinkModel)
        .where(
            EvidenceLinkModel.workspace_id == workspace_id,
            EvidenceLinkModel.entity_kind == entity_kind,
            EvidenceLinkModel.entity_id == entity_id,
        )
    )
    conflict_count = session.scalar(
        select(func.count())
        .select_from(FieldConflictModel)
        .where(
            FieldConflictModel.workspace_id == workspace_id,
            FieldConflictModel.entity_kind == entity_kind,
            FieldConflictModel.entity_id == entity_id,
            FieldConflictModel.resolved_at.is_(None),
        )
    )
    return int(provenance_count or 0), int(conflict_count or 0)


def _radar_item(
    session: Session,
    score: RelevanceScoreModel,
) -> RadarItemResponse:
    entity_kind = cast(EntityKind, score.entity_kind)
    entity = _load_entity(session, score.workspace_id, entity_kind, score.entity_id)
    title, summary = _entity_title_summary(entity)
    provenance_count, conflict_count = _counts(
        session, score.workspace_id, entity_kind, score.entity_id
    )
    return RadarItemResponse(
        entity_kind=entity_kind,
        entity_id=score.entity_id,
        title=title,
        summary=summary,
        score=score.score,
        score_components=score.components_json,
        provenance_count=provenance_count,
        conflict_count=conflict_count,
        feedback_state=_feedback_state(session, score.workspace_id, entity_kind, score.entity_id),
        last_seen_at=_as_utc(entity.last_seen_at),
    )


@router.get(
    "/radar",
    operation_id="get_today_radar",
    response_model=list[RadarItemResponse],
)
def get_today_radar(
    workspace_id: uuid.UUID,
    profile_draft_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = session_dependency,
) -> list[RadarItemResponse]:
    scores = session.scalars(
        select(RelevanceScoreModel)
        .where(
            RelevanceScoreModel.workspace_id == workspace_id,
            RelevanceScoreModel.profile_draft_id == profile_draft_id,
            RelevanceScoreModel.rules_version == SCORING_RULES_VERSION,
        )
        .order_by(RelevanceScoreModel.score.desc(), RelevanceScoreModel.scored_at.desc())
        .limit(limit)
    ).all()
    return [_radar_item(session, score) for score in scores]


@router.get(
    "/{entity_kind}/{entity_id}",
    operation_id="get_intelligence_entity",
    response_model=EntityDetailResponse,
)
def get_intelligence_entity(
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
    workspace_id: uuid.UUID,
    profile_draft_id: uuid.UUID,
    session: Session = session_dependency,
) -> EntityDetailResponse:
    entity = _load_entity(session, workspace_id, entity_kind, entity_id)
    score = session.scalar(
        select(RelevanceScoreModel).where(
            RelevanceScoreModel.workspace_id == workspace_id,
            RelevanceScoreModel.entity_kind == entity_kind,
            RelevanceScoreModel.entity_id == entity_id,
            RelevanceScoreModel.profile_draft_id == profile_draft_id,
            RelevanceScoreModel.rules_version == SCORING_RULES_VERSION,
        )
    )
    if score is None:
        raise HTTPException(status_code=404, detail="relevance score not found")
    item = _radar_item(session, score)
    return EntityDetailResponse(**item.model_dump(), fields=_entity_fields(entity))


@router.get(
    "/{entity_kind}/{entity_id}/evidence",
    operation_id="list_intelligence_evidence",
    response_model=list[EvidenceResponse],
)
def list_intelligence_evidence(
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
    workspace_id: uuid.UUID,
    session: Session = session_dependency,
) -> list[EvidenceResponse]:
    _load_entity(session, workspace_id, entity_kind, entity_id)
    evidence = session.scalars(
        select(EvidenceLinkModel)
        .where(
            EvidenceLinkModel.workspace_id == workspace_id,
            EvidenceLinkModel.entity_kind == entity_kind,
            EvidenceLinkModel.entity_id == entity_id,
        )
        .order_by(EvidenceLinkModel.observed_at, EvidenceLinkModel.id)
    ).all()
    return [
        EvidenceResponse(
            id=item.id,
            provider=item.provider,
            raw_payload_id=item.raw_payload_id,
            candidate_kind=item.candidate_kind,
            source_external_id=item.source_external_id,
            observed_at=_as_utc(item.observed_at),
            field_values=item.field_values_json,
        )
        for item in evidence
    ]


@router.get(
    "/{entity_kind}/{entity_id}/conflicts",
    operation_id="list_intelligence_conflicts",
    response_model=list[ConflictResponse],
)
def list_intelligence_conflicts(
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
    workspace_id: uuid.UUID,
    session: Session = session_dependency,
) -> list[ConflictResponse]:
    _load_entity(session, workspace_id, entity_kind, entity_id)
    conflicts = session.scalars(
        select(FieldConflictModel)
        .where(
            FieldConflictModel.workspace_id == workspace_id,
            FieldConflictModel.entity_kind == entity_kind,
            FieldConflictModel.entity_id == entity_id,
        )
        .order_by(FieldConflictModel.detected_at, FieldConflictModel.id)
    ).all()
    return [
        ConflictResponse(
            id=item.id,
            field_name=item.field_name,
            values=item.values_json,
            detected_at=_as_utc(item.detected_at),
            resolved_at=_as_optional_utc(item.resolved_at),
        )
        for item in conflicts
    ]


@router.post(
    "/{entity_kind}/{entity_id}/feedback",
    operation_id="create_intelligence_feedback",
    response_model=FeedbackResponse,
    dependencies=[Depends(require_loopback_intelligence)],
)
def create_intelligence_feedback(
    entity_kind: EntityKind,
    entity_id: uuid.UUID,
    feedback_request: FeedbackRequest,
    session: Session = session_dependency,
) -> FeedbackResponse:
    profile = session.scalar(
        select(ProfileDraftModel).where(
            ProfileDraftModel.id == feedback_request.profile_draft_id,
            ProfileDraftModel.workspace_id == feedback_request.workspace_id,
            ProfileDraftModel.status == "confirmed",
        )
    )
    if profile is None or profile.confirmed_at is None:
        raise HTTPException(status_code=400, detail="confirmed profile not found")
    try:
        feedback = record_feedback(
            session,
            feedback_request.workspace_id,
            entity_kind,
            entity_id,
            idempotency_key=feedback_request.idempotency_key,
            action=feedback_request.action,
            reason=feedback_request.reason,
        )
        score = score_entity(
            session,
            feedback_request.workspace_id,
            entity_kind,
            entity_id,
            feedback_request.profile_draft_id,
            now=datetime.now(UTC),
        )
    except ValueError as exc:
        detail = str(exc)
        status_code = 409 if "conflicting feedback replay" in detail else 404
        raise HTTPException(status_code=status_code, detail=detail) from exc
    feedback_state = _feedback_state(session, feedback_request.workspace_id, entity_kind, entity_id)
    return FeedbackResponse(
        operation_id=feedback.record.id,
        created=feedback.created,
        feedback_state=feedback_state,
        score=score.score,
        score_components=score.components,
        output_location=f"/api/v1/intelligence/{entity_kind}/{entity_id}",
    )
