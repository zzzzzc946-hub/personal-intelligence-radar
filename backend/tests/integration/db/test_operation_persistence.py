import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import (
    CostLedgerModel,
    JobModel,
    RawPayloadModel,
    ToolCallModel,
    WorkspaceModel,
)


def test_operation_models_round_trip_through_sqlite(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'round-trip.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000001")
    raw_payload_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000003")
    cost_id = uuid.UUID("00000000-0000-0000-0000-000000000004")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000005")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.add(
            RawPayloadModel(
                id=raw_payload_id,
                provider="rss",
                storage_reference="raw/rss-1.json",
                payload_hash="a" * 64,
            )
        )
        session.flush()
        session.add_all(
            [
                ToolCallModel(
                    id=tool_call_id,
                    workspace_id=workspace_id,
                    raw_payload_id=raw_payload_id,
                    provider="rss",
                    platform="rss",
                    capability="poll",
                ),
                JobModel(
                    id=job_id,
                    workspace_id=workspace_id,
                    job_type="rss_poll",
                    idempotency_key="workspace:rss:2026-07-18T08",
                ),
            ]
        )
        session.flush()
        session.add(
            CostLedgerModel(
                id=cost_id,
                workspace_id=workspace_id,
                tool_call_id=tool_call_id,
                provider="rss",
                cost_type="actual",
                amount=Decimal("0.12500000"),
                unit="usd",
            )
        )
        session.commit()

    with engine.connect() as connection:
        tool_status = connection.execute(text("SELECT status FROM tool_calls")).scalar_one()
        job_status = connection.execute(text("SELECT status FROM jobs")).scalar_one()

    assert tool_status == "pending"
    assert job_status == "pending"

    with session_factory() as session:
        loaded_tool_call = session.get(ToolCallModel, tool_call_id)
        loaded_cost = session.get(CostLedgerModel, cost_id)
        loaded_job = session.get(JobModel, job_id)

    assert loaded_tool_call is not None
    assert loaded_tool_call.workspace_id == workspace_id
    assert isinstance(loaded_tool_call.workspace_id, uuid.UUID)
    assert loaded_cost is not None
    assert loaded_cost.amount == Decimal("0.12500000")
    assert loaded_job is not None
    assert loaded_job.id == job_id
    assert isinstance(loaded_job.id, uuid.UUID)


def test_sqlite_rejects_missing_workspace_foreign_key(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'foreign-key.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    with session_factory() as session:
        session.add(
            ToolCallModel(
                workspace_id=uuid.uuid4(),
                provider="rss",
                platform="rss",
                capability="poll",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
