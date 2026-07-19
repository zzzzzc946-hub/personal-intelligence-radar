import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from pir.trends.models import TrendObservationModel


@dataclass(frozen=True, slots=True)
class RankPoint:
    observed_at: datetime
    rank: int | None
    source_item_id: str | None
    title: str
    observation_hash: str


def rank_history(
    session: Session,
    source_id: uuid.UUID,
    limit: int = 100,
) -> list[RankPoint]:
    observations = list(
        session.scalars(
            select(TrendObservationModel)
            .where(TrendObservationModel.trend_source_id == source_id)
            .order_by(
                TrendObservationModel.observed_at.desc(),
                TrendObservationModel.id.desc(),
            )
            .limit(limit)
        )
    )
    return [
        RankPoint(
            observed_at=observation.observed_at,
            rank=observation.rank,
            source_item_id=observation.source_item_id,
            title=observation.title,
            observation_hash=observation.observation_hash,
        )
        for observation in observations
    ]
