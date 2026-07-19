from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_knowledge_profile_migration_round_trips_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "knowledge.db"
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
    }

    command.upgrade(config, "0002_knowledge_profile")

    application_tables = {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }
    assert application_tables == expected_tables

    inspector = inspect(engine)
    knowledge_source_foreign_keys = {
        (foreign_key["constrained_columns"][0], foreign_key["referred_table"])
        for foreign_key in inspector.get_foreign_keys("knowledge_sources")
    }
    profile_draft_foreign_keys = {
        (foreign_key["constrained_columns"][0], foreign_key["referred_table"])
        for foreign_key in inspector.get_foreign_keys("profile_drafts")
    }
    assert ("workspace_id", "workspaces") in knowledge_source_foreign_keys
    assert ("workspace_id", "workspaces") in profile_draft_foreign_keys

    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        fts_sql = connection.execute(
            text("SELECT sql FROM sqlite_schema WHERE type = 'table' AND name = 'knowledge_fts'")
        ).scalar_one()
        fts_shadow_tables = (
            connection.execute(
                text(
                    "SELECT name FROM sqlite_schema "
                    "WHERE type = 'table' AND name LIKE 'knowledge_fts_%'"
                )
            )
            .scalars()
            .all()
        )

    assert version == "0002_knowledge_profile"
    assert "using fts5" in fts_sql.lower()
    assert fts_shadow_tables

    command.downgrade(config, "0001_shared_core")

    downgraded_tables = set(inspect(engine).get_table_names())
    assert downgraded_tables == {
        "alembic_version",
        "workspaces",
        "raw_payloads",
        "tool_calls",
        "cost_ledger",
        "jobs",
    }

    command.upgrade(config, "0002_knowledge_profile")

    reupgraded_tables = {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }
    assert reupgraded_tables == expected_tables
    with engine.connect() as connection:
        reupgraded_version = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert reupgraded_version == "0002_knowledge_profile"
