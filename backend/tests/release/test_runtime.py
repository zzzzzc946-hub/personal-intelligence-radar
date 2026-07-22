from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from pir.core.settings import Settings
from pir.main import create_app
from pir.migrations.config import require_database_url
from pir.runtime import upgrade_database


def test_packaged_config_upgrades_to_fixed_head(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'installed.db'}"

    upgrade_database(database_url)

    engine = create_engine(database_url)
    with engine.connect() as connection:
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0007_intelligence_resolution"
        )


def test_app_serves_packaged_index_when_present(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'pir.db'}", _env_file=None))

    with TestClient(app) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/").status_code == 200


def test_missing_migration_database_url_is_a_configuration_error() -> None:
    with pytest.raises(RuntimeError, match=r"Alembic sqlalchemy\.url is required"):
        require_database_url(None)
