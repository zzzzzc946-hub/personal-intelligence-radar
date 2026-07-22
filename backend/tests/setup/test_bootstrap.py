import os
import uuid
from pathlib import Path

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

import pir.setup.bootstrap as bootstrap_module
from pir.db.base import Base
from pir.db.models import WorkspaceModel
from pir.db.session import build_engine
from pir.knowledge.models import KnowledgeSourceModel, ProfileDraftModel
from pir.setup.bootstrap import (
    BootstrapConflictError,
    BootstrapInput,
    BootstrapValidationError,
    bootstrap_workspace,
)
from pir.setup.state import load_setup_state
from pir.trends.models import TrendSourceModel

IDEMPOTENCY_KEY = uuid.UUID("00000000-0000-4000-8000-000000000099")


def _session() -> Session:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE VIRTUAL TABLE knowledge_fts USING fts5("
            "chunk_id UNINDEXED, document_id UNINDEXED, heading_path, content)"
        )
    return Session(engine)


def _request(**overrides: object) -> BootstrapInput:
    values: dict[str, object] = {
        "idempotency_key": IDEMPOTENCY_KEY,
        "workspace_name": "我的情报雷达",
        "industry": "内容科技",
        "knowledge_path": None,
        "rss_catalog_keys": ("world",),
        "custom_rss_urls": (),
    }
    values.update(overrides)
    return BootstrapInput(**values)  # type: ignore[arg-type]


def _count(session: Session, model: type[object]) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_bootstrap_is_idempotent_and_never_calls_external_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden_send(*_: object, **__: object) -> None:
        raise AssertionError("bootstrap must not send HTTP requests")

    monkeypatch.setattr(httpx2.Client, "send", forbidden_send)
    data_dir = tmp_path / "data"
    with _session() as session:
        first = bootstrap_workspace(session, _request(), data_dir=data_dir)
        profile_path = data_dir / "workspaces" / str(first.workspace_id) / "profile.md"
        first_content = profile_path.read_text(encoding="utf-8")
        first_mtime = profile_path.stat().st_mtime_ns
        second = bootstrap_workspace(session, _request(), data_dir=data_dir)

        assert first.workspace_id == second.workspace_id
        assert first.knowledge_source_id == second.knowledge_source_id
        assert first.profile_draft_id == second.profile_draft_id
        assert first.rss_source_ids == second.rss_source_ids
        assert first.indexed_count == 1
        assert second.unchanged_count == 1
        assert first.ready is True
        assert second.ready is True
        assert _count(session, WorkspaceModel) == 1
        assert _count(session, KnowledgeSourceModel) == 1
        assert _count(session, ProfileDraftModel) == 1
        assert _count(session, TrendSourceModel) == 1

    assert first_content == "# 我的情报雷达\n\n## industry\n\n- 内容科技\n"
    assert profile_path.read_text(encoding="utf-8") == first_content
    assert profile_path.stat().st_mtime_ns == first_mtime


