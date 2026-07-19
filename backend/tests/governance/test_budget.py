import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import CostLedgerModel, ToolCallModel, WorkspaceModel
from pir.governance.models import BudgetPolicyModel, CostReservationModel


def _budget_api() -> tuple[object, ...]:
    from pir.governance.budget import (
        BudgetExceededError,
        BudgetUnitMismatch,
        BudgetWorkspaceMismatch,
        release,
        reserve,
        settle,
    )

    return (
        BudgetExceededError,
        BudgetUnitMismatch,
        BudgetWorkspaceMismatch,
        release,
        reserve,
        settle,
    )


def _session_factory(tmp_path: Path) -> object:
    engine = build_engine(f"sqlite:///{tmp_path / 'budget.db'}")
    Base.metadata.create_all(engine)
    return build_session_factory(engine)


def _add_workspace_and_tool_call(
    session: object,
    *,
    workspace_id: uuid.UUID,
    tool_call_id: uuid.UUID,
    unit: str = "credits",
    limit: Decimal = Decimal("5.00000000"),
) -> None:
    session.add(WorkspaceModel(id=workspace_id, name=f"workspace-{workspace_id}"))
    session.flush()
    session.add(
        ToolCallModel(
            id=tool_call_id,
            workspace_id=workspace_id,
            provider="qveris",
            platform="public-web",
            capability="search",
            status="running",
        )
    )
    session.add(
        BudgetPolicyModel(
            workspace_id=workspace_id,
            period="month",
            limit_amount=limit,
            unit=unit,
        )
    )
    session.flush()


