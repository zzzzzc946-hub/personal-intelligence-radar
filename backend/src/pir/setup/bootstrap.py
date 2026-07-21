import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import SplitResult, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.db.models import WorkspaceModel
from pir.knowledge.models import KnowledgeSourceModel, ProfileDraftModel
from pir.knowledge.profile import (
    StaleProfileDraftError,
    build_profile_draft,
    confirm_profile_draft,
)
from pir.knowledge.sync import sync_source
from pir.setup.catalog import FREE_FEED_CATALOG, FreeFeed
from pir.trends.models import TrendSourceModel

SETUP_NAMESPACE = uuid.UUID("b9fe7cf3-23cd-4f55-b35c-6f6a3051d75b")
MARKDOWN_SUFFIXES = frozenset({".md", ".markdown"})


class BootstrapValidationError(ValueError):
    def __init__(self, stage: str, message: str) -> None:
        self.stage = stage
        super().__init__(message)


class BootstrapConflictError(RuntimeError):
    def __init__(self, stage: str, message: str) -> None:
        self.stage = stage
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class BootstrapInput:
    idempotency_key: uuid.UUID
    workspace_name: str
    industry: str | None
    knowledge_path: Path | None
    rss_catalog_keys: tuple[str, ...]
    custom_rss_urls: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    workspace_id: uuid.UUID
    knowledge_source_id: uuid.UUID
    profile_draft_id: uuid.UUID
    rss_source_ids: tuple[uuid.UUID, ...]
    completed_stages: tuple[str, ...]
    indexed_count: int
    unchanged_count: int
    missing_count: int
    unreadable_count: int
    warnings: tuple[str, ...]
    ready: bool


@dataclass(frozen=True, slots=True)
class _ValidatedFeed:
    url: str
    name: str
    category: str
    language: str
    catalog_key: str | None


@dataclass(frozen=True, slots=True)
class _ValidatedInput:
    knowledge_path: Path | None
    feeds: tuple[_ValidatedFeed, ...]


