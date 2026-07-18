import asyncio
from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings
from pir.db.session import build_engine


def test_health_reports_application_and_database(tmp_path: Path) -> None:
    app = main_module.create_app(
        Settings(database_url=f"sqlite:///{tmp_path / 'health.db'}", _env_file=None)
    )

    with TestClient(app) as client:
        response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "application": "ok",
        "database": "ok",
    }


def test_lifespan_disposes_engine_when_lifespan_context_raises(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'exception.db'}"
    engine = build_engine(database_url)
    dispose = Mock(wraps=engine.dispose)
    monkeypatch.setattr(engine, "dispose", dispose)
    monkeypatch.setattr(main_module, "build_engine", lambda _: engine)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    async def raise_inside_lifespan() -> None:
        async with app.router.lifespan_context(app):
            raise RuntimeError("lifespan body failed")

    with pytest.raises(RuntimeError, match="lifespan body failed"):
        asyncio.run(raise_inside_lifespan())

    dispose.assert_called_once_with()
