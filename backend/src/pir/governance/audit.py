import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.core.contracts import ProviderResult
from pir.db.models import RawPayloadModel, ToolCallModel, WorkspaceModel
from pir.governance.budget import BudgetError, BudgetUnitMismatch, release, settle
from pir.governance.models import CostReservationModel
from pir.governance.schemas import ProviderSelection


class AuditError(RuntimeError):
    pass


class ToolCallNotFound(AuditError):
    pass


class InvalidAuditTransition(AuditError):
    pass


class SettlementAuditError(AuditError):
    pass


class ToolCallAudit(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    tool_call_id: uuid.UUID
    workspace_id: uuid.UUID
    provider: str
    tool_id: str | None
    platform: str
    capability: str
    status: str


def utc_now() -> datetime:
    return datetime.now(UTC)


def _get_tool_call(session: Session, tool_call_id: uuid.UUID) -> ToolCallModel:
    tool_call = session.get(ToolCallModel, tool_call_id)
    if tool_call is None:
        raise ToolCallNotFound(f"tool call not found: {tool_call_id}")
    return tool_call


def _audit(tool_call: ToolCallModel) -> ToolCallAudit:
    return ToolCallAudit(
        tool_call_id=tool_call.id,
        workspace_id=tool_call.workspace_id,
        provider=tool_call.provider,
        tool_id=tool_call.tool_id,
        platform=tool_call.platform,
        capability=tool_call.capability,
        status=tool_call.status,
    )


def start_tool_call(
    session: Session,
    selection: ProviderSelection,
    summary: dict[str, Any],
    *,
    workspace_id: uuid.UUID,
) -> ToolCallAudit:
    if "workspace_id" in summary:
        raise ValueError("workspace_id must not be included in parameters_summary")
    if session.get(WorkspaceModel, workspace_id) is None:
        raise ValueError(f"workspace not found: {workspace_id}")
    tool_call = ToolCallModel(
        workspace_id=workspace_id,
        provider=selection.provider,
        tool_id=selection.tool_id,
        platform=selection.platform,
        capability=selection.capability,
        status="running",
        requested_at=utc_now(),
        parameters_summary=dict(summary),
    )
    session.add(tool_call)
    session.flush()
    return _audit(tool_call)


def _reservation_for_tool_call(
    session: Session,
    tool_call_id: uuid.UUID,
) -> CostReservationModel | None:
    return session.scalar(
        select(CostReservationModel).where(CostReservationModel.tool_call_id == tool_call_id)
    )


def fail_tool_call(
    session: Session,
    tool_call_id: uuid.UUID,
    error_code: str,
    message: str,
) -> None:
    tool_call = _get_tool_call(session, tool_call_id)
    if tool_call.status == "succeeded":
        raise InvalidAuditTransition("a succeeded tool call cannot be failed")
    tool_call.status = "failed"
    tool_call.error_code = error_code
    tool_call.error_message = message
    tool_call.completed_at = utc_now()
    reservation = _reservation_for_tool_call(session, tool_call_id)
    if reservation is not None and reservation.status == "reserved":
        release(session, reservation.id)
    session.flush()


def finish_tool_call(
    session: Session,
    tool_call_id: uuid.UUID,
    result: ProviderResult,
) -> None:
    tool_call = _get_tool_call(session, tool_call_id)
    if tool_call.status == "failed":
        raise InvalidAuditTransition("a failed tool call cannot be completed")
    envelope = result.envelope
    if (
        envelope.provider != tool_call.provider
        or envelope.platform != tool_call.platform
        or envelope.capability != tool_call.capability
    ):
        fail_tool_call(
            session,
            tool_call_id,
            "provider_result_mismatch",
            "provider result does not match the selected capability",
        )
        raise SettlementAuditError("provider result does not match tool call")

    result_tool_id = envelope.parameters_summary.get("tool_id")
    tool_mismatch = (
        result_tool_id != tool_call.tool_id
        if tool_call.tool_id is not None
        else result_tool_id not in (None, "")
    )
    if tool_mismatch:
        if tool_call.status == "succeeded":
            raise SettlementAuditError("provider tool identity does not match tool call")
        fail_tool_call(
            session,
            tool_call_id,
            "provider_tool_mismatch",
            "provider result tool does not match the selected tool",
        )
        raise SettlementAuditError("provider tool identity does not match tool call")

    reservation = _reservation_for_tool_call(session, tool_call_id)
    if reservation is None:
        fail_tool_call(
            session,
            tool_call_id,
            "budget_reservation_missing",
            "tool call completed without a budget reservation",
        )
        raise SettlementAuditError("budget reservation is missing")
    if envelope.actual_cost is None:
        fail_tool_call(
            session,
            tool_call_id,
            "actual_cost_missing",
            "provider result did not include actual cost",
        )
        raise SettlementAuditError("actual cost is missing")

    already_succeeded = tool_call.status == "succeeded"
    if already_succeeded and (
        tool_call.provider_request_id != envelope.request_id
        or tool_call.result_count != len(result.candidates)
    ):
        raise SettlementAuditError("completed result identity does not match existing audit")

    try:
        settle(
            session,
            reservation.id,
            envelope.actual_cost.amount,
            envelope.actual_cost.unit,
        )
    except (TypeError, ValueError) as exc:
        if tool_call.status == "succeeded":
            raise SettlementAuditError(str(exc)) from exc
        fail_tool_call(
            session,
            tool_call_id,
            "settlement_invalid_amount",
            str(exc),
        )
        raise SettlementAuditError(str(exc)) from exc
    except BudgetUnitMismatch as exc:
        if tool_call.status == "succeeded":
            raise SettlementAuditError(str(exc)) from exc
        fail_tool_call(
            session,
            tool_call_id,
            "settlement_unit_mismatch",
            str(exc),
        )
        raise SettlementAuditError(str(exc)) from exc
    except BudgetError as exc:
        if tool_call.status == "succeeded":
            raise SettlementAuditError(str(exc)) from exc
        fail_tool_call(
            session,
            tool_call_id,
            "settlement_failed",
            str(exc),
        )
        raise SettlementAuditError(str(exc)) from exc

    if already_succeeded:
        return

    raw_payload = session.scalar(
        select(RawPayloadModel).where(
            RawPayloadModel.storage_reference == envelope.raw_payload_reference
        )
    )
    tool_call.raw_payload_id = raw_payload.id if raw_payload is not None else None
    tool_call.status = "succeeded"
    tool_call.completed_at = utc_now()
    tool_call.provider_request_id = envelope.request_id
    tool_call.result_count = len(result.candidates)
    tool_call.error_code = None
    tool_call.error_message = None
    session.flush()
