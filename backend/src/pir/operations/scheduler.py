import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.db.models import JobModel
from pir.operations.models import JobCheckpointModel
from pir.operations.repository import JobLease, JobRepository
from pir.operations.retry import classify_failure, next_retry
from pir.operations.runner import JobExecutionError, JobExecutionResult

SessionFactory = Callable[[], Session]
RunState = Literal[
    "idle",
    "stopped",
    "succeeded",
    "partially_succeeded",
    "retrying",
    "failed",
]


@dataclass(frozen=True)
class JobContext:
    job_id: uuid.UUID
    workspace_id: uuid.UUID
    job_type: str
    attempt_number: int
    progress: dict[str, Any]
    checkpoints: dict[str, dict[str, Any]]
    renew_lease: Callable[[], bool]
    save_checkpoint: Callable[[str, dict[str, Any]], None]


class JobHandler(Protocol):
    def __call__(self, context: JobContext) -> JobExecutionResult: ...


@dataclass(frozen=True)
class RunResult:
    state: RunState
    job_id: uuid.UUID | None = None
    attempt_number: int | None = None
    summary: dict[str, Any] | None = None
    error_code: str | None = None


class Scheduler:
    def __init__(
        self,
        session_factory: SessionFactory,
        owner: str,
        clock: Callable[[], datetime],
        *,
        handler: JobHandler,
        repository: JobRepository | None = None,
        jitter: Callable[[float], float] | None = None,
        max_attempts: int = 5,
    ) -> None:
        if not owner:
            raise ValueError("owner must not be empty")
        self._session_factory = session_factory
        self._owner = owner
        self._clock = clock
        self._handler = handler
        self._repository = repository or JobRepository()
        self._jitter = jitter
        self._max_attempts = max_attempts
        self._stopped = False

    def run_once(self) -> RunResult:
        if self._stopped:
            return RunResult(state="stopped")
        now = self._now()
        with self._session_factory() as claim_session:
            lease = self._repository.claim_next(claim_session, self._owner, now)
        if lease is None:
            return RunResult(state="idle")
        return self._run_lease(lease)

    def run_job(self, job_id: uuid.UUID) -> RunResult:
        if self._stopped:
            return RunResult(state="stopped")
        with self._session_factory() as claim_session:
            lease = self._repository.claim(claim_session, job_id, self._owner, self._now())
        if lease is None:
            return RunResult(state="idle", job_id=job_id)
        return self._run_lease(lease)

    def _run_lease(self, lease: JobLease) -> RunResult:
        context = self._build_context(lease)
        try:
            execution = self._handler(context)
        except JobExecutionError as exc:
            return self._handle_execution_error(lease, exc)
        except Exception as exc:
            with self._session_factory() as failure_session:
                self._repository.fail(
                    failure_session,
                    lease,
                    "handler_exception",
                    str(exc),
                )
            raise

        with self._session_factory() as completion_session:
            self._repository.complete(
                completion_session,
                lease,
                execution.summary,
                execution.terminal_status,
            )
        return RunResult(
            state=execution.terminal_status,
            job_id=lease.job_id,
            attempt_number=lease.attempt_number,
            summary=execution.summary,
        )

    def stop(self) -> None:
        self._stopped = True

    def _build_context(self, lease: JobLease) -> JobContext:
        with self._session_factory() as session:
            job = session.get(JobModel, lease.job_id)
            if job is None:
                raise RuntimeError(f"claimed job not found: {lease.job_id}")
            checkpoint_rows = session.scalars(
                select(JobCheckpointModel).where(JobCheckpointModel.job_id == lease.job_id)
            ).all()
            workspace_id = job.workspace_id
            job_type = job.job_type
            progress = dict(job.progress)
            checkpoints = {
                checkpoint.checkpoint_key: dict(checkpoint.cursor_json)
                for checkpoint in checkpoint_rows
            }

        def renew_lease() -> bool:
            with self._session_factory() as renewal_session:
                return self._repository.renew(renewal_session, lease, self._now())

        def save_checkpoint(checkpoint_key: str, cursor_json: dict[str, Any]) -> None:
            with self._session_factory() as checkpoint_session:
                self._repository.save_checkpoint(
                    checkpoint_session,
                    lease,
                    checkpoint_key,
                    cursor_json,
                    self._now(),
                )

        return JobContext(
            job_id=lease.job_id,
            workspace_id=workspace_id,
            job_type=job_type,
            attempt_number=lease.attempt_number,
            progress=progress,
            checkpoints=checkpoints,
            renew_lease=renew_lease,
            save_checkpoint=save_checkpoint,
        )

    def _handle_execution_error(
        self,
        lease: JobLease,
        error: JobExecutionError,
    ) -> RunResult:
        now = self._now()
        category = classify_failure(error.error_code, error.status_code)
        if category == "retryable":
            kwargs: dict[str, object] = {"max_attempts": self._max_attempts}
            if self._jitter is not None:
                kwargs["jitter"] = self._jitter
            decision = next_retry(
                now,
                lease.attempt_number,
                error.retry_after_seconds,
                **kwargs,  # type: ignore[arg-type]
            )
            if decision.action == "retry":
                assert decision.next_attempt_at is not None
                with self._session_factory() as retry_session:
                    self._repository.retry(
                        retry_session,
                        lease,
                        error_code=error.error_code,
                        reason=decision.reason,
                        next_attempt_at=decision.next_attempt_at,
                        message=error.message,
                        summary=error.summary,
                    )
                return RunResult(
                    state="retrying",
                    job_id=lease.job_id,
                    attempt_number=lease.attempt_number,
                    error_code=error.error_code,
                )

        with self._session_factory() as failure_session:
            self._repository.fail(
                failure_session,
                lease,
                error.error_code,
                error.message,
                error.summary,
            )
        return RunResult(
            state="failed",
            job_id=lease.job_id,
            attempt_number=lease.attempt_number,
            error_code=error.error_code,
        )

    def _now(self) -> datetime:
        now = self._clock()
        offset = now.utcoffset()
        if now.tzinfo is None or offset is None:
            raise ValueError("scheduler clock must return a timezone-aware datetime")
        if offset.total_seconds() != 0:
            raise ValueError("scheduler clock must return UTC")
        return now
