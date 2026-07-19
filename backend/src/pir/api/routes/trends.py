import uuid
from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import ProviderResult, UtcDatetime
from pir.trends.ingest import IngestSummary, ingest_trend_result
from pir.trends.models import SidecarHealthModel, TrendSourceModel
from pir.trends.ranking import RankPoint, rank_history

router = APIRouter(prefix="/trends", tags=["trends"])
session_dependency = Depends(get_session)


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
