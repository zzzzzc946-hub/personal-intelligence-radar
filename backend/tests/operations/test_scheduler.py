import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from sqlalchemy.orm import Session

from pir.core.contracts import JobStatus, ProviderResult
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.governance.schemas import ProviderSelection
from pir.governance.service import AdmittedToolCall
from pir.operations.circuit import CircuitBreakerRegistry
from pir.operations.limits import ProviderCapabilityKey, TokenBucketRateLimiter
from pir.operations.models import JobAttemptModel
from pir.operations.repository import JobRepository
from pir.operations.runner import (
    GovernedJobRunner,
    GovernedProviderCall,
    JobExecutionError,
    JobExecutionResult,
)
from pir.operations.scheduler import Scheduler


def _seed_job(tmp_path: Path) -> tuple[Callable[[], Session], uuid.UUID]:
    engine = build_engine(f"sqlite:///{tmp_path / 'scheduler.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000721")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000722")
    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="scheduler"))
        session.flush()
        session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="rss.poll",
                idempotency_key="scheduler:once",
            )
        )
        session.commit()
    return session_factory, job_id


def test_scheduler_claims_due_job_once_renews_and_completes(tmp_path: Path) -> None:
    session_factory, job_id = _seed_job(tmp_path)
    now = datetime(2026, 7, 20, 11, 0, tzinfo=UTC)
    handled: list[uuid.UUID] = []

    def handler(context: object) -> JobExecutionResult:
        assert context.renew_lease() is True  # type: ignore[attr-defined]
        handled.append(context.job_id)  # type: ignore[attr-defined]
        return JobExecutionResult(summary={"items": 2})

    scheduler = Scheduler(
        session_factory,
        owner="scheduler-a",
        clock=lambda: now,
        handler=handler,
        repository=JobRepository(lease_duration=timedelta(seconds=30)),
    )

    completed = scheduler.run_once()
    idle = scheduler.run_once()

    assert completed.state == "succeeded"
    assert completed.job_id == job_id
    assert idle.state == "idle"
    assert handled == [job_id]
    with session_factory() as session:
        job = session.get(JobModel, job_id)
        assert job is not None
        assert job.status == JobStatus.SUCCEEDED.value
        assert job.result_summary == {"items": 2}


def test_scheduler_persists_partial_completion_with_succeeded_attempt(tmp_path: Path) -> None:
    session_factory, job_id = _seed_job(tmp_path)
    now = datetime(2026, 7, 21, 9, 0, tzinfo=UTC)

    def handler(_: object) -> JobExecutionResult:
        return JobExecutionResult(
            summary={"sources": [{"status": "failed"}, {"status": "succeeded"}]},
            terminal_status="partially_succeeded",
        )

    result = Scheduler(
        session_factory,
        owner="scheduler-a",
        clock=lambda: now,
        handler=handler,
    ).run_once()

    assert result.state == "partially_succeeded"
    with session_factory() as session:
        job = session.get(JobModel, job_id)
        attempt = session.query(JobAttemptModel).one()
        assert job is not None
        assert job.status == JobStatus.PARTIALLY_SUCCEEDED.value
        assert attempt.outcome == "succeeded"


def test_scheduler_run_job_claims_only_the_requested_job(tmp_path: Path) -> None:
    session_factory, requested_id = _seed_job(tmp_path)
    older_id = uuid.UUID("00000000-0000-0000-0000-000000000720")
    now = datetime(2026, 7, 21, 10, 0, tzinfo=UTC)
    with session_factory() as session:
        workspace_id = session.get(JobModel, requested_id).workspace_id  # type: ignore[union-attr]
        session.add(
            JobModel(
                id=older_id,
                workspace_id=workspace_id,
                job_type="unrelated.pending",
                idempotency_key="unrelated:older",
                created_at=datetime(2026, 7, 20, tzinfo=UTC),
            )
        )
        session.commit()

    result = Scheduler(
        session_factory,
        owner="scheduler-targeted",
        clock=lambda: now,
        handler=lambda _: JobExecutionResult(summary={"handled": "requested"}),
    ).run_job(requested_id)

    assert result.state == "succeeded"
    assert result.job_id == requested_id
    with session_factory() as session:
        assert session.get(JobModel, requested_id).status == JobStatus.SUCCEEDED.value  # type: ignore[union-attr]
        assert session.get(JobModel, older_id).status == JobStatus.PENDING.value  # type: ignore[union-attr]


def test_scheduler_persists_execution_error_summary(tmp_path: Path) -> None:
    session_factory, job_id = _seed_job(tmp_path)
    now = datetime(2026, 7, 21, 10, 5, tzinfo=UTC)

    def handler(_: object) -> JobExecutionResult:
        raise JobExecutionError(
            "all_sources_failed",
            "all sources failed",
            summary={"sources": [{"error_code": "timeout"}]},
        )

    result = Scheduler(
        session_factory, "scheduler-summary", lambda: now, handler=handler
    ).run_once()

    assert result.state == "failed"
    with session_factory() as session:
        job = session.get(JobModel, job_id)
        assert job is not None
        assert job.result_summary == {"sources": [{"error_code": "timeout"}]}


def test_job_execution_result_rejects_unknown_terminal_status() -> None:
    with pytest.raises(ValueError, match="terminal_status"):
        JobExecutionResult(summary={}, terminal_status="failed")  # type: ignore[arg-type]


