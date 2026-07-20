import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pir.intelligence.models import (
    CanonicalAccountModel,
    CanonicalContentModel,
    FeedbackRecordModel,
    IntelligenceEventModel,
)

ALLOWED_ACTIONS = {"relevant", "not_relevant", "saved", "dismissed"}


@dataclass(frozen=True, slots=True)
class FeedbackResult:
    record: FeedbackRecordModel
    created: bool


def _entity_exists(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: str,
    entity_id: uuid.UUID,
) -> bool:
    if entity_kind == "account":
        return (
            session.scalar(
                select(CanonicalAccountModel.id).where(
                    CanonicalAccountModel.id == entity_id,
                    CanonicalAccountModel.workspace_id == workspace_id,
                )
            )
            is not None
        )
    if entity_kind == "content":
        return (
            session.scalar(
                select(CanonicalContentModel.id).where(
                    CanonicalContentModel.id == entity_id,
                    CanonicalContentModel.workspace_id == workspace_id,
                )
            )
            is not None
        )
    if entity_kind == "event":
        return (
            session.scalar(
                select(IntelligenceEventModel.id).where(
                    IntelligenceEventModel.id == entity_id,
                    IntelligenceEventModel.workspace_id == workspace_id,
                )
            )
            is not None
        )
    return False


def record_feedback(
    session: Session,
    workspace_id: uuid.UUID,
    entity_kind: str,
    entity_id: uuid.UUID,
    *,
    idempotency_key: str,
    action: str,
    reason: str | None = None,
) -> FeedbackResult:
    if action not in ALLOWED_ACTIONS:
        raise ValueError("unsupported feedback action")
    if not idempotency_key:
        raise ValueError("feedback idempotency key is required")
    if not _entity_exists(session, workspace_id, entity_kind, entity_id):
        raise ValueError("entity not found in workspace")

    statement = select(FeedbackRecordModel).where(
        FeedbackRecordModel.workspace_id == workspace_id,
        FeedbackRecordModel.idempotency_key == idempotency_key,
    )
    existing = session.scalar(statement)
    if existing is not None:
        if (
            existing.entity_kind != entity_kind
            or existing.entity_id != entity_id
            or existing.action != action
            or existing.reason != reason
        ):
            raise ValueError("conflicting feedback replay")
        return FeedbackResult(record=existing, created=False)

    record = FeedbackRecordModel(
        workspace_id=workspace_id,
        entity_kind=entity_kind,
        entity_id=entity_id,
        idempotency_key=idempotency_key,
        action=action,
        reason=reason,
    )
    try:
        with session.begin_nested():
            session.add(record)
            session.flush()
        session.commit()
        return FeedbackResult(record=record, created=True)
    except IntegrityError:
        session.rollback()
        existing = session.scalar(statement)
        if existing is None:
            raise
        if (
            existing.entity_kind != entity_kind
            or existing.entity_id != entity_id
            or existing.action != action
            or existing.reason != reason
        ):
            raise ValueError("conflicting feedback replay") from None
        return FeedbackResult(record=existing, created=False)
