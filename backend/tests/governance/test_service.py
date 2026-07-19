import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import func, select

from pir.core.contracts import CostAmount, ProviderEnvelope, ProviderResult
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import CostLedgerModel, ToolCallModel, WorkspaceModel
from pir.governance.models import BudgetPolicyModel, CostReservationModel
from pir.governance.schemas import ProviderSelection


def _service_api() -> tuple[object, ...]:
    from pir.governance.service import (
        admit_tool_call,
        finalize_failure,
        finalize_success,
    )

    return admit_tool_call, finalize_failure, finalize_success


def _selection(
    amount: Decimal = Decimal("1.00000000"),
    *,
    tool_id: str | None = "search",
) -> ProviderSelection:
    return ProviderSelection(
        provider="qveris",
        tool_id=tool_id,
        platform="public-web",
        capability="search",
        health_status="healthy",
        estimated_cost_amount=amount,
        estimated_cost_unit="credits",
        requires_credentials=True,
        credentials_available=True,
    )


def _result(
    amount: Decimal = Decimal("0.75000000"),
    *,
    tool_id: str | None = "search",
) -> ProviderResult:
    parameters_summary = {"query": "AI"}
    if tool_id is not None:
        parameters_summary["tool_id"] = tool_id
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider="qveris",
            platform="public-web",
            capability="search",
            schema_version="1",
            request_id="request-1",
            collected_at=datetime.now(UTC),
            parameters_summary=parameters_summary,
            raw_payload_reference="raw/request-1.json",
            estimated_cost=CostAmount(amount=Decimal("1.00000000"), unit="credits"),
            actual_cost=CostAmount(amount=amount, unit="credits"),
        )
    )


def _setup(tmp_path: Path, *, limit: Decimal = Decimal("1.00000000")) -> tuple[object, uuid.UUID]:
    engine = build_engine(f"sqlite:///{tmp_path / 'service.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000601")
    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        session.add(
            BudgetPolicyModel(
                workspace_id=workspace_id,
                period="month",
                limit_amount=limit,
                unit="credits",
            )
        )
        session.commit()
    return session_factory, workspace_id


def test_admission_commits_before_external_execution_and_survives_caller_rollback(
    tmp_path: Path,
) -> None:
    admit_tool_call, _, _ = _service_api()
    session_factory, workspace_id = _setup(tmp_path)
    admitted = admit_tool_call(
        session_factory,
        workspace_id=workspace_id,
        selection=_selection(),
        summary={"query": "AI"},
        idempotency_key="durable-admission",
    )

    execution_events: list[str] = []
    with session_factory() as session:
        tool_call = session.get(ToolCallModel, admitted.audit.tool_call_id)
        reservation = session.get(CostReservationModel, admitted.budget.reservation_id)
        assert tool_call is not None
        assert tool_call.status == "running"
        assert reservation is not None
        assert reservation.status == "reserved"
        execution_events.append("external-called")
        tool_call.status = "cancelled"
        session.rollback()

    with session_factory() as session:
        durable = session.get(ToolCallModel, admitted.audit.tool_call_id)
        assert execution_events == ["external-called"]
        assert durable is not None
        assert durable.status == "running"


def test_budget_rejection_commits_failed_audit_before_raising(tmp_path: Path) -> None:
    from pir.governance.budget import BudgetExceededError

    admit_tool_call, _, _ = _service_api()
    session_factory, workspace_id = _setup(tmp_path, limit=Decimal("0.50000000"))

    with pytest.raises(BudgetExceededError):
        admit_tool_call(
            session_factory,
            workspace_id=workspace_id,
            selection=_selection(),
            summary={"query": "AI"},
            idempotency_key="durable-rejection",
        )

    with session_factory() as session:
        tool_call = session.scalar(select(ToolCallModel))
        assert tool_call is not None
        assert tool_call.status == "failed"
        assert tool_call.error_code == "budget_exceeded"
        session.rollback()
    with session_factory() as session:
        durable = session.scalar(select(ToolCallModel))
        assert durable is not None
        assert durable.status == "failed"


