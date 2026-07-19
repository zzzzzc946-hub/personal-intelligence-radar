from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import pir.main as main_module
from pir.core.settings import Settings
from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.trends.models import SidecarHealthModel, TrendSourceModel


def test_trends_api_ingests_and_exposes_health_history(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'trends-api.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    session = build_session_factory(engine)()
    workspace = WorkspaceModel(name="Trends API workspace")
    session.add(workspace)
    session.flush()
    source = TrendSourceModel(
        workspace_id=workspace.id,
        provider="newsnow",
        source_key="global",
        source_kind="newsnow",
    )
    health = SidecarHealthModel(
        provider="newsnow",
        checked_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
        status="healthy",
        version="fixture-1",
    )
    session.add_all([source, health])
    session.commit()

    result_payload = {
        "envelope": {
            "provider": "newsnow",
            "platform": "newsnow",
            "capability": "public-news",
            "schema_version": "newsnow-v1",
            "collected_at": "2026-07-18T08:00:00Z",
            "parameters_summary": {
                "source_key": "global",
                "workspace_id": str(workspace.id),
            },
            "raw_payload_reference": "newsnow://global/api-test",
        },
        "candidates": [
            {
                "kind": "event",
                "external_id": "news-api-001",
                "title": "API public signal",
                "source_url": "https://example.com/api-signal",
                "observed_at": "2026-07-18T08:00:00Z",
                "provider_fields": {
                    "source_rank": 2,
                    "observation_hash": "api-hash-1",
                },
            }
        ],
    }

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app) as client:
        fetch_response = client.post(
            f"/api/v1/trends/sources/{source.id}/fetch",
            json=result_payload,
        )
        duplicate_response = client.post(
            f"/api/v1/trends/sources/{source.id}/fetch",
            json=result_payload,
        )
        unavailable_payload = {
            **result_payload,
            "candidates": [],
            "warnings": ["sidecar_unavailable:http_503"],
        }
        unavailable_response = client.post(
            f"/api/v1/trends/sources/{source.id}/fetch",
            json=unavailable_payload,
        )
        health_response = client.get(f"/api/v1/trends/sources/{source.id}/health")
        history_response = client.get(f"/api/v1/trends/sources/{source.id}/history")
        schema = client.get("/openapi.json").json()

    assert fetch_response.status_code == 200
    assert fetch_response.json()["status"] == "succeeded"
    assert duplicate_response.status_code == 200
    assert duplicate_response.json()["duplicate_count"] == 1
    assert unavailable_response.status_code == 200
    assert unavailable_response.json()["status"] == "unavailable"
    assert health_response.status_code == 200
    assert health_response.json()["status"] == "healthy"
    assert history_response.status_code == 200
    assert history_response.json()[0]["rank"] == 2
    assert (
        schema["paths"]["/api/v1/trends/sources/{source_id}/fetch"]["post"]["operationId"]
        == "fetch_trend_source"
    )
    assert (
        schema["paths"]["/api/v1/trends/sources/{source_id}/health"]["get"]["operationId"]
        == "get_trend_source_health"
    )
    assert (
        schema["paths"]["/api/v1/trends/sources/{source_id}/history"]["get"]["operationId"]
        == "get_trend_source_history"
    )
