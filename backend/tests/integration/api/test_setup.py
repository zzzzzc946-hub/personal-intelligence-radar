from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings


def _app(tmp_path: Path, *, host: str = "127.0.0.1"):
    database_url = f"sqlite:///{tmp_path / 'setup-api.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    return main_module.create_app(
        Settings(
            app_host=host,
            database_url=database_url,
            data_dir=tmp_path / "data",
            _env_file=None,
        )
    )


def test_setup_api_exposes_catalog_and_empty_state_without_external_work(tmp_path: Path) -> None:
    app = _app(tmp_path)

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        catalog_response = client.get("/api/v1/setup/catalog")
        state_response = client.get("/api/v1/setup/state")
        schema = client.get("/openapi.json").json()

    assert catalog_response.status_code == 200
    assert [item["key"] for item in catalog_response.json()] == [
        "world",
        "technology",
        "ai-development",
    ]
    assert all(item["enabled_by_default"] is False for item in catalog_response.json())
    assert state_response.status_code == 200
    assert state_response.json() == {
        "api_version": "0.1.1",
        "database_revision": "0007_intelligence_resolution",
        "paid_providers_enabled": False,
        "ready": False,
        "workspaces": [],
    }
    assert schema["paths"]["/api/v1/setup/catalog"]["get"]["operationId"] == "get_setup_catalog"
    assert schema["paths"]["/api/v1/setup/state"]["get"]["operationId"] == "get_setup_state"


def test_setup_api_requires_loopback_bind_and_client(tmp_path: Path) -> None:
    local_app = _app(tmp_path / "local")
    exposed_app = _app(tmp_path / "exposed", host="0.0.0.0")

    with TestClient(local_app, client=("203.0.113.10", 50000)) as remote_client:
        remote_response = remote_client.get("/api/v1/setup/state")
    with TestClient(exposed_app, client=("127.0.0.1", 50000)) as exposed_client:
        exposed_response = exposed_client.get("/api/v1/setup/catalog")

    assert remote_response.status_code == 403
    assert exposed_response.status_code == 403


def test_setup_api_bootstraps_and_rediscovers_workspace(tmp_path: Path) -> None:
    app = _app(tmp_path)
    request = {
        "idempotency_key": "00000000-0000-4000-8000-000000000099",
        "workspace_name": "我的情报雷达",
        "industry": "内容科技",
        "knowledge_path": None,
        "rss_catalog_keys": ["world"],
        "custom_rss_urls": [],
    }

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        bootstrap_response = client.post("/api/v1/setup/bootstrap", json=request)
        repeated_response = client.post("/api/v1/setup/bootstrap", json=request)
        state_response = client.get("/api/v1/setup/state")
        schema = client.get("/openapi.json").json()

    assert bootstrap_response.status_code == 200
    assert repeated_response.status_code == 200
    result = bootstrap_response.json()
    repeated = repeated_response.json()
    assert result["workspace_id"] == repeated["workspace_id"]
    assert result["knowledge_source_id"] == repeated["knowledge_source_id"]
    assert result["profile_draft_id"] == repeated["profile_draft_id"]
    assert result["rss_source_ids"] == repeated["rss_source_ids"]
    assert result["indexed_count"] == 1
    assert repeated["unchanged_count"] == 1
    assert result["ready"] is True
    state = state_response.json()
    assert state["ready"] is True
    assert state["workspaces"][0]["profile_draft_id"] == result["profile_draft_id"]
    assert schema["paths"]["/api/v1/setup/bootstrap"]["post"]["operationId"] == "bootstrap_setup"


def test_setup_api_rejects_extra_fields_and_identity_conflicts(tmp_path: Path) -> None:
    app = _app(tmp_path)
    request = {
        "idempotency_key": "00000000-0000-4000-8000-000000000099",
        "workspace_name": "我的情报雷达",
        "rss_catalog_keys": ["world"],
    }
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        extra_response = client.post(
            "/api/v1/setup/bootstrap",
            json={**request, "provider_api_key": "must-not-be-accepted"},
        )
        first_response = client.post("/api/v1/setup/bootstrap", json=request)
        conflict_response = client.post(
            "/api/v1/setup/bootstrap",
            json={**request, "workspace_name": "另一个名字"},
        )

    assert extra_response.status_code == 422
    assert first_response.status_code == 200
    assert conflict_response.status_code == 409
    assert conflict_response.json()["detail"]["failed_stage"] == "workspace"
