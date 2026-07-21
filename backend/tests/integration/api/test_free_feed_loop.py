import uuid
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select

import pir.main as main_module
from pir.core.settings import Settings
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import JobModel, WorkspaceModel
from pir.trends.free_feed import FreeFeedFetchError
from pir.trends.models import TrendSourceModel


class _Fetcher:
    def fetch(self, endpoint: str) -> bytes:
        if endpoint == "https://failed.test/feed":
            raise FreeFeedFetchError("timeout")
        return (
            b"<rss><channel><item><guid>feed-1</guid><title>Fresh signal</title>"
            b"</item></channel></rss>"
        )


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
