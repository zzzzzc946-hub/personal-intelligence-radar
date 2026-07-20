import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import WorkspaceModel
from pir.intelligence.feedback import ALLOWED_ACTIONS, record_feedback
from pir.intelligence.models import FeedbackRecordModel, IntelligenceEventModel

WORKSPACE_ID = uuid.UUID("00000000-0000-0000-0000-000000000631")
EVENT_ID = uuid.UUID("00000000-0000-0000-0000-000000000632")


def _database(tmp_path: Path) -> object:
    engine = build_engine(f"sqlite:///{tmp_path / 'feedback.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    with session_factory() as session:
        session.add(WorkspaceModel(id=WORKSPACE_ID, name="feedback"))
        session.add(
            IntelligenceEventModel(
                id=EVENT_ID,
                workspace_id=WORKSPACE_ID,
                canonical_key="feedback-event",
                title="Feedback event",
                first_seen_at=datetime(2026, 7, 20, tzinfo=UTC),
                last_seen_at=datetime(2026, 7, 20, tzinfo=UTC),
            )
        )
        session.commit()
    return session_factory


def test_feedback_is_append_only_and_idempotent(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        first = record_feedback(
            session,
            WORKSPACE_ID,
            "event",
            EVENT_ID,
            idempotency_key="client-1",
            action="relevant",
            reason="Useful source",
        )
        replay = record_feedback(
            session,
            WORKSPACE_ID,
            "event",
            EVENT_ID,
            idempotency_key="client-1",
            action="relevant",
            reason="Useful source",
        )
        second = record_feedback(
            session,
            WORKSPACE_ID,
            "event",
            EVENT_ID,
            idempotency_key="client-2",
            action="saved",
        )

    assert ALLOWED_ACTIONS == {"relevant", "not_relevant", "saved", "dismissed"}
    assert first.created is True
    assert replay.created is False
    assert replay.record.id == first.record.id
    assert second.record.id != first.record.id
    with session_factory() as session:
        assert session.scalar(select(func.count()).select_from(FeedbackRecordModel)) == 2


def test_conflicting_feedback_replay_fails(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        record_feedback(
            session,
            WORKSPACE_ID,
            "event",
            EVENT_ID,
            idempotency_key="client-conflict",
            action="relevant",
        )
        with pytest.raises(ValueError, match="conflicting feedback replay"):
            record_feedback(
                session,
                WORKSPACE_ID,
                "event",
                EVENT_ID,
                idempotency_key="client-conflict",
                action="dismissed",
            )


def test_feedback_validates_action_entity_and_workspace(tmp_path: Path) -> None:
    session_factory = _database(tmp_path)
    with session_factory() as session:
        with pytest.raises(ValueError, match="unsupported feedback action"):
            record_feedback(
                session,
                WORKSPACE_ID,
                "event",
                EVENT_ID,
                idempotency_key="bad-action",
                action="liked",
            )
        with pytest.raises(ValueError, match="entity not found"):
            record_feedback(
                session,
                WORKSPACE_ID,
                "event",
                uuid.uuid4(),
                idempotency_key="missing-entity",
                action="relevant",
            )
        with pytest.raises(ValueError, match="entity not found"):
            record_feedback(
                session,
                uuid.uuid4(),
                "event",
                EVENT_ID,
                idempotency_key="wrong-workspace",
                action="relevant",
            )
