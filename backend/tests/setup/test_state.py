import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from pir.db.base import Base
from pir.db.models import WorkspaceModel
from pir.db.session import build_engine
from pir.knowledge.models import KnowledgeSourceModel, ProfileDraftModel
from pir.platforms.models import PlatformSourceModel
from pir.setup.catalog import FREE_FEED_CATALOG
from pir.setup.state import load_setup_state
from pir.trends.models import TrendSourceModel


def _session() -> Session:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    return Session(engine)


def test_empty_setup_state_is_unconfigured() -> None:
    with _session() as session:
        state = load_setup_state(session, api_version="0.1.0")

    assert state.ready is False
    assert state.workspaces == ()
    assert state.database_revision is None
    assert state.paid_providers_enabled is False


def test_catalog_is_static_https_and_disabled_by_default() -> None:
    assert {item.key for item in FREE_FEED_CATALOG} == {
        "world",
        "technology",
        "ai-development",
    }
    assert all(item.url.startswith("https://") for item in FREE_FEED_CATALOG)
    assert all(item.enabled_by_default is False for item in FREE_FEED_CATALOG)


def test_setup_state_projects_ready_workspace_without_private_configuration() -> None:
    workspace_id = uuid.UUID("00000000-0000-4000-8000-000000000901")
    knowledge_id = uuid.UUID("00000000-0000-4000-8000-000000000902")
    profile_id = uuid.UUID("00000000-0000-4000-8000-000000000903")
    trend_id = uuid.UUID("00000000-0000-4000-8000-000000000904")
    platform_id = uuid.UUID("00000000-0000-4000-8000-000000000905")
    confirmed_at = datetime(2026, 7, 21, 8, 0, tzinfo=UTC)
    with _session() as session:
        session.add(WorkspaceModel(id=workspace_id, name="我的雷达", industry="AI"))
        session.add(
            KnowledgeSourceModel(
                id=knowledge_id,
                workspace_id=workspace_id,
                root_path="/Users/example/private/profile.md",
                source_kind="markdown_file",
            )
        )
        session.add(
            ProfileDraftModel(
                id=profile_id,
                workspace_id=workspace_id,
                source_hash="a" * 64,
                profile_json={"source_ids": [str(knowledge_id)]},
                status="confirmed",
                confirmed_at=confirmed_at,
            )
        )
        session.add(
            TrendSourceModel(
                id=trend_id,
                workspace_id=workspace_id,
                provider="rss",
                source_key="rss-world",
                source_kind="feed",
                config_json={
                    "name": "BBC World",
                    "endpoint": "https://feeds.example.test/private-token",
                },
            )
        )
        session.add(
            PlatformSourceModel(
                id=platform_id,
                workspace_id=workspace_id,
                source_key="mock-platform",
                source_kind="search",
                platform="youtube",
                provider="mock",
                capability="search",
                config_json={"secret": "must-not-leak"},
            )
        )
        session.commit()

        state = load_setup_state(session, api_version="0.1.0")

    assert state.ready is True
    assert len(state.workspaces) == 1
    workspace = state.workspaces[0]
    assert workspace.profile_draft_id == profile_id
    assert workspace.ready is True
    assert workspace.needs_profile is False
    assert workspace.needs_sources is False
    assert workspace.knowledge_sources[0].name == "profile.md"
    assert workspace.rss_sources[0].name == "BBC World"
    assert workspace.platform_sources[0].name == "youtube"
    assert "private-token" not in repr(state)
    assert "must-not-leak" not in repr(state)


def test_setup_state_marks_confirmed_markdown_workspace_ready_without_rss() -> None:
    workspace_id = uuid.UUID("00000000-0000-4000-8000-000000000911")
    knowledge_id = uuid.UUID("00000000-0000-4000-8000-000000000912")
    profile_id = uuid.UUID("00000000-0000-4000-8000-000000000913")
    with _session() as session:
        session.add(WorkspaceModel(id=workspace_id, name="离线雷达", industry=None))
        session.add(
            KnowledgeSourceModel(
                id=knowledge_id,
                workspace_id=workspace_id,
                root_path="/knowledge/profile.md",
                source_kind="markdown_file",
            )
        )
        session.add(
            ProfileDraftModel(
                id=profile_id,
                workspace_id=workspace_id,
                source_hash="b" * 64,
                profile_json={"source_ids": [str(knowledge_id)]},
                status="confirmed",
                confirmed_at=datetime(2026, 7, 23, 8, 0, tzinfo=UTC),
            )
        )
        session.commit()

        state = load_setup_state(session, api_version="0.1.1")

    assert state.ready is True
    workspace = state.workspaces[0]
    assert workspace.ready is True
    assert workspace.needs_profile is False
    assert workspace.needs_sources is False
    assert workspace.rss_sources == ()
