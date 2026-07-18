from pathlib import Path

from fastapi.testclient import TestClient

from pir.core.settings import Settings
from pir.main import create_app


def test_health_reports_application_and_database(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'health.db'}", _env_file=None))

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "ok",
        "database": "ok",
    }
