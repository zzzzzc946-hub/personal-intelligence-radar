import uuid
from datetime import datetime
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

import pir.main as main_module
from pir.core.settings import Settings
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.operations.models import JobAttemptModel
from pir.trends.free_feed import FreeFeedFetchError
from pir.trends.models import TrendSourceModel


class _Fetcher:
    def __init__(self) -> None:
        self.calls = 0

    def fetch(self, endpoint: str) -> bytes:
        self.calls += 1
        if endpoint == "https://failed.test/feed":
            raise FreeFeedFetchError("timeout")
        return (
            b"<rss><channel><item><guid>feed-1</guid><title>Fresh signal</title>"
            b"</item></channel></rss>"
        )


class _NoFetch:
    def __init__(self) -> None:
        self.calls = 0

    def fetch(self, endpoint: str) -> bytes:
        self.calls += 1
        raise AssertionError(f"fetch must not run for {endpoint}")


def test_explicit_free_feed_fetch_runs_a_durable_partial_job(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'free-feed-api.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000901")
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="API workspace"))
        session.add_all(
            [
                TrendSourceModel(
                    workspace_id=workspace_id,
                    provider="rss",
                    source_key="ok",
                    source_kind="feed",
                    config_json={"name": "OK", "endpoint": "https://ok.test/feed"},
                ),
                TrendSourceModel(
                    workspace_id=workspace_id,
                    provider="rss",
                    source_key="failed",
                    source_kind="feed",
                    config_json={"name": "Failed", "endpoint": "https://failed.test/feed"},
                ),
            ]
        )
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    app.state.free_feed_fetcher = _Fetcher()
    payload = {
        "workspace_id": str(workspace_id),
        "idempotency_key": "00000000-0000-0000-0000-000000000902",
    }
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        first = client.post("/api/v1/trends/free-feeds/fetch", json=payload)
        repeated = client.post("/api/v1/trends/free-feeds/fetch", json=payload)

    assert first.status_code == 200
    assert repeated.status_code == 200
    assert first.json()["status"] == "partially_succeeded"
    assert first.json()["operation_id"] == repeated.json()["operation_id"]
    assert sorted(result["status"] for result in first.json()["sources"]) == ["failed", "succeeded"]
    with sessions() as session:
        job = session.scalar(select(JobModel))
        assert job is not None
        assert job.status == "partially_succeeded"
        assert job.job_type == "free_feed.fetch"


def test_free_feed_fetch_requires_loopback_client(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'free-feed-loopback.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Loopback workspace"))
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="ok",
                source_kind="feed",
                config_json={"endpoint": "https://ok.test/feed"},
            )
        )
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app, client=("203.0.113.10", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(uuid.uuid4())},
        )

    assert response.status_code == 403

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app, client=("203.0.113.10", 50000)) as client:
        response = client.get(
            f"/api/v1/trends/free-feeds/jobs/{uuid.uuid4()}?workspace_id={workspace_id}"
        )

    assert response.status_code == 403


def test_free_feed_fetch_targets_its_new_job_not_an_older_pending_job(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'targeted-job.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Targeted workspace"))
        session.flush()
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="ok",
                source_kind="feed",
                config_json={"endpoint": "https://ok.test/feed"},
            )
        )
        older = JobModel(
            workspace_id=workspace_id,
            job_type="unrelated.pending",
            idempotency_key="unrelated:older",
        )
        session.add(older)
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    app.state.free_feed_fetcher = _Fetcher()
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(uuid.uuid4())},
        )

    assert response.json()["status"] == "succeeded"
    with sessions() as session:
        assert session.get(JobModel, older.id).status == "pending"  # type: ignore[union-attr]


def test_free_feed_fetch_persists_source_errors_when_all_sources_fail(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'all-failed-api.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Failed workspace"))
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="failed",
                source_kind="feed",
                config_json={"name": "Failed", "endpoint": "https://failed.test/feed"},
            )
        )
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    app.state.free_feed_fetcher = _Fetcher()
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(uuid.uuid4())},
        )

    assert response.json()["status"] == "failed"
    assert response.json()["sources"] == [
        {
            "source_id": response.json()["sources"][0]["source_id"],
            "name": "Failed",
            "status": "failed",
            "inserted_count": 0,
            "duplicate_count": 0,
            "warning_count": 0,
            "error_code": "timeout",
        }
    ]


def test_free_feed_fetch_recovers_a_pending_idempotent_job(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'pending-idempotency.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    idempotency_key = uuid.uuid4()
    key = f"free_feed.fetch:{workspace_id}:{idempotency_key}"
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Pending workspace"))
        session.flush()
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="ok",
                source_kind="feed",
                config_json={"endpoint": "https://ok.test/feed"},
            )
        )
        job = JobModel(
            workspace_id=workspace_id,
            job_type="free_feed.fetch",
            idempotency_key=key,
        )
        session.add(job)
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    app.state.free_feed_fetcher = _Fetcher()
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(idempotency_key)},
        )

    assert response.json()["operation_id"] == str(job.id)
    assert response.json()["status"] == "succeeded"


