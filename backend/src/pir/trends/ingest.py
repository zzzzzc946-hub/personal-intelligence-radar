import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.core.contracts import EventCandidate, ProviderResult
from pir.db.models.operations import RawPayloadModel
from pir.trends.models import TrendObservationModel, TrendSourceModel


@dataclass(frozen=True, slots=True)
class IngestSummary:
    inserted_count: int = 0
    duplicate_count: int = 0
    warning_count: int = 0


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _payload_hash(result: ProviderResult) -> str:
    encoded = json.dumps(
        result.model_dump(mode="json", exclude_none=False),
        ensure_ascii=True,
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _source_key(result: ProviderResult) -> str:
    value = result.envelope.parameters_summary.get("source_key")
    if not isinstance(value, str) or not value:
        raise ValueError("provider result source_key is required")
    return value


def _workspace_id(result: ProviderResult) -> uuid.UUID | None:
    value = result.envelope.parameters_summary.get("workspace_id")
    if value is None:
        return None
    try:
        return uuid.UUID(str(value))
    except (ValueError, AttributeError) as exc:
        raise ValueError("provider result workspace_id is invalid") from exc


def _find_source(session: Session, result: ProviderResult) -> TrendSourceModel:
    statement = select(TrendSourceModel).where(
        TrendSourceModel.provider == result.envelope.provider,
        TrendSourceModel.source_key == _source_key(result),
    )
    workspace_id = _workspace_id(result)
    if workspace_id is not None:
        statement = statement.where(TrendSourceModel.workspace_id == workspace_id)
    sources = list(session.scalars(statement))
    if len(sources) != 1:
        raise ValueError("provider result does not resolve to exactly one trend source")
    return sources[0]


def _get_or_create_raw_payload(session: Session, result: ProviderResult) -> RawPayloadModel:
    storage_reference = result.envelope.raw_payload_reference
    raw_payload = session.scalar(
        select(RawPayloadModel).where(RawPayloadModel.storage_reference == storage_reference)
    )
    if raw_payload is not None:
        return raw_payload
    raw_payload = RawPayloadModel(
        provider=result.envelope.provider,
        request_id=result.envelope.request_id,
        storage_reference=storage_reference,
        payload_hash=_payload_hash(result),
        summary={
            "source_key": _source_key(result),
            "candidate_count": len(result.candidates),
            "warning_count": len(result.warnings),
        },
    )
    session.add(raw_payload)
    session.flush()
    return raw_payload


def _observation_hash(candidate: EventCandidate) -> str:
    provider_hash = candidate.provider_fields.get("observation_hash")
    if isinstance(provider_hash, str) and provider_hash:
        return provider_hash
    payload = {
        "external_id": candidate.external_id,
        "title": candidate.title,
        "source_url": candidate.source_url,
        "observed_at": candidate.observed_at.isoformat(),
    }
    encoded = json.dumps(payload, ensure_ascii=True, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _source_item_id(candidate: EventCandidate, observation_hash: str) -> str:
    return candidate.external_id or observation_hash


def _rank(candidate: EventCandidate) -> int | None:
    value = candidate.provider_fields.get("source_rank")
    if value is None:
        return None
    if not isinstance(value, int):
        raise ValueError("candidate source_rank must be an integer")
    return value


def _is_duplicate(
    existing: TrendObservationModel,
    *,
    observed_at: datetime,
    rank: int | None,
    observation_hash: str,
) -> bool:
    return (
        _as_utc(existing.observed_at) == _as_utc(observed_at)
        and existing.rank == rank
        and existing.observation_hash == observation_hash
    )


def ingest_trend_result(session: Session, result: ProviderResult) -> IngestSummary:
    source = _find_source(session, result)
    raw_payload = _get_or_create_raw_payload(session, result)
    inserted_count = 0
    duplicate_count = 0

    try:
        for candidate in result.candidates:
            if not isinstance(candidate, EventCandidate):
                continue
            observation_hash = _observation_hash(candidate)
            source_item_id = _source_item_id(candidate, observation_hash)
            rank = _rank(candidate)
            existing_observations = list(
                session.scalars(
                    select(TrendObservationModel).where(
                        TrendObservationModel.trend_source_id == source.id,
                        TrendObservationModel.source_item_id == source_item_id,
                    )
                )
            )
            if any(
                _is_duplicate(
                    existing,
                    observed_at=candidate.observed_at,
                    rank=rank,
                    observation_hash=observation_hash,
                )
                for existing in existing_observations
            ):
                duplicate_count += 1
                continue
            session.add(
                TrendObservationModel(
                    trend_source_id=source.id,
                    observed_at=candidate.observed_at,
                    rank=rank,
                    title=candidate.title,
                    url=candidate.source_url,
                    source_item_id=source_item_id,
                    raw_payload_id=raw_payload.id,
                    observation_hash=observation_hash,
                )
            )
            inserted_count += 1
        session.commit()
    except Exception:
        session.rollback()
        raise
    return IngestSummary(
        inserted_count=inserted_count,
        duplicate_count=duplicate_count,
        warning_count=len(result.warnings),
    )
