from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_public_trends_migration_round_trips_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "public-trends.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)
    expected_tables = {
        "alembic_version",
        "workspaces",
        "raw_payloads",
        "tool_calls",
        "cost_ledger",
        "jobs",
        "knowledge_sources",
        "knowledge_documents",
        "knowledge_chunks",
        "knowledge_fts",
        "profile_drafts",
        "trend_sources",
        "trend_observations",
        "public_events",
        "sidecar_health",
    }

    command.upgrade(config, "0003_public_trends")

    application_tables = {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }
    assert application_tables == expected_tables

    command.downgrade(config, "0002_knowledge_profile")

    downgraded_tables = {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }
    assert downgraded_tables == expected_tables - {
        "trend_sources",
        "trend_observations",
        "public_events",
        "sidecar_health",
    }

    command.upgrade(config, "0003_public_trends")

    reupgraded_tables = {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }
    assert reupgraded_tables == expected_tables
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0003_public_trends"