def test_bootstrap_accepts_markdown_only_workspace_without_rss(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with _session() as session:
        first = bootstrap_workspace(
            session,
            _request(rss_catalog_keys=(), custom_rss_urls=()),
            data_dir=data_dir,
        )
        second = bootstrap_workspace(
            session,
            _request(rss_catalog_keys=(), custom_rss_urls=()),
            data_dir=data_dir,
        )
        state = load_setup_state(session, api_version="0.1.1")

        assert first.rss_source_ids == ()
        assert second.rss_source_ids == ()
        assert first.ready is True
        assert second.ready is True
        assert _count(session, TrendSourceModel) == 0
        assert state.workspaces[0].ready is True
        assert state.workspaces[0].needs_sources is False


def test_bootstrap_never_writes_user_markdown(tmp_path: Path) -> None:
    profile_path = tmp_path / "user-profile.md"
    profile_path.write_text("# Profile\n\n## keywords\n\n- local-first\n", encoding="utf-8")
    before_bytes = profile_path.read_bytes()
    before_stat = profile_path.stat()

    with _session() as session:
        result = bootstrap_workspace(
            session,
            _request(knowledge_path=profile_path),
            data_dir=tmp_path / "data",
        )

    after_stat = profile_path.stat()
    assert result.ready is True
    assert profile_path.read_bytes() == before_bytes
    assert after_stat.st_mtime_ns == before_stat.st_mtime_ns
    assert after_stat.st_size == before_stat.st_size


def test_bootstrap_does_not_overwrite_app_owned_profile(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    with _session() as session:
        first = bootstrap_workspace(session, _request(), data_dir=data_dir)
        profile_path = data_dir / "workspaces" / str(first.workspace_id) / "profile.md"
        profile_path.write_text("# 用户已修改\n\n## keywords\n\n- 新主题\n", encoding="utf-8")
        edited = profile_path.read_bytes()
        second = bootstrap_workspace(session, _request(), data_dir=data_dir)

        assert profile_path.read_bytes() == edited
        assert second.ready is True
        assert second.profile_draft_id != first.profile_draft_id
        assert _count(session, ProfileDraftModel) == 2


@pytest.mark.parametrize(
    ("overrides", "stage"),
    [
        ({"knowledge_path": Path("/definitely/missing/profile.md")}, "knowledge"),
        ({"custom_rss_urls": ("http://example.com/feed.xml",)}, "sources"),
        ({"custom_rss_urls": ("https://user:pass@example.com/feed.xml",)}, "sources"),
        ({"custom_rss_urls": ("https://example.com/feed.xml#fragment",)}, "sources"),
        ({"custom_rss_urls": ("https:///feed.xml",)}, "sources"),
        ({"rss_catalog_keys": ("unknown",)}, "sources"),
    ],
)
def test_bootstrap_rejects_invalid_inputs_before_persistence(
    tmp_path: Path,
    overrides: dict[str, object],
    stage: str,
) -> None:
    with _session() as session:
        with pytest.raises(BootstrapValidationError) as error:
            bootstrap_workspace(session, _request(**overrides), data_dir=tmp_path / "data")

        assert error.value.stage == stage
        assert _count(session, WorkspaceModel) == 0


def test_bootstrap_rejects_non_markdown_file(tmp_path: Path) -> None:
    text_path = tmp_path / "profile.txt"
    text_path.write_text("not markdown", encoding="utf-8")
    with _session() as session, pytest.raises(BootstrapValidationError) as error:
        bootstrap_workspace(
            session,
            _request(knowledge_path=text_path),
            data_dir=tmp_path / "data",
        )
    assert error.value.stage == "knowledge"


@pytest.mark.parametrize(
    "overrides",
    [
        {"workspace_name": "雷达\n\n## keywords\n- injected"},
        {"industry": "内容科技\r\n## goals\r\n- injected"},
    ],
)
def test_bootstrap_rejects_profile_template_structure_injection(
    tmp_path: Path,
    overrides: dict[str, object],
) -> None:
    with _session() as session:
        with pytest.raises(BootstrapValidationError) as error:
            bootstrap_workspace(session, _request(**overrides), data_dir=tmp_path / "data")

        assert error.value.stage == "workspace"
        assert _count(session, WorkspaceModel) == 0


@pytest.mark.parametrize(
    ("overrides", "stage"),
    [
        ({"workspace_name": "x" * 201}, "workspace"),
        ({"industry": "x" * 201}, "workspace"),
        ({"custom_rss_urls": (f"https://example.com/{'x' * 2049}",)}, "sources"),
    ],
)
def test_bootstrap_rejects_values_that_exceed_persistence_contracts(
    tmp_path: Path,
    overrides: dict[str, object],
    stage: str,
) -> None:
    with _session() as session:
        with pytest.raises(BootstrapValidationError) as error:
            bootstrap_workspace(session, _request(**overrides), data_dir=tmp_path / "data")

        assert error.value.stage == stage
        assert _count(session, WorkspaceModel) == 0


def test_bootstrap_rejects_reused_key_with_different_identity(tmp_path: Path) -> None:
    with _session() as session:
        bootstrap_workspace(session, _request(), data_dir=tmp_path / "data")
        with pytest.raises(BootstrapConflictError):
            bootstrap_workspace(
                session,
                _request(workspace_name="另一个名字"),
                data_dir=tmp_path / "data",
            )
        assert _count(session, WorkspaceModel) == 1


def test_bootstrap_recovers_after_durable_partial_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_sync = bootstrap_module.sync_source
    calls = 0

    def fail_once(session: Session, source_id: uuid.UUID):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("injected sync failure")
        return real_sync(session, source_id)

    monkeypatch.setattr(bootstrap_module, "sync_source", fail_once)
    with _session() as session:
        with pytest.raises(OSError, match="injected sync failure"):
            bootstrap_workspace(session, _request(), data_dir=tmp_path / "data")
        partial = load_setup_state(session, api_version="0.1.0")
        assert len(partial.workspaces) == 1
        assert partial.workspaces[0].needs_profile is True
        assert partial.workspaces[0].needs_sources is False

        recovered = bootstrap_workspace(session, _request(), data_dir=tmp_path / "data")
        assert recovered.ready is True
        assert _count(session, WorkspaceModel) == 1
        assert _count(session, KnowledgeSourceModel) == 1


def test_bootstrap_deduplicates_equivalent_custom_feed_urls(tmp_path: Path) -> None:
    with _session() as session:
        result = bootstrap_workspace(
            session,
            _request(
                rss_catalog_keys=(),
                custom_rss_urls=(
                    "https://EXAMPLE.com",
                    "https://example.com/",
                ),
            ),
            data_dir=tmp_path / "data",
        )
        source = session.scalar(select(TrendSourceModel))

        assert len(result.rss_source_ids) == 1
        assert _count(session, TrendSourceModel) == 1
        assert source is not None
        assert source.config_json["endpoint"] == "https://example.com/"


def test_bootstrap_directory_source_remains_read_only(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    profile_path = root / "profile.md"
    profile_path.write_text("# Profile\n\n## goals\n\n- publish\n", encoding="utf-8")
    before = {
        path.relative_to(root): (path.read_bytes(), os.stat(path).st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }
    with _session() as session:
        bootstrap_workspace(
            session,
            _request(knowledge_path=root),
            data_dir=tmp_path / "data",
        )
    after = {
        path.relative_to(root): (path.read_bytes(), os.stat(path).st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }
    assert after == before
