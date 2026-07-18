from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def test_initial_migration_round_trips_shared_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "nested" / "migration.db"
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
    }

    command.upgrade(config, "0001_shared_core")

    assert set(inspect(engine).get_table_names()) == expected_tables
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0001_shared_core"

    command.downgrade(config, "base")

    assert set(inspect(engine).get_table_names()) == {"alembic_version"}
    with engine.connect() as connection:
        version_rows = connection.execute(text("SELECT COUNT(*) FROM alembic_version")).scalar_one()
    assert version_rows == 0

    command.upgrade(config, "0001_shared_core")

    inspector = inspect(engine)
    assert set(inspector.get_table_names()) == expected_tables
    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    assert revision == "0001_shared_core"

    tool_call_columns = {column["name"]: column for column in inspector.get_columns("tool_calls")}
    job_columns = {column["name"]: column for column in inspector.get_columns("jobs")}
    assert str(tool_call_columns["status"]["type"]) == "VARCHAR(32)"
    assert str(job_columns["status"]["type"]) == "VARCHAR(32)"

    job_unique_constraints = {
        constraint["name"] for constraint in inspector.get_unique_constraints("jobs")
    }
    assert "uq_jobs_idempotency_key" in job_unique_constraints
