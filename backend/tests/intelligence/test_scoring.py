import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, select

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import RawPayloadModel, WorkspaceModel
from pir.intelligence.models import (
    EvidenceLinkModel,
    FeedbackRecordModel,
    IntelligenceEventModel,
    RelevanceScoreModel,
)
from pir.intelligence.scoring import SCORING_RULES_VERSION, WEIGHTS, score_entity
from pir.knowledge.models import ProfileDraftModel

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000621")
PROFILE_ID = uuid.UUID("00000000-0000-0000-0000-000000000622")
EVENT_ID = uuid.UUID("00000000-0000-0000-0000-000000000623")
NOW = datetime(2026, 7, 20, 12, tzinfo=UTC)


def _database(tmp_path: Path, *, profile_status: str = "confirmed") -> object:
    engine = build_engine(f"sqlite:///{tmp_path / f'scoring-{profile_status}.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add(WorkspaceModel(id=WORKSPACE_ID, name="scoring"))
        session.add(
            ProfileDraftModel(
                id=PROFILE_ID,
                workspace_id=WORKSPACE_ID,
                source_hash="a" * 64,
                profile_json={
                    "industry": ["Technology"],
                    "audience": ["Creators"],
                    "goals": ["Build workflows"],
                    "keywords": ["\uff21\uff29"],
                    "exclusions": ["Gambling"],
                },
                status=profile_status,
                confirmed_at=NOW if profile_status == "confirmed" else None,
            )
        )
        session.add(
            IntelligenceEventModel(
                id=EVENT_ID,
                workspace_id=WORKSPACE_ID,
                canonical_key="event-1",
                title="AI launch for creators",
                summary="AI tools help teams build workflows",
                category="technology",
                first_seen_at=NOW - timedelta(hours=3),
                last_seen_at=NOW - timedelta(hours=1),
            )
        )
        raw_ids = [
            uuid.UUID("00000000-0000-0000-0000-000000000624"),
            uuid.UUID("00000000-0000-0000-0000-000000000625"),
        ]
        for index, (raw_id, provider) in enumerate(
            zip(raw_ids, ("trendradar", "rss"), strict=True)
        ):
            session.add(
                RawPayloadModel(
                    id=raw_id,
                    provider=provider,
                    storage_reference=f"raw/score-{index}.json",
                    payload_hash=str(index) * 64,
                )
            )
            session.flush()
            session.add(
                EvidenceLinkModel(
                    workspace_id=WORKSPACE_ID,
                    entity_kind="event",
                    entity_id=EVENT_ID,
                    provider=provider,
                    raw_payload_id=raw_id,
                    candidate_kind="event",
                    source_external_id=f"source-{index}",
                    observed_at=NOW - timedelta(hours=index + 1),
                    field_values_json={"title": "AI launch for creators"},
                )
            )
        session.commit()
    return session_factory


def _assert_no_float(value: Any) -> None:
    assert not isinstance(value, float)
    if isinstance(value, dict):
        for item in value.values():
            _assert_no_float(item)
    elif isinstance(value, list):
        for item in value:
            _assert_no_float(item)


def test_scoring_uses_exact_decimal_weights_and_persists_components(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)

    with session_factory() as session:
        result = score_entity(
            session,
            WORKSPACE_ID,
            "event",
            EVENT_ID,
            PROFILE_ID,
            now=NOW,
        )

    assert SCORING_RULES_VERSION == "phase0-v1"
    assert WEIGHTS == {
        "keyword_title": Decimal("25"),
        "keyword_summary": Decimal("15"),
        "industry": Decimal("15"),
        "audience_or_goal": Decimal("15"),
        "source_diversity": Decimal("10"),
        "recency": Decimal("10"),
        "positive_feedback": Decimal("10"),
        "exclusion": Decimal("-100"),
    }
    assert result.score == Decimal("90.00")
    assert result.components["keyword_title"]["score"] == "25.00"
    assert result.components["keyword_title"]["matches"] == ["\uff21\uff29"]
    assert result.components["source_diversity"]["providers"] == ["rss", "trendradar"]
    _assert_no_float(result.components)

    with session_factory() as session:
        stored = session.scalar(select(RelevanceScoreModel))
    assert stored is not None
    assert stored.score == Decimal("90.00")
    assert stored.components_json == result.components


def test_scoring_is_idempotent_and_feedback_changes_same_score_record(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        first = score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)
        session.add(
            FeedbackRecordModel(
                workspace_id=WORKSPACE_ID,
                entity_kind="event",
                entity_id=EVENT_ID,
                idempotency_key="saved-1",
                action="saved",
            )
        )
        session.commit()
        second = score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)

    assert first.score == Decimal("90.00")
    assert second.score == Decimal("100.00")
    assert second.components["positive_feedback"]["score"] == "10.00"
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(RelevanceScoreModel)) == 1


def test_exclusion_clamps_score_to_zero(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        event = session.get(IntelligenceEventModel, EVENT_ID)
        assert event is not None
        event.summary = "AI gambling workflow for creators"
        session.commit()
        result = score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)

    assert result.score == Decimal("0.00")
    assert result.components["exclusion"]["score"] == "-100.00"
    assert result.components["exclusion"]["matches"] == ["Gambling"]


def test_old_entity_gets_no_recency_weight_and_optional_fields_may_be_missing(
    tmp_path: Path,
) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        event = session.get(IntelligenceEventModel, EVENT_ID)
        assert event is not None
        event.summary = None
        event.category = None
        event.last_seen_at = NOW - timedelta(days=8)
        session.commit()
        result = score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)

    assert result.components["recency"]["score"] == "0.00"
    assert result.components["keyword_summary"]["score"] == "0.00"


@pytest.mark.parametrize("status", ["draft", "rejected", "stale"])
def test_scoring_rejects_unconfirmed_or_stale_profile(tmp_path: Path, status: str) -> None:
    session_factory = _database(tmp_path, profile_status=status)

    with session_factory() as session:
        with pytest.raises(ValueError, match="confirmed and non-stale"):
            score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)
