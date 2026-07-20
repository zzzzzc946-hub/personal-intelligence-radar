import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings
from pir.db import build_engine, build_session_factory
from pir.db.models import RawPayloadModel, WorkspaceModel
from pir.intelligence.models import EvidenceLinkModel, FieldConflictModel, IntelligenceEventModel
from pir.intelligence.scoring import score_entity
from pir.knowledge.models import ProfileDraftModel

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000641")
OTHER_WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000642")
PROFILE_ID = uuid.UUID("00000000-0000-0000-0000-000000000643")
EVENT_ID = uuid.UUID("00000000-0000-0000-0000-000000000644")
RAW_ID = uuid.UUID("00000000-0000-0000-0000-000000000645")
NOW = datetime(2026, 7, 20, 12, tzinfo=UTC)


def _seed(database_url: str) -> None:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add_all(
            [
                WorkspaceModel(id=WORKSPACE_ID, name="intelligence-api"),
                WorkspaceModel(id=OTHER_WORKSPACE_ID, name="other-intelligence-api"),
            ]
        )
        session.add(
            ProfileDraftModel(
                id=PROFILE_ID,
                workspace_id=WORKSPACE_ID,
                source_hash="a" * 64,
                profile_json={
                    "industry": ["technology"],
                    "audience": ["creators"],
                    "goals": ["build workflows"],
                    "keywords": ["AI"],
                    "exclusions": [],
                },
                status="confirmed",
                confirmed_at=NOW,
            )
        )
        session.add(
            IntelligenceEventModel(
                id=EVENT_ID,
                workspace_id=WORKSPACE_ID,
                canonical_key="api-event",
                title="AI tools for creators",
                summary="Teams build workflows",
                category="technology",
                first_seen_at=NOW - timedelta(hours=2),
                last_seen_at=NOW - timedelta(hours=1),
            )
        )
        session.add(
            RawPayloadModel(
                id=RAW_ID,
                provider="rss",
                storage_reference="raw/api-event.json",
                payload_hash="b" * 64,
            )
        )
        session.flush()
        session.add(
            EvidenceLinkModel(
                workspace_id=WORKSPACE_ID,
                entity_kind="event",
                entity_id=EVENT_ID,
                provider="rss",
                raw_payload_id=RAW_ID,
                candidate_kind="event",
                source_external_id="rss-api-event",
                observed_at=NOW,
                field_values_json={"title": "AI tools for creators"},
            )
        )
        session.add(
            FieldConflictModel(
                workspace_id=WORKSPACE_ID,
                entity_kind="event",
                entity_id=EVENT_ID,
                field_name="summary",
                values_json=[
                    {"provider": "rss", "raw_payload_id": str(RAW_ID), "value": "Version A"},
                    {
                        "provider": "trendradar",
                        "raw_payload_id": str(uuid.uuid4()),
                        "value": "Version B",
                    },
                ],
            )
        )
        session.commit()
    with session_factory() as session:
        score_entity(session, WORKSPACE_ID, "event", EVENT_ID, PROFILE_ID, now=NOW)
    engine.dispose()


def test_intelligence_read_and_feedback_apis_are_scoped_and_stable(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'intelligence-api.db'}"
    _seed(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    feedback_body = {
        "workspace_id": str(WORKSPACE_ID),
        "profile_draft_id": str(PROFILE_ID),
        "idempotency_key": "api-feedback-1",
        "action": "saved",
        "reason": "Use in report",
    }

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        radar = client.get(
            f"/api/v1/intelligence/radar?workspace_id={WORKSPACE_ID}&profile_draft_id={PROFILE_ID}"
        )
        detail = client.get(
            f"/api/v1/intelligence/event/{EVENT_ID}?workspace_id={WORKSPACE_ID}"
            f"&profile_draft_id={PROFILE_ID}"
        )
        evidence = client.get(
            f"/api/v1/intelligence/event/{EVENT_ID}/evidence?workspace_id={WORKSPACE_ID}"
        )
        conflicts = client.get(
            f"/api/v1/intelligence/event/{EVENT_ID}/conflicts?workspace_id={WORKSPACE_ID}"
        )
        cross_workspace = client.get(
            f"/api/v1/intelligence/event/{EVENT_ID}?workspace_id={OTHER_WORKSPACE_ID}"
            f"&profile_draft_id={PROFILE_ID}"
        )
        feedback = client.post(
            f"/api/v1/intelligence/event/{EVENT_ID}/feedback", json=feedback_body
        )
        replay = client.post(f"/api/v1/intelligence/event/{EVENT_ID}/feedback", json=feedback_body)
        schema = client.get("/openapi.json").json()

    assert radar.status_code == 200, radar.json()
    assert len(radar.json()) == 1
    assert radar.json()[0]["entity_id"] == str(EVENT_ID)
    assert radar.json()[0]["provenance_count"] == 1
    assert radar.json()[0]["conflict_count"] == 1
    assert radar.json()[0]["score_components"]["keyword_title"]["score"] == "25.00"
    assert detail.status_code == 200
    assert detail.json()["fields"]["title"] == "AI tools for creators"
    assert evidence.status_code == 200
    assert evidence.json()[0]["raw_payload_id"] == str(RAW_ID)
    assert "payload_hash" not in str(evidence.json())
    assert conflicts.status_code == 200
    assert conflicts.json()[0]["field_name"] == "summary"
    assert cross_workspace.status_code == 404
    assert feedback.status_code == 200, feedback.json()
    assert feedback.json()["operation_id"] == replay.json()["operation_id"]
    assert feedback.json()["created"] is True
    assert replay.json()["created"] is False
    assert Decimal(feedback.json()["score"]) == min(
        Decimal("100"), Decimal(radar.json()[0]["score"]) + Decimal("10")
    )
    assert feedback.json()["output_location"].endswith(f"/event/{EVENT_ID}")
    expected_operations = {
        ("/api/v1/intelligence/radar", "get"): "get_today_radar",
        ("/api/v1/intelligence/{entity_kind}/{entity_id}", "get"): ("get_intelligence_entity"),
        ("/api/v1/intelligence/{entity_kind}/{entity_id}/evidence", "get"): (
            "list_intelligence_evidence"
        ),
        ("/api/v1/intelligence/{entity_kind}/{entity_id}/conflicts", "get"): (
            "list_intelligence_conflicts"
        ),
        ("/api/v1/intelligence/{entity_kind}/{entity_id}/feedback", "post"): (
            "create_intelligence_feedback"
        ),
    }
    for (path, method), operation_id in expected_operations.items():
        assert schema["paths"][path][method]["operationId"] == operation_id


def test_feedback_mutation_requires_loopback_bind_and_client(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'intelligence-security.db'}"
    _seed(database_url)
    local_app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    exposed_app = main_module.create_app(
        Settings(app_host="0.0.0.0", database_url=database_url, _env_file=None)
    )
    body = {
        "workspace_id": str(WORKSPACE_ID),
        "profile_draft_id": str(PROFILE_ID),
        "idempotency_key": "blocked-feedback",
        "action": "relevant",
    }

    with TestClient(local_app, client=("203.0.113.10", 50000)) as remote_client:
        remote = remote_client.post(f"/api/v1/intelligence/event/{EVENT_ID}/feedback", json=body)
    with TestClient(exposed_app, client=("127.0.0.1", 50000)) as exposed_client:
        exposed = exposed_client.post(f"/api/v1/intelligence/event/{EVENT_ID}/feedback", json=body)

    assert remote.status_code == 403
    assert exposed.status_code == 403
