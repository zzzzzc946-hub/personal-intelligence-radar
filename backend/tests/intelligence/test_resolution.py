import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from pir.core.contracts import (
    AccountCandidate,
    ContentCandidate,
    ContentType,
    EventCandidate,
    ProviderEnvelope,
    ProviderResult,
)
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import RawPayloadModel, WorkspaceModel
from pir.intelligence.models import (
    CanonicalAccountModel,
    CanonicalContentModel,
    EvidenceLinkModel,
    FieldConflictModel,
    IntelligenceEventModel,
)
from pir.intelligence.resolve import resolve_provider_result

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000611")
COLLECTED_AT = datetime(2026, 7, 20, 9, tzinfo=UTC)


def _result(
    *,
    provider: str,
    platform: str,
    candidate: AccountCandidate | ContentCandidate | EventCandidate,
    reference: str,
) -> ProviderResult:
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider=provider,
            platform=platform,
            capability="test",
            schema_version="v1",
            collected_at=COLLECTED_AT,
            raw_payload_reference=reference,
        ),
        candidates=[candidate],
    )


def _database(tmp_path: Path) -> tuple[object, object]:
    engine = build_engine(f"sqlite:///{tmp_path / 'resolution.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add(WorkspaceModel(id=WORKSPACE_ID, name="resolution"))
        session.add_all(
            [
                RawPayloadModel(
                    id=uuid.UUID("00000000-0000-0000-0000-000000000612"),
                    provider="tikhub",
                    storage_reference="raw/tikhub-one.json",
                    payload_hash="a" * 64,
                ),
                RawPayloadModel(
                    id=uuid.UUID("00000000-0000-0000-0000-000000000613"),
                    provider="qveris",
                    storage_reference="raw/qveris-two.json",
                    payload_hash="b" * 64,
                ),
                RawPayloadModel(
                    id=uuid.UUID("00000000-0000-0000-0000-000000000614"),
                    provider="trendradar",
                    storage_reference="raw/trend.json",
                    payload_hash="c" * 64,
                ),
                RawPayloadModel(
                    id=uuid.UUID("00000000-0000-0000-0000-000000000615"),
                    provider="rss",
                    storage_reference="raw/rss.json",
                    payload_hash="d" * 64,
                ),
            ]
        )
        session.commit()
    return engine, session_factory


def test_account_and_content_deduplicate_with_multiple_evidence(tmp_path: Path) -> None:
    _, session_factory = _database(tmp_path)
    first_raw = uuid.UUID("00000000-0000-0000-0000-000000000612")
    second_raw = uuid.UUID("00000000-0000-0000-0000-000000000613")
    first = _result(
        provider="tikhub",
        platform="douyin",
        reference="raw/tikhub-one.json",
        candidate=ContentCandidate(
            platform_content_id="Video-01",
            content_type=ContentType.VIDEO,
            title="Original Title",
            description="First description",
            source_url="HTTPS://Example.COM/video/1#top",
            provider_fields={"private_cursor": "secret"},
        ),
    )
    second = _result(
        provider="qveris",
        platform="\uff24\uff2f\uff35\uff39\uff29\uff2e",
        reference="raw/qveris-two.json",
        candidate=ContentCandidate(
            platform_content_id=" video-01 ",
            content_type=ContentType.VIDEO,
            title="Conflicting Title",
            description="First description",
            source_url="https://example.com/video/1",
            provider_fields={"private_rank": 7},
        ),
    )

    with session_factory() as session:
        first_resolution = resolve_provider_result(session, WORKSPACE_ID, first, first_raw)
    with session_factory() as session:
        second_resolution = resolve_provider_result(session, WORKSPACE_ID, second, second_raw)
        replay = resolve_provider_result(session, WORKSPACE_ID, second, second_raw)

    assert first_resolution.created_count == 1
    assert second_resolution.created_count == 0
    assert second_resolution.evidence_created_count == 1
    assert second_resolution.conflict_count == 1
    assert replay.evidence_created_count == 0
    assert replay.duplicate_evidence_count == 1

    with session_factory() as session:
        contents = list(session.scalars(select(CanonicalContentModel)))
        evidence = list(session.scalars(select(EvidenceLinkModel)))
        conflicts = list(session.scalars(select(FieldConflictModel)))
    assert len(contents) == 1
    assert contents[0].title == "Original Title"
    assert contents[0].source_url == "https://example.com/video/1"
    assert len(evidence) == 2
    assert {item.provider for item in evidence} == {"tikhub", "qveris"}
    assert all("provider_fields" not in item.field_values_json for item in evidence)
    assert all("private_cursor" not in item.field_values_json for item in evidence)
    assert all("private_rank" not in item.field_values_json for item in evidence)
    assert len(conflicts) == 1
    assert conflicts[0].field_name == "title"
    assert {entry["value"] for entry in conflicts[0].values_json} == {
        "Original Title",
        "Conflicting Title",
    }


def test_accounts_deduplicate_by_platform_and_platform_account_id(tmp_path: Path) -> None:
    _, session_factory = _database(tmp_path)
    raw_payload_id = uuid.UUID("00000000-0000-0000-0000-000000000612")
    result = _result(
        provider="tikhub",
        platform="douyin",
        reference="raw/tikhub-one.json",
        candidate=AccountCandidate(
            platform_account_id="Creator-01",
            display_name="Creator",
            profile_url="https://example.com/creator",
        ),
    )

    with session_factory() as session:
        resolve_provider_result(session, WORKSPACE_ID, result, raw_payload_id)
        resolve_provider_result(session, WORKSPACE_ID, result, raw_payload_id)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(CanonicalAccountModel)) == 1
        assert session.scalar(select(func.count()).select_from(EvidenceLinkModel)) == 1


