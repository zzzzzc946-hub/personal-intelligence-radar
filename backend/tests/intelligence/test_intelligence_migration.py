import uuid
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import WorkspaceModel
from pir.intelligence.models import RelevanceScoreModel
from pir.knowledge.models import ProfileDraftModel

INTELLIGENCE_TABLES = {
    "canonical_accounts",
    "canonical_contents",
    "evidence_links",
    "feedback_records",
    "field_conflicts",
    "intelligence_events",
    "relevance_scores",
}

EXPECTED_TABLES = {
    "alembic_version",
    "budget_policies",
    "canonical_accounts",
    "canonical_contents",
    "cost_ledger",
    "cost_reservations",
    "evidence_links",
    "feedback_records",
    "field_conflicts",
    "intelligence_events",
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
    "relevance_scores",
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


def _foreign_keys(engine: object, table_name: str) -> set[tuple[tuple[str, ...], str]]:
    return {
        (tuple(foreign_key["constrained_columns"]), foreign_key["referred_table"])
        for foreign_key in inspect(engine).get_foreign_keys(table_name)
    }


def _named_uniques(engine: object, table_name: str) -> dict[str, tuple[str, ...]]:
    return {
        str(constraint["name"]): tuple(constraint["column_names"])
        for constraint in inspect(engine).get_unique_constraints(table_name)
    }


def test_intelligence_migration_round_trips_from_content_platforms(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "intelligence.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "0006_content_platforms")
    assert not INTELLIGENCE_TABLES.intersection(_application_tables(engine))

    command.upgrade(config, "0007_intelligence_resolution")
    assert _application_tables(engine) == EXPECTED_TABLES
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0007_intelligence_resolution"

    workspace_tables = INTELLIGENCE_TABLES - {"evidence_links"}
    for table_name in workspace_tables:
        assert (("workspace_id",), "workspaces") in _foreign_keys(engine, table_name)
    assert (("workspace_id",), "workspaces") in _foreign_keys(engine, "evidence_links")
    assert (("raw_payload_id",), "raw_payloads") in _foreign_keys(engine, "evidence_links")
    assert (("profile_draft_id",), "profile_drafts") in _foreign_keys(engine, "relevance_scores")
    assert (("author_id",), "canonical_accounts") in _foreign_keys(engine, "canonical_contents")

    assert _named_uniques(engine, "canonical_accounts") == {
        "uq_canonical_accounts_identity": ("workspace_id", "platform", "canonical_key")
    }
    assert _named_uniques(engine, "canonical_contents") == {
        "uq_canonical_contents_identity": ("workspace_id", "platform", "canonical_key")
    }
    assert _named_uniques(engine, "intelligence_events") == {
        "uq_intelligence_events_identity": ("workspace_id", "canonical_key")
    }
    assert _named_uniques(engine, "evidence_links") == {
        "uq_evidence_links_identity": (
            "workspace_id",
            "entity_kind",
            "entity_id",
            "provider",
            "raw_payload_id",
            "candidate_kind",
            "source_external_id",
        )
    }
    assert _named_uniques(engine, "relevance_scores") == {
        "uq_relevance_scores_identity": (
            "workspace_id",
            "entity_kind",
            "entity_id",
            "profile_draft_id",
            "rules_version",
        )
    }
    assert _named_uniques(engine, "feedback_records") == {
        "uq_feedback_records_idempotency": ("workspace_id", "idempotency_key")
    }

    command.downgrade(config, "0006_content_platforms")
    assert _application_tables(engine) == EXPECTED_TABLES - INTELLIGENCE_TABLES
    command.upgrade(config, "head")
    assert _application_tables(engine) == EXPECTED_TABLES
    with engine.connect() as connection:
        head_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert head_revision == "0007_intelligence_resolution"


def test_relevance_score_decimal_round_trip(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'score.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000601")
    profile_id = uuid.UUID("00000000-0000-0000-0000-000000000602")
    score_id = uuid.UUID("00000000-0000-0000-0000-000000000603")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="intelligence"))
        session.add(
            ProfileDraftModel(
                id=profile_id,
                workspace_id=workspace_id,
                source_hash="a" * 64,
                profile_json={},
                status="confirmed",
            )
        )
        session.flush()
        session.add(
            RelevanceScoreModel(
                id=score_id,
                workspace_id=workspace_id,
                entity_kind="event",
                entity_id=uuid.UUID("00000000-0000-0000-0000-000000000604"),
                profile_draft_id=profile_id,
                score=Decimal("87.35"),
                components_json={"keyword_title": "25.00"},
                rules_version="phase0-v1",
            )
        )
        session.commit()

    with session_factory() as session:
        stored = session.get(RelevanceScoreModel, score_id)

    assert stored is not None
    assert stored.score == Decimal("87.35")
    assert isinstance(stored.score, Decimal)
