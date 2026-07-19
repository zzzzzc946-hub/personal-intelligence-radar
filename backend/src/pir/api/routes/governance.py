import ipaddress
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.settings import Settings
from pir.db.models import ToolCallModel, WorkspaceModel
from pir.governance.models import (
    BudgetPolicyModel,
    CostReservationModel,
    ProviderCapabilityModel,
    ProviderRegistrationModel,
)


def require_loopback_bind(request: Request) -> None:
    settings = cast(Settings, request.app.state.settings)
    host = settings.app_host.strip().lower()
    if host == "localhost":
        is_loopback = True
    else:
        try:
            is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            is_loopback = False
    if not is_loopback:
        raise HTTPException(
            status_code=403,
            detail="governance API requires loopback bind",
        )
    client_host = request.client.host if request.client is not None else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not client_is_loopback:
        raise HTTPException(
            status_code=403,
            detail="governance API requires loopback bind",
        )


router = APIRouter(
    prefix="/governance",
    tags=["governance"],
    dependencies=[Depends(require_loopback_bind)],
)
session_dependency = Depends(get_session)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _as_optional_utc(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None


class ProviderHealthResponse(BaseModel):
    provider: str
    enabled: bool
    status: Literal["healthy", "degraded", "unavailable"]
    checked_at: datetime | None


class CapabilityResponse(BaseModel):
    provider: str
    tool_id: str | None
    platform: str
    capability: str
    estimated_cost_amount: Decimal | None
    estimated_cost_unit: str | None
    requires_credentials: bool
    enabled: bool


class BudgetPolicyResponse(BaseModel):
    period: Literal["request", "day", "month"]
    limit_amount: Decimal
    unit: str
    enabled: bool


class BudgetSummaryResponse(BaseModel):
    workspace_id: uuid.UUID
    policies: list[BudgetPolicyResponse]
    reserved_by_unit: dict[str, Decimal]
    settled_by_unit: dict[str, Decimal]
    released_by_unit: dict[str, Decimal]


class ToolCallHistoryResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    provider: str
    tool_id: str | None
    platform: str
    capability: str
    status: str
    requested_at: datetime
    completed_at: datetime | None
    parameter_keys: list[str]
    retry_count: int
    latency_ms: int | None
    result_count: int | None
    provider_request_id: str | None
    error_code: str | None


@router.get(
    "/providers/health",
    operation_id="list_provider_health",
    response_model=list[ProviderHealthResponse],
)
def list_provider_health(
    session: Session = session_dependency,
) -> list[ProviderHealthResponse]:
    registrations = session.scalars(
        select(ProviderRegistrationModel).order_by(ProviderRegistrationModel.provider)
    ).all()
    return [
        ProviderHealthResponse(
            provider=registration.provider,
            enabled=registration.enabled,
            status=registration.health_status,
            checked_at=_as_optional_utc(registration.checked_at),
        )
        for registration in registrations
    ]


@router.get(
    "/capabilities",
    operation_id="list_provider_capabilities",
    response_model=list[CapabilityResponse],
)
def list_provider_capabilities(
    session: Session = session_dependency,
) -> list[CapabilityResponse]:
    rows = session.execute(
        select(ProviderCapabilityModel, ProviderRegistrationModel)
        .join(
            ProviderRegistrationModel,
            ProviderRegistrationModel.id == ProviderCapabilityModel.registration_id,
        )
        .order_by(
            ProviderRegistrationModel.provider,
            ProviderCapabilityModel.tool_id,
            ProviderCapabilityModel.platform,
            ProviderCapabilityModel.capability,
        )
    ).all()
    return [
        CapabilityResponse(
            provider=registration.provider,
            tool_id=capability.tool_id,
            platform=capability.platform,
            capability=capability.capability,
            estimated_cost_amount=capability.estimated_cost_amount,
            estimated_cost_unit=capability.estimated_cost_unit,
            requires_credentials=capability.requires_credentials,
            enabled=registration.enabled and capability.enabled,
        )
        for capability, registration in rows
    ]


def _add_amount(target: dict[str, Decimal], unit: str, amount: Decimal) -> None:
    target[unit] = target.get(unit, Decimal("0")) + amount


@router.get(
    "/workspaces/{workspace_id}/budget",
    operation_id="get_workspace_budget_summary",
    response_model=BudgetSummaryResponse,
)
def get_workspace_budget_summary(
    workspace_id: uuid.UUID,
    session: Session = session_dependency,
) -> BudgetSummaryResponse:
    if session.get(WorkspaceModel, workspace_id) is None:
        raise HTTPException(status_code=404, detail="workspace not found")
    policies = session.scalars(
        select(BudgetPolicyModel)
        .where(BudgetPolicyModel.workspace_id == workspace_id)
        .order_by(BudgetPolicyModel.unit, BudgetPolicyModel.period)
    ).all()
    reservations = session.scalars(
        select(CostReservationModel)
        .where(CostReservationModel.workspace_id == workspace_id)
        .order_by(CostReservationModel.created_at)
    ).all()
    reserved_by_unit: dict[str, Decimal] = {}
    settled_by_unit: dict[str, Decimal] = {}
    released_by_unit: dict[str, Decimal] = {}
    for reservation in reservations:
        if reservation.status == "reserved":
            _add_amount(reserved_by_unit, reservation.unit, reservation.reserved_amount)
        elif reservation.status == "settled" and reservation.settled_amount is not None:
            _add_amount(settled_by_unit, reservation.unit, reservation.settled_amount)
        elif reservation.status == "released":
            _add_amount(released_by_unit, reservation.unit, reservation.reserved_amount)
    return BudgetSummaryResponse(
        workspace_id=workspace_id,
        policies=[
            BudgetPolicyResponse(
                period=policy.period,
                limit_amount=policy.limit_amount,
                unit=policy.unit,
                enabled=policy.enabled,
            )
            for policy in policies
        ],
        reserved_by_unit=reserved_by_unit,
        settled_by_unit=settled_by_unit,
        released_by_unit=released_by_unit,
    )


@router.get(
    "/tool-calls",
    operation_id="list_tool_calls",
    response_model=list[ToolCallHistoryResponse],
)
def list_tool_calls(
    workspace_id: uuid.UUID,
    limit: int = Query(default=100, ge=1, le=200),
    session: Session = session_dependency,
) -> list[ToolCallHistoryResponse]:
    statement = select(ToolCallModel).where(ToolCallModel.workspace_id == workspace_id)
    tool_calls = session.scalars(
        statement.order_by(ToolCallModel.requested_at.desc()).limit(limit)
    ).all()
    return [
        ToolCallHistoryResponse(
            id=tool_call.id,
            workspace_id=tool_call.workspace_id,
            provider=tool_call.provider,
            tool_id=tool_call.tool_id,
            platform=tool_call.platform,
            capability=tool_call.capability,
            status=tool_call.status,
            requested_at=_as_utc(tool_call.requested_at),
            completed_at=_as_optional_utc(tool_call.completed_at),
            parameter_keys=sorted(tool_call.parameters_summary),
            retry_count=tool_call.retry_count,
            latency_ms=tool_call.latency_ms,
            result_count=tool_call.result_count,
            provider_request_id=tool_call.provider_request_id,
            error_code=tool_call.error_code,
        )
        for tool_call in tool_calls
    ]
