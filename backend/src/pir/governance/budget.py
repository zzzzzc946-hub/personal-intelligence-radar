import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pir.db.models import CostLedgerModel, ToolCallModel
from pir.governance.models import BudgetPolicyModel, CostReservationModel


class BudgetError(RuntimeError):
    pass


class BudgetExceededError(BudgetError):
    pass


class BudgetUnitMismatch(BudgetError):
    pass


class BudgetWorkspaceMismatch(BudgetError):
    pass


class BudgetIdempotencyConflict(BudgetError):
    pass


class ToolCallReservationConflict(BudgetIdempotencyConflict):
    pass


class ReservationNotFound(BudgetError):
    pass


class InvalidReservationState(BudgetError):
    pass


class SettlementConflict(BudgetError):
    pass


class BudgetAdmission(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    reservation_id: uuid.UUID
    workspace_id: uuid.UUID
    tool_call_id: uuid.UUID
    reserved_amount: Decimal
    unit: str
    status: str
    reused: bool = False


class SettlementResult(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    reservation_id: uuid.UUID
    settled_amount: Decimal
    unit: str
    reused: bool = False


class ReleaseResult(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True)

    reservation_id: uuid.UUID
    status: Literal["released"]
    reused: bool = False


def utc_now() -> datetime:
    return datetime.now(UTC)


def _validate_amount(amount: Decimal) -> Decimal:
    if not isinstance(amount, Decimal):
        raise TypeError("cost amounts must be Decimal")
    if not amount.is_finite():
        raise ValueError("cost amounts must be finite")
    if amount < Decimal("0"):
        raise ValueError("cost amounts cannot be negative")
    exponent = amount.as_tuple().exponent
    if not isinstance(exponent, int):
        raise ValueError("cost amounts must have a finite decimal exponent")
    if exponent < -8:
        raise ValueError("cost amounts cannot exceed eight decimal places")
    digits = amount.as_tuple().digits
    integer_digits = max(len(digits) + exponent, 0)
    if len(digits) > 20 or integer_digits > 12:
        raise ValueError("cost amounts cannot exceed twenty digits")
    return amount


def _validate_unit(unit: str) -> str:
    if not isinstance(unit, str) or not unit or len(unit) > 32:
        raise ValueError("unit must contain between one and thirty-two characters")
    return unit


def _terminate_tool_call(
    session: Session,
    tool_call: ToolCallModel,
    *,
    error_code: str,
    message: str,
) -> None:
    now = utc_now()
    reservations = session.scalars(
        select(CostReservationModel).where(
            CostReservationModel.tool_call_id == tool_call.id,
            CostReservationModel.status == "reserved",
        )
    ).all()
    for reservation in reservations:
        reservation.status = "released"
        reservation.settled_at = now
    tool_call.status = "failed"
    tool_call.error_code = error_code
    tool_call.error_message = message
    tool_call.completed_at = now
    session.flush()


def _period_start(period: str, now: datetime) -> datetime | None:
    if period == "request":
        return None
    if period == "day":
        return datetime(now.year, now.month, now.day, tzinfo=UTC)
    if period == "month":
        return datetime(now.year, now.month, 1, tzinfo=UTC)
    raise ValueError(f"unsupported budget period: {period}")


def _reserved_total(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    unit: str,
    period_start: datetime | None,
) -> Decimal:
    statement = select(CostReservationModel).where(
        CostReservationModel.workspace_id == workspace_id,
        CostReservationModel.unit == unit,
        CostReservationModel.status.in_(("reserved", "settled")),
    )
    if period_start is not None:
        statement = statement.where(CostReservationModel.created_at >= period_start)
    reservations = session.scalars(statement).all()
    total = Decimal("0")
    for reservation in reservations:
        amount = (
            reservation.settled_amount
            if reservation.status == "settled" and reservation.settled_amount is not None
            else reservation.reserved_amount
        )
        total += amount
    return total


def _admission(reservation: CostReservationModel, *, reused: bool) -> BudgetAdmission:
    return BudgetAdmission(
        reservation_id=reservation.id,
        workspace_id=reservation.workspace_id,
        tool_call_id=reservation.tool_call_id,
        reserved_amount=reservation.reserved_amount,
        unit=reservation.unit,
        status=reservation.status,
        reused=reused,
    )


def _validate_existing_reservation(
    reservation: CostReservationModel,
    *,
    workspace_id: uuid.UUID,
    tool_call_id: uuid.UUID,
    estimated_amount: Decimal,
    unit: str,
) -> None:
    if reservation.workspace_id != workspace_id or reservation.tool_call_id != tool_call_id:
        raise BudgetIdempotencyConflict("idempotency key belongs to another tool call")
    if reservation.reserved_amount != estimated_amount or reservation.unit != unit:
        raise BudgetIdempotencyConflict("idempotent reservation parameters do not match")
    if reservation.status not in {"reserved", "settled"}:
        raise InvalidReservationState(
            f"reservation cannot be reused from status {reservation.status}"
        )


def reserve(
    session: Session,
    workspace_id: uuid.UUID,
    tool_call_id: uuid.UUID,
    idempotency_key: str,
    estimated_amount: Decimal,
    unit: str,
) -> BudgetAdmission:
    tool_call = session.get(ToolCallModel, tool_call_id)
    if tool_call is None:
        raise ReservationNotFound(f"tool call not found: {tool_call_id}")
    if tool_call.workspace_id != workspace_id:
        _terminate_tool_call(
            session,
            tool_call,
            error_code="budget_workspace_mismatch",
            message="tool call and budget reservation workspaces differ",
        )
        raise BudgetWorkspaceMismatch("tool call and reservation workspaces differ")
    try:
        estimated_amount = _validate_amount(estimated_amount)
    except (TypeError, ValueError) as exc:
        _terminate_tool_call(
            session,
            tool_call,
            error_code="budget_invalid_amount",
            message=str(exc),
        )
        raise
    try:
        unit = _validate_unit(unit)
    except ValueError as exc:
        _terminate_tool_call(
            session,
            tool_call,
            error_code="budget_invalid_unit",
            message=str(exc),
        )
        raise
    if not idempotency_key or len(idempotency_key) > 256:
        message = "idempotency_key must contain between one and 256 characters"
        _terminate_tool_call(
            session,
            tool_call,
            error_code="budget_invalid_idempotency_key",
            message=message,
        )
        raise ValueError(message)

    existing = session.scalar(
        select(CostReservationModel).where(CostReservationModel.idempotency_key == idempotency_key)
    )
    if existing is not None:
        try:
            _validate_existing_reservation(
                existing,
                workspace_id=workspace_id,
                tool_call_id=tool_call_id,
                estimated_amount=estimated_amount,
                unit=unit,
            )
        except (BudgetIdempotencyConflict, InvalidReservationState) as exc:
            _terminate_tool_call(
                session,
                tool_call,
                error_code="budget_idempotency_conflict",
                message=str(exc),
            )
            raise
        return _admission(existing, reused=True)

    existing_for_tool_call = session.scalar(
        select(CostReservationModel).where(CostReservationModel.tool_call_id == tool_call_id)
    )
    if existing_for_tool_call is not None:
        message = "tool call already has a reservation under another idempotency key"
        raise ToolCallReservationConflict(message)

    policies = session.scalars(
        select(BudgetPolicyModel).where(
            BudgetPolicyModel.workspace_id == workspace_id,
            BudgetPolicyModel.enabled.is_(True),
        )
    ).all()
    matching_policies = [policy for policy in policies if policy.unit == unit]
    if policies and not matching_policies:
        _terminate_tool_call(
            session,
            tool_call,
            error_code="budget_unit_mismatch",
            message=f"no enabled budget policy uses unit {unit}",
        )
        raise BudgetUnitMismatch(f"no enabled budget policy uses unit {unit}")

    now = utc_now()
    for policy in matching_policies:
        period_start = _period_start(policy.period, now)
        used = (
            Decimal("0")
            if policy.period == "request"
            else _reserved_total(
                session,
                workspace_id=workspace_id,
                unit=unit,
                period_start=period_start,
            )
        )
        if used + estimated_amount > policy.limit_amount:
            _terminate_tool_call(
                session,
                tool_call,
                error_code="budget_exceeded",
                message=f"{policy.period} budget would be exceeded",
            )
            raise BudgetExceededError(f"{policy.period} budget would be exceeded")

    reservation = CostReservationModel(
        workspace_id=workspace_id,
        tool_call_id=tool_call_id,
        idempotency_key=idempotency_key,
        reserved_amount=estimated_amount,
        unit=unit,
    )
    try:
        with session.begin_nested():
            session.add(reservation)
            session.flush()
    except IntegrityError as exc:
        existing = session.scalar(
            select(CostReservationModel).where(
                CostReservationModel.idempotency_key == idempotency_key
            )
        )
        if existing is None:
            existing_for_tool_call = session.scalar(
                select(CostReservationModel).where(
                    CostReservationModel.tool_call_id == tool_call_id
                )
            )
            if existing_for_tool_call is not None:
                message = "tool call already has a reservation under another idempotency key"
                raise ToolCallReservationConflict(message) from exc
            _terminate_tool_call(
                session,
                tool_call,
                error_code="budget_reservation_failed",
                message="budget reservation could not be persisted",
            )
            raise
        _validate_existing_reservation(
            existing,
            workspace_id=workspace_id,
            tool_call_id=tool_call_id,
            estimated_amount=estimated_amount,
            unit=unit,
        )
        return _admission(existing, reused=True)
    return _admission(reservation, reused=False)


def release(session: Session, reservation_id: uuid.UUID) -> ReleaseResult:
    reservation = session.get(CostReservationModel, reservation_id)
    if reservation is None:
        raise ReservationNotFound(f"reservation not found: {reservation_id}")
    if reservation.status == "released":
        return ReleaseResult(
            reservation_id=reservation.id,
            status="released",
            reused=True,
        )
    if reservation.status != "reserved":
        raise InvalidReservationState(
            f"reservation cannot be released from status {reservation.status}"
        )
    reservation.status = "released"
    reservation.settled_at = utc_now()
    session.flush()
    return ReleaseResult(
        reservation_id=reservation.id,
        status="released",
        reused=False,
    )


def _ensure_ledger(
    session: Session,
    *,
    reservation: CostReservationModel,
    tool_call: ToolCallModel,
    actual_amount: Decimal,
    unit: str,
) -> None:
    external_ledger_id = f"reservation:{reservation.id}"
    existing = session.scalar(
        select(CostLedgerModel).where(CostLedgerModel.external_ledger_id == external_ledger_id)
    )
    if existing is not None:
        if not _ledger_matches(
            existing,
            reservation=reservation,
            tool_call=tool_call,
            actual_amount=actual_amount,
            unit=unit,
            external_ledger_id=external_ledger_id,
        ):
            raise SettlementConflict("existing ledger identity does not match settlement")
        return
    ledger = CostLedgerModel(
        workspace_id=reservation.workspace_id,
        tool_call_id=reservation.tool_call_id,
        provider=tool_call.provider,
        cost_type="actual",
        amount=actual_amount,
        unit=unit,
        external_ledger_id=external_ledger_id,
    )
    try:
        with session.begin_nested():
            session.add(ledger)
            session.flush()
    except IntegrityError as exc:
        existing = session.scalar(
            select(CostLedgerModel).where(CostLedgerModel.external_ledger_id == external_ledger_id)
        )
        if existing is None or not _ledger_matches(
            existing,
            reservation=reservation,
            tool_call=tool_call,
            actual_amount=actual_amount,
            unit=unit,
            external_ledger_id=external_ledger_id,
        ):
            raise SettlementConflict("ledger identity conflicts with settlement") from exc


def _ledger_matches(
    ledger: CostLedgerModel,
    *,
    reservation: CostReservationModel,
    tool_call: ToolCallModel,
    actual_amount: Decimal,
    unit: str,
    external_ledger_id: str,
) -> bool:
    return (
        ledger.workspace_id == reservation.workspace_id
        and ledger.tool_call_id == reservation.tool_call_id
        and ledger.provider == tool_call.provider
        and ledger.cost_type == "actual"
        and ledger.amount == actual_amount
        and ledger.unit == unit
        and ledger.external_ledger_id == external_ledger_id
    )


def settle(
    session: Session,
    reservation_id: uuid.UUID,
    actual_amount: Decimal,
    unit: str,
) -> SettlementResult:
    actual_amount = _validate_amount(actual_amount)
    unit = _validate_unit(unit)
    reservation = session.get(CostReservationModel, reservation_id)
    if reservation is None:
        raise ReservationNotFound(f"reservation not found: {reservation_id}")
    tool_call = session.get(ToolCallModel, reservation.tool_call_id)
    if tool_call is None:
        raise ReservationNotFound(f"tool call not found: {reservation.tool_call_id}")
    if tool_call.workspace_id != reservation.workspace_id:
        raise BudgetWorkspaceMismatch("reservation and tool call workspaces differ")
    if reservation.unit != unit:
        raise BudgetUnitMismatch(
            f"settlement unit {unit} does not match reservation unit {reservation.unit}"
        )
    if reservation.status == "settled":
        if reservation.settled_amount != actual_amount:
            raise SettlementConflict("settlement amount differs from existing settlement")
        _ensure_ledger(
            session,
            reservation=reservation,
            tool_call=tool_call,
            actual_amount=actual_amount,
            unit=unit,
        )
        return SettlementResult(
            reservation_id=reservation.id,
            settled_amount=actual_amount,
            unit=unit,
            reused=True,
        )
    if reservation.status != "reserved":
        raise InvalidReservationState(
            f"reservation cannot be settled from status {reservation.status}"
        )

    _ensure_ledger(
        session,
        reservation=reservation,
        tool_call=tool_call,
        actual_amount=actual_amount,
        unit=unit,
    )
    reservation.status = "settled"
    reservation.settled_amount = actual_amount
    reservation.settled_at = utc_now()
    session.flush()
    return SettlementResult(
        reservation_id=reservation.id,
        settled_amount=actual_amount,
        unit=unit,
        reused=False,
    )