def test_reservation_is_idempotent_and_release_restores_capacity(tmp_path: Path) -> None:
    BudgetExceededError, _, _, release, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000301")
    first_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000302")
    rejected_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000303")
    final_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000304")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=first_tool_call_id,
        )
        first = reserve(
            session,
            workspace_id,
            first_tool_call_id,
            "first",
            Decimal("4.00000000"),
            "credits",
        )
        repeated = reserve(
            session,
            workspace_id,
            first_tool_call_id,
            "first",
            Decimal("4.00000000"),
            "credits",
        )
        assert repeated.reservation_id == first.reservation_id
        assert repeated.reused is True

        session.add(
            ToolCallModel(
                id=rejected_tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()
        with pytest.raises(BudgetExceededError):
            reserve(
                session,
                workspace_id,
                rejected_tool_call_id,
                "rejected",
                Decimal("2.00000000"),
                "credits",
            )
        rejected = session.get(ToolCallModel, rejected_tool_call_id)
        assert rejected is not None
        assert rejected.status == "failed"
        assert rejected.error_code == "budget_exceeded"

        released = release(session, first.reservation_id)
        repeated_release = release(session, first.reservation_id)
        assert released.status == "released"
        assert repeated_release.reused is True

        session.add(
            ToolCallModel(
                id=final_tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()
        final = reserve(
            session,
            workspace_id,
            final_tool_call_id,
            "final",
            Decimal("2.00000000"),
            "credits",
        )
        assert final.status == "reserved"


def test_reserve_rejects_cross_workspace_and_policy_unit_mismatch(tmp_path: Path) -> None:
    _, BudgetUnitMismatch, BudgetWorkspaceMismatch, _, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_a = uuid.UUID("00000000-0000-0000-0000-000000000311")
    workspace_b = uuid.UUID("00000000-0000-0000-0000-000000000312")
    cross_workspace_call = uuid.UUID("00000000-0000-0000-0000-000000000313")
    unit_mismatch_call = uuid.UUID("00000000-0000-0000-0000-000000000314")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_a,
            tool_call_id=cross_workspace_call,
            unit="usd",
        )
        session.add(WorkspaceModel(id=workspace_b, name="workspace-b"))
        session.add(
            ToolCallModel(
                id=unit_mismatch_call,
                workspace_id=workspace_a,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()

        with pytest.raises(BudgetWorkspaceMismatch):
            reserve(
                session,
                workspace_b,
                cross_workspace_call,
                "cross-workspace",
                Decimal("1.00000000"),
                "usd",
            )
        with pytest.raises(BudgetUnitMismatch):
            reserve(
                session,
                workspace_a,
                unit_mismatch_call,
                "unit-mismatch",
                Decimal("1.00000000"),
                "credits",
            )

        cross_workspace = session.get(ToolCallModel, cross_workspace_call)
        unit_mismatch = session.get(ToolCallModel, unit_mismatch_call)
        assert cross_workspace is not None
        assert cross_workspace.status == "failed"
        assert cross_workspace.error_code == "budget_workspace_mismatch"
        assert unit_mismatch is not None
        assert unit_mismatch.status == "failed"
        assert unit_mismatch.error_code == "budget_unit_mismatch"
        reservation_count = session.scalar(select(func.count()).select_from(CostReservationModel))
        assert reservation_count == 0


def test_settlement_is_idempotent_and_never_duplicates_ledger(tmp_path: Path) -> None:
    *_, reserve, settle = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000321")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000322")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=tool_call_id,
        )
        admission = reserve(
            session,
            workspace_id,
            tool_call_id,
            "settlement",
            Decimal("2.00000000"),
            "credits",
        )
        first = settle(
            session,
            admission.reservation_id,
            Decimal("1.25000000"),
            "credits",
        )
        repeated = settle(
            session,
            admission.reservation_id,
            Decimal("1.25000000"),
            "credits",
        )

        assert first.settled_amount == Decimal("1.25000000")
        assert repeated.reused is True
        ledger_count = session.scalar(select(func.count()).select_from(CostLedgerModel))
        assert ledger_count == 1


def test_budget_public_boundaries_reject_float_amounts(tmp_path: Path) -> None:
    *_, reserve, settle = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000331")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000332")
    valid_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000333")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=tool_call_id,
        )
        with pytest.raises((TypeError, ValidationError)):
            reserve(
                session,
                workspace_id,
                tool_call_id,
                "float",
                0.5,
                "credits",
            )
        invalid = session.get(ToolCallModel, tool_call_id)
        assert invalid is not None
        assert invalid.status == "failed"
        assert invalid.error_code == "budget_invalid_amount"

        session.add(
            ToolCallModel(
                id=valid_tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()
        admission = reserve(
            session,
            workspace_id,
            valid_tool_call_id,
            "decimal",
            Decimal("0.50000000"),
            "credits",
        )
        with pytest.raises((TypeError, ValidationError)):
            settle(session, admission.reservation_id, 0.25, "credits")


def test_one_tool_call_cannot_create_multiple_reservations(tmp_path: Path) -> None:
    from pir.governance.budget import BudgetIdempotencyConflict

    *_, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000341")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000342")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=tool_call_id,
        )
        admission = reserve(
            session,
            workspace_id,
            tool_call_id,
            "first-key",
            Decimal("1.00000000"),
            "credits",
        )

        with pytest.raises(BudgetIdempotencyConflict):
            reserve(
                session,
                workspace_id,
                tool_call_id,
                "second-key",
                Decimal("1.00000000"),
                "credits",
            )

        tool_call = session.get(ToolCallModel, tool_call_id)
        reservation = session.get(CostReservationModel, admission.reservation_id)
        reservation_count = session.scalar(select(func.count()).select_from(CostReservationModel))
        assert tool_call is not None
        assert tool_call.status == "running"
        assert tool_call.error_code is None
        assert reservation is not None
        assert reservation.status == "reserved"
        assert reservation_count == 1


def test_budget_amounts_match_numeric_twenty_eight_precision(tmp_path: Path) -> None:
    *_, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000351")
    valid_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000352")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=valid_tool_call_id,
            limit=Decimal("999999999999.99999999"),
        )
        admission = reserve(
            session,
            workspace_id,
            valid_tool_call_id,
            "precision-valid",
            Decimal("999999999999.99999999"),
            "credits",
        )
        assert admission.reserved_amount == Decimal("999999999999.99999999")

        for offset, invalid_amount in enumerate(
            (Decimal("1000000000000"), Decimal("1E+20")),
            start=1,
        ):
            tool_call_id = uuid.UUID(f"00000000-0000-0000-0000-{352 + offset:012d}")
            session.add(
                ToolCallModel(
                    id=tool_call_id,
                    workspace_id=workspace_id,
                    provider="qveris",
                    platform="public-web",
                    capability="search",
                    status="running",
                )
            )
            session.flush()
            with pytest.raises(ValueError):
                reserve(
                    session,
                    workspace_id,
                    tool_call_id,
                    f"precision-invalid-{offset}",
                    invalid_amount,
                    "credits",
                )
            failed = session.get(ToolCallModel, tool_call_id)
            assert failed is not None
            assert failed.status == "failed"
            assert failed.error_code == "budget_invalid_amount"


