import json
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import pir.main as main_module
from pir.core.contracts import ProviderResult
from pir.core.settings import Settings
from pir.db import build_engine, build_session_factory
from pir.db.models import CostLedgerModel, RawPayloadModel, ToolCallModel, WorkspaceModel
from pir.intelligence.models import (
    CanonicalContentModel,
    EvidenceLinkModel,
    FieldConflictModel,
    IntelligenceEventModel,
)
from pir.intelligence.resolve import ResolutionInput, resolve_provider_results
from pir.intelligence.scoring import score_entity
from pir.knowledge.models import ProfileDraftModel

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000651")
PROFILE_ID = uuid.UUID("00000000-0000-0000-0000-000000000652")
NOW = datetime(2026, 7, 20, 12, tzinfo=UTC)
FIXTURE_ROOT = Path("backend/tests/fixtures/intelligence")


def _fixture(name: str) -> ProviderResult:
    return ProviderResult.model_validate_json((FIXTURE_ROOT / name).read_text(encoding="utf-8"))


def _database(tmp_path: Path) -> tuple[str, object, dict[str, uuid.UUID]]:
    database_url = f"sqlite:///{tmp_path / 'vertical.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    raw_ids = {
        "tikhub": uuid.UUID("00000000-0000-0000-0000-000000000653"),
        "trendradar": uuid.UUID("00000000-0000-0000-0000-000000000654"),
        "rss": uuid.UUID("00000000-0000-0000-0000-000000000655"),
    }
    with session_factory() as session:
        session.add(WorkspaceModel(id=WORKSPACE_ID, name="vertical"))
        session.add(
            ProfileDraftModel(
                id=PROFILE_ID,
                workspace_id=WORKSPACE_ID,
                source_hash="f" * 64,
                profile_json={
                    "industry": ["technology"],
                    "audience": ["creators"],
                    "goals": ["research workflows"],
                    "keywords": ["AI"],
                    "exclusions": [],
                },
                status="confirmed",
                confirmed_at=NOW,
            )
        )
        for provider, raw_id in raw_ids.items():
            fixture = _fixture(
                {
                    "tikhub": "tikhub_content.json",
                    "trendradar": "trend_event.json",
                    "rss": "rss_event.json",
                }[provider]
            )
            raw = RawPayloadModel(
                id=raw_id,
                provider=provider,
                request_id=fixture.envelope.request_id,
                storage_reference=fixture.envelope.raw_payload_reference,
                payload_hash=provider[0] * 64,
                summary={"fixture": True},
            )
            session.add(raw)
            session.flush()
            tool_call = ToolCallModel(
                workspace_id=WORKSPACE_ID,
                raw_payload_id=raw_id,
                provider=provider,
                platform=fixture.envelope.platform,
                capability=fixture.envelope.capability,
                status="succeeded",
                requested_at=fixture.envelope.collected_at,
                completed_at=fixture.envelope.collected_at,
                parameters_summary={"fixture": True},
                result_count=len(fixture.candidates),
            )
            session.add(tool_call)
            session.flush()
            session.add(
                CostLedgerModel(
                    workspace_id=WORKSPACE_ID,
                    tool_call_id=tool_call.id,
                    provider=provider,
                    cost_type="actual",
                    amount=Decimal("0"),
                    unit="credits",
                )
            )
        session.commit()
    engine.dispose()
    return database_url, session_factory, raw_ids


def test_cross_provider_vertical_slice_and_feedback_rescore(tmp_path: Path) -> None:
    database_url, session_factory, raw_ids = _database(tmp_path)
    inputs = (
        ResolutionInput(_fixture("tikhub_content.json"), raw_ids["tikhub"]),
        ResolutionInput(_fixture("trend_event.json"), raw_ids["trendradar"]),
        ResolutionInput(_fixture("rss_event.json"), raw_ids["rss"]),
    )
    with session_factory() as session:
        resolution = resolve_provider_results(session, WORKSPACE_ID, inputs)

    assert resolution.status == "success"
    assert not resolution.failures
    with session_factory() as session:
        contents = list(session.scalars(select(CanonicalContentModel)))
        events = list(session.scalars(select(IntelligenceEventModel)))
        all_evidence = list(session.scalars(select(EvidenceLinkModel)))
        event_evidence = list(
            session.scalars(
                select(EvidenceLinkModel).where(EvidenceLinkModel.entity_kind == "event")
            )
        )
        conflicts = list(session.scalars(select(FieldConflictModel)))
        tool_calls = list(session.scalars(select(ToolCallModel)))
        costs = list(session.scalars(select(CostLedgerModel)))
        assert len(tool_calls) == 3
        assert {item.raw_payload_id for item in tool_calls} == set(raw_ids.values())
        assert len(costs) == 3
        assert {item.tool_call_id for item in costs} == {item.id for item in tool_calls}
        assert sum(session.scalars(select(CostLedgerModel.amount)), start=Decimal("0")) == Decimal(
            "0"
        )
        event_id = events[0].id
        before = score_entity(session, WORKSPACE_ID, "event", event_id, PROFILE_ID, now=NOW)

    assert len(contents) == 1
    assert len(events) == 1
    assert any(item.entity_kind == "content" and item.provider == "tikhub" for item in all_evidence)
    assert len(event_evidence) == 2
    assert {item.provider for item in event_evidence} == {"trendradar", "rss"}
    assert len(conflicts) == 1
    assert conflicts[0].field_name == "summary"
    assert "private_cursor" not in json.dumps(
        [item.field_values_json for item in all_evidence], sort_keys=True
    )
    assert "feed_internal_id" not in json.dumps(
        [item.field_values_json for item in all_evidence], sort_keys=True
    )

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        radar = client.get(
            f"/api/v1/intelligence/radar?workspace_id={WORKSPACE_ID}&profile_draft_id={PROFILE_ID}"
        )
        feedback = client.post(
            f"/api/v1/intelligence/event/{event_id}/feedback",
            json={
                "workspace_id": str(WORKSPACE_ID),
                "profile_draft_id": str(PROFILE_ID),
                "idempotency_key": "vertical-saved",
                "action": "saved",
            },
        )

    assert radar.status_code == 200
    assert radar.json()[0]["entity_id"] == str(event_id)
    assert feedback.status_code == 200
    assert Decimal(feedback.json()["score"]) == min(Decimal("100"), before.score + Decimal("10"))


@pytest.mark.parametrize("failed_provider", ["tikhub", "trendradar", "rss"])
def test_provider_failure_is_partial_and_unrelated_candidates_survive(
    tmp_path: Path,
    failed_provider: str,
) -> None:
    _, session_factory, raw_ids = _database(tmp_path)
    fixture_names = {
        "tikhub": "tikhub_content.json",
        "trendradar": "trend_event.json",
        "rss": "rss_event.json",
    }
    inputs = []
    for provider, fixture_name in fixture_names.items():
        raw_id = uuid.uuid4() if provider == failed_provider else raw_ids[provider]
        inputs.append(ResolutionInput(_fixture(fixture_name), raw_id))

    with session_factory() as session:
        result = resolve_provider_results(session, WORKSPACE_ID, tuple(inputs))

    assert result.status == "partial"
    assert [failure.provider for failure in result.failures] == [failed_provider]
    with session_factory() as session:
        raw_count = session.scalar(select(func.count()).select_from(RawPayloadModel))
        canonical_count = session.scalar(
            select(func.count()).select_from(CanonicalContentModel)
        ) + session.scalar(select(func.count()).select_from(IntelligenceEventModel))
    assert raw_count == 3
    assert canonical_count >= 1
