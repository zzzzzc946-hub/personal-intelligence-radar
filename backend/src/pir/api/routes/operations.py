import ipaddress
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import JobStatus
from pir.core.settings import Settings
from pir.db.models import JobModel
from pir.operations.backup import backup_database
from pir.operations.logging import operation_logger


def require_loopback_operations(request: Request) -> None:
    settings = cast(Settings, request.app.state.settings)
    host = settings.app_host.strip().lower()
    if host == "localhost":
        bind_is_loopback = True
    else:
        try:
            bind_is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            bind_is_loopback = False
    client_host = request.client.host if request.client is not None else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not bind_is_loopback or not client_is_loopback:
        raise HTTPException(status_code=403, detail="operations API requires loopback bind")


router = APIRouter(
    prefix="/operations",
    tags=["operations"],
    dependencies=[Depends(require_loopback_operations)],
)
session_dependency = Depends(get_session)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _as_optional_utc(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None


class JobResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    job_type: str
    status: str
    scheduled_for: datetime | None
    attempt_count: int
    lease_expires_at: datetime | None
    progress: dict[str, object]
    result_summary: dict[str, object]
    error_code: str | None
    created_at: datetime
    updated_at: datetime


class OperationsHealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    scheduler: Literal["in_process"]
    storage: Literal["sqlite"]
    jobs_by_status: dict[str, int]
    expired_running_leases: int


class BackupResponse(BaseModel):
    output_location: str
    checksum_sha256: str
    revision: str
    size_bytes: int
    table_counts: dict[str, int]


@router.get(
    "/jobs",
    operation_id="list_operation_jobs",
    response_model=list[JobResponse],
)
def list_operation_jobs(
    workspace_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = session_dependency,
) -> list[JobResponse]:
    jobs = session.scalars(
        select(JobModel)
        .where(JobModel.workspace_id == workspace_id)
        .order_by(JobModel.created_at.desc())
        .limit(limit)
    ).all()
    return [
        JobResponse(
            id=job.id,
            workspace_id=job.workspace_id,
            job_type=job.job_type,
            status=job.status,
            scheduled_for=_as_optional_utc(job.scheduled_for),
            attempt_count=job.attempt_count,
            lease_expires_at=_as_optional_utc(job.lease_expires_at),
            progress=job.progress,
            result_summary=job.result_summary,
            error_code=job.error_code,
            created_at=_as_utc(job.created_at),
            updated_at=_as_utc(job.updated_at),
        )
        for job in jobs
    ]


@router.get(
    "/health",
    operation_id="get_operations_health",
    response_model=OperationsHealthResponse,
)
def get_operations_health(
    session: Session = session_dependency,
) -> OperationsHealthResponse:
    counts = {
        status: count
        for status, count in session.execute(
            select(JobModel.status, func.count()).group_by(JobModel.status)
        )
    }
    now = datetime.now(UTC)
    expired_running_leases = session.scalar(
        select(func.count())
        .select_from(JobModel)
        .where(
            JobModel.status == JobStatus.RUNNING.value,
            JobModel.lease_expires_at.is_not(None),
            JobModel.lease_expires_at <= now,
        )
    )
    expired = int(expired_running_leases or 0)
    return OperationsHealthResponse(
        status="degraded" if expired else "ok",
        scheduler="in_process",
        storage="sqlite",
        jobs_by_status=counts,
        expired_running_leases=expired,
    )


def _backup_destination(database_url: str) -> Path:
    url = make_url(database_url)
    database = url.database
    if url.get_backend_name() != "sqlite" or database is None or database in ("", ":memory:"):
        raise HTTPException(status_code=409, detail="file-backed SQLite database required")
    database_path = Path(database).expanduser().resolve()
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    return database_path.parent / "backups" / f"pir-{timestamp}-{uuid.uuid4().hex[:8]}.db"


@router.post(
    "/backup",
    operation_id="create_operations_backup",
    response_model=BackupResponse,
)
def create_operations_backup(request: Request) -> BackupResponse:
    settings = cast(Settings, request.app.state.settings)
    result = backup_database(
        settings.database_url,
        _backup_destination(settings.database_url),
    )
    operation_logger(
        "backup_created",
        artifact_name=result.destination.name,
        checksum_sha256=result.checksum_sha256,
        revision=result.revision,
        size_bytes=result.size_bytes,
    )
    return BackupResponse(
        output_location=str(result.destination),
        checksum_sha256=result.checksum_sha256,
        revision=result.revision,
        size_bytes=result.size_bytes,
        table_counts=result.table_counts,
    )
