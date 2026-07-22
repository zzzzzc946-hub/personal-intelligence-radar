import re
import uuid
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.knowledge.models import (
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeSourceModel,
    ProfileDraftModel,
)

PROFILE_FIELDS = ("industry", "audience", "goals", "keywords", "exclusions")
PROFILE_FIELD_ALIASES = {
    "industry": frozenset({"industry", "行业"}),
    "audience": frozenset({"audience", "受众"}),
    "goals": frozenset({"goals", "目标"}),
    "keywords": frozenset({"keywords", "关键词"}),
    "exclusions": frozenset({"exclusions", "排除项"}),
}
LIST_PREFIX_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s*")


class StaleProfileDraftError(RuntimeError):
    """Raised when a draft's indexed sources changed before confirmation."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _source_hash(session: Session, source_ids: list[uuid.UUID]) -> str:
    documents = list(
        session.scalars(
            select(KnowledgeDocumentModel).where(KnowledgeDocumentModel.source_id.in_(source_ids))
        )
    )
    parts = [f"source:{source_id}" for source_id in sorted(source_ids, key=str)]
    parts.extend(
        f"{document.source_id}:{document.relative_path}:{document.status}:{document.content_hash}"
        for document in sorted(
            documents,
            key=lambda item: (str(item.source_id), item.relative_path),
        )
    )
    return sha256("\n".join(parts).encode("utf-8")).hexdigest()


def _normalize_values(content: str) -> list[str]:
    values: list[str] = []
    for line in content.splitlines():
        normalized_line = LIST_PREFIX_RE.sub("", line).strip()
        if not normalized_line:
            continue
        for value in re.split(r"[,;\uFF0C\uFF1B]", normalized_line):
            cleaned = value.strip()
            if cleaned and cleaned.casefold() not in {item.casefold() for item in values}:
                values.append(cleaned)
    return values


def _source_ids_for_draft(draft: ProfileDraftModel) -> list[uuid.UUID]:
    raw_source_ids = draft.profile_json.get("source_ids", [])
    if not isinstance(raw_source_ids, list):
        raise ValueError("profile draft source_ids are invalid")
    return [uuid.UUID(str(source_id)) for source_id in raw_source_ids]


def _profile_field_for_heading(heading_path: str) -> str:
    for part in heading_path.split(" > "):
        normalized = part.strip().casefold()
        for field, aliases in PROFILE_FIELD_ALIASES.items():
            if normalized in aliases:
                return field
    return ""


def _validate_sources(
    session: Session,
    workspace_id: uuid.UUID,
    source_ids: list[uuid.UUID],
) -> None:
    unique_source_ids = set(source_ids)
    if not source_ids or len(unique_source_ids) != len(source_ids):
        raise ValueError("source_ids must contain at least one unique source")
    sources = list(
        session.scalars(
            select(KnowledgeSourceModel).where(
                KnowledgeSourceModel.id.in_(unique_source_ids),
                KnowledgeSourceModel.workspace_id == workspace_id,
            )
        )
    )
    if len(sources) != len(unique_source_ids):
        raise ValueError("one or more knowledge sources are not in the workspace")


def build_profile_draft(
    session: Session,
    workspace_id: uuid.UUID,
    source_ids: list[uuid.UUID],
) -> ProfileDraftModel:
    _validate_sources(session, workspace_id, source_ids)
    profile: dict[str, Any] = {field: [] for field in PROFILE_FIELDS}
    profile["source_ids"] = [str(source_id) for source_id in source_ids]
    evidence: list[dict[str, str]] = []

    rows = session.execute(
        select(KnowledgeChunkModel, KnowledgeDocumentModel)
        .join(
            KnowledgeDocumentModel,
            KnowledgeDocumentModel.id == KnowledgeChunkModel.document_id,
        )
        .where(
            KnowledgeDocumentModel.source_id.in_(source_ids),
            KnowledgeDocumentModel.status == "indexed",
        )
        .order_by(
            KnowledgeDocumentModel.relative_path,
            KnowledgeChunkModel.ordinal,
        )
    ).all()
    for chunk, document in rows:
        section = _profile_field_for_heading(chunk.heading_path)
        if section not in PROFILE_FIELDS:
            continue
        profile[section].extend(_normalize_values(chunk.content))
        evidence_item = {
            "relative_path": document.relative_path,
            "heading_path": chunk.heading_path,
        }
        if evidence_item not in evidence:
            evidence.append(evidence_item)

    for field in PROFILE_FIELDS:
        values: list[str] = profile[field]
        profile[field] = _deduplicate(values)
    profile["evidence"] = evidence

    draft = ProfileDraftModel(
        workspace_id=workspace_id,
        source_hash=_source_hash(session, source_ids),
        profile_json=profile,
        status="draft",
    )
    session.add(draft)
    session.commit()
    return draft


def _deduplicate(values: list[str]) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        key = value.casefold()
        if key not in seen:
            result.append(value)
            seen.add(key)
    return result


def confirm_profile_draft(
    session: Session,
    draft_id: uuid.UUID,
) -> ProfileDraftModel:
    draft = session.get(ProfileDraftModel, draft_id)
    if draft is None:
        raise ValueError(f"profile draft not found: {draft_id}")

    source_ids = _source_ids_for_draft(draft)
    if _source_hash(session, source_ids) != draft.source_hash:
        raise StaleProfileDraftError("profile draft source hash no longer matches indexed sources")

    draft.status = "confirmed"
    draft.confirmed_at = _utc_now()
    session.commit()
    return draft
