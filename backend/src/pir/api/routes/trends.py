import ipaddress
import uuid
from datetime import UTC, datetime
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import ProviderResult, UtcDatetime
from pir.core.settings import Settings
from pir.db import build_session_factory
from pir.db.models import JobModel
from pir.operations.scheduler import Scheduler
from pir.trends.free_feed import SafeFeedFetcher
from pir.trends.free_feed_job import FreeFeedJobHandler
from pir.trends.ingest import IngestSummary, ingest_trend_result
from pir.trends.models import SidecarHealthModel, TrendSourceModel
from pir.trends.ranking import RankPoint, rank_history

router = APIRouter(prefix="/trends", tags=["trends"])
session_dependency = Depends(get_session)


def require_loopback_free_feeds(request: Request) -> None:
    settings = cast(Settings, request.app.state.settings)
    host = settings.app_host.strip().lower()
    try:
        bind_is_loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        bind_is_loopback = False
    client_host = request.client.host if request.client is not None else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not bind_is_loopback or not client_is_loopback:
        raise HTTPException(status_code=403, detail="free feed API requires loopback bind")


class TrendFetchResponse(BaseModel):
    source_id: uuid.UUID
    status: Literal["succeeded", "partial", "unavailable"]
    inserted_count: int
    duplicate_count: int
    warning_count: int

    @classmethod
    def from_summary(
        cls,
        source_id: uuid.UUID,
        result: ProviderResult,
        summary: IngestSummary,
    ) -> "TrendFetchResponse":
        if not result.candidates and result.warnings:
            status: Literal["succeeded", "partial", "unavailable"] = "unavailable"
        elif result.warnings:
            status = "partial"
        else:
            status = "succeeded"
        return cls(
            source_id=source_id,
            status=status,
            inserted_count=summary.inserted_count,
            duplicate_count=summary.duplicate_count,
            warning_count=summary.warning_count,
        )


class TrendHealthResponse(BaseModel):
    source_id: uuid.UUID
    provider: str
    status: Literal["healthy", "degraded", "unavailable"]
    checked_at: UtcDatetime
    version: str | None
    error_code: str | None


class FreeFeedFetchRequest(BaseModel):
    workspace_id: uuid.UUID
    idempotency_key: uuid.UUID


class FreeFeedSourceResult(BaseModel):
    source_id: uuid.UUID
    name: str
    status: Literal["succeeded", "failed"]
    inserted_count: int = 0
    duplicate_count: int = 0
    warning_count: int = 0
    error_code: str | None = None


class FreeFeedFetchResponse(BaseModel):
    operation_id: uuid.UUID
    status: Literal["succeeded", "partially_succeeded", "failed", "pending"]
    sources: list[FreeFeedSourceResult] = Field(default_factory=list)
    error_code: str | None = None


def _free_feed_response(job: JobModel) -> FreeFeedFetchResponse:
    summary = job.result_summary or {}
    sources = [FreeFeedSourceResult.model_validate(item) for item in summary.get("sources", [])]
    status = (
        job.status if job.status in {"succeeded", "partially_succeeded", "failed"} else "pending"
    )
    return FreeFeedFetchResponse(
        operation_id=job.id,
        status=status,
        sources=sources,
        error_code=job.error_code,
    )


class RankPointResponse(BaseModel):
    observed_at: UtcDatetime
    rank: int | None
    source_item_id: str | None
    title: str
    observation_hash: str

    @classmethod
    def from_point(cls, point: RankPoint) -> "RankPointResponse":
        return cls(
            observed_at=_as_utc(point.observed_at),
            rank=point.rank,
            source_item_id=point.source_item_id,
            title=point.title,
            observation_hash=point.observation_hash,
        )


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


