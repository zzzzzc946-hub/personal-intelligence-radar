import uuid
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select

import pir.main as main_module
from pir.core.contracts import ContentCandidate, ContentType, ProviderEnvelope, ProviderResult
from pir.core.settings import Settings
from pir.db import build_engine, build_session_factory
from pir.db.models import JobModel, RawPayloadModel, ToolCallModel, WorkspaceModel
from pir.platforms.ingest import ingest_platform_result
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000471")
OTHER_WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000472")
SOURCE_ID = uuid.UUID("00000000-0000-0000-0000-000000000473")
OTHER_SOURCE_ID = uuid.UUID("00000000-0000-0000-0000-000000000474")
COLLECTED_AT = datetime(2026, 7, 20, 15, 0, tzinfo=UTC)


def _provider_result(
    *,
    raw_reference: str = "tikhub://request/api-1",
    warnings: list[str] | None = None,
) -> ProviderResult:
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider="tikhub",
            platform="douyin",
            capability="search",
            schema_version="tikhub-phase0-v1",
            request_id=raw_reference.rsplit("/", 1)[-1],
            collected_at=COLLECTED_AT,
            raw_payload_reference=raw_reference,
        ),
        candidates=[
            ContentCandidate(
                platform_content_id="douyin-api-video-1",
                content_type=ContentType.VIDEO,
                title="API candidate",
                interaction_metrics={"likes": 20},
                provider_fields={"cursor": "private-api-cursor"},
            )
        ],
        warnings=warnings or [],
    )


def _seed(database_url: str, *, with_observation: bool = False) -> None:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add_all(
            [
                WorkspaceModel(id=WORKSPACE_ID, name="platform-api"),
                WorkspaceModel(id=OTHER_WORKSPACE_ID, name="other-platform-api"),
            ]
        )
        session.flush()
        session.add_all(
            [
                PlatformSourceModel(
                    id=SOURCE_ID,
                    workspace_id=WORKSPACE_ID,
                    provider="tikhub",
                    platform="douyin",
                    capability="search",
                    source_kind="search",
                    source_key="AI",
                ),
                PlatformSourceModel(
                    id=OTHER_SOURCE_ID,
                    workspace_id=OTHER_WORKSPACE_ID,
                    provider="tikhub",
                    platform="youtube",
                    capability="search",
                    source_kind="account",
                    source_key="other-channel",
                ),
            ]
        )
        session.commit()
    if with_observation:
        with session_factory() as session:
            ingest_platform_result(session, SOURCE_ID, _provider_result())
    engine.dispose()


def test_platform_routes_scope_sources_observations_and_health(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'platform-api.db'}"
    _seed(database_url, with_observation=True)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        sources = client.get(f"/api/v1/platforms/sources?workspace_id={WORKSPACE_ID}")
        observations = client.get(
            f"/api/v1/platforms/sources/{SOURCE_ID}/observations?workspace_id={WORKSPACE_ID}"
        )
        cross_workspace = client.get(
            f"/api/v1/platforms/sources/{SOURCE_ID}/observations?workspace_id={OTHER_WORKSPACE_ID}"
        )
        health = client.get("/api/v1/platforms/tikhub/health")
        schema = client.get("/openapi.json").json()

    assert sources.status_code == 200
    assert [row["id"] for row in sources.json()] == [str(SOURCE_ID)]
    assert sources.json()[0]["source_key"] == "AI"
    assert observations.status_code == 200
    assert len(observations.json()) == 1
    assert observations.json()[0]["candidate_json"]["platform_content_id"] == ("douyin-api-video-1")
    assert "provider_fields" not in str(observations.json())
    assert "cursor" not in str(observations.json())
    assert cross_workspace.status_code == 404
    assert health.status_code == 200
    assert health.json()["status"] == "unavailable"
    assert health.json()["error_code"] == "adapter_not_configured"
    assert (
        schema["paths"]["/api/v1/platforms/sources"]["get"]["operationId"]
        == "list_platform_sources"
    )
    assert (
        schema["paths"]["/api/v1/platforms/sources/{source_id}/observations"]["get"]["operationId"]
        == "list_platform_observations"
    )
    assert (
        schema["paths"]["/api/v1/platforms/sources/{source_id}/fetch"]["post"]["operationId"]
        == "fetch_platform_source"
    )
    assert (
        schema["paths"]["/api/v1/platforms/tikhub/health"]["get"]["operationId"]
        == "get_tikhub_health"
    )


def test_fetch_defaults_to_idempotent_dry_run_without_external_work(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'platform-dry-run.db'}"
    _seed(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    body = {"workspace_id": str(WORKSPACE_ID), "idempotency_key": "dry-run-1"}

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        first = client.post(f"/api/v1/platforms/sources/{SOURCE_ID}/fetch", json=body)
        repeated = client.post(f"/api/v1/platforms/sources/{SOURCE_ID}/fetch", json=body)

    assert first.status_code == 200
    assert first.json()["status"] == "pending"
    assert first.json()["operation_id"] == repeated.json()["operation_id"]
    assert first.json()["output_location"].endswith(f"/{SOURCE_ID}/observations")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(JobModel)) == 1
        assert session.scalar(select(func.count()).select_from(RawPayloadModel)) == 0
        assert session.scalar(select(func.count()).select_from(PlatformObservationModel)) == 0
        assert session.scalar(select(func.count()).select_from(ToolCallModel)) == 0
    engine.dispose()


