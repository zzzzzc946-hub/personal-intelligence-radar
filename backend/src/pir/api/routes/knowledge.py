import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.api.dependencies import get_session
from pir.core.contracts import UtcDatetime
from pir.knowledge.models import (
    KnowledgeDocumentModel,
    KnowledgeSourceModel,
    ProfileDraftModel,
)
from pir.knowledge.profile import (
    StaleProfileDraftError,
    build_profile_draft,
    confirm_profile_draft,
)
from pir.knowledge.sync import SyncResult, sync_source

router = APIRouter(prefix="/knowledge", tags=["knowledge"])
session_dependency = Depends(get_session)


class SyncResponse(BaseModel):
    source_id: uuid.UUID
    indexed_count: int
    unchanged_count: int
    missing_count: int
    unreadable_count: int

    @classmethod
    def from_result(cls, source_id: uuid.UUID, result: SyncResult) -> "SyncResponse":
        return cls(
            source_id=source_id,
            indexed_count=result.indexed_count,
            unchanged_count=result.unchanged_count,
            missing_count=result.missing_count,
            unreadable_count=result.unreadable_count,
        )


class KnowledgeDocumentStatusResponse(BaseModel):
    relative_path: str
    absolute_path: str
    content_hash: str
    byte_size: int
    modified_at: UtcDatetime
    status: Literal["indexed", "missing", "unreadable"]
    indexed_at: UtcDatetime | None


class KnowledgeSourceStatusResponse(BaseModel):
    source_id: uuid.UUID
    workspace_id: uuid.UUID
    root_path: str
    source_kind: Literal["markdown_directory", "markdown_file"]
    enabled: bool
    documents: list[KnowledgeDocumentStatusResponse]


class ProfileDraftRequest(BaseModel):
    workspace_id: uuid.UUID
    source_ids: list[uuid.UUID] = Field(min_length=1)


class ProfileDraftResponse(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    source_hash: str
    profile_json: dict[str, Any]
    status: Literal["draft", "confirmed", "rejected"]
    created_at: UtcDatetime
    confirmed_at: UtcDatetime | None


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _as_optional_utc(value: datetime | None) -> datetime | None:
    return _as_utc(value) if value is not None else None


def _draft_response(draft: ProfileDraftModel) -> ProfileDraftResponse:
    return ProfileDraftResponse(
        id=draft.id,
        workspace_id=draft.workspace_id,
        source_hash=draft.source_hash,
        profile_json=draft.profile_json,
        status=draft.status,
        created_at=_as_utc(draft.created_at),
        confirmed_at=_as_optional_utc(draft.confirmed_at),
    )


@router.post(
    "/sources/{source_id}/sync",
    operation_id="sync_knowledge_source",
    response_model=SyncResponse,
)
def sync_knowledge_source(
    source_id: uuid.UUID,
    session: Session = session_dependency,
) -> SyncResponse:
    if session.get(KnowledgeSourceModel, source_id) is None:
        raise HTTPException(status_code=404, detail="knowledge source not found")
    try:
        result = sync_source(session, source_id)
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return SyncResponse.from_result(source_id, result)


@router.get(
    "/sources/{source_id}/status",
    operation_id="get_knowledge_source_status",
    response_model=KnowledgeSourceStatusResponse,
)
def get_knowledge_source_status(
    source_id: uuid.UUID,
    session: Session = session_dependency,
) -> KnowledgeSourceStatusResponse:
    source = session.get(KnowledgeSourceModel, source_id)
    if source is None:
        raise HTTPException(status_code=404, detail="knowledge source not found")
    documents = list(
        session.scalars(
            select(KnowledgeDocumentModel)
            .where(KnowledgeDocumentModel.source_id == source_id)
            .order_by(KnowledgeDocumentModel.relative_path)
        )
    )
    return KnowledgeSourceStatusResponse(
        source_id=source.id,
        workspace_id=source.workspace_id,
        root_path=source.root_path,
        source_kind=source.source_kind,
        enabled=source.enabled,
        documents=[
            KnowledgeDocumentStatusResponse(
                relative_path=document.relative_path,
                absolute_path=document.absolute_path,
                content_hash=document.content_hash,
                byte_size=document.byte_size,
                modified_at=_as_utc(document.modified_at),
                status=document.status,
                indexed_at=_as_optional_utc(document.indexed_at),
            )
            for document in documents
        ],
    )


@router.post(
    "/profile/drafts",
    operation_id="create_profile_draft",
    response_model=ProfileDraftResponse,
)
def create_profile_draft(
    request: ProfileDraftRequest,
    session: Session = session_dependency,
) -> ProfileDraftResponse:
    try:
        draft = build_profile_draft(session, request.workspace_id, request.source_ids)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _draft_response(draft)


@router.post(
    "/profile/drafts/{draft_id}/confirm",
    operation_id="confirm_profile_draft",
    response_model=ProfileDraftResponse,
)
def confirm_profile_draft_route(
    draft_id: uuid.UUID,
    session: Session = session_dependency,
) -> ProfileDraftResponse:
    try:
        draft = confirm_profile_draft(session, draft_id)
    except StaleProfileDraftError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _draft_response(draft)
