import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pir.core.contracts import JobStatus
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.operations.models import JobAttemptModel, JobCheckpointModel
from pir.operations.repository import JobRepository
from pir.operations.runner import JobExecutionResult
from pir.operations.scheduler import Scheduler


class SimulatedProcessExit(BaseException):
    pass


def test_expired_lease_recovers_with_new_scheduler_and_session(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'restart.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000731")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000732")
    started_at = datetime(2026, 7, 20, 13, 0, tzinfo=UTC)
    repository = JobRepository(lease_duration=timedelta(seconds=30))

    with session_factory() as seed_session:
        session_id = id(seed_session)
        seed_session.add(WorkspaceModel(id=workspace_id, name="restart"))
        seed_session.flush()
        seed_session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="rss.paginate",
                idempotency_key="restart:checkpoint",
            )
        )
        seed_session.commit()

    def crashing_handler(context: object) -> JobExecutionResult:
        context.save_checkpoint("page", {"cursor": "page-2"})  # type: ignore[attr-defined]
        raise SimulatedProcessExit

    scheduler_a = Scheduler(
        session_factory,
        owner="scheduler-a",
        clock=lambda: started_at,
        handler=crashing_handler,
        repository=repository,
    )
    with pytest.raises(SimulatedProcessExit):
        scheduler_a.run_once()

    with session_factory() as restart_session:
        assert id(restart_session) != session_id
        running_job = restart_session.get(JobModel, job_id)
        assert running_job is not None
        assert running_job.status == JobStatus.RUNNING.value

    recovered_checkpoints: list[dict[str, object]] = []

    def recovered_handler(context: object) -> JobExecutionResult:
        recovered_checkpoints.append(context.checkpoints["page"])  # type: ignore[attr-defined]
        return JobExecutionResult(summary={"resumed": True})

    scheduler_b = Scheduler(
        session_factory,
        owner="scheduler-b",
        clock=lambda: started_at + timedelta(seconds=31),
        handler=recovered_handler,
        repository=repository,
    )
    result = scheduler_b.run_once()

    assert scheduler_b is not scheduler_a
    assert result.state == "succeeded"
    assert result.attempt_number == 2
    assert recovered_checkpoints == [{"cursor": "page-2"}]
    with session_factory() as verification_session:
        job = verification_session.get(JobModel, job_id)
        attempts = verification_session.query(JobAttemptModel).order_by(
            JobAttemptModel.attempt_number
        )
        checkpoint = verification_session.query(JobCheckpointModel).one()
        assert job is not None
        assert job.status == JobStatus.SUCCEEDED.value
        assert job.result_summary == {"resumed": True}
        assert [(attempt.attempt_number, attempt.outcome) for attempt in attempts] == [
            (1, "retryable"),
            (2, "succeeded"),
        ]
        assert checkpoint.cursor_json == {"cursor": "page-2"}
