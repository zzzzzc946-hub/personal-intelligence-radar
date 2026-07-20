import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from pir.core.contracts import ContentCandidate, ContentType
from pir.db import Base, build_engine, build_session_factory
from pir.db.models import RawPayloadModel, WorkspaceModel
from pir.platforms.models import PlatformObservationModel, PlatformSourceModel
from pir.platforms.repository import PlatformRepository

EXPECTED_TABLES = {
    "alembic_version",
    "budget_policies",
    "cost_ledger",
    "cost_reservations",
    "job_attempts",
    "job_checkpoints",
    "jobs",
    "knowledge_chunks",
    "knowledge_documents",
    "knowledge_fts",
    "knowledge_sources",
    "platform_observations",
    "platform_sources",
    "profile_drafts",
    "provider_capabilities",
    "provider_registrations",
    "public_events",
    "raw_payloads",
    "sidecar_health",
    "tool_calls",
    "trend_observations",
    "trend_sources",
    "workspaces",
}


def _application_tables(engine: object) -> set[str]:
    return {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }


def _foreign_keys(engine: object, table_name: str) -> set[tuple[str, str]]:
    return {
        (foreign_key["constrained_columns"][0], foreign_key["referred_table"])
        for foreign_key in inspect(engine).get_foreign_keys(table_name)
    }


def _unique_constraints(engine: object, table_name: str) -> set[tuple[str, ...]]:
    return {
        tuple(constraint["column_names"])
        for constraint in inspect(engine).get_unique_constraints(table_name)
    }


def test_platform_migration_round_trips_from_operations(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "platforms.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "0005_operations")
    assert "platform_sources" not in _application_tables(engine)
    assert "platform_observations" not in _application_tables(engine)

    command.upgrade(config, "0006_content_platforms")
    assert _application_tables(engine) == EXPECTED_TABLES
    assert ("workspace_id", "workspaces") in _foreign_keys(engine, "platform_sources")
    assert ("source_id", "platform_sources") in _foreign_keys(engine, "platform_observations")
    assert ("raw_payload_id", "raw_payloads") in _foreign_keys(engine, "platform_observations")
    assert (
        "workspace_id",
        "provider",
        "platform",
        "capability",
        "source_kind",
        "source_key",
    ) in _unique_constraints(engine, "platform_sources")
    assert ("source_id", "observation_hash") in _unique_constraints(engine, "platform_observations")
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0006_content_platforms"

    command.downgrade(config, "0005_operations")
    assert _application_tables(engine) == EXPECTED_TABLES - {
        "platform_sources",
        "platform_observations",
    }
    with engine.connect() as connection:
        downgraded_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert downgraded_revision == "0005_operations"

    command.upgrade(config, "0006_content_platforms")
    assert _application_tables(engine) == EXPECTED_TABLES
    with engine.connect() as connection:
        head_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert head_revision == "0006_content_platforms"


def test_platform_repository_round_trips_candidate_without_provider_fields(
    tmp_path: Path,
) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'platform-round-trip.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    repository = PlatformRepository()
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000401")
    source_id = uuid.UUID("00000000-0000-0000-0000-000000000402")
    raw_payload_id = uuid.UUID("00000000-0000-0000-0000-000000000403")
    observation_id: uuid.UUID
    observed_at = datetime(2026, 7, 20, 8, 30, tzinfo=UTC)
    candidate = ContentCandidate(
        platform_content_id="douyin-video-1",
        content_type=ContentType.VIDEO,
        title="Provider observation",
        author_external_id="douyin-account-1",
        published_at=observed_at,
        interaction_metrics={"likes": 12, "comments": 3},
        source_url="https://example.com/douyin-video-1",
        provider_fields={
            "cursor": "private-next-page",
            "comment_body": "private comment evidence",
        },
    )

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="platforms"))
        session.add(
            RawPayloadModel(
                id=raw_payload_id,
                provider="tikhub",
                storage_reference="raw/tikhub/douyin-video-1.json",
                payload_hash="a" * 64,
            )
        )
        session.flush()
        source = repository.add_source(
            session,
            PlatformSourceModel(
                id=source_id,
                workspace_id=workspace_id,
                provider="tikhub",
                platform="douyin",
                capability="content-detail",
                source_kind="account",
                source_key="douyin-account-1",
                config_json={"max_pages": 2},
            ),
        )
        observation = repository.add_observation(
            session,
            source_id=source.id,
            raw_payload_id=raw_payload_id,
            candidate=candidate,
            observation_hash="b" * 64,
            observed_at=observed_at,
        )
        observation_id = observation.id
        session.commit()

    with engine.connect() as connection:
        stored = connection.execute(
            text(
                "SELECT candidate_kind, external_id, candidate_json "
                "FROM platform_observations WHERE id = :id"
            ),
            {"id": observation_id.hex},
        ).one()
    candidate_json = json.loads(stored.candidate_json)
    assert stored.candidate_kind == "content"
    assert stored.external_id == "douyin-video-1"
    assert candidate_json["interaction_metrics"] == {"likes": 12, "comments": 3}
    assert "provider_fields" not in candidate_json
    assert "cursor" not in candidate_json
    assert "comment_body" not in candidate_json

    with session_factory() as session:
        loaded_source = repository.get_source(
            session,
            workspace_id=workspace_id,
            source_id=source_id,
        )
        loaded_observation = session.get(PlatformObservationModel, observation_id)
    assert loaded_source is not None
    assert loaded_source.id == source_id
    assert isinstance(loaded_source.id, uuid.UUID)
    assert loaded_source.enabled is True
    assert loaded_source.config_json == {"max_pages": 2}
    assert loaded_observation is not None
    assert loaded_observation.raw_payload_id == raw_payload_id
    assert isinstance(loaded_observation.raw_payload_id, uuid.UUID)
    assert loaded_observation.candidate_json == candidate_json


