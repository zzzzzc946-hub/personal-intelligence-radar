import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from pir.core.contracts import (
    ContentCandidate,
    ContentType,
    EventCandidate,
    ProviderEnvelope,
    ProviderResult,
)
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import RawPayloadModel, WorkspaceModel
from pir.platforms.ingest import ingest_platform_result
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel

COLLECTED_AT = datetime(2026, 7, 20, 14, 0, tzinfo=UTC)
WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000461")
SOURCE_ID = uuid.UUID("00000000-0000-0000-0000-000000000462")


def _setup(tmp_path: Path) -> object:
    engine = build_engine(f"sqlite:///{tmp_path / 'platform-ingest.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add(WorkspaceModel(id=WORKSPACE_ID, name="platform-ingest"))
        session.add(
            PlatformSourceModel(
                id=SOURCE_ID,
                workspace_id=WORKSPACE_ID,
                provider="tikhub",
                platform="douyin",
                capability="search",
                source_kind="search",
                source_key="ai-workflow",
            )
        )
        session.commit()
    return session_factory


def _result(
    *,
    raw_reference: str = "tikhub://request/ingest-1",
    likes: int = 10,
    provider: str = "tikhub",
    platform: str = "douyin",
    capability: str = "search",
    warnings: list[str] | None = None,
) -> ProviderResult:
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider=provider,
            platform=platform,
            capability=capability,
            schema_version="tikhub-phase0-v1",
            request_id=raw_reference.rsplit("/", 1)[-1],
            collected_at=COLLECTED_AT,
            raw_payload_reference=raw_reference,
        ),
        candidates=[
            ContentCandidate(
                platform_content_id="douyin-video-1",
                content_type=ContentType.VIDEO,
                title="AI workflow",
                author_external_id="douyin-user-1",
                published_at=datetime(2026, 7, 20, 13, 0, tzinfo=UTC),
                interaction_metrics={"likes": likes, "comments": 2},
                source_url="https://www.douyin.com/video/douyin-video-1",
                provider_fields={
                    "cursor": "private-cursor",
                    "comment_body": "private-comment",
                },
            )
        ],
        warnings=warnings or [],
    )


def test_ingest_persists_raw_payload_before_sanitized_observation(tmp_path: Path) -> None:
    session_factory = _setup(tmp_path)

    with session_factory() as session:
        summary = ingest_platform_result(session, SOURCE_ID, _result(warnings=["partial-sibling"]))

    assert summary.inserted_count == 1
    assert summary.duplicate_count == 0
    assert summary.warning_count == 1
    with session_factory() as session:
        raw_payload = session.scalar(select(RawPayloadModel))
        observation = session.scalar(select(PlatformObservationModel))
    assert raw_payload is not None
    assert observation is not None
    assert observation.raw_payload_id == raw_payload.id
    assert observation.source_id == SOURCE_ID
    assert observation.candidate_kind == "content"
    assert observation.external_id == "douyin-video-1"
    assert observation.observed_at == COLLECTED_AT.replace(tzinfo=None)
    assert observation.candidate_json["interaction_metrics"] == {"likes": 10, "comments": 2}
    assert "provider_fields" not in observation.candidate_json
    assert "cursor" not in str(observation.candidate_json)
    assert "comment_body" not in str(observation.candidate_json)
    assert raw_payload.summary == {
        "source_id": str(SOURCE_ID),
        "candidate_count": 1,
        "warning_count": 1,
    }


def test_reingest_is_idempotent_and_changed_metrics_create_observation(tmp_path: Path) -> None:
    session_factory = _setup(tmp_path)
    original = _result()

    with session_factory() as session:
        first = ingest_platform_result(session, SOURCE_ID, original)
    with session_factory() as session:
        duplicate = ingest_platform_result(session, SOURCE_ID, original)
    with session_factory() as session:
        changed = ingest_platform_result(
            session,
            SOURCE_ID,
            _result(raw_reference="tikhub://request/ingest-2", likes=11),
        )

    assert (first.inserted_count, first.duplicate_count) == (1, 0)
    assert (duplicate.inserted_count, duplicate.duplicate_count) == (0, 1)
    assert (changed.inserted_count, changed.duplicate_count) == (1, 0)
    with session_factory() as session:
        raw_count = session.scalar(select(func.count()).select_from(RawPayloadModel))
        observations = session.scalars(
            select(PlatformObservationModel).order_by(PlatformObservationModel.observation_hash)
        ).all()
    assert raw_count == 2
    assert len(observations) == 2
    assert {row.candidate_json["interaction_metrics"]["likes"] for row in observations} == {
        10,
        11,
    }
    assert len({row.observation_hash for row in observations}) == 2


@pytest.mark.parametrize(
    "result",
    [
        _result(provider="other"),
        _result(platform="youtube"),
        _result(capability="content-detail"),
    ],
)
def test_ingest_rejects_source_contract_mismatch_without_writes(
    tmp_path: Path,
    result: ProviderResult,
) -> None:
    session_factory = _setup(tmp_path)

    with session_factory() as session, pytest.raises(ValueError, match="does not match source"):
        ingest_platform_result(session, SOURCE_ID, result)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(RawPayloadModel)) == 0
        assert session.scalar(select(func.count()).select_from(PlatformObservationModel)) == 0


def test_ingest_rejects_event_candidates_and_unknown_source(tmp_path: Path) -> None:
    session_factory = _setup(tmp_path)
    event_result = ProviderResult(
        envelope=_result().envelope,
        candidates=[
            EventCandidate(
                external_id="event-1",
                title="Canonical event is outside workstream 04",
                observed_at=COLLECTED_AT,
            )
        ],
    )

    with session_factory() as session, pytest.raises(ValueError, match="content or account"):
        ingest_platform_result(session, SOURCE_ID, event_result)
    with session_factory() as session, pytest.raises(ValueError, match="source not found"):
        ingest_platform_result(session, uuid.uuid4(), _result())

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(RawPayloadModel)) == 0
        assert session.scalar(select(func.count()).select_from(PlatformObservationModel)) == 0