def test_cross_provider_events_merge_by_normalized_url_and_keep_conflict(tmp_path: Path) -> None:
    _, session_factory = _database(tmp_path)
    trend_raw = uuid.UUID("00000000-0000-0000-0000-000000000614")
    rss_raw = uuid.UUID("00000000-0000-0000-0000-000000000615")
    trend = _result(
        provider="trendradar",
        platform="cross-platform",
        reference="raw/trend.json",
        candidate=EventCandidate(
            external_id="trend-1",
            title="AI workflow launch",
            summary="Macro summary",
            category="technology",
            observed_at=COLLECTED_AT,
            source_url="HTTPS://Example.COM/events/ai?id=1#ranking",
        ),
    )
    rss = _result(
        provider="rss",
        platform="web",
        reference="raw/rss.json",
        candidate=EventCandidate(
            external_id="rss-9",
            title="AI workflow launch",
            summary="Publisher summary",
            category="technology",
            observed_at=COLLECTED_AT,
            source_url="https://example.com/events/ai?id=1",
        ),
    )

    with session_factory() as session:
        resolve_provider_result(session, WORKSPACE_ID, trend, trend_raw)
    with session_factory() as session:
        resolved = resolve_provider_result(session, WORKSPACE_ID, rss, rss_raw)

    with session_factory() as session:
        events = list(session.scalars(select(IntelligenceEventModel)))
        evidence = list(session.scalars(select(EvidenceLinkModel)))
        conflicts = list(session.scalars(select(FieldConflictModel)))
    assert len(events) == 1
    assert len(evidence) == 2
    assert resolved.conflict_count == 1
    assert conflicts[0].field_name == "summary"


def test_event_similarity_without_exact_fallback_does_not_merge(tmp_path: Path) -> None:
    _, session_factory = _database(tmp_path)
    trend_raw = uuid.UUID("00000000-0000-0000-0000-000000000614")
    rss_raw = uuid.UUID("00000000-0000-0000-0000-000000000615")
    events = [
        (
            trend_raw,
            _result(
                provider="trendradar",
                platform="cross-platform",
                reference="raw/trend.json",
                candidate=EventCandidate(
                    title="AI workflow launch",
                    category="technology",
                    observed_at=COLLECTED_AT,
                ),
            ),
        ),
        (
            rss_raw,
            _result(
                provider="rss",
                platform="web",
                reference="raw/rss.json",
                candidate=EventCandidate(
                    title="AI workflows launch",
                    category="technology",
                    observed_at=COLLECTED_AT,
                ),
            ),
        ),
    ]

    for raw_payload_id, result in events:
        with session_factory() as session:
            resolve_provider_result(session, WORKSPACE_ID, result, raw_payload_id)

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(IntelligenceEventModel)) == 2


def test_invalid_raw_payload_rolls_back_entire_provider_result(tmp_path: Path) -> None:
    _, session_factory = _database(tmp_path)
    result = _result(
        provider="tikhub",
        platform="douyin",
        reference="raw/missing.json",
        candidate=ContentCandidate(
            platform_content_id="video-rollback",
            content_type=ContentType.VIDEO,
        ),
    )

    with session_factory() as session:
        with pytest.raises(ValueError, match="raw payload"):
            resolve_provider_result(session, WORKSPACE_ID, result, uuid.uuid4())

    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(CanonicalContentModel)) == 0
