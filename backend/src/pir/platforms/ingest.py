import hashlib
import json
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.core.contracts import AccountCandidate, ContentCandidate, ProviderResult
from pir.db.models.operations import RawPayloadModel
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel
from pir.platforms.repository import PlatformRepository


@dataclass(frozen=True, slots=True)
class PlatformIngestSummary:
    raw_payload_id: uuid.UUID
    inserted_count: int = 0
    duplicate_count: int = 0
    warning_count: int = 0


def _json_hash(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _candidate_json(candidate: ContentCandidate | AccountCandidate) -> dict[str, object]:
    return candidate.model_dump(mode="json", exclude={"provider_fields"})


def _external_id(candidate: ContentCandidate | AccountCandidate) -> str:
    if isinstance(candidate, ContentCandidate):
        return candidate.platform_content_id
    return candidate.platform_account_id


def _validate_result(
    source: PlatformSourceModel,
    result: ProviderResult,
) -> list[ContentCandidate | AccountCandidate]:
    envelope = result.envelope
    if (
        envelope.provider != source.provider
        or envelope.platform != source.platform
        or envelope.capability != source.capability
    ):
        raise ValueError("provider result does not match source")
    candidates: list[ContentCandidate | AccountCandidate] = []
    for candidate in result.candidates:
        if not isinstance(candidate, (ContentCandidate, AccountCandidate)):
            raise ValueError("platform observations require content or account candidates")
        candidates.append(candidate)
    return candidates


def _get_or_create_raw_payload(
    session: Session,
    source: PlatformSourceModel,
    result: ProviderResult,
) -> RawPayloadModel:
    storage_reference = result.envelope.raw_payload_reference
    payload_hash = _json_hash(result.model_dump(mode="json", exclude_none=False))
    existing = session.scalar(
        select(RawPayloadModel).where(RawPayloadModel.storage_reference == storage_reference)
    )
    if existing is not None:
        if existing.provider != result.envelope.provider or existing.payload_hash != payload_hash:
            raise ValueError("raw payload reference does not match existing payload")
        return existing
    raw_payload = RawPayloadModel(
        provider=result.envelope.provider,
        request_id=result.envelope.request_id,
        storage_reference=storage_reference,
        payload_hash=payload_hash,
        summary={
            "source_id": str(source.id),
            "candidate_count": len(result.candidates),
            "warning_count": len(result.warnings),
        },
    )
    session.add(raw_payload)
    session.flush()
    return raw_payload


def ingest_platform_result(
    session: Session,
    source_id: uuid.UUID,
    result: ProviderResult,
) -> PlatformIngestSummary:
    source = session.get(PlatformSourceModel, source_id)
    if source is None:
        raise ValueError("platform source not found")
    candidates = _validate_result(source, result)
    repository = PlatformRepository()
    inserted_count = 0
    duplicate_count = 0

    try:
        raw_payload = _get_or_create_raw_payload(session, source, result)
        for candidate in candidates:
            candidate_json = _candidate_json(candidate)
            observation_hash = _json_hash(candidate_json)
            existing = session.scalar(
                select(PlatformObservationModel.id).where(
                    PlatformObservationModel.source_id == source.id,
                    PlatformObservationModel.observation_hash == observation_hash,
                )
            )
            if existing is not None:
                duplicate_count += 1
                continue
            repository.add_observation(
                session,
                source_id=source.id,
                raw_payload_id=raw_payload.id,
                candidate=candidate,
                observation_hash=observation_hash,
                observed_at=result.envelope.collected_at,
            )
            inserted_count += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return PlatformIngestSummary(
        raw_payload_id=raw_payload.id,
        inserted_count=inserted_count,
        duplicate_count=duplicate_count,
        warning_count=len(result.warnings),
    )
