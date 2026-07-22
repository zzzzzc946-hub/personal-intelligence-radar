from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine

from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.knowledge.models import KnowledgeSourceModel
from pir.knowledge.profile import (
    StaleProfileDraftError,
    build_profile_draft,
    confirm_profile_draft,
)
from pir.knowledge.sync import sync_source


def _session_for_profile(tmp_path: Path, root: Path):
    database_path = tmp_path / "db" / "knowledge.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    session = build_session_factory(engine)()
    workspace = WorkspaceModel(name="Test workspace")
    session.add(workspace)
    session.flush()
    source = KnowledgeSourceModel(
        workspace_id=workspace.id,
        root_path=str(root),
        source_kind="markdown_directory",
    )
    session.add(source)
    session.commit()
    return session, workspace, source


def _write_profile_markdown(path: Path) -> None:
    path.write_text(
        """# Project

## industry
- AI tools
- creator software

## audience
- independent creators
- small studios

## goals
- publish useful workflows

## keywords
- local-first
- automation

## exclusions
- gambling
""",
        encoding="utf-8",
    )


def test_build_and_confirm_profile_draft_is_source_hash_bound(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    source_path = root / "profile.md"
    _write_profile_markdown(source_path)
    session, workspace, source = _session_for_profile(tmp_path, root)
    sync_source(session, source.id)
    before_confirmation = source_path.read_bytes()

    draft = build_profile_draft(session, workspace.id, [source.id])

    assert draft.status == "draft"
    assert draft.source_hash
    assert draft.profile_json["industry"] == ["AI tools", "creator software"]
    assert draft.profile_json["audience"] == ["independent creators", "small studios"]
    assert draft.profile_json["goals"] == ["publish useful workflows"]
    assert draft.profile_json["keywords"] == ["local-first", "automation"]
    assert draft.profile_json["exclusions"] == ["gambling"]
    assert draft.profile_json["evidence"] == [
        {"relative_path": "profile.md", "heading_path": "Project > industry"},
        {"relative_path": "profile.md", "heading_path": "Project > audience"},
        {"relative_path": "profile.md", "heading_path": "Project > goals"},
        {"relative_path": "profile.md", "heading_path": "Project > keywords"},
        {"relative_path": "profile.md", "heading_path": "Project > exclusions"},
    ]

    confirmed = confirm_profile_draft(session, draft.id)

    assert confirmed.status == "confirmed"
    assert confirmed.confirmed_at is not None
    assert source_path.read_bytes() == before_confirmation


def test_build_profile_draft_accepts_explicit_chinese_heading_aliases(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    source_path = root / "profile.md"
    source_path.write_text(
        """# 项目

## 行业
- AI

## 目标
- 发布

## 关键词
- local-first
""",
        encoding="utf-8",
    )
    session, workspace, source = _session_for_profile(tmp_path, root)
    sync_source(session, source.id)

    draft = build_profile_draft(session, workspace.id, [source.id])

    assert draft.profile_json["industry"] == ["AI"]
    assert draft.profile_json["goals"] == ["发布"]
    assert draft.profile_json["keywords"] == ["local-first"]
    assert draft.profile_json["audience"] == []
    assert draft.profile_json["exclusions"] == []


def test_confirm_profile_draft_rejects_stale_indexed_sources(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    source_path = root / "profile.md"
    _write_profile_markdown(source_path)
    session, workspace, source = _session_for_profile(tmp_path, root)
    sync_source(session, source.id)
    draft = build_profile_draft(session, workspace.id, [source.id])

    source_path.write_text(source_path.read_text(encoding="utf-8") + "\nnew", encoding="utf-8")
    sync_source(session, source.id)

    with pytest.raises(StaleProfileDraftError, match="source hash"):
        confirm_profile_draft(session, draft.id)

    refreshed = session.get(type(draft), draft.id)
    assert refreshed is not None
    assert refreshed.status == "draft"
