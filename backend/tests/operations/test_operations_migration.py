import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from pir.core.contracts import JobStatus
from pir.db import build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.operations.models import JobAttemptModel, JobCheckpointModel
from pir.operations.repository import JobRepository

EXPECTED_TABLES = {
    "alembic_version",
    "workspaces",
    "raw_payloads",
    "tool_calls",
    "cost_ledger",
    "jobs",
    "trend_sources",
    "trend_observations",
    "public_events",
    "sidecar_health",
    "provider_registrations",
    "provider_capabilities",
    "budget_policies",
    "cost_reservations",
    "knowledge_sources",
    "knowledge_documents",
    "knowledge_chunks",
    "knowledge_fts",
    "profile_drafts",
    "job_attempts",
    "job_checkpoints",
}


def _application_tables(engine: object) -> set[str]:
    return {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }


def _foreign_keys(engine: object, table_name: str) -> set[tuple[str, str]]:
    return {
        (foreign_key["constrained_columns"][0], foreign_key["referred_table"])
        for foreign_key in inspect(engine).get_foreign_keys(table_name)
    }


def _unique_constraints(engine: object, table_name: str) -> set[tuple[str, ...]]:
    return {
        tuple(constraint["column_names"])
        for constraint in inspect(engine).get_unique_constraints(table_name)
    }


def test_operations_migration_round_trips_from_tool_governance(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "operations.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "0004_tool_governance")
    assert "job_attempts" not in _application_tables(engine)

    command.upgrade(config, "0005_operations")
    assert _application_tables(engine) == EXPECTED_TABLES
    assert ("job_id", "jobs") in _foreign_keys(engine, "job_attempts")
    assert ("job_id", "jobs") in _foreign_keys(engine, "job_checkpoints")
    assert ("job_id", "attempt_number") in _unique_constraints(engine, "job_attempts")
    assert ("job_id", "checkpoint_key") in _unique_constraints(engine, "job_checkpoints")
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0005_operations"

    command.downgrade(config, "0004_tool_governance")
    assert _application_tables(engine) == EXPECTED_TABLES - {"job_attempts", "job_checkpoints"}
    with engine.connect() as connection:
        downgraded_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert downgraded_revision == "0004_tool_governance"

    command.upgrade(config, "0005_operations")
    assert _application_tables(engine) == EXPECTED_TABLES
    with engine.connect() as connection:
        head_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert head_revision == "0005_operations"


def test_repository_claims_due_job_once_and_fences_stale_lease(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'repository.db'}")
    WorkspaceModel.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    repository = JobRepository(lease_duration=timedelta(seconds=30))
    now = datetime(2026, 7, 20, 8, 0, tzinfo=UTC)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000701")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000702")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="operations"))
        session.flush()
        session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="public_trends.poll",
                idempotency_key="operations:claim-once",
            )
        )
        session.commit()

    with session_factory() as first_session:
        first_lease = repository.claim_next(first_session, owner="scheduler-a", now=now)
    assert first_lease is not None
    assert first_lease.job_id == job_id
    assert first_lease.owner == "scheduler-a"
    assert first_lease.attempt_number == 1

    with session_factory() as competing_session:
        assert repository.claim_next(competing_session, owner="scheduler-b", now=now) is None

    with session_factory() as renewal_session:
        assert repository.renew(renewal_session, first_lease, now + timedelta(seconds=5)) is True

    stale_lease = first_lease
    reclaim_time = now + timedelta(seconds=40)
    with session_factory() as reclaim_session:
        second_lease = repository.claim_next(
            reclaim_session,
            owner="scheduler-b",
            now=reclaim_time,
        )
    assert second_lease is not None
    assert second_lease.job_id == job_id
    assert second_lease.attempt_number == 2

    with session_factory() as stale_session:
        assert repository.renew(stale_session, stale_lease, reclaim_time) is False

    with session_factory() as completion_session:
        repository.complete(completion_session, second_lease, {"items": 3})

    with session_factory() as verification_session:
        job = verification_session.get(JobModel, job_id)
        attempts = verification_session.query(JobAttemptModel).order_by(
            JobAttemptModel.attempt_number
        )
        assert job is not None
        assert job.status == JobStatus.SUCCEEDED.value
        assert job.result_summary == {"items": 3}
        assert [(attempt.attempt_number, attempt.outcome) for attempt in attempts] == [
            (1, "retryable"),
            (2, "succeeded"),
        ]


def test_repository_persists_checkpoint_and_retry_schedule(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'checkpoint.db'}")
    WorkspaceModel.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    repository = JobRepository(lease_duration=timedelta(seconds=30))
    now = datetime(2026, 7, 20, 9, 0, tzinfo=UTC)
    next_attempt_at = now + timedelta(minutes=2)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000711")
    job_id = uuid.UUID("00000000-0000-0000-0000-000000000712")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="operations"))
        session.flush()
        session.add(
            JobModel(
                id=job_id,
                workspace_id=workspace_id,
                job_type="rss.poll",
                idempotency_key="operations:checkpoint",
            )
        )
        session.commit()

    with session_factory() as session:
        lease = repository.claim_next(session, owner="scheduler-a", now=now)
        assert lease is not None
        repository.save_checkpoint(session, lease, "page", {"cursor": "next-2"}, now)
        repository.retry(
            session,
            lease,
            error_code="http_503",
            reason="transient_5xx",
            next_attempt_at=next_attempt_at,
        )

    with session_factory() as verification_session:
        job = verification_session.get(JobModel, job_id)
        attempt = verification_session.query(JobAttemptModel).one()
        checkpoint = verification_session.query(JobCheckpointModel).one()
        assert job is not None
        assert job.status == JobStatus.PENDING.value
        assert job.scheduled_for == next_attempt_at.replace(tzinfo=None)
        assert attempt.outcome == "retryable"
        assert attempt.error_code == "http_503"
        assert attempt.retry_reason == "transient_5xx"
        assert attempt.next_attempt_at == next_attempt_at.replace(tzinfo=None)
        assert checkpoint.checkpoint_key == "page"
        assert checkpoint.cursor_json == {"cursor": "next-2"}