def test_free_feed_fetch_recovers_expired_running_idempotent_job_with_fencing(
    tmp_path: Path,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'running-idempotency.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    idempotency_key = uuid.uuid4()
    key = f"free_feed.fetch:{workspace_id}:{idempotency_key}"
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Running workspace"))
        session.flush()
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="ok",
                source_kind="feed",
                config_json={"endpoint": "https://ok.test/feed"},
            )
        )
        job = JobModel(
            workspace_id=workspace_id,
            job_type="free_feed.fetch",
            idempotency_key=key,
            status="running",
            attempt_count=1,
            lease_owner="crashed-worker",
            lease_expires_at=datetime(2000, 1, 1),
        )
        session.add(job)
        session.flush()
        session.add(JobAttemptModel(job_id=job.id, attempt_number=1, outcome="running"))
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    fetcher = _Fetcher()
    app.state.free_feed_fetcher = fetcher
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(idempotency_key)},
        )

    assert response.json()["status"] == "succeeded"
    assert fetcher.calls == 1
    with sessions() as session:
        recovered = session.get(JobModel, job.id)
        attempts = list(
            session.scalars(
                select(JobAttemptModel)
                .where(JobAttemptModel.job_id == job.id)
                .order_by(JobAttemptModel.attempt_number)
            )
        )
    assert recovered is not None
    assert recovered.attempt_count == 2
    assert [(attempt.attempt_number, attempt.outcome) for attempt in attempts] == [
        (1, "retryable"),
        (2, "succeeded"),
    ]
    assert attempts[0].error_code == "lease_expired"


def test_free_feed_fetch_returns_active_running_idempotent_job_without_refetching(
    tmp_path: Path,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'active-running-idempotency.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    idempotency_key = uuid.uuid4()
    key = f"free_feed.fetch:{workspace_id}:{idempotency_key}"
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Active workspace"))
        session.flush()
        job = JobModel(
            workspace_id=workspace_id,
            job_type="free_feed.fetch",
            idempotency_key=key,
            status="running",
            lease_expires_at=datetime(2099, 1, 1),
        )
        session.add(job)
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    fetcher = _NoFetch()
    app.state.free_feed_fetcher = fetcher
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(idempotency_key)},
        )

    assert response.json()["status"] == "pending"
    assert fetcher.calls == 0


def test_free_feed_fetch_returns_future_pending_idempotent_job_without_refetching(
    tmp_path: Path,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'future-pending-idempotency.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    idempotency_key = uuid.uuid4()
    key = f"free_feed.fetch:{workspace_id}:{idempotency_key}"
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="Future workspace"))
        session.flush()
        job = JobModel(
            workspace_id=workspace_id,
            job_type="free_feed.fetch",
            idempotency_key=key,
            status="pending",
            scheduled_for=datetime(2099, 1, 1),
        )
        session.add(job)
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    fetcher = _NoFetch()
    app.state.free_feed_fetcher = fetcher
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.post(
            "/api/v1/trends/free-feeds/fetch",
            json={"workspace_id": str(workspace_id), "idempotency_key": str(idempotency_key)},
        )

    assert response.json()["status"] == "pending"
    assert fetcher.calls == 0


def test_get_free_feed_job_requires_same_workspace_and_never_fetches(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'free-feed-status.db'}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    owner_id = uuid.uuid4()
    other_id = uuid.uuid4()
    with sessions() as session:
        session.add_all(
            [WorkspaceModel(id=owner_id, name="Owner"), WorkspaceModel(id=other_id, name="Other")]
        )
        session.flush()
        job = JobModel(
            workspace_id=owner_id,
            job_type="free_feed.fetch",
            idempotency_key="free-feed:status",
            status="failed",
            result_summary={"sources": []},
            error_code="all_sources_failed",
        )
        session.add(job)
        session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        owned = client.get(f"/api/v1/trends/free-feeds/jobs/{job.id}?workspace_id={owner_id}")
        cross_workspace = client.get(
            f"/api/v1/trends/free-feeds/jobs/{job.id}?workspace_id={other_id}"
        )
        missing = client.get(
            f"/api/v1/trends/free-feeds/jobs/{uuid.uuid4()}?workspace_id={owner_id}"
        )

    assert owned.status_code == 200
    assert owned.json()["status"] == "failed"
    assert cross_workspace.status_code == 404
    assert missing.status_code == 404
