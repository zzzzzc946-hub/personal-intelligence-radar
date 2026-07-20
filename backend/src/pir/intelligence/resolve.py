import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from pir.core.contracts import (
    AccountCandidate,
    ContentCandidate,
    EventCandidate,
    ProviderResult,
)
from pir.db.models.operations import RawPayloadModel
from pir.intelligence.identity import account_key, content_key, event_key
from pir.intelligence.models import (
    CanonicalAccountModel,
    CanonicalContentModel,
    EvidenceLinkModel,
    FieldConflictModel,
    IntelligenceEventModel,
)
from pir.intelligence.normalize import NormalizedCandidate, identity_text, normalize_candidate

CanonicalModel = CanonicalAccountModel | CanonicalContentModel | IntelligenceEventModel
EntityKind = Literal["account", "content", "event"]


@dataclass(frozen=True, slots=True)
class ResolutionResult:
    created_count: int = 0
    evidence_created_count: int = 0
    duplicate_evidence_count: int = 0
    conflict_count: int = 0
    entity_ids: tuple[uuid.UUID, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class ResolutionInput:
    result: ProviderResult
    raw_payload_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class ResolutionFailure:
    provider: str
    raw_payload_id: uuid.UUID
    error: str


@dataclass(frozen=True, slots=True)
class BatchResolutionResult:
    status: Literal["success", "partial", "failure"]
    results: tuple[ResolutionResult, ...]
    failures: tuple[ResolutionFailure, ...]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _get_or_create(
    session: Session,
    statement: Select[Any],
    model: CanonicalModel,
) -> tuple[CanonicalModel, bool]:
    existing = session.scalar(statement)
    if existing is not None:
        return existing, False
    try:
        with session.begin_nested():
            session.add(model)
            session.flush()
        return model, True
    except IntegrityError:
        existing = session.scalar(statement)
        if existing is None:
            raise
        return existing, False


def _canonical_entity(
    session: Session,
    workspace_id: uuid.UUID,
    result: ProviderResult,
    candidate: AccountCandidate | ContentCandidate | EventCandidate,
    normalized: NormalizedCandidate,
) -> tuple[CanonicalModel, EntityKind, bool]:
    seen_at = (
        candidate.observed_at
        if isinstance(candidate, EventCandidate)
        else result.envelope.collected_at
    )
    if isinstance(candidate, AccountCandidate):
        key = account_key(candidate, result.envelope.platform)
        platform = identity_text(result.envelope.platform)
        account_statement = select(CanonicalAccountModel).where(
            CanonicalAccountModel.workspace_id == workspace_id,
            CanonicalAccountModel.platform == platform,
            CanonicalAccountModel.canonical_key == key,
        )
        entity, created = _get_or_create(
            session,
            account_statement,
            CanonicalAccountModel(
                workspace_id=workspace_id,
                platform=platform,
                canonical_key=key,
                first_seen_at=seen_at,
                last_seen_at=seen_at,
                **normalized.canonical_fields,
            ),
        )
        return entity, "account", created
    if isinstance(candidate, ContentCandidate):
        key = content_key(candidate, result.envelope.platform)
        platform = identity_text(result.envelope.platform)
        content_statement = select(CanonicalContentModel).where(
            CanonicalContentModel.workspace_id == workspace_id,
            CanonicalContentModel.platform == platform,
            CanonicalContentModel.canonical_key == key,
        )
        entity, created = _get_or_create(
            session,
            content_statement,
            CanonicalContentModel(
                workspace_id=workspace_id,
                platform=platform,
                canonical_key=key,
                author_id=None,
                first_seen_at=seen_at,
                last_seen_at=seen_at,
                **normalized.canonical_fields,
            ),
        )
        return entity, "content", created
    key = event_key(candidate)
    event_statement = select(IntelligenceEventModel).where(
        IntelligenceEventModel.workspace_id == workspace_id,
        IntelligenceEventModel.canonical_key == key,
    )
    entity, created = _get_or_create(
        session,
        event_statement,
        IntelligenceEventModel(
            workspace_id=workspace_id,
            canonical_key=key,
            first_seen_at=seen_at,
            last_seen_at=seen_at,
            **normalized.canonical_fields,
        ),
    )
    return entity, "event", created


def _source_external_id(
    candidate: AccountCandidate | ContentCandidate | EventCandidate,
    entity: CanonicalModel,
) -> str:
    if isinstance(candidate, AccountCandidate):
        return candidate.platform_account_id
    if isinstance(candidate, ContentCandidate):
        return candidate.platform_content_id
    return candidate.external_id or entity.canonical_key


def _add_evidence(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    result: ProviderResult,
    raw_payload_id: uuid.UUID,
    candidate: AccountCandidate | ContentCandidate | EventCandidate,
    entity: CanonicalModel,
    entity_kind: EntityKind,
    normalized: NormalizedCandidate,
) -> tuple[EvidenceLinkModel, bool]:
    source_external_id = _source_external_id(candidate, entity)
    statement = select(EvidenceLinkModel).where(
        EvidenceLinkModel.workspace_id == workspace_id,
        EvidenceLinkModel.entity_kind == entity_kind,
        EvidenceLinkModel.entity_id == entity.id,
        EvidenceLinkModel.provider == result.envelope.provider,
        EvidenceLinkModel.raw_payload_id == raw_payload_id,
        EvidenceLinkModel.candidate_kind == candidate.kind.value,
        EvidenceLinkModel.source_external_id == source_external_id,
    )
    existing = session.scalar(statement)
    if existing is not None:
        return existing, False
    observed_at = (
        candidate.observed_at
        if isinstance(candidate, EventCandidate)
        else result.envelope.collected_at
    )
    evidence = EvidenceLinkModel(
        workspace_id=workspace_id,
        entity_kind=entity_kind,
        entity_id=entity.id,
        provider=result.envelope.provider,
        raw_payload_id=raw_payload_id,
        candidate_kind=candidate.kind.value,
        source_external_id=source_external_id,
        observed_at=observed_at,
        field_values_json=normalized.evidence_fields,
    )
    try:
        with session.begin_nested():
            session.add(evidence)
            session.flush()
        return evidence, True
    except IntegrityError:
        existing = session.scalar(statement)
        if existing is None:
            raise
        return existing, False


def _conflict_entry(evidence: EvidenceLinkModel, value: Any) -> dict[str, Any]:
    return {
        "provider": evidence.provider,
        "raw_payload_id": str(evidence.raw_payload_id),
        "value": value,
    }


def _merge_fields(
    session: Session,
    *,
    workspace_id: uuid.UUID,
    entity: CanonicalModel,
    entity_kind: EntityKind,
    canonical_fields: dict[str, Any],
) -> int:
    conflicts_changed = 0
    for field_name, incoming_value in canonical_fields.items():
        current_value = getattr(entity, field_name)
        if incoming_value is None or incoming_value == "":
            continue
        if current_value is None or current_value == "":
            setattr(entity, field_name, incoming_value)
            continue
        if current_value == incoming_value:
            continue

        conflict = session.scalar(
            select(FieldConflictModel).where(
                FieldConflictModel.workspace_id == workspace_id,
                FieldConflictModel.entity_kind == entity_kind,
                FieldConflictModel.entity_id == entity.id,
                FieldConflictModel.field_name == field_name,
                FieldConflictModel.resolved_at.is_(None),
            )
        )
        evidence = list(
            session.scalars(
                select(EvidenceLinkModel).where(
                    EvidenceLinkModel.workspace_id == workspace_id,
                    EvidenceLinkModel.entity_kind == entity_kind,
                    EvidenceLinkModel.entity_id == entity.id,
                )
            )
        )
        entries: list[dict[str, Any]] = []
        for item in evidence:
            value = item.field_values_json.get(field_name)
            if value is not None and value != "":
                entry = _conflict_entry(item, value)
                if entry not in entries:
                    entries.append(entry)
        if conflict is None:
            session.add(
                FieldConflictModel(
                    workspace_id=workspace_id,
                    entity_kind=entity_kind,
                    entity_id=entity.id,
                    field_name=field_name,
                    values_json=entries,
                )
            )
            conflicts_changed += 1
        elif conflict.values_json != entries:
            conflict.values_json = entries
            conflicts_changed += 1
    return conflicts_changed


def resolve_provider_result(
    session: Session,
    workspace_id: uuid.UUID,
    result: ProviderResult,
    raw_payload_id: uuid.UUID,
) -> ResolutionResult:
    raw_payload = session.get(RawPayloadModel, raw_payload_id)
    if raw_payload is None:
        raise ValueError("raw payload not found")
    if raw_payload.provider != result.envelope.provider:
        raise ValueError("raw payload provider does not match provider result")

    created_count = 0
    evidence_created_count = 0
    duplicate_evidence_count = 0
    conflict_count = 0
    entity_ids: list[uuid.UUID] = []
    try:
        for candidate in result.candidates:
            normalized = normalize_candidate(candidate)
            entity, entity_kind, created = _canonical_entity(
                session, workspace_id, result, candidate, normalized
            )
            entity_ids.append(entity.id)
            created_count += int(created)
            _, evidence_created = _add_evidence(
                session,
                workspace_id=workspace_id,
                result=result,
                raw_payload_id=raw_payload_id,
                candidate=candidate,
                entity=entity,
                entity_kind=entity_kind,
                normalized=normalized,
            )
            evidence_created_count += int(evidence_created)
            duplicate_evidence_count += int(not evidence_created)
            if evidence_created and not created:
                conflict_count += _merge_fields(
                    session,
                    workspace_id=workspace_id,
                    entity=entity,
                    entity_kind=entity_kind,
                    canonical_fields=normalized.canonical_fields,
                )
            seen_at = (
                candidate.observed_at
                if isinstance(candidate, EventCandidate)
                else result.envelope.collected_at
            )
            if _as_utc(seen_at) > _as_utc(entity.last_seen_at):
                entity.last_seen_at = seen_at
        session.commit()
    except Exception:
        session.rollback()
        raise
    return ResolutionResult(
        created_count=created_count,
        evidence_created_count=evidence_created_count,
        duplicate_evidence_count=duplicate_evidence_count,
        conflict_count=conflict_count,
        entity_ids=tuple(entity_ids),
    )


def resolve_provider_results(
    session: Session,
    workspace_id: uuid.UUID,
    inputs: tuple[ResolutionInput, ...],
) -> BatchResolutionResult:
    results: list[ResolutionResult] = []
    failures: list[ResolutionFailure] = []
    for item in inputs:
        try:
            results.append(
                resolve_provider_result(
                    session,
                    workspace_id,
                    item.result,
                    item.raw_payload_id,
                )
            )
        except ValueError as exc:
            session.rollback()
            failures.append(
                ResolutionFailure(
                    provider=item.result.envelope.provider,
                    raw_payload_id=item.raw_payload_id,
                    error=str(exc),
                )
            )
    if not failures:
        status: Literal["success", "partial", "failure"] = "success"
    elif results:
        status = "partial"
    else:
        status = "failure"
    return BatchResolutionResult(
        status=status,
        results=tuple(results),
        failures=tuple(failures),
    )
