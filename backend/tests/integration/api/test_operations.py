import hashlib
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings
from pir.db import build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel


def _seed_operations(database_url: str) -> tuple[uuid.UUID, uuid.UUID]:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "0005_operations")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000751")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000752")
    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="operations-api"))
        session.flush()
        session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="rss.poll",
                idempotency_key="operations-api:job",
            )
        )
        session.commit()
    engine.dispose()
    return workspace_id, job_id


def test_operations_routes_expose_jobs_health_and_verified_backup(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'operations-api.db'}"
    workspace_id, job_id = _seed_operations(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        jobs_response = client.get(f"/api/v1/operations/jobs?workspace_id={workspace_id}")
        health_response = client.get("/api/v1/operations/health")
        backup_response = client.post("/api/v1/operations/backup")
        schema = client.get("/openapi.json").json()

    assert jobs_response.status_code == 200
    assert jobs_response.json()[0]["id"] == str(job_id)
    assert jobs_response.json()[0]["status"] == "pending"
    assert health_response.status_code == 200
    assert health_response.json()["status"] == "ok"
    assert health_response.json()["jobs_by_status"] == {"pending": 1}
    assert health_response.json()["expired_running_leases"] == 0
    assert backup_response.status_code == 200
    output_location = Path(backup_response.json()["output_location"])
    assert output_location.is_file()
    assert backup_response.json()["revision"] == "0005_operations"
    assert (
        backup_response.json()["checksum_sha256"]
        == hashlib.sha256(output_location.read_bytes()).hexdigest()
    )
    assert schema["paths"]["/api/v1/operations/jobs"]["get"]["operationId"] == "list_operation_jobs"
    assert (
        schema["paths"]["/api/v1/operations/health"]["get"]["operationId"]
        == "get_operations_health"
    )
    assert (
        schema["paths"]["/api/v1/operations/backup"]["post"]["operationId"]
        == "create_operations_backup"
    )


def test_operations_routes_require_loopback_and_workspace_scope(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'operations-security.db'}"
    _seed_operations(database_url)
    local_app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    exposed_app = main_module.create_app(
        Settings(app_host="0.0.0.0", database_url=database_url, _env_file=None)
    )

    with TestClient(local_app, client=("127.0.0.1", 50000)) as local_client:
        missing_scope = local_client.get("/api/v1/operations/jobs")
    with TestClient(local_app, client=("203.0.113.10", 50000)) as remote_client:
        remote_response = remote_client.get("/api/v1/operations/health")
    with TestClient(exposed_app, client=("127.0.0.1", 50000)) as exposed_client:
        exposed_response = exposed_client.post("/api/v1/operations/backup")

    assert missing_scope.status_code == 422
    assert remote_response.status_code == 403
    assert exposed_response.status_code == 403