def test_scheduler_persists_retry_and_fails_permanent_errors(tmp_path: Path) -> None:
    session_factory, job_id = _seed_job(tmp_path)
    now = datetime(2026, 7, 20, 11, 30, tzinfo=UTC)

    def retryable_handler(_: object) -> JobExecutionResult:
        raise JobExecutionError("timeout", "provider timed out")

    scheduler = Scheduler(
        session_factory,
        owner="scheduler-a",
        clock=lambda: now,
        handler=retryable_handler,
        repository=JobRepository(lease_duration=timedelta(seconds=30)),
        jitter=lambda delay: delay,
    )
    retrying = scheduler.run_once()
    assert retrying.state == "retrying"

    with session_factory() as session:
        job = session.get(JobModel, job_id)
        attempt = session.query(JobAttemptModel).one()
        assert job is not None
        assert job.status == JobStatus.PENDING.value
        assert job.scheduled_for == (now + timedelta(seconds=1)).replace(tzinfo=None)
        assert attempt.retry_reason == "exponential_backoff"
        job.scheduled_for = now.replace(tzinfo=None)
        session.commit()

    def permanent_handler(_: object) -> JobExecutionResult:
        raise JobExecutionError("authentication_error", "credentials rejected", status_code=401)

    permanent_scheduler = Scheduler(
        session_factory,
        owner="scheduler-b",
        clock=lambda: now,
        handler=permanent_handler,
        repository=JobRepository(lease_duration=timedelta(seconds=30)),
    )
    failed = permanent_scheduler.run_once()
    assert failed.state == "failed"
    with session_factory() as session:
        job = session.get(JobModel, job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED.value


def test_scheduler_marks_unexpected_exception_failed_and_reraises(tmp_path: Path) -> None:
    session_factory, job_id = _seed_job(tmp_path)
    now = datetime(2026, 7, 20, 12, 0, tzinfo=UTC)

    def broken_handler(_: object) -> JobExecutionResult:
        raise RuntimeError("handler bug")

    scheduler = Scheduler(
        session_factory,
        owner="scheduler-a",
        clock=lambda: now,
        handler=broken_handler,
    )

    with pytest.raises(RuntimeError, match="handler bug"):
        scheduler.run_once()
    with session_factory() as session:
        job = session.get(JobModel, job_id)
        assert job is not None
        assert job.status == JobStatus.FAILED.value


def test_governed_runner_orders_admission_external_call_and_finalization() -> None:
    calls: list[str] = []
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000729")

    class Admission:
        class Audit:
            pass

        audit = Audit()
        audit.tool_call_id = tool_call_id

    def admit(*_: object, **__: object) -> AdmittedToolCall:
        calls.append("admit_committed")
        return cast(AdmittedToolCall, Admission())

    def invoke() -> ProviderResult:
        calls.append("external_call")
        return cast(ProviderResult, object())

    def finalize_success(*_: object, **__: object) -> None:
        calls.append("success_committed")

    runner = GovernedJobRunner(
        lambda: cast(Session, SimpleNamespace()),
        admit=admit,
        finalize_success=finalize_success,
    )
    call = GovernedProviderCall(
        workspace_id=uuid.UUID("00000000-0000-0000-0000-000000000728"),
        selection=ProviderSelection(
            provider="qveris",
            tool_id="web-search",
            platform="tools",
            capability="discover",
            health_status="healthy",
            estimated_cost_amount=Decimal("0"),
            estimated_cost_unit="credits",
        ),
        parameters_summary={"query": "ai"},
        budget_idempotency_key="job:provider:1",
        invoke=invoke,
    )

    runner.run(call)

    assert calls == ["admit_committed", "external_call", "success_committed"]


def test_rate_denial_does_not_consume_half_open_probe() -> None:
    now = [100.0]
    tool_call_number = [0]
    selection = ProviderSelection(
        provider="qveris",
        tool_id="web-search",
        platform="tools",
        capability="discover",
        health_status="healthy",
        estimated_cost_amount=Decimal("0"),
        estimated_cost_unit="credits",
    )
    key = ProviderCapabilityKey("qveris", "tools", "discover", "web-search")
    rate_limiter = TokenBucketRateLimiter(
        capacity=1,
        refill_rate=1.0,
        clock=lambda: now[0],
    )
    circuits = CircuitBreakerRegistry(
        failure_threshold=1,
        open_duration_seconds=10,
        clock=lambda: now[0],
    )
    circuits.record_failure(key, "retryable")
    now[0] += 10
    assert rate_limiter.admit(key).allowed is True

    class Admission:
        class Audit:
            pass

        audit = Audit()

    def admit(*_: object, **__: object) -> AdmittedToolCall:
        tool_call_number[0] += 1
        Admission.audit.tool_call_id = uuid.UUID(int=tool_call_number[0])
        return cast(AdmittedToolCall, Admission())

    def finalize_success(*_: object, **__: object) -> None:
        return None

    def finalize_failure(*_: object, **__: object) -> None:
        return None

    runner = GovernedJobRunner(
        lambda: cast(Session, SimpleNamespace()),
        admit=admit,
        finalize_success=finalize_success,
        finalize_failure=finalize_failure,
        rate_limiter=rate_limiter,
        circuits=circuits,
    )
    call = GovernedProviderCall(
        workspace_id=uuid.UUID("00000000-0000-0000-0000-000000000728"),
        selection=selection,
        parameters_summary={"query": "ai"},
        budget_idempotency_key="job:provider:probe",
        invoke=lambda: cast(ProviderResult, object()),
    )

    with pytest.raises(JobExecutionError) as denied:
        runner.run(call)
    assert denied.value.error_code == "rate_limited"

    now[0] += 1
    assert runner.run(call) is not None
