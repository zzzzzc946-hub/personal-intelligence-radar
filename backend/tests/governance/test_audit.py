import uuid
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


def _audit_api() -> tuple[object, ...]:
    from pir.governance.audit import (
        SettlementAuditError,
        fail_tool_call,
        finish_tool_call,
        start_tool_call,
    )
    from pir.governance.budget import reserve

    return SettlementAuditError, fail_tool_call, finish_tool_call, reserve, start_tool_call


def _session_factory(tmp_path: Path) -> object:
    engine = build_engine(f"sqlite:///{tmp_path / 'audit.db'}")
    Base.metadata.create_all(engine)
    return build_session_factory(engine)


def _selection(*, tool_id: str | None = "search") -> ProviderSelection:
    return ProviderSelection(
        provider="qveris",
        tool_id=tool_id,
        platform="public-web",
        capability="search",
        health_status="healthy",
        estimated_cost_amount=Decimal("2.00000000"),
        estimated_cost_unit="credits",
        requires_credentials=True,
        credentials_available=True,
    )


def _result(*, actual_unit: str = "credits", tool_id: str | None = "search") -> ProviderResult:
    parameters_summary = {"query": "AI"}
    if tool_id is not None:
        parameters_summary["tool_id"] = tool_id
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider="qveris",
            platform="public-web",
            capability="search",
            schema_version="1",
            request_id="qveris-request-1",
            collected_at=datetime.now(UTC),
            parameters_summary=parameters_summary,
            raw_payload_reference="raw/qveris-request-1.json",
            estimated_cost=CostAmount(amount=Decimal("2.00000000"), unit="credits"),
            actual_cost=CostAmount(amount=Decimal("1.25000000"), unit=actual_unit),
        )
    )


def test_start_uses_workspace_fk_without_polluting_summary(tmp_path: Path) -> None:
    *_, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000401")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )

        stored = session.get(ToolCallModel, audit.tool_call_id)
        assert stored is not None
        assert stored.workspace_id == workspace_id
        assert stored.tool_id == "search"
        assert audit.tool_id == "search"
        assert stored.status == "running"
        assert stored.parameters_summary == {"query": "AI"}
        assert "workspace_id" not in stored.parameters_summary
        tool_call_count = session.scalar(select(func.count()).select_from(ToolCallModel))
        assert tool_call_count == 1


def test_external_execution_observes_reservation_before_success_settlement(
    tmp_path: Path,
) -> None:
    _, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000411")
    execution_events: list[str] = []

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        session.add(
            BudgetPolicyModel(
                workspace_id=workspace_id,
                period="month",
                limit_amount=Decimal("5.00000000"),
                unit="credits",
            )
        )
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "audit-success",
            Decimal("2.00000000"),
            "credits",
        )

        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert reservation is not None
        assert reservation.status == "reserved"
        execution_events.append("external-called")

        finish_tool_call(session, audit.tool_call_id, _result())
        first_completed_at = session.get(ToolCallModel, audit.tool_call_id).completed_at
        finish_tool_call(session, audit.tool_call_id, _result())

        stored = session.get(ToolCallModel, audit.tool_call_id)
        assert execution_events == ["external-called"]
        assert stored is not None
        assert stored.status == "succeeded"
        assert stored.completed_at is not None
        assert stored.completed_at == first_completed_at
        assert stored.provider_request_id == "qveris-request-1"
        assert stored.result_count == 0
        ledger = session.scalars(select(CostLedgerModel)).all()
        assert len(ledger) == 1
        assert ledger[0].amount == Decimal("1.25000000")


