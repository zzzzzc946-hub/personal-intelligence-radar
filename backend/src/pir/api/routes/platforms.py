import ipaddress
import uuid
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import ProviderResult, UtcDatetime
from pir.core.settings import Settings
from pir.db.models import JobModel
from pir.governance.schemas import ProviderSelection
from pir.platforms.ingest import PlatformIngestSummary, ingest_platform_result
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel
from pir.platforms.protocol import LiveCallPermit
from pir.platforms.tikhub import TikHubAdapter

FetchMode = Literal["dry_run", "mock", "live"]
FetchStatus = Literal["pending", "running", "partial", "success", "failure"]


def require_loopback_platforms(request: Request) -> None:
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
        raise HTTPException(status_code=403, detail="platforms API requires loopback bind")


router = APIRouter(
    prefix="/platforms",
    tags=["platforms"],
    dependencies=[Depends(require_loopback_platforms)],
)
session_dependency = Depends(get_session)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class PlatformSourceResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    provider: str
    platform: str
    capability: str
    source_kind: str
    source_key: str
    enabled: bool
    created_at: UtcDatetime
    updated_at: UtcDatetime


class PlatformObservationResponse(BaseModel):
    id: uuid.UUID
    source_id: uuid.UUID
    candidate_kind: str
    external_id: str | None
    observation_hash: str
    observed_at: UtcDatetime
    candidate_json: dict[str, Any]