def test_settlement_rejects_forged_cross_workspace_ledger_identity(tmp_path: Path) -> None:
    from pir.governance.budget import SettlementConflict

    *_, reserve, settle = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000361")
    forged_workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000362")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000363")
    forged_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000364")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=tool_call_id,
        )
        session.add(WorkspaceModel(id=forged_workspace_id, name="forged"))
        session.flush()
        session.add(
            ToolCallModel(
                id=forged_tool_call_id,
                workspace_id=forged_workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()
        admission = reserve(
            session,
            workspace_id,
            tool_call_id,
            "forged-ledger",
            Decimal("1.00000000"),
            "credits",
        )
        session.add(
            CostLedgerModel(
                workspace_id=forged_workspace_id,
                tool_call_id=forged_tool_call_id,
                provider="qveris",
                cost_type="actual",
                amount=Decimal("1.00000000"),
                unit="credits",
                external_ledger_id=f"reservation:{admission.reservation_id}",
            )
        )
        session.flush()

        with pytest.raises(SettlementConflict):
            settle(
                session,
                admission.reservation_id,
                Decimal("1.00000000"),
                "credits",
            )

        reservation = session.get(CostReservationModel, admission.reservation_id)
        assert reservation is not None
        assert reservation.status == "reserved"


def test_request_budget_applies_per_call_instead_of_accumulating(tmp_path: Path) -> None:
    *_, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000371")
    first_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000372")
    second_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000373")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=first_tool_call_id,
            limit=Decimal("1.00000000"),
        )
        policy = session.scalar(select(BudgetPolicyModel))
        assert policy is not None
        policy.period = "request"
        session.add(
            ToolCallModel(
                id=second_tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="running",
            )
        )
        session.flush()

        first = reserve(
            session,
            workspace_id,
            first_tool_call_id,
            "request-first",
            Decimal("1.00000000"),
            "credits",
        )
        second = reserve(
            session,
            workspace_id,
            second_tool_call_id,
            "request-second",
            Decimal("1.00000000"),
            "credits",
        )

        assert first.status == "reserved"
        assert second.status == "reserved"


def test_day_budget_ignores_reservations_from_previous_day(tmp_path: Path) -> None:
    *_, reserve, _ = _budget_api()
    session_factory = _session_factory(tmp_path)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000381")
    old_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000382")
    current_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000383")

    with session_factory() as session:
        _add_workspace_and_tool_call(
            session,
            workspace_id=workspace_id,
            tool_call_id=current_tool_call_id,
            limit=Decimal("1.00000000"),
        )
        policy = session.scalar(select(BudgetPolicyModel))
        assert policy is not None
        policy.period = "day"
        session.add(
            ToolCallModel(
                id=old_tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
                status="succeeded",
            )
        )
        session.flush()
        session.add(
            CostReservationModel(
                workspace_id=workspace_id,
                tool_call_id=old_tool_call_id,
                idempotency_key="previous-day",
                reserved_amount=Decimal("1.00000000"),
                settled_amount=Decimal("1.00000000"),
                unit="credits",
                status="settled",
                created_at=datetime.now(UTC) - timedelta(days=1),
                settled_at=datetime.now(UTC) - timedelta(days=1),
            )
        )
        session.flush()

        admission = reserve(
            session,
            workspace_id,
            current_tool_call_id,
            "current-day",
            Decimal("1.00000000"),
            "credits",
        )

        assert admission.status == "reserved"