def test_mock_fetch_ingests_partial_result_and_exposes_operation(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'platform-mock.db'}"
    _seed(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    body = {
        "workspace_id": str(WORKSPACE_ID),
        "idempotency_key": "mock-1",
        "mode": "mock",
        "provider_result": _provider_result(warnings=["malformed-sibling"]).model_dump(mode="json"),
    }

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(f"/api/v1/platforms/sources/{SOURCE_ID}/fetch", json=body)
        observations = client.get(
            f"/api/v1/platforms/sources/{SOURCE_ID}/observations?workspace_id={WORKSPACE_ID}"
        )

    assert response.status_code == 200
    assert response.json()["status"] == "partial"
    assert response.json()["inserted_count"] == 1
    assert response.json()["warning_count"] == 1
    assert observations.status_code == 200
    assert len(observations.json()) == 1
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        job = session.scalar(select(JobModel))
        assert job is not None
        assert job.status == "partially_succeeded"
        assert session.scalar(select(func.count()).select_from(ToolCallModel)) == 0
    engine.dispose()


def test_live_requires_permit_and_configured_adapter_with_zero_tool_calls(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'platform-live-rejected.db'}"
    _seed(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    body = {
        "workspace_id": str(WORKSPACE_ID),
        "idempotency_key": "live-rejected-1",
        "mode": "live",
    }

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(f"/api/v1/platforms/sources/{SOURCE_ID}/fetch", json=body)
        configured_body = {
            "workspace_id": str(WORKSPACE_ID),
            "idempotency_key": "live-adapter-missing-1",
            "mode": "live",
            "endpoint_key": (
                "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"
            ),
            "selection": {
                "provider": "tikhub",
                "tool_id": None,
                "platform": "douyin",
                "capability": "search",
                "health_status": "healthy",
                "estimated_cost_amount": "0.12500000",
                "estimated_cost_unit": "credits",
                "requires_credentials": True,
                "credentials_available": True,
                "enabled": True,
                "disabled_reason": None,
            },
            "live_permit": {
                "endpoint_key": (
                    "fetch_general_search_v2_api_v1_douyin_search_fetch_general_search_v2_post"
                ),
                "api_key_present": True,
                "quoted_cost": {"amount": "0.12500000", "unit": "credits"},
                "spend_cap": {"amount": "0.25000000", "unit": "credits"},
                "pricing_checked_at": "2026-07-20T15:00:00Z",
                "confirmation_id": "test-only-confirmation",
            },
        }
        configured_gate = client.post(
            f"/api/v1/platforms/sources/{SOURCE_ID}/fetch",
            json=configured_body,
        )
        float_body = {
            **configured_body,
            "idempotency_key": "float-rejected-before-route",
            "live_permit": {
                **configured_body["live_permit"],
                "quoted_cost": {"amount": 0.125, "unit": "credits"},
            },
        }
        float_rejected = client.post(
            f"/api/v1/platforms/sources/{SOURCE_ID}/fetch",
            json=float_body,
        )

    assert response.status_code == 200
    assert response.json()["status"] == "failure"
    assert response.json()["error_code"] == "live_permit_required"
    assert configured_gate.status_code == 200, configured_gate.json()
    assert configured_gate.json()["status"] == "failure"
    assert configured_gate.json()["error_code"] == "live_adapter_not_configured"
    assert float_rejected.status_code == 422
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        jobs = session.scalars(select(JobModel).order_by(JobModel.idempotency_key)).all()
        assert len(jobs) == 2
        assert {job.status for job in jobs} == {"failed"}
        assert session.scalar(select(func.count()).select_from(ToolCallModel)) == 0
        assert session.scalar(select(func.count()).select_from(RawPayloadModel)) == 0
    engine.dispose()


def test_platform_routes_require_loopback_bind_client_and_workspace_scope(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'platform-security.db'}"
    _seed(database_url)
    local_app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    exposed_app = main_module.create_app(
        Settings(app_host="0.0.0.0", database_url=database_url, _env_file=None)
    )

    with TestClient(local_app, client=("127.0.0.1", 50000)) as local_client:
        missing_scope = local_client.get("/api/v1/platforms/sources")
    with TestClient(local_app, client=("203.0.113.10", 50000)) as remote_client:
        remote_response = remote_client.get("/api/v1/platforms/tikhub/health")
    with TestClient(exposed_app, client=("127.0.0.1", 50000)) as exposed_client:
        exposed_response = exposed_client.get(
            f"/api/v1/platforms/sources?workspace_id={WORKSPACE_ID}"
        )

    assert missing_scope.status_code == 422
    assert remote_response.status_code == 403
    assert exposed_response.status_code == 403
