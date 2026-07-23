import uuid
from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from pir.db.models import WorkspaceModel
from pir.knowledge.models import KnowledgeSourceModel, ProfileDraftModel
from pir.platforms.models import PlatformSourceModel
from pir.trends.models import TrendSourceModel


@dataclass(frozen=True, slots=True)
class SourceSummary:
    id: uuid.UUID
    kind: str
    name: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class WorkspaceSetupState:
    id: uuid.UUID
    name: str
    industry: str | None
    profile_draft_id: uuid.UUID | None
    knowledge_sources: tuple[SourceSummary, ...]
    rss_sources: tuple[SourceSummary, ...]
    platform_sources: tuple[SourceSummary, ...]
    ready: bool
    needs_profile: bool
    needs_sources: bool


@dataclass(frozen=True, slots=True)
class SetupState:
    api_version: str
    database_revision: str | None
    paid_providers_enabled: bool
    ready: bool
    workspaces: tuple[WorkspaceSetupState, ...]


def _group_sources[T](items: list[T], workspace_id: uuid.UUID) -> list[T]:
    return [item for item in items if item.workspace_id == workspace_id]  # type: ignore[attr-defined]


def _knowledge_summary(source: KnowledgeSourceModel) -> SourceSummary:
    return SourceSummary(
        id=source.id,
        kind=source.source_kind,
        name=Path(source.root_path).name,
        enabled=source.enabled,
    )


def _trend_summary(source: TrendSourceModel) -> SourceSummary:
    configured_name = source.config_json.get("name")
    name = configured_name.strip() if isinstance(configured_name, str) else source.source_key
    return SourceSummary(
        id=source.id,
        kind=source.source_kind,
        name=name or source.source_key,
        enabled=source.enabled,
    )


def _platform_summary(source: PlatformSourceModel) -> SourceSummary:
    return SourceSummary(
        id=source.id,
        kind=source.source_kind,
        name=source.platform,
        enabled=source.enabled,
    )


def _database_revision(session: Session) -> str | None:
    try:
        return session.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
    except OperationalError:
        return None


def load_setup_state(session: Session, api_version: str) -> SetupState:
    workspaces = list(
        session.scalars(select(WorkspaceModel).order_by(WorkspaceModel.name, WorkspaceModel.id))
    )
    knowledge_sources = list(
        session.scalars(
            select(KnowledgeSourceModel).order_by(
                KnowledgeSourceModel.workspace_id,
                KnowledgeSourceModel.created_at,
                KnowledgeSourceModel.id,
            )
        )
    )
    rss_sources = list(
        session.scalars(
            select(TrendSourceModel)
            .where(TrendSourceModel.provider == "rss")
            .order_by(
                TrendSourceModel.workspace_id, TrendSourceModel.source_key, TrendSourceModel.id
            )
        )
    )
    platform_sources = list(
        session.scalars(
            select(PlatformSourceModel).order_by(
                PlatformSourceModel.workspace_id,
                PlatformSourceModel.platform,
                PlatformSourceModel.id,
            )
        )
    )
    profiles = list(
        session.scalars(
            select(ProfileDraftModel)
            .where(ProfileDraftModel.status == "confirmed")
            .order_by(
                ProfileDraftModel.workspace_id,
                ProfileDraftModel.confirmed_at.desc(),
                ProfileDraftModel.id.desc(),
            )
        )
    )
    profile_by_workspace: dict[uuid.UUID, ProfileDraftModel] = {}
    for profile in profiles:
        profile_by_workspace.setdefault(profile.workspace_id, profile)

    workspace_states: list[WorkspaceSetupState] = []
    for workspace in workspaces:
        confirmed_profile = profile_by_workspace.get(workspace.id)
        workspace_knowledge = tuple(
            _knowledge_summary(source) for source in _group_sources(knowledge_sources, workspace.id)
        )
        workspace_rss = tuple(
            _trend_summary(source) for source in _group_sources(rss_sources, workspace.id)
        )
        workspace_platforms = tuple(
            _platform_summary(source) for source in _group_sources(platform_sources, workspace.id)
        )
        needs_profile = confirmed_profile is None
        needs_sources = False
        has_enabled_knowledge = any(source.enabled for source in workspace_knowledge)
        workspace_states.append(
            WorkspaceSetupState(
                id=workspace.id,
                name=workspace.name,
                industry=workspace.industry,
                profile_draft_id=(confirmed_profile.id if confirmed_profile is not None else None),
                knowledge_sources=workspace_knowledge,
                rss_sources=workspace_rss,
                platform_sources=workspace_platforms,
                ready=not needs_profile and has_enabled_knowledge,
                needs_profile=needs_profile,
                needs_sources=needs_sources,
            )
        )

    states = tuple(workspace_states)
    return SetupState(
        api_version=api_version,
        database_revision=_database_revision(session),
        paid_providers_enabled=False,
        ready=any(workspace.ready for workspace in states),
        workspaces=states,
    )
