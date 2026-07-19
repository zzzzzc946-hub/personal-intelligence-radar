import hashlib
import json
import logging
import sqlite3
import uuid
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from pir.db import build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.operations.backup import backup_database
from pir.operations.logging import operation_logger


def _seed_database(tmp_path: Path) -> tuple[str, uuid.UUID, uuid.UUID]:
    database_path = tmp_path / "source" / "pir.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "0005_operations")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000741")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000742")
    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="backup"))
        session.flush()
        session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="backup.proof",
                idempotency_key="backup:proof",
            )
        )
        session.commit()
    engine.dispose()
    return database_url, workspace_id, job_id


def test_backup_uses_snapshot_and_reopens_read_only_with_revision_and_data(
    tmp_path: Path,
) -> None:
    database_url, workspace_id, job_id = _seed_database(tmp_path)
    destination = tmp_path / "backups" / "pir-backup.db"

    result = backup_database(database_url, destination)

    assert result.destination == destination.resolve()
    assert result.revision == "0005_operations"
    assert result.table_counts == {"workspaces": 1, "jobs": 1}
    assert result.size_bytes == destination.stat().st_size
    assert result.checksum_sha256 == hashlib.sha256(destination.read_bytes()).hexdigest()

    connection = sqlite3.connect(f"{destination.resolve().as_uri()}?mode=ro", uri=True)
    try:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchone() == (
            "0005_operations",
        )
        assert connection.execute("SELECT id FROM workspaces").fetchone() == (workspace_id.hex,)
        assert connection.execute("SELECT id FROM jobs").fetchone() == (job_id.hex,)
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            connection.execute("DELETE FROM jobs")
    finally:
        connection.close()


def test_operation_logger_redacts_secrets_payload_bodies_and_private_paths(
    caplog: pytest.LogCaptureFixture,
) -> None:
    logger = logging.getLogger("pir.operations")
    with caplog.at_level(logging.INFO, logger=logger.name):
        operation_logger(
            "provider_failed",
            api_key="secret-api-key",
            provider_api_key="provider-secret-key",
            nested={"authorization": "Bearer secret-token"},
            raw_payload_body={"private": "raw-secret"},
            output_path=Path("/Users/chen.zip/Documents/private/output.json"),
            message=(
                "api_key=message-secret Bearer bearer-secret failed at "
                "/Users/chen.zip/Documents/private/source.json"
            ),
        )

    payload = json.loads(caplog.records[-1].message)
    serialized = json.dumps(payload)
    assert payload["event"] == "provider_failed"
    assert payload["api_key"] == "[REDACTED]"
    assert payload["nested"]["authorization"] == "[REDACTED]"
    assert payload["raw_payload_body"] == "[REDACTED]"
    assert "secret-api-key" not in serialized
    assert "provider-secret-key" not in serialized
    assert "message-secret" not in serialized
    assert "bearer-secret" not in serialized
    assert "secret-token" not in serialized
    assert "raw-secret" not in serialized
    assert "/Users/chen.zip" not in serialized