class PlatformFetchRequest(BaseModel):
    workspace_id: uuid.UUID
    idempotency_key: str = Field(min_length=1, max_length=200)
    mode: FetchMode = "dry_run"
    provider_result: ProviderResult | None = None
    endpoint_key: str | None = Field(default=None, min_length=1, max_length=256)
    selection: ProviderSelection | None = None
    live_permit: LiveCallPermit | None = None
    parameters: dict[str, Any] = Field(default_factory=dict)

    @field_validator("selection", mode="before")
    @classmethod
    def parse_selection_wire_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        parsed = dict(value)
        parsed["estimated_cost_amount"] = _wire_decimal(parsed.get("estimated_cost_amount"))
        return parsed

    @field_validator("live_permit", mode="before")
    @classmethod
    def parse_permit_wire_values(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        parsed = dict(value)
        for field in ("quoted_cost", "spend_cap"):
            cost = parsed.get(field)
            if isinstance(cost, dict):
                parsed[field] = {**cost, "amount": _wire_decimal(cost.get("amount"))}
        checked_at = parsed.get("pricing_checked_at")
        if isinstance(checked_at, str):
            try:
                parsed["pricing_checked_at"] = datetime.fromisoformat(
                    checked_at.replace("Z", "+00:00")
                )
            except ValueError:
                pass
        return parsed


class PlatformFetchResponse(BaseModel):
    operation_id: uuid.UUID
    source_id: uuid.UUID
    status: FetchStatus
    inserted_count: int = 0
    duplicate_count: int = 0
    warning_count: int = 0
    output_location: str
    error_code: str | None = None


class TikHubHealthResponse(BaseModel):
    provider: Literal["tikhub"] = "tikhub"
    status: Literal["healthy", "degraded", "unavailable"]
    checked_at: UtcDatetime
    error_code: str | None
    message: str | None


def _wire_decimal(value: object) -> object:
    if not isinstance(value, str):
        return value
    try:
        return Decimal(value)
    except InvalidOperation:
        return value


def _source_for_workspace(
    session: Session,
    source_id: uuid.UUID,
    workspace_id: uuid.UUID,
) -> PlatformSourceModel:
    source = session.scalar(
        select(PlatformSourceModel).where(
            PlatformSourceModel.id == source_id,
            PlatformSourceModel.workspace_id == workspace_id,
        )
    )
    if source is None:
        raise HTTPException(status_code=404, detail="platform source not found")
    return source


def _operation_key(source_id: uuid.UUID, request: PlatformFetchRequest) -> str:
    return f"platform.fetch:{source_id}:{request.idempotency_key}"


def _get_or_create_job(
    session: Session,
    source: PlatformSourceModel,
    fetch_request: PlatformFetchRequest,
) -> tuple[JobModel, bool]:
    idempotency_key = _operation_key(source.id, fetch_request)
    existing = session.scalar(select(JobModel).where(JobModel.idempotency_key == idempotency_key))
    if existing is not None:
        return existing, False
    job = JobModel(
        workspace_id=source.workspace_id,
        job_type="platform.fetch",
        idempotency_key=idempotency_key,
        progress={"source_id": str(source.id), "mode": fetch_request.mode},
    )
    session.add(job)
    session.commit()
    return job, True


def _fetch_status(status: str) -> FetchStatus:
    statuses: dict[str, FetchStatus] = {
        "pending": "pending",
        "running": "running",
        "partially_succeeded": "partial",
        "succeeded": "success",
        "failed": "failure",
        "cancelled": "failure",
    }
    return statuses.get(status, "failure")


def _fetch_response(job: JobModel, source_id: uuid.UUID) -> PlatformFetchResponse:
    summary = job.result_summary or {}
    return PlatformFetchResponse(
        operation_id=job.id,
        source_id=source_id,
        status=_fetch_status(job.status),
        inserted_count=int(summary.get("inserted_count", 0)),
        duplicate_count=int(summary.get("duplicate_count", 0)),
        warning_count=int(summary.get("warning_count", 0)),
        output_location=f"/api/v1/platforms/sources/{source_id}/observations",
        error_code=job.error_code,
    )


def _fail_job(
    session: Session,
    job: JobModel,
    source_id: uuid.UUID,
    error_code: str,
) -> PlatformFetchResponse:
    job.status = "failed"
    job.error_code = error_code
    job.result_summary = {}
    job.updated_at = datetime.now(UTC)
    session.commit()
    return _fetch_response(job, source_id)


def _complete_job(
    session: Session,
    job: JobModel,
    source_id: uuid.UUID,
    summary: PlatformIngestSummary,
) -> PlatformFetchResponse:
    job.status = "partially_succeeded" if summary.warning_count else "succeeded"
    job.error_code = None
    job.result_summary = {
        "inserted_count": summary.inserted_count,
        "duplicate_count": summary.duplicate_count,
        "warning_count": summary.warning_count,
    }
    job.updated_at = datetime.now(UTC)
    session.commit()
    return _fetch_response(job, source_id)


@router.get(
    "/sources",
    operation_id="list_platform_sources",
    response_model=list[PlatformSourceResponse],
)
def list_platform_sources(
    workspace_id: uuid.UUID,
    session: Session = session_dependency,
) -> list[PlatformSourceResponse]:
    sources = session.scalars(
        select(PlatformSourceModel)
        .where(PlatformSourceModel.workspace_id == workspace_id)
        .order_by(PlatformSourceModel.created_at, PlatformSourceModel.id)
    ).all()
    return [
        PlatformSourceResponse(
            id=source.id,
            workspace_id=source.workspace_id,
            provider=source.provider,
            platform=source.platform,
            capability=source.capability,
            source_kind=source.source_kind,
            source_key=source.source_key,
            enabled=source.enabled,
            created_at=_as_utc(source.created_at),
            updated_at=_as_utc(source.updated_at),
        )
        for source in sources
    ]


@router.get(
    "/sources/{source_id}/observations",
    operation_id="list_platform_observations",
    response_model=list[PlatformObservationResponse],
)
def list_platform_observations(
    source_id: uuid.UUID,
    workspace_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = session_dependency,
) -> list[PlatformObservationResponse]:
    source = _source_for_workspace(session, source_id, workspace_id)
    observations = session.scalars(
        select(PlatformObservationModel)
        .where(PlatformObservationModel.source_id == source.id)
        .order_by(PlatformObservationModel.observed_at.desc(), PlatformObservationModel.id.desc())
        .limit(limit)
    ).all()
    return [
        PlatformObservationResponse(
            id=observation.id,
            source_id=observation.source_id,
            candidate_kind=observation.candidate_kind,
            external_id=observation.external_id,
            observation_hash=observation.observation_hash,
            observed_at=_as_utc(observation.observed_at),
            candidate_json=observation.candidate_json,
        )
        for observation in observations
    ]


@router.post(
    "/sources/{source_id}/fetch",
    operation_id="fetch_platform_source",
    response_model=PlatformFetchResponse,
)
def fetch_platform_source(
    source_id: uuid.UUID,
    fetch_request: PlatformFetchRequest,
    request: Request,
    session: Session = session_dependency,
) -> PlatformFetchResponse:
    source = _source_for_workspace(session, source_id, fetch_request.workspace_id)
    job, created = _get_or_create_job(session, source, fetch_request)
    if not created:
        return _fetch_response(job, source.id)
    if not source.enabled:
        return _fail_job(session, job, source.id, "source_disabled")
    if fetch_request.mode == "dry_run":
        return _fetch_response(job, source.id)

    job.status = "running"
    job.updated_at = datetime.now(UTC)
    session.commit()
    result: ProviderResult
    if fetch_request.mode == "mock":
        if fetch_request.provider_result is None:
            return _fail_job(session, job, source.id, "mock_result_required")
        result = fetch_request.provider_result
    else:
        if (
            fetch_request.live_permit is None
            or fetch_request.selection is None
            or fetch_request.endpoint_key is None
        ):
            return _fail_job(session, job, source.id, "live_permit_required")
        adapter = getattr(request.app.state, "tikhub_adapter", None)
        if not isinstance(adapter, TikHubAdapter):
            return _fail_job(session, job, source.id, "live_adapter_not_configured")
        try:
            page = adapter.fetch_live(
                workspace_id=source.workspace_id,
                selection=fetch_request.selection,
                endpoint_key=fetch_request.endpoint_key,
                parameters=fetch_request.parameters,
                permit=fetch_request.live_permit,
                budget_idempotency_key=_operation_key(source.id, fetch_request),
            )
        except Exception as exc:
            error_code = str(getattr(exc, "error_code", "live_fetch_failed"))
            return _fail_job(session, job, source.id, error_code)
        result = page.result
    try:
        summary = ingest_platform_result(session, source.id, result)
    except ValueError:
        return _fail_job(session, job, source.id, "provider_result_invalid")
    return _complete_job(session, job, source.id, summary)


@router.get(
    "/tikhub/health",
    operation_id="get_tikhub_health",
    response_model=TikHubHealthResponse,
)
def get_tikhub_health(request: Request) -> TikHubHealthResponse:
    adapter = getattr(request.app.state, "tikhub_adapter", None)
    if not isinstance(adapter, TikHubAdapter):
        return TikHubHealthResponse(
            status="unavailable",
            checked_at=datetime.now(UTC),
            error_code="adapter_not_configured",
            message="TikHub adapter is not configured",
        )
    health = adapter.health()
    return TikHubHealthResponse(
        status=health.status,
        checked_at=health.checked_at,
        error_code=health.error_code,
        message=health.message,
    )