@router.post(
    "/free-feeds/fetch",
    operation_id="fetch_free_feeds",
    response_model=FreeFeedFetchResponse,
)
def fetch_free_feeds(
    payload: FreeFeedFetchRequest,
    request: Request,
    session: Session = session_dependency,
) -> FreeFeedFetchResponse:
    require_loopback_free_feeds(request)
    key = f"free_feed.fetch:{payload.workspace_id}:{payload.idempotency_key}"
    job = session.scalar(select(JobModel).where(JobModel.idempotency_key == key))
    if job is not None:
        if job.status in {"succeeded", "partially_succeeded", "failed"}:
            return _free_feed_response(job)
        now = datetime.now(UTC)
        if job.status == "running" and (
            job.lease_expires_at is None or _as_utc(job.lease_expires_at) > now
        ):
            return _free_feed_response(job)
        if job.status == "pending" and (
            job.scheduled_for is not None and _as_utc(job.scheduled_for) > now
        ):
            return _free_feed_response(job)
    sources = list(
        session.scalars(
            select(TrendSourceModel).where(
                TrendSourceModel.workspace_id == payload.workspace_id,
                TrendSourceModel.provider == "rss",
                TrendSourceModel.source_kind == "feed",
                TrendSourceModel.enabled.is_(True),
            )
        )
    )
    if not sources:
        raise HTTPException(status_code=404, detail="no enabled RSS sources for workspace")
    if job is None:
        job = JobModel(
            workspace_id=payload.workspace_id,
            job_type="free_feed.fetch",
            idempotency_key=key,
            progress={"source_count": len(sources), "cost": 0},
        )
        session.add(job)
        session.commit()
    session_factory = build_session_factory(request.app.state.engine)
    fetcher = getattr(request.app.state, "free_feed_fetcher", None) or SafeFeedFetcher()
    handler = FreeFeedJobHandler(session_factory, fetcher)
    Scheduler(
        session_factory,
        owner=f"free-feed-api:{job.id}",
        clock=lambda: datetime.now(UTC),
        handler=handler,
    ).run_job(job.id)
    session.expire_all()
    refreshed = session.get(JobModel, job.id)
    if refreshed is None:
        raise HTTPException(status_code=500, detail="free feed job disappeared")
    return _free_feed_response(refreshed)


@router.get(
    "/free-feeds/jobs/{job_id}",
    operation_id="get_free_feed_job",
    response_model=FreeFeedFetchResponse,
)
def get_free_feed_job(
    job_id: uuid.UUID,
    workspace_id: uuid.UUID,
    request: Request,
    session: Session = session_dependency,
) -> FreeFeedFetchResponse:
    require_loopback_free_feeds(request)
    job = session.scalar(
        select(JobModel).where(
            JobModel.id == job_id,
            JobModel.workspace_id == workspace_id,
            JobModel.job_type == "free_feed.fetch",
        )
    )
    if job is None:
        raise HTTPException(status_code=404, detail="free feed job not found")
    return _free_feed_response(job)


@router.post(
    "/sources/{source_id}/fetch",
    operation_id="fetch_trend_source",
    response_model=TrendFetchResponse,
)
def fetch_trend_source(
    source_id: uuid.UUID,
    result: ProviderResult,
    session: Session = session_dependency,
) -> TrendFetchResponse:
    source = session.get(TrendSourceModel, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="trend source not found")
    parameters = result.envelope.parameters_summary
    if parameters.get("workspace_id") != str(source.workspace_id):
        raise HTTPException(
            status_code=400,
            detail="provider result workspace does not match source",
        )
    if result.envelope.provider != source.provider:
        raise HTTPException(
            status_code=400,
            detail="provider result provider does not match source",
        )
    try:
        summary = ingest_trend_result(session, result)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TrendFetchResponse.from_summary(source.id, result, summary)


@router.get(
    "/sources/{source_id}/health",
    operation_id="get_trend_source_health",
    response_model=TrendHealthResponse,
)
def get_trend_source_health(
    source_id: uuid.UUID,
    session: Session = session_dependency,
) -> TrendHealthResponse:
    source = session.get(TrendSourceModel, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="trend source not found")
    health = session.scalar(
        select(SidecarHealthModel)
        .where(SidecarHealthModel.provider == source.provider)
        .order_by(SidecarHealthModel.checked_at.desc(), SidecarHealthModel.id.desc())
    )
    if health is None:
        return TrendHealthResponse(
            source_id=source.id,
            provider=source.provider,
            status="unavailable",
            checked_at=datetime.now(UTC),
            version=None,
            error_code="no_health_observation",
        )
    return TrendHealthResponse(
        source_id=source.id,
        provider=health.provider,
        status=health.status,
        checked_at=_as_utc(health.checked_at),
        version=health.version,
        error_code=health.error_code,
    )


@router.get(
    "/sources/{source_id}/history",
    operation_id="get_trend_source_history",
    response_model=list[RankPointResponse],
)
def get_trend_source_history(
    source_id: uuid.UUID,
    limit: int = 100,
    session: Session = session_dependency,
) -> list[RankPointResponse]:
    if session.get(TrendSourceModel, source_id) is None:
        raise HTTPException(status_code=404, detail="trend source not found")
    return [
        RankPointResponse.from_point(point) for point in rank_history(session, source_id, limit)
    ]
