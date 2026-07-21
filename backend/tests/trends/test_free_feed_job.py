import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import RawPayloadModel, ToolCallModel, WorkspaceModel
from pir.intelligence.models import IntelligenceEventModel
from pir.operations.runner import JobExecutionError
from pir.operations.scheduler import JobContext
from pir.trends.free_feed import FreeFeedFetchError
from pir.trends.free_feed_job import FreeFeedJobHandler
from pir.trends.models import TrendObservationModel, TrendSourceModel


class _Fetcher:
    def __init__(self, values: dict[str, bytes | Exception]) -> None:
        self.values = values

    def fetch(self, endpoint: str) -> bytes:
        value = self.values[endpoint]
        if isinstance(value, Exception):
            raise value
        return value


def _context(workspace_id: uuid.UUID) -> JobContext:
    return JobContext(
        job_id=uuid.UUID("00000000-0000-0000-0000-000000000801"),
        workspace_id=workspace_id,
        job_type="free_feed.fetch",
        attempt_number=1,
        progress={},
        checkpoints={},
        renew_lease=lambda: True,
        save_checkpoint=lambda _key, _value: None,
    )


def test_free_feed_job_persists_and_resolves_successes_while_isolating_failure(
    tmp_path: Path,
) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'free-feed.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000800")
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="free feeds"))
        session.add_all(
            [
                TrendSourceModel(
                    workspace_id=workspace_id,
                    provider="rss",
                    source_key="one",
                    source_kind="feed",
                    config_json={"name": "One", "endpoint": "https://one.test/feed"},
                ),
                TrendSourceModel(
                    workspace_id=workspace_id,
                    provider="rss",
                    source_key="two",
                    source_kind="feed",
                    config_json={"name": "Two", "endpoint": "https://two.test/feed"},
                ),
            ]
        )
        session.commit()
    handler = FreeFeedJobHandler(
        sessions,
        _Fetcher(
            {
                "https://one.test/feed": b"<rss><channel><item><guid>one</guid><title>Free signal</title><link>https://one.test/item</link></item></channel></rss>",
                "https://two.test/feed": FreeFeedFetchError("timeout"),
            }
        ),
        clock=lambda: datetime(2026, 7, 21, 10, tzinfo=UTC),
    )

    result = handler(_context(workspace_id))

    assert result.terminal_status == "partially_succeeded"
    assert sorted(item["status"] for item in result.summary["sources"]) == ["failed", "succeeded"]
    with sessions() as session:
        assert len(list(session.scalars(select(RawPayloadModel)))) == 1
        assert len(list(session.scalars(select(TrendObservationModel)))) == 1
        assert len(list(session.scalars(select(IntelligenceEventModel)))) == 1
        assert list(session.scalars(select(ToolCallModel))) == []


def test_free_feed_job_raises_when_every_source_fails(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'all-fail.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    source_id = uuid.uuid4()
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="free feeds"))
        session.add(
            TrendSourceModel(
                id=source_id,
                workspace_id=workspace_id,
                provider="rss",
                source_key="one",
                source_kind="feed",
                config_json={"endpoint": "https://one.test/feed"},
            )
        )
        session.commit()

    with pytest.raises(JobExecutionError, match="all enabled") as error:
        FreeFeedJobHandler(
            sessions, _Fetcher({"https://one.test/feed": FreeFeedFetchError("timeout")})
        )(_context(workspace_id))

    assert error.value.summary == {
        "sources": [
            {
                "source_id": str(source_id),
                "name": "one",
                "status": "failed",
                "error_code": "timeout",
            }
        ],
        "source_count": 1,
        "cost": 0,
    }


def test_free_feed_job_marks_success_with_entry_warning_as_partial(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'warning.db'}")
    Base.metadata.create_all(engine)
    sessions = build_session_factory(engine)
    workspace_id = uuid.uuid4()
    with sessions() as session:
        session.add(WorkspaceModel(id=workspace_id, name="free feeds"))
        session.add(
            TrendSourceModel(
                workspace_id=workspace_id,
                provider="rss",
                source_key="one",
                source_kind="feed",
                config_json={"endpoint": "https://one.test/feed"},
            )
        )
        session.commit()

    result = FreeFeedJobHandler(
        sessions,
        _Fetcher(
            {
                "https://one.test/feed": (
                    b"<rss><channel><item><guid>missing-title</guid></item>"
                    b"<item><guid>valid</guid><title>Valid</title></item></channel></rss>"
                )
            }
        ),
    )(_context(workspace_id))

    assert result.terminal_status == "partially_succeeded"
    assert result.summary["sources"][0]["status"] == "succeeded"
    assert result.summary["sources"][0]["warning_count"] == 1
