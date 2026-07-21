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
        "api_version": "0.1.0",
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
