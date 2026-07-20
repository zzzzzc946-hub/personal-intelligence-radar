import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.intelligence.models import (
    CanonicalAccountModel,
    CanonicalContentModel,
    EvidenceLinkModel,
    FeedbackRecordModel,
    IntelligenceEventModel,
    RelevanceScoreModel,
)
from pir.intelligence.normalize import identity_text
from pir.knowledge.models import ProfileDraftModel

SCORING_RULES_VERSION = "phase0-v1"
WEIGHTS = {
    "keyword_title": Decimal("25"),
    "keyword_summary": Decimal("15"),
    "industry": Decimal("15"),
    "audience_or_goal": Decimal("15"),
    "source_diversity": Decimal("10"),
    "recency": Decimal("10"),
    "positive_feedback": Decimal("10"),
    "exclusion": Decimal("-100"),
}
ZERO = Decimal("0.00")
HUNDRED = Decimal("100.00")
QUANTUM = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class ScoreResult:
    score: Decimal
    components: dict[str, Any]
    record_id: uuid.UUID


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _profile_values(profile: ProfileDraftModel, field_name: str) -> list[str]:
    values = profile.profile_json.get(field_name, [])
    if not isinstance(values, list) or not all(isinstance(value, str) for value in values):
        raise ValueError(f"profile field {field_name} must be a list of strings")
    return values


def _matches(values: list[str], text: str) -> list[str]:
    normalized_text = identity_text(text)
    return [value for value in values if identity_text(value) in normalized_text]


def _component(score: Decimal, **details: Any) -> dict[str, Any]:
    return {"score": str(score.quantize(QUANTUM)), **details}


def _load_entity(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: str,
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
            raise ValueError("entity not found in workspace")
        return account
    if entity_kind == "content":
        content = session.scalar(
            select(CanonicalContentModel).where(
                CanonicalContentModel.id == entity_id,
                CanonicalContentModel.workspace_id == workspace_id,
            )
        )
        if content is None:
            raise ValueError("entity not found in workspace")
        return content
    if entity_kind == "event":
        event = session.scalar(
            select(IntelligenceEventModel).where(
                IntelligenceEventModel.id == entity_id,
                IntelligenceEventModel.workspace_id == workspace_id,
            )
        )
        if event is None:
            raise ValueError("entity not found in workspace")
        return event
    raise ValueError("unsupported entity kind")


def _entity_text(
    entity: CanonicalAccountModel | CanonicalContentModel | IntelligenceEventModel,
) -> tuple[str, str, str]:
    if isinstance(entity, IntelligenceEventModel):
        return entity.title, entity.summary or "", entity.category or ""
    if isinstance(entity, CanonicalContentModel):
        return entity.title or "", entity.description or "", entity.content_type
    return entity.display_name or "", entity.profile_url or "", entity.platform


def score_entity(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: str,
    entity_id: uuid.UUID,
    profile_draft_id: uuid.UUID,
    *,
    now: datetime,
) -> ScoreResult:
    now_utc = _as_utc(now)
    profile = session.scalar(
        select(ProfileDraftModel).where(
            ProfileDraftModel.id == profile_draft_id,
            ProfileDraftModel.workspace_id == workspace_id,
        )
    )
    if profile is None or profile.status != "confirmed" or profile.confirmed_at is None:
        raise ValueError("profile must be confirmed and non-stale")
    entity = _load_entity(session, workspace_id, entity_kind, entity_id)
    title, summary, category = _entity_text(entity)
    all_text = " ".join((title, summary, category))

    keywords = _profile_values(profile, "keywords")
    title_matches = _matches(keywords, title)
    summary_matches = _matches(keywords, summary)
    industry_matches = _matches(_profile_values(profile, "industry"), all_text)
    audience_goal_matches = _matches(
        _profile_values(profile, "audience") + _profile_values(profile, "goals"),
        all_text,
    )
    exclusion_matches = _matches(_profile_values(profile, "exclusions"), all_text)

    providers = sorted(
        set(
            session.scalars(
                select(EvidenceLinkModel.provider).where(
                    EvidenceLinkModel.workspace_id == workspace_id,
                    EvidenceLinkModel.entity_kind == entity_kind,
                    EvidenceLinkModel.entity_id == entity_id,
                )
            )
        )
    )
    feedback_actions = sorted(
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
    age = now_utc - _as_utc(entity.last_seen_at)

    components = {
        "keyword_title": _component(
            WEIGHTS["keyword_title"] if title_matches else ZERO,
            matches=title_matches,
        ),
        "keyword_summary": _component(
            WEIGHTS["keyword_summary"] if summary_matches else ZERO,
            matches=summary_matches,
        ),
        "industry": _component(
            WEIGHTS["industry"] if industry_matches else ZERO,
            matches=industry_matches,
        ),
        "audience_or_goal": _component(
            WEIGHTS["audience_or_goal"] if audience_goal_matches else ZERO,
            matches=audience_goal_matches,
        ),
        "source_diversity": _component(
            WEIGHTS["source_diversity"] if len(providers) >= 2 else ZERO,
            providers=providers,
        ),
        "recency": _component(
            WEIGHTS["recency"] if age <= timedelta(days=7) else ZERO,
            last_seen_at=_as_utc(entity.last_seen_at).isoformat(),
        ),
        "positive_feedback": _component(
            WEIGHTS["positive_feedback"]
            if {"relevant", "saved"}.intersection(feedback_actions)
            else ZERO,
            actions=feedback_actions,
        ),
        "exclusion": _component(
            WEIGHTS["exclusion"] if exclusion_matches else ZERO,
            matches=exclusion_matches,
        ),
    }
    total = sum(
        (Decimal(component["score"]) for component in components.values()),
        start=ZERO,
    )
    score = min(HUNDRED, max(ZERO, total)).quantize(QUANTUM)
    components["total"] = _component(score)

    statement = select(RelevanceScoreModel).where(
        RelevanceScoreModel.workspace_id == workspace_id,
        RelevanceScoreModel.entity_kind == entity_kind,
        RelevanceScoreModel.entity_id == entity_id,
        RelevanceScoreModel.profile_draft_id == profile_draft_id,
        RelevanceScoreModel.rules_version == SCORING_RULES_VERSION,
    )
    record = session.scalar(statement)
    if record is None:
        record = RelevanceScoreModel(
            workspace_id=workspace_id,
            entity_kind=entity_kind,
            entity_id=entity_id,
            profile_draft_id=profile_draft_id,
            score=score,
            components_json=components,
            rules_version=SCORING_RULES_VERSION,
            scored_at=now_utc,
        )
        session.add(record)
    else:
        record.score = score
        record.components_json = components
        record.scored_at = now_utc
    session.commit()
    return ScoreResult(score=score, components=components, record_id=record.id)