def test_platform_source_identity_is_unique(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'platform-source-unique.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000411")
    source_values = {
        "workspace_id": workspace_id,
        "provider": "tikhub",
        "platform": "douyin",
        "capability": "search",
        "source_kind": "search",
        "source_key": "ai-workflow",
    }

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="platforms"))
        session.add(PlatformSourceModel(**source_values))
        session.commit()

    with session_factory() as session:
        session.add(PlatformSourceModel(**source_values))
        with pytest.raises(IntegrityError):
            session.commit()


def test_platform_observation_hash_is_unique_per_source(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'platform-observation-unique.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000421")
    source_id = uuid.UUID("00000000-0000-0000-0000-000000000422")
    raw_payload_id = uuid.UUID("00000000-0000-0000-0000-000000000423")
    observation_values = {
        "source_id": source_id,
        "raw_payload_id": raw_payload_id,
        "candidate_kind": "account",
        "external_id": "douyin-account-1",
        "observation_hash": "c" * 64,
        "candidate_json": {
            "kind": "account",
            "platform_account_id": "douyin-account-1",
        },
    }

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="platforms"))
        session.add(
            RawPayloadModel(
                id=raw_payload_id,
                provider="tikhub",
                storage_reference="raw/tikhub/account-1.json",
                payload_hash="d" * 64,
            )
        )
        session.add(
            PlatformSourceModel(
                id=source_id,
                workspace_id=workspace_id,
                provider="tikhub",
                platform="douyin",
                capability="account-detail",
                source_kind="account",
                source_key="douyin-account-1",
            )
        )
        session.flush()
        session.add(PlatformObservationModel(**observation_values))
        session.commit()

    with session_factory() as session:
        session.add(PlatformObservationModel(**observation_values))
        with pytest.raises(IntegrityError):
            session.commit()


@pytest.mark.parametrize(
    "model",
    [
        PlatformSourceModel(
            workspace_id=uuid.UUID("00000000-0000-0000-0000-000000000431"),
            provider="tikhub",
            platform="douyin",
            capability="search",
            source_kind="search",
            source_key="missing-workspace",
        ),
        PlatformObservationModel(
            source_id=uuid.UUID("00000000-0000-0000-0000-000000000432"),
            raw_payload_id=uuid.UUID("00000000-0000-0000-0000-000000000433"),
            candidate_kind="content",
            external_id="missing-parents",
            observation_hash="e" * 64,
            candidate_json={"kind": "content"},
        ),
    ],
)
def test_platform_models_reject_missing_foreign_keys(tmp_path: Path, model: object) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / f'platform-foreign-key-{uuid.uuid4()}.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    with session_factory() as session:
        session.add(model)
        with pytest.raises(IntegrityError):
            session.commit()