def test_begin_immediate_serializes_two_connection_budget_admission(tmp_path: Path) -> None:
    from pir.governance.audit import start_tool_call
    from pir.governance.budget import BudgetExceededError, reserve

    admit_tool_call, _, _ = _service_api()
    session_factory, workspace_id = _setup(tmp_path)
    first_session = session_factory()
    first_session.connection().exec_driver_sql("BEGIN IMMEDIATE")
    first_audit = start_tool_call(
        first_session,
        _selection(),
        {"query": "first"},
        workspace_id=workspace_id,
    )
    reserve(
        first_session,
        workspace_id,
        first_audit.tool_call_id,
        "first",
        Decimal("1.00000000"),
        "credits",
    )
    worker_started = threading.Event()

    def attempt_second() -> str:
        worker_started.set()
        with pytest.raises(BudgetExceededError):
            admit_tool_call(
                session_factory,
                workspace_id=workspace_id,
                selection=_selection(),
                summary={"query": "second"},
                idempotency_key="second",
            )
        return "rejected"

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(attempt_second)
        assert worker_started.wait(timeout=5)
        first_session.commit()
        assert future.result(timeout=10) == "rejected"
    first_session.close()

    with session_factory() as session:
        reserved_count = session.scalar(
            select(func.count())
            .select_from(CostReservationModel)
            .where(CostReservationModel.status == "reserved")
        )
        failed_count = session.scalar(
            select(func.count()).select_from(ToolCallModel).where(ToolCallModel.status == "failed")
        )
        assert reserved_count == 1
        assert failed_count == 1


def test_finalization_commits_success_or_failure_atomically(tmp_path: Path) -> None:
    from pir.governance.audit import SettlementAuditError

    admit_tool_call, _, finalize_success = _service_api()
    session_factory, workspace_id = _setup(tmp_path, limit=Decimal("2.00000000"))
    succeeded = admit_tool_call(
        session_factory,
        workspace_id=workspace_id,
        selection=_selection(),
        summary={"query": "success"},
        idempotency_key="final-success",
    )
    finalize_success(session_factory, succeeded.audit.tool_call_id, _result())

    failed = admit_tool_call(
        session_factory,
        workspace_id=workspace_id,
        selection=_selection(),
        summary={"query": "failure"},
        idempotency_key="final-failure",
    )
    with pytest.raises(SettlementAuditError):
        finalize_success(
            session_factory,
            failed.audit.tool_call_id,
            _result(Decimal("0.000000001")),
        )

    with session_factory() as session:
        success_call = session.get(ToolCallModel, succeeded.audit.tool_call_id)
        success_reservation = session.get(
            CostReservationModel,
            succeeded.budget.reservation_id,
        )
        failed_call = session.get(ToolCallModel, failed.audit.tool_call_id)
        failed_reservation = session.get(
            CostReservationModel,
            failed.budget.reservation_id,
        )
        ledger_count = session.scalar(select(func.count()).select_from(CostLedgerModel))
        assert success_call is not None
        assert success_call.status == "succeeded"
        assert success_reservation is not None
        assert success_reservation.status == "settled"
        assert failed_call is not None
        assert failed_call.status == "failed"
        assert failed_reservation is not None
        assert failed_reservation.status == "released"
        assert ledger_count == 1


@pytest.mark.parametrize(
    ("selection_tool_id", "result_tool_id"),
    [("search", None), ("search", "other-search"), (None, "unexpected-dynamic-tool")],
)
def test_tool_identity_mismatch_is_durable_after_finalization_raises(
    tmp_path: Path,
    selection_tool_id: str | None,
    result_tool_id: str | None,
) -> None:
    from pir.governance.audit import SettlementAuditError

    admit_tool_call, _, finalize_success = _service_api()
    session_factory, workspace_id = _setup(tmp_path, limit=Decimal("2.00000000"))
    admitted = admit_tool_call(
        session_factory,
        workspace_id=workspace_id,
        selection=_selection(tool_id=selection_tool_id),
        summary={"query": "mismatch"},
        idempotency_key=f"durable-tool-mismatch:{selection_tool_id}:{result_tool_id}",
    )

    with pytest.raises(SettlementAuditError):
        finalize_success(
            session_factory,
            admitted.audit.tool_call_id,
            _result(tool_id=result_tool_id),
        )

    with session_factory() as session:
        tool_call = session.get(ToolCallModel, admitted.audit.tool_call_id)
        reservation = session.get(CostReservationModel, admitted.budget.reservation_id)
        assert tool_call is not None
        assert tool_call.status == "failed"
        assert tool_call.error_code == "provider_tool_mismatch"
        assert reservation is not None
        assert reservation.status == "released"
        assert session.scalar(select(func.count()).select_from(CostLedgerModel)) == 0
