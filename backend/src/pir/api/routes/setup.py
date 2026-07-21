import ipaddress
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Annotated, Self, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.settings import Settings
from pir.setup import (
    FREE_FEED_CATALOG,
    BootstrapConflictError,
    BootstrapInput,
    BootstrapResult,
    BootstrapValidationError,
    SetupState,
    SourceSummary,
    WorkspaceSetupState,
    bootstrap_workspace,
)
from pir.setup import load_setup_state as load_state


def require_loopback_setup(request: Request) -> None:
    settings = cast(Settings, request.app.state.settings)
    host = settings.app_host.strip().lower()
    if host == "localhost":
        bind_is_loopback = True
    else:
        try:
            bind_is_loopback = ipaddress.ip_address(host).is_loopback
        except ValueError:
            bind_is_loopback = False
    client_host = request.client.host if request.client is not None else ""
    try:
        client_is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        client_is_loopback = False
    if not bind_is_loopback or not client_is_loopback:
        raise HTTPException(status_code=403, detail="setup API requires loopback bind")


router = APIRouter(
    prefix="/setup",
    tags=["setup"],
    dependencies=[Depends(require_loopback_setup)],
)
session_dependency = Depends(get_session)


class FreeFeedResponse(BaseModel):
    key: str
    name: str
    category: str
    url: str
    language: str
    enabled_by_default: bool


class SourceSummaryResponse(BaseModel):
    id: uuid.UUID
    kind: str
    name: str
    enabled: bool

    @classmethod
    def from_summary(cls, summary: SourceSummary) -> Self:
        return cls.model_validate(asdict(summary))


class WorkspaceSetupResponse(BaseModel):
    id: uuid.UUID
    name: str
    industry: str | None
    profile_draft_id: uuid.UUID | None
    knowledge_sources: list[SourceSummaryResponse]
    rss_sources: list[SourceSummaryResponse]
    platform_sources: list[SourceSummaryResponse]
    ready: bool
    needs_profile: bool
    needs_sources: bool

    @classmethod
    def from_state(cls, state: WorkspaceSetupState) -> Self:
        return cls(
            id=state.id,
            name=state.name,
            industry=state.industry,
            profile_draft_id=state.profile_draft_id,
            knowledge_sources=[
                SourceSummaryResponse.from_summary(item) for item in state.knowledge_sources
            ],
            rss_sources=[SourceSummaryResponse.from_summary(item) for item in state.rss_sources],
            platform_sources=[
                SourceSummaryResponse.from_summary(item) for item in state.platform_sources
            ],
            ready=state.ready,
            needs_profile=state.needs_profile,
            needs_sources=state.needs_sources,
        )


class SetupStateResponse(BaseModel):
    api_version: str
    database_revision: str | None
    paid_providers_enabled: bool
    ready: bool
    workspaces: list[WorkspaceSetupResponse]

    @classmethod
    def from_state(cls, state: SetupState) -> Self:
        return cls(
            api_version=state.api_version,
            database_revision=state.database_revision,
            paid_providers_enabled=state.paid_providers_enabled,
            ready=state.ready,
            workspaces=[WorkspaceSetupResponse.from_state(item) for item in state.workspaces],
        )


class BootstrapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    idempotency_key: uuid.UUID
    workspace_name: str = Field(min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=200)
    knowledge_path: Annotated[str, Field(max_length=4096)] | None = None
    rss_catalog_keys: list[Annotated[str, Field(max_length=128)]] = Field(
        default_factory=list,
        max_length=20,
    )
    custom_rss_urls: list[Annotated[str, Field(max_length=2048)]] = Field(
        default_factory=list,
        max_length=20,
    )

    @model_validator(mode="after")
    def normalize_text(self) -> Self:
        self.workspace_name = self.workspace_name.strip()
        if not self.workspace_name:
            raise ValueError("workspace_name must not be blank")
        if self.industry is not None:
            self.industry = self.industry.strip() or None
        if self.knowledge_path is not None:
            self.knowledge_path = self.knowledge_path.strip() or None
        self.rss_catalog_keys = [value.strip() for value in self.rss_catalog_keys]
        self.custom_rss_urls = [value.strip() for value in self.custom_rss_urls]
        return self

    def to_input(self) -> BootstrapInput:
        return BootstrapInput(
            idempotency_key=self.idempotency_key,
            workspace_name=self.workspace_name,
            industry=self.industry,
            knowledge_path=Path(self.knowledge_path) if self.knowledge_path is not None else None,
            rss_catalog_keys=tuple(self.rss_catalog_keys),
            custom_rss_urls=tuple(self.custom_rss_urls),
        )


class BootstrapResponse(BaseModel):
    workspace_id: uuid.UUID
    knowledge_source_id: uuid.UUID
    profile_draft_id: uuid.UUID
    rss_source_ids: list[uuid.UUID]
    completed_stages: list[str]
    indexed_count: int
    unchanged_count: int
    missing_count: int
    unreadable_count: int
    warnings: list[str]
    ready: bool

    @classmethod
    def from_result(cls, result: BootstrapResult) -> Self:
        return cls(
            workspace_id=result.workspace_id,
            knowledge_source_id=result.knowledge_source_id,
            profile_draft_id=result.profile_draft_id,
            rss_source_ids=list(result.rss_source_ids),
            completed_stages=list(result.completed_stages),
            indexed_count=result.indexed_count,
            unchanged_count=result.unchanged_count,
            missing_count=result.missing_count,
            unreadable_count=result.unreadable_count,
            warnings=list(result.warnings),
            ready=result.ready,
        )


@router.get(
    "/catalog",
    operation_id="get_setup_catalog",
    response_model=list[FreeFeedResponse],
)
def get_setup_catalog() -> list[FreeFeedResponse]:
    return [FreeFeedResponse.model_validate(asdict(item)) for item in FREE_FEED_CATALOG]


@router.get(
    "/state",
    operation_id="get_setup_state",
    response_model=SetupStateResponse,
)
def get_setup_state(
    request: Request,
    session: Session = session_dependency,
) -> SetupStateResponse:
    state = load_state(session, api_version=request.app.version)
    return SetupStateResponse.from_state(state)


@router.post(
    "/bootstrap",
    operation_id="bootstrap_setup",
    response_model=BootstrapResponse,
)
def bootstrap_setup(
    payload: BootstrapRequest,
    request: Request,
    session: Session = session_dependency,
) -> BootstrapResponse:
    settings = cast(Settings, request.app.state.settings)
    try:
        result = bootstrap_workspace(session, payload.to_input(), data_dir=settings.data_dir)
    except BootstrapValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail={"failed_stage": exc.stage, "message": str(exc)},
        ) from exc
    except BootstrapConflictError as exc:
        raise HTTPException(
            status_code=409,
            detail={"failed_stage": exc.stage, "message": str(exc)},
        ) from exc
    return BootstrapResponse.from_result(result)
