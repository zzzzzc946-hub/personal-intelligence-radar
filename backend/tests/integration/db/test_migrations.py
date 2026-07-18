from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect


def test_initial_migration_creates_shared_tables(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'migration.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")

    inspector = inspect(create_engine(database_url))
    tables = set(inspector.get_table_names())
    assert {
        "alembic_version",
        "workspaces",
        "raw_payloads",
        "tool_calls",
        "cost_ledger",
        "jobs",
    } <= tables

    tool_call_columns = {column["name"]: column for column in inspector.get_columns("tool_calls")}
    job_columns = {column["name"]: column for column in inspector.get_columns("jobs")}
    assert str(tool_call_columns["status"]["type"]) == "VARCHAR(32)"
    assert str(job_columns["status"]["type"]) == "VARCHAR(32)"

    job_unique_constraints = {
        constraint["name"] for constraint in inspector.get_unique_constraints("jobs")
    }
    assert "uq_jobs_idempotency_key" in job_unique_constraints
