import uuid
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select

from pir.core.contracts import EventCandidate, ProviderEnvelope, ProviderResult
from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.trends.ingest import ingest_trend_result
from pir.trends.models import TrendObservationModel, TrendSourceModel
from pir.trends.ranking import rank_history


def provider_result(
    workspace_id: uuid.UUID,
    *,
    rank: int,
    observed_at: datetime,
    raw_reference: str,
    observation_hash: str,
) -> ProviderResult:
    return ProviderResult(
        envelope=ProviderEnvelope(
            provider="newsnow",
            platform="newsnow",
            capability="public-news",
            schema_version="newsnow-v1",
            collected_at=observed_at,
            parameters_summary={
                "source_key": "global",
                "workspace_id": str(workspace_id),
            },
            raw_payload_reference=raw_reference,
        ),
        candidates=[
            EventCandidate(
                external_id="news-001",
                title="Public signal",
                source_url="https://example.com/news-001",
                observed_at=observed_at,
                provider_fields={
                    "source_rank": rank,
                    "observation_hash": observation_hash,
                },
            )
        ],
    )


def test_ingest_is_idempotent_but_records_rank_changes(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'ingest.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    session = build_session_factory(engine)()
    workspace = WorkspaceModel(name="Trend workspace")
    session.add(workspace)
    session.flush()
    source = TrendSourceModel(
        workspace_id=workspace.id,
        provider="newsnow",
        source_key="global",
        source_kind="newsnow",
    )
    session.add(source)
    session.commit()

    first = provider_result(
        workspace.id,
        rank=1,
        observed_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
        raw_reference="newsnow://global/1",
        observation_hash="hash-1",
    )
    duplicate = provider_result(
        workspace.id,
        rank=1,
        observed_at=datetime(2026, 7, 18, 8, 0, tzinfo=UTC),
        raw_reference="newsnow://global/1",
        observation_hash="hash-1",
    )
    rank_changed = provider_result(
        workspace.id,
        rank=3,
        observed_at=datetime(2026, 7, 18, 9, 0, tzinfo=UTC),
        raw_reference="newsnow://global/2",
        observation_hash="hash-2",
    )

    first_summary = ingest_trend_result(session, first)
    duplicate_summary = ingest_trend_result(session, duplicate)
    changed_summary = ingest_trend_result(session, rank_changed)

    observations = list(
        session.scalars(
            select(TrendObservationModel).where(TrendObservationModel.trend_source_id == source.id)
        )
    )
    assert first_summary.inserted_count == 1
    assert duplicate_summary.duplicate_count == 1
    assert changed_summary.inserted_count == 1
    assert len(observations) == 2
    assert {observation.source_item_id for observation in observations} == {"news-001"}
    assert all(observation.raw_payload_id is not None for observation in observations)
    assert [point.rank for point in rank_history(session, source.id)] == [3, 1]