@pytest.mark.parametrize(
    ("selection_tool_id", "result_tool_id"),
    [("search", None), ("search", "other-search"), (None, "unexpected-dynamic-tool")],
)
def test_tool_identity_mismatch_fails_and_releases_without_settlement(
    tmp_path: Path,
    selection_tool_id: str | None,
    result_tool_id: str | None,
) -> None:
    SettlementAuditError, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.uuid4()

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(tool_id=selection_tool_id),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            f"tool-mismatch:{selection_tool_id}:{result_tool_id}",
            Decimal("2.00000000"),
            "credits",
        )

        with pytest.raises(SettlementAuditError):
            finish_tool_call(
                session,
                audit.tool_call_id,
                _result(tool_id=result_tool_id),
            )

        stored = session.get(ToolCallModel, audit.tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert stored is not None
        assert stored.status == "failed"
        assert stored.error_code == "provider_tool_mismatch"
        assert reservation is not None
        assert reservation.status == "released"
        ledger_count = session.scalar(select(func.count()).select_from(CostLedgerModel))
        assert ledger_count == 0


def test_failure_records_error_and_releases_reservation(tmp_path: Path) -> None:
    _, fail_tool_call, _, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000421")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "audit-failure",
            Decimal("2.00000000"),
            "credits",
        )

        fail_tool_call(
            session,
            audit.tool_call_id,
            "provider_timeout",
            "provider request timed out",
        )

        stored = session.get(ToolCallModel, audit.tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert stored is not None
        assert stored.status == "failed"
        assert stored.error_code == "provider_timeout"
        assert stored.error_message == "provider request timed out"
        assert stored.completed_at is not None
        assert reservation is not None
        assert reservation.status == "released"


def test_settlement_unit_mismatch_terminates_tool_call(tmp_path: Path) -> None:
    SettlementAuditError, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000431")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "unit-mismatch",
            Decimal("2.00000000"),
            "credits",
        )

        with pytest.raises(SettlementAuditError):
            finish_tool_call(
                session,
                audit.tool_call_id,
                _result(actual_unit="usd"),
            )

        stored = session.get(ToolCallModel, audit.tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert stored is not None
        assert stored.status == "failed"
        assert stored.error_code == "settlement_unit_mismatch"
        assert reservation is not None
        assert reservation.status == "released"
        ledger_count = session.scalar(select(func.count()).select_from(CostLedgerModel))
        assert ledger_count == 0


def test_invalid_actual_cost_terminates_tool_call_and_releases_reservation(
    tmp_path: Path,
) -> None:
    SettlementAuditError, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000441")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "invalid-actual-cost",
            Decimal("2.00000000"),
            "credits",
        )
        result = _result()
        result.envelope = result.envelope.model_copy(
            update={
                "actual_cost": CostAmount(
                    amount=Decimal("0.000000001"),
                    unit="credits",
                )
            }
        )

        with pytest.raises(SettlementAuditError):
            finish_tool_call(session, audit.tool_call_id, result)

        stored = session.get(ToolCallModel, audit.tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert stored is not None
        assert stored.status == "failed"
        assert stored.error_code == "settlement_invalid_amount"
        assert reservation is not None
        assert reservation.status == "released"


def test_conflicting_repeated_finish_preserves_succeeded_audit(tmp_path: Path) -> None:
    SettlementAuditError, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000451")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        admission = reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "conflicting-finish",
            Decimal("2.00000000"),
            "credits",
        )
        finish_tool_call(session, audit.tool_call_id, _result())
        conflicting = _result()
        conflicting.envelope = conflicting.envelope.model_copy(
            update={
                "actual_cost": CostAmount(
                    amount=Decimal("1.50000000"),
                    unit="credits",
                )
            }
        )

        with pytest.raises(SettlementAuditError):
            finish_tool_call(session, audit.tool_call_id, conflicting)

        stored = session.get(ToolCallModel, audit.tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert stored is not None
        assert stored.status == "succeeded"
        assert stored.error_code is None
        assert reservation is not None
        assert reservation.status == "settled"
        assert reservation.settled_amount == Decimal("1.25000000")
        ledger_count = session.scalar(select(func.count()).select_from(CostLedgerModel))
        assert ledger_count == 1


def test_repeated_finish_rejects_different_provider_request_identity(tmp_path: Path) -> None:
    SettlementAuditError, _, finish_tool_call, reserve, start_tool_call = _audit_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000461")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        audit = start_tool_call(
            session,
            _selection(),
            {"query": "AI"},
            workspace_id=workspace_id,
        )
        reserve(
            session,
            workspace_id,
            audit.tool_call_id,
            "request-identity",
            Decimal("2.00000000"),
            "credits",
        )
        finish_tool_call(session, audit.tool_call_id, _result())
        original = session.get(ToolCallModel, audit.tool_call_id)
        assert original is not None
        original_completed_at = original.completed_at
        conflicting = _result()
        conflicting.envelope = conflicting.envelope.model_copy(
            update={"request_id": "qveris-request-2"}
        )

        with pytest.raises(SettlementAuditError):
            finish_tool_call(session, audit.tool_call_id, conflicting)

        stored = session.get(ToolCallModel, audit.tool_call_id)
        assert stored is not None
        assert stored.status == "succeeded"
        assert stored.provider_request_id == "qveris-request-1"
        assert stored.completed_at == original_completed_at