def workspace_id_for(key: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(SETUP_NAMESPACE, f"workspace:{key}")


def source_id_for(workspace_id: uuid.UUID, kind: str, identity: str) -> uuid.UUID:
    return uuid.uuid5(SETUP_NAMESPACE, f"{workspace_id}:{kind}:{identity}")


def _normalize_feed_url(value: str) -> str:
    stripped = value.strip()
    if len(stripped) > 2048:
        raise BootstrapValidationError("sources", "RSS URL exceeds 2048 characters")
    if not stripped or any(ord(character) < 32 or ord(character) == 127 for character in stripped):
        raise BootstrapValidationError("sources", "RSS URL contains invalid characters")
    try:
        parsed = urlsplit(stripped)
        port = parsed.port
    except ValueError as exc:
        raise BootstrapValidationError("sources", "RSS URL is invalid") from exc
    if parsed.scheme.lower() != "https":
        raise BootstrapValidationError("sources", "RSS URL must use https")
    if not parsed.hostname:
        raise BootstrapValidationError("sources", "RSS URL must include a hostname")
    if parsed.username is not None or parsed.password is not None:
        raise BootstrapValidationError("sources", "RSS URL credentials are not allowed")
    if parsed.fragment:
        raise BootstrapValidationError("sources", "RSS URL fragments are not allowed")

    hostname = parsed.hostname.lower()
    rendered_host = f"[{hostname}]" if ":" in hostname else hostname
    netloc = rendered_host if port in {None, 443} else f"{rendered_host}:{port}"
    normalized = SplitResult(
        scheme="https",
        netloc=netloc,
        path=parsed.path or "/",
        query=parsed.query,
        fragment="",
    )
    return urlunsplit(normalized)


def _validate_knowledge_path(path: Path | None) -> Path | None:
    if path is None:
        return None
    try:
        resolved = path.expanduser().resolve(strict=True)
    except OSError as exc:
        raise BootstrapValidationError("knowledge", "knowledge path does not exist") from exc
    if resolved.is_file() and resolved.suffix.lower() not in MARKDOWN_SUFFIXES:
        raise BootstrapValidationError("knowledge", "knowledge file must be Markdown")
    if not resolved.is_file() and not resolved.is_dir():
        raise BootstrapValidationError("knowledge", "knowledge path must be a file or directory")
    return resolved


def _catalog_feed(item: FreeFeed) -> _ValidatedFeed:
    return _ValidatedFeed(
        url=_normalize_feed_url(item.url),
        name=item.name,
        category=item.category,
        language=item.language,
        catalog_key=item.key,
    )


def _validate_feeds(request: BootstrapInput) -> tuple[_ValidatedFeed, ...]:
    catalog = {item.key: item for item in FREE_FEED_CATALOG}
    unknown_keys = sorted(set(request.rss_catalog_keys).difference(catalog))
    if unknown_keys:
        raise BootstrapValidationError(
            "sources",
            f"unknown RSS catalog key: {unknown_keys[0]}",
        )
    feeds = [_catalog_feed(catalog[key]) for key in request.rss_catalog_keys]
    for value in request.custom_rss_urls:
        normalized = _normalize_feed_url(value)
        hostname = urlsplit(normalized).hostname or normalized
        feeds.append(
            _ValidatedFeed(
                url=normalized,
                name=hostname,
                category="自定义",
                language="und",
                catalog_key=None,
            )
        )
    deduplicated = {feed.url: feed for feed in feeds}
    if not deduplicated:
        raise BootstrapValidationError("sources", "at least one RSS source is required")
    return tuple(deduplicated[url] for url in sorted(deduplicated))


def _validate_input(request: BootstrapInput) -> _ValidatedInput:
    if not request.workspace_name.strip():
        raise BootstrapValidationError("workspace", "workspace name is required")
    if len(request.workspace_name) > 200:
        raise BootstrapValidationError("workspace", "workspace name exceeds 200 characters")
    if request.industry is not None and len(request.industry) > 200:
        raise BootstrapValidationError("workspace", "industry exceeds 200 characters")
    for value in (request.workspace_name, request.industry):
        if value is not None and any(
            ord(character) < 32 or ord(character) == 127 for character in value
        ):
            raise BootstrapValidationError(
                "workspace",
                "workspace values must not contain control characters",
            )
    return _ValidatedInput(
        knowledge_path=_validate_knowledge_path(request.knowledge_path),
        feeds=_validate_feeds(request),
    )


def _get_or_create_workspace(session: Session, request: BootstrapInput) -> WorkspaceModel:
    workspace_id = workspace_id_for(request.idempotency_key)
    workspace = session.get(WorkspaceModel, workspace_id)
    if workspace is not None:
        if workspace.name != request.workspace_name or workspace.industry != request.industry:
            raise BootstrapConflictError(
                "workspace",
                "idempotency key is already bound to different workspace values",
            )
        return workspace
    workspace = WorkspaceModel(
        id=workspace_id,
        name=request.workspace_name,
        industry=request.industry,
    )
    session.add(workspace)
    session.commit()
    return workspace


def _create_app_owned_profile(
    *,
    data_dir: Path,
    workspace: WorkspaceModel,
) -> Path:
    profile_path = data_dir / "workspaces" / str(workspace.id) / "profile.md"
    profile_path.parent.mkdir(parents=True, exist_ok=True)
    content = f"# {workspace.name}\n"
    if workspace.industry:
        content += f"\n## industry\n\n- {workspace.industry}\n"
    try:
        with profile_path.open("x", encoding="utf-8") as profile_file:
            profile_file.write(content)
    except FileExistsError:
        pass
    return profile_path.resolve(strict=True)


def _get_or_create_knowledge_source(
    session: Session,
    *,
    workspace: WorkspaceModel,
    knowledge_path: Path | None,
    data_dir: Path,
) -> KnowledgeSourceModel:
    resolved_path = knowledge_path or _create_app_owned_profile(
        data_dir=data_dir,
        workspace=workspace,
    )
    source_id = source_id_for(workspace.id, "knowledge", str(resolved_path))
    source = session.get(KnowledgeSourceModel, source_id)
    if source is not None:
        if source.workspace_id != workspace.id or source.root_path != str(resolved_path):
            raise BootstrapConflictError("knowledge", "knowledge source identity conflict")
        return source
    source = KnowledgeSourceModel(
        id=source_id,
        workspace_id=workspace.id,
        root_path=str(resolved_path),
        source_kind="markdown_file" if resolved_path.is_file() else "markdown_directory",
    )
    session.add(source)
    session.commit()
    return source


def _source_ids(profile: ProfileDraftModel) -> list[str]:
    values = profile.profile_json.get("source_ids")
    if not isinstance(values, list):
        return []
    return [str(value) for value in values]


def _get_or_create_confirmed_profile(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    source_id: uuid.UUID,
) -> ProfileDraftModel:
    profiles = list(
        session.scalars(
            select(ProfileDraftModel)
            .where(
                ProfileDraftModel.workspace_id == workspace_id,
                ProfileDraftModel.status == "confirmed",
            )
            .order_by(ProfileDraftModel.confirmed_at.desc(), ProfileDraftModel.id.desc())
        )
    )
    expected_source_ids = [str(source_id)]
    for profile in profiles:
        if _source_ids(profile) != expected_source_ids:
            continue
        try:
            return confirm_profile_draft(session, profile.id)
        except StaleProfileDraftError:
            continue
    draft = build_profile_draft(session, workspace_id, [source_id])
    return confirm_profile_draft(session, draft.id)


def _feed_source_key(url: str) -> str:
    return f"rss-{hashlib.sha256(url.encode('utf-8')).hexdigest()}"


def _get_or_create_rss_sources(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    feeds: tuple[_ValidatedFeed, ...],
) -> tuple[TrendSourceModel, ...]:
    sources: list[TrendSourceModel] = []
    for feed in feeds:
        source_key = _feed_source_key(feed.url)
        source_id = source_id_for(workspace_id, "rss", feed.url)
        source = session.get(TrendSourceModel, source_id)
        if source is None:
            source = TrendSourceModel(
                id=source_id,
                workspace_id=workspace_id,
                provider="rss",
                source_key=source_key,
                source_kind="feed",
                config_json={
                    "name": feed.name,
                    "category": feed.category,
                    "language": feed.language,
                    "endpoint": feed.url,
                    "catalog_key": feed.catalog_key,
                },
            )
            session.add(source)
        elif (
            source.workspace_id != workspace_id
            or source.provider != "rss"
            or source.source_key != source_key
            or source.config_json.get("endpoint") != feed.url
        ):
            raise BootstrapConflictError("sources", "RSS source identity conflict")
        sources.append(source)
    session.commit()
    return tuple(sources)


def bootstrap_workspace(
    session: Session,
    request: BootstrapInput,
    *,
    data_dir: Path,
) -> BootstrapResult:
    validated = _validate_input(request)
    workspace = _get_or_create_workspace(session, request)
    knowledge_source = _get_or_create_knowledge_source(
        session,
        workspace=workspace,
        knowledge_path=validated.knowledge_path,
        data_dir=data_dir,
    )
    sync_result = sync_source(session, knowledge_source.id)
    profile = _get_or_create_confirmed_profile(
        session,
        workspace_id=workspace.id,
        source_id=knowledge_source.id,
    )
    rss_sources = _get_or_create_rss_sources(
        session,
        workspace_id=workspace.id,
        feeds=validated.feeds,
    )
    return BootstrapResult(
        workspace_id=workspace.id,
        knowledge_source_id=knowledge_source.id,
        profile_draft_id=profile.id,
        rss_source_ids=tuple(source.id for source in rss_sources),
        completed_stages=("workspace", "knowledge", "profile", "sources"),
        indexed_count=sync_result.indexed_count,
        unchanged_count=sync_result.unchanged_count,
        missing_count=sync_result.missing_count,
        unreadable_count=sync_result.unreadable_count,
        warnings=(),
        ready=True,
    )
