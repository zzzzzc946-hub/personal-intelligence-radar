import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.core.contracts import AccountCandidate, Candidate, ContentCandidate, EventCandidate
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel


def _external_id(candidate: Candidate) -> str | None:
    if isinstance(candidate, ContentCandidate):
        return candidate.platform_content_id
    if isinstance(candidate, AccountCandidate):
        return candidate.platform_account_id
    if isinstance(candidate, EventCandidate):
        return candidate.external_id
    raise TypeError("unsupported candidate type")


class PlatformRepository:
    def add_source(self, session: Session, source: PlatformSourceModel) -> PlatformSourceModel:
        session.add(source)
        session.flush()
        return source

    def get_source(
        self,
        session: Session,
        *,
        workspace_id: uuid.UUID,
        source_id: uuid.UUID,
    ) -> PlatformSourceModel | None:
        return session.scalar(
            select(PlatformSourceModel).where(
                PlatformSourceModel.id == source_id,
                PlatformSourceModel.workspace_id == workspace_id,
            )
        )

    def add_observation(
        self,
        session: Session,
        *,
        source_id: uuid.UUID,
        raw_payload_id: uuid.UUID,
        candidate: Candidate,
        observation_hash: str,
        observed_at: datetime,
    ) -> PlatformObservationModel:
        candidate_json = candidate.model_dump(mode="json", exclude={"provider_fields"})
        observation = PlatformObservationModel(
            source_id=source_id,
            raw_payload_id=raw_payload_id,
            candidate_kind=candidate.kind.value,
            external_id=_external_id(candidate),
            observation_hash=observation_hash,
            observed_at=observed_at,
            candidate_json=candidate_json,
        )
        session.add(observation)
        session.flush()
        return observation
