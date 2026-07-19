import uuid
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from pir.core.contracts import ProviderResult
from pir.db.models import ToolCallModel
from pir.governance.audit import (
    SettlementAuditError,
    ToolCallAudit,
    fail_tool_call,
    finish_tool_call,
    start_tool_call,
)
from pir.governance.budget import BudgetAdmission, ToolCallReservationConflict, reserve
from pir.governance.schemas import ProviderSelection

SessionFactory = Callable[[], Session]


class AdmittedToolCall(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    audit: ToolCallAudit
    budget: BudgetAdmission


def _begin_admission(session: Session) -> None:
    connection = session.connection()
    if connection.dialect.name == "sqlite":
        connection.exec_driver_sql("BEGIN IMMEDIATE")


def admit_tool_call(
    session_factory: SessionFactory,
    *,
    workspace_id: uuid.UUID,
    selection: ProviderSelection,
    summary: dict[str, Any],
    idempotency_key: str,
) -> AdmittedToolCall:
    session = session_factory()
    audit: ToolCallAudit | None = None
    try:
        _begin_admission(session)
        audit = start_tool_call(
            session,
            selection,
            summary,
            workspace_id=workspace_id,
        )
        try:
            budget = reserve(
                session,
                workspace_id,
                audit.tool_call_id,
                idempotency_key,
                selection.estimated_cost_amount,
                selection.estimated_cost_unit,
            )
        except Exception as exc:
            if isinstance(exc, ToolCallReservationConflict):
                session.rollback()
                raise
            if session.is_active:
                tool_call = session.get(ToolCallModel, audit.tool_call_id)
                if tool_call is not None and tool_call.status == "running":
                    fail_tool_call(
                        session,
                        audit.tool_call_id,
                        "budget_reservation_failed",
                        str(exc),
                    )
                session.commit()
            else:
                session.rollback()
            raise
        session.commit()
        return AdmittedToolCall(audit=audit, budget=budget)
    except Exception:
        if session.in_transaction():
            session.rollback()
        raise
    finally:
        session.close()


def finalize_success(
    session_factory: SessionFactory,
    tool_call_id: uuid.UUID,
    result: ProviderResult,
) -> None:
    session = session_factory()
    try:
        try:
            finish_tool_call(session, tool_call_id, result)
        except SettlementAuditError:
            session.commit()
            raise
        session.commit()
    except Exception:
        if session.in_transaction():
            session.rollback()
        raise
    finally:
        session.close()


def finalize_failure(
    session_factory: SessionFactory,
    tool_call_id: uuid.UUID,
    error_code: str,
    message: str,
) -> None:
    session = session_factory()
    try:
        fail_tool_call(session, tool_call_id, error_code, message)
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
