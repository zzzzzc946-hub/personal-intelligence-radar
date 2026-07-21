import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal, cast

from sqlalchemy import and_, case, or_, select, update
from sqlalchemy.engine import CursorResult
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from pir.core.contracts import JobStatus
from pir.db.models.operations import JobModel
from pir.operations.models import JobAttemptModel, JobCheckpointModel


class LeaseLostError(RuntimeError):
    pass


@dataclass(frozen=True)
class JobLease:
    job_id: uuid.UUID
    owner: str
    attempt_number: int
    lease_expires_at: datetime


class JobRepository:
    def __init__(self, lease_duration: timedelta = timedelta(minutes=1)) -> None:
        if lease_duration <= timedelta(0):
            raise ValueError("lease_duration must be positive")
        self._lease_duration = lease_duration

    def claim_next(self, session: Session, owner: str, now: datetime) -> JobLease | None:
        if not owner:
            raise ValueError("owner must not be empty")
        candidate = (
            select(JobModel.id)
            .where(
                or_(
                    and_(
                        JobModel.status == JobStatus.PENDING.value,
                        or_(JobModel.scheduled_for.is_(None), JobModel.scheduled_for <= now),
                    ),
                    and_(
                        JobModel.status == JobStatus.RUNNING.value,
                        JobModel.lease_expires_at.is_not(None),
                        JobModel.lease_expires_at <= now,
                    ),
                )
            )
            .order_by(
                case((JobModel.status == JobStatus.RUNNING.value, 0), else_=1),
                JobModel.scheduled_for.asc(),
                JobModel.created_at.asc(),
                JobModel.id.asc(),
            )
            .limit(1)
            .scalar_subquery()
        )
        return self._claim_candidate(session, candidate, owner, now)

    def claim(
        self, session: Session, job_id: uuid.UUID, owner: str, now: datetime
    ) -> JobLease | None:
        if not owner:
            raise ValueError("owner must not be empty")
        candidate = (
            select(JobModel.id)
            .where(
                JobModel.id == job_id,
                or_(
                    and_(
                        JobModel.status == JobStatus.PENDING.value,
                        or_(JobModel.scheduled_for.is_(None), JobModel.scheduled_for <= now),
                    ),
                    and_(
                        JobModel.status == JobStatus.RUNNING.value,
                        JobModel.lease_expires_at.is_not(None),
                        JobModel.lease_expires_at <= now,
                    ),
                ),
            )
            .scalar_subquery()
        )
        return self._claim_candidate(session, candidate, owner, now)

    def _claim_candidate(
        self,
        session: Session,
        candidate: object,
        owner: str,
        now: datetime,
    ) -> JobLease | None:
        lease_expires_at = now + self._lease_duration
        claimed = session.execute(
            update(JobModel)
            .where(JobModel.id == candidate)
            .values(
                status=JobStatus.RUNNING.value,
                lease_owner=owner,
                lease_expires_at=lease_expires_at,
                attempt_count=JobModel.attempt_count + 1,
                updated_at=now,
            )
            .returning(JobModel.id, JobModel.attempt_count)
        ).one_or_none()
        if claimed is None:
            session.rollback()
            return None

        job_id, attempt_number = claimed
        if attempt_number > 1:
            session.execute(
                update(JobAttemptModel)
                .where(
                    JobAttemptModel.job_id == job_id,
                    JobAttemptModel.attempt_number == attempt_number - 1,
                    JobAttemptModel.outcome == "running",
                )
                .values(
                    finished_at=now,
                    outcome="retryable",
                    error_code="lease_expired",
                    error_message="job lease expired before completion",
                    retry_reason="lease_expired",
                    next_attempt_at=now,
                )
            )
        session.add(
            JobAttemptModel(
                job_id=job_id,
                attempt_number=attempt_number,
                started_at=now,
            )
        )
        session.commit()
        return JobLease(
            job_id=job_id,
            owner=owner,
            attempt_number=attempt_number,
            lease_expires_at=lease_expires_at,
        )

    def renew(self, session: Session, lease: JobLease, now: datetime) -> bool:
        renewed = cast(
            CursorResult[Any],
            session.execute(
                update(JobModel)
                .where(*self._lease_predicates(lease), JobModel.lease_expires_at > now)
                .values(lease_expires_at=now + self._lease_duration, updated_at=now)
            ),
        )
        session.commit()
        return renewed.rowcount == 1

    def complete(
        self,
        session: Session,
        lease: JobLease,
        summary: dict[str, Any],
        terminal_status: Literal["succeeded", "partially_succeeded"] = "succeeded",
    ) -> None:
        if terminal_status not in {"succeeded", "partially_succeeded"}:
            raise ValueError("terminal_status must be succeeded or partially_succeeded")
        self._finish_job(
            session,
            lease,
            status=terminal_status,
            outcome="succeeded",
            summary=summary,
        )

    def fail(
        self,
        session: Session,
        lease: JobLease,
        error_code: str,
        message: str,
        summary: dict[str, Any] | None = None,
    ) -> None:
        self._finish_job(
            session,
            lease,
            status=JobStatus.FAILED.value,
            outcome="failed",
            error_code=error_code,
            message=message,
            summary=summary,
        )

    def retry(
        self,
        session: Session,
        lease: JobLease,
        *,
        error_code: str,
        reason: str,
        next_attempt_at: datetime,
        message: str | None = None,
        summary: dict[str, Any] | None = None,
    ) -> None:
        result = cast(
            CursorResult[Any],
            session.execute(
                update(JobModel)
                .where(*self._lease_predicates(lease))
                .values(
                    status=JobStatus.PENDING.value,
                    scheduled_for=next_attempt_at,
                    lease_owner=None,
                    lease_expires_at=None,
                    error_code=error_code,
                    result_summary=summary or {},
                    updated_at=next_attempt_at,
                )
            ),
        )
        if result.rowcount != 1:
            session.rollback()
            raise LeaseLostError(f"lease lost for job {lease.job_id}")
        session.execute(
            update(JobAttemptModel)
            .where(
                JobAttemptModel.job_id == lease.job_id,
                JobAttemptModel.attempt_number == lease.attempt_number,
                JobAttemptModel.outcome == "running",
            )
            .values(
                finished_at=next_attempt_at,
                outcome="retryable",
                error_code=error_code,
                error_message=message,
                retry_reason=reason,
                next_attempt_at=next_attempt_at,
            )
        )
        session.commit()

    def save_checkpoint(
        self,
        session: Session,
        lease: JobLease,
        checkpoint_key: str,
        cursor_json: dict[str, Any],
        now: datetime,
    ) -> None:
        active = session.scalar(select(JobModel.id).where(*self._lease_predicates(lease)))
        if active is None:
            raise LeaseLostError(f"lease lost for job {lease.job_id}")
        checkpoint = session.scalar(
            select(JobCheckpointModel).where(
                JobCheckpointModel.job_id == lease.job_id,
                JobCheckpointModel.checkpoint_key == checkpoint_key,
            )
        )
        if checkpoint is None:
            session.add(
                JobCheckpointModel(
                    job_id=lease.job_id,
                    checkpoint_key=checkpoint_key,
                    cursor_json=cursor_json,
                    updated_at=now,
                )
            )
        else:
            checkpoint.cursor_json = cursor_json
            checkpoint.updated_at = now
        session.commit()

    @staticmethod
    def _lease_predicates(lease: JobLease) -> tuple[ColumnElement[bool], ...]:
        return (
            JobModel.id == lease.job_id,
            JobModel.status == JobStatus.RUNNING.value,
            JobModel.lease_owner == lease.owner,
            JobModel.attempt_count == lease.attempt_number,
        )

    def _finish_job(
        self,
        session: Session,
        lease: JobLease,
        *,
        status: str,
        outcome: str,
        summary: dict[str, Any] | None = None,
        error_code: str | None = None,
        message: str | None = None,
    ) -> None:
        finished_at = datetime.now(UTC)
        result = cast(
            CursorResult[Any],
            session.execute(
                update(JobModel)
                .where(*self._lease_predicates(lease))
                .values(
                    status=status,
                    lease_owner=None,
                    lease_expires_at=None,
                    result_summary=summary or {},
                    error_code=error_code,
                    updated_at=finished_at,
                )
            ),
        )
        if result.rowcount != 1:
            session.rollback()
            raise LeaseLostError(f"lease lost for job {lease.job_id}")
        session.execute(
            update(JobAttemptModel)
            .where(
                JobAttemptModel.job_id == lease.job_id,
                JobAttemptModel.attempt_number == lease.attempt_number,
                JobAttemptModel.outcome == "running",
            )
            .values(
                finished_at=finished_at,
                outcome=outcome,
                error_code=error_code,
                error_message=message,
            )
        )
        session.commit()
