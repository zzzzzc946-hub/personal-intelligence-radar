import ipaddress
import uuid
from dataclasses import asdict
from typing import Self, cast

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.settings import Settings
from pir.setup import FREE_FEED_CATALOG, SetupState, SourceSummary, WorkspaceSetupState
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
