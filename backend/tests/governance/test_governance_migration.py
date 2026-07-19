import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError

from pir.db import Base, build_engine, build_session_factory
from pir.db.models import ToolCallModel, WorkspaceModel
from pir.db.models.operations import CostLedgerModel
from pir.governance.models import (
    BudgetPolicyModel,
    CostReservationModel,
    ProviderCapabilityModel,
    ProviderRegistrationModel,
)

FIXED_CAPABILITY_INDEX = "uq_provider_capabilities_fixed_adapter"
TOOL_CAPABILITY_INDEX = "uq_provider_capabilities_tool_backed"
COST_LEDGER_EXTERNAL_ID_INDEX = "uq_cost_ledger_external_id"
LEGACY_COST_LEDGER_EXTERNAL_ID_INDEX = "ix_cost_ledger_external_ledger_id"
COST_RESERVATION_TOOL_CALL_INDEX = "uq_cost_reservations_tool_call_id"
TOOL_CALL_TOOL_ID_INDEX = "ix_tool_calls_tool_id"

GOVERNANCE_TABLES = {
    "provider_registrations",
    "provider_capabilities",
    "budget_policies",
    "cost_reservations",
}

EXPECTED_TABLES = {
    "alembic_version",
    "workspaces",
    "raw_payloads",
    "tool_calls",
    "cost_ledger",
    "jobs",
    "trend_sources",
    "trend_observations",
    "public_events",
    "sidecar_health",
    "provider_registrations",
    "provider_capabilities",
    "budget_policies",
    "cost_reservations",
    "knowledge_sources",
    "knowledge_documents",
    "knowledge_chunks",
    "knowledge_fts",
    "profile_drafts",
}


def _application_tables(engine: object) -> set[str]:
    return {
        name for name in inspect(engine).get_table_names() if not name.startswith("knowledge_fts_")
    }


def _unique_constraints(engine: object, table_name: str) -> set[tuple[str, ...]]:
    return {
        tuple(constraint["column_names"])
        for constraint in inspect(engine).get_unique_constraints(table_name)
    }


def _foreign_keys(engine: object, table_name: str) -> set[tuple[str, str]]:
    return {
        (foreign_key["constrained_columns"][0], foreign_key["referred_table"])
        for foreign_key in inspect(engine).get_foreign_keys(table_name)
    }


def test_governance_migration_round_trips_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "missing" / "nested" / "governance.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    engine = create_engine(database_url)

    command.upgrade(config, "0004_tool_governance")

    assert _application_tables(engine) == EXPECTED_TABLES
    assert ("provider",) in _unique_constraints(engine, "provider_registrations")
    capability_indexes = {
        index["name"]: index for index in inspect(engine).get_indexes("provider_capabilities")
    }
    assert capability_indexes[FIXED_CAPABILITY_INDEX]["unique"] == 1
    assert capability_indexes[FIXED_CAPABILITY_INDEX]["column_names"] == [
        "registration_id",
        "platform",
        "capability",
    ]
    assert capability_indexes[TOOL_CAPABILITY_INDEX]["unique"] == 1
    assert capability_indexes[TOOL_CAPABILITY_INDEX]["column_names"] == [
        "registration_id",
        "tool_id",
        "platform",
        "capability",
    ]
    assert ("idempotency_key",) in _unique_constraints(engine, "cost_reservations")
    reservation_indexes = {
        index["name"]: index for index in inspect(engine).get_indexes("cost_reservations")
    }
    assert reservation_indexes[COST_RESERVATION_TOOL_CALL_INDEX]["unique"] == 1
    assert reservation_indexes[COST_RESERVATION_TOOL_CALL_INDEX]["column_names"] == ["tool_call_id"]
    ledger_indexes = {index["name"]: index for index in inspect(engine).get_indexes("cost_ledger")}
    assert ledger_indexes[COST_LEDGER_EXTERNAL_ID_INDEX]["unique"] == 1
    assert ledger_indexes[COST_LEDGER_EXTERNAL_ID_INDEX]["column_names"] == ["external_ledger_id"]
    assert LEGACY_COST_LEDGER_EXTERNAL_ID_INDEX not in ledger_indexes
    assert ("workspace_id", "workspaces") in _foreign_keys(engine, "budget_policies")
    assert ("workspace_id", "workspaces") in _foreign_keys(engine, "cost_reservations")
    assert ("tool_call_id", "tool_calls") in _foreign_keys(engine, "cost_reservations")
    tool_call_columns = {
        column["name"]: column for column in inspect(engine).get_columns("tool_calls")
    }
    assert tool_call_columns["tool_id"]["type"].length == 256
    assert tool_call_columns["tool_id"]["nullable"] is True
    tool_call_indexes = {
        index["name"]: index for index in inspect(engine).get_indexes("tool_calls")
    }
    assert tool_call_indexes[TOOL_CALL_TOOL_ID_INDEX]["column_names"] == ["tool_id"]
    assert tool_call_indexes[TOOL_CALL_TOOL_ID_INDEX]["unique"] == 0

    with engine.connect() as connection:
        revision = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        partial_index_sql = {
            name: sql
            for name, sql in connection.execute(
                text(
                    "SELECT name, sql FROM sqlite_schema "
                    "WHERE type = 'index' "
                    "AND name IN (:fixed_name, :tool_name, :ledger_name)"
                ),
                {
                    "fixed_name": FIXED_CAPABILITY_INDEX,
                    "tool_name": TOOL_CAPABILITY_INDEX,
                    "ledger_name": COST_LEDGER_EXTERNAL_ID_INDEX,
                },
            )
        }
    assert revision == "0004_tool_governance"
    assert "where tool_id is null" in partial_index_sql[FIXED_CAPABILITY_INDEX].lower()
    assert "where tool_id is not null" in partial_index_sql[TOOL_CAPABILITY_INDEX].lower()
    assert (
        "where external_ledger_id is not null"
        in partial_index_sql[COST_LEDGER_EXTERNAL_ID_INDEX].lower()
    )

    command.downgrade(config, "0003_public_trends")

    assert _application_tables(engine) == EXPECTED_TABLES - GOVERNANCE_TABLES
    assert COST_LEDGER_EXTERNAL_ID_INDEX not in {
        index["name"] for index in inspect(engine).get_indexes("cost_ledger")
    }
    assert LEGACY_COST_LEDGER_EXTERNAL_ID_INDEX in {
        index["name"] for index in inspect(engine).get_indexes("cost_ledger")
    }
    assert "tool_id" not in {column["name"] for column in inspect(engine).get_columns("tool_calls")}
    assert TOOL_CALL_TOOL_ID_INDEX not in {
        index["name"] for index in inspect(engine).get_indexes("tool_calls")
    }
    with engine.connect() as connection:
        downgraded_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert downgraded_revision == "0003_public_trends"

    command.upgrade(config, "0004_tool_governance")

    assert _application_tables(engine) == EXPECTED_TABLES
    assert COST_LEDGER_EXTERNAL_ID_INDEX in {
        index["name"] for index in inspect(engine).get_indexes("cost_ledger")
    }
    assert LEGACY_COST_LEDGER_EXTERNAL_ID_INDEX not in {
        index["name"] for index in inspect(engine).get_indexes("cost_ledger")
    }
    assert "tool_id" in {column["name"] for column in inspect(engine).get_columns("tool_calls")}
    assert TOOL_CALL_TOOL_ID_INDEX in {
        index["name"] for index in inspect(engine).get_indexes("tool_calls")
    }
    with engine.connect() as connection:
        reupgraded_revision = connection.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    assert reupgraded_revision == "0004_tool_governance"


def test_governance_models_persist_decimal_uuid_and_lowercase_statuses(
    tmp_path: Path,
) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'governance-models.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000101")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000102")
    reservation_id = uuid.UUID("00000000-0000-0000-0000-000000000103")
    provider_id = uuid.UUID("00000000-0000-0000-0000-000000000104")

    registration = ProviderRegistrationModel(
        id=provider_id,
        provider="qveris",
    )
    reservation = CostReservationModel(
        id=reservation_id,
        workspace_id=workspace_id,
        tool_call_id=tool_call_id,
        idempotency_key="workspace:qveris:discover:1",
        reserved_amount=Decimal("0.12500000"),
        unit="credits",
    )

    assert registration.health_status == "healthy"
    assert reservation.status == "reserved"

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        session.add(
            ToolCallModel(
                id=tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                tool_id="web-search",
                platform="tools",
                capability="discover",
            )
        )
        session.flush()
        session.add(registration)
        session.add(
            BudgetPolicyModel(
                workspace_id=workspace_id,
                period="month",
                limit_amount=Decimal("10.00000000"),
                unit="credits",
            )
        )
        session.add(reservation)
        session.commit()

    with engine.connect() as connection:
        health_status = connection.execute(
            text("SELECT health_status FROM provider_registrations")
        ).scalar_one()
        reservation_status = connection.execute(
            text("SELECT status FROM cost_reservations")
        ).scalar_one()
        tool_id = connection.execute(text("SELECT tool_id FROM tool_calls")).scalar_one()

    assert health_status == "healthy"
    assert reservation_status == "reserved"
    assert tool_id == "web-search"

    with session_factory() as session:
        loaded = session.get(CostReservationModel, reservation_id)

    assert loaded is not None
    assert loaded.workspace_id == workspace_id
    assert isinstance(loaded.workspace_id, uuid.UUID)
    assert loaded.reserved_amount == Decimal("0.12500000")


def test_provider_capability_partial_unique_indexes_preserve_tool_identity(
    tmp_path: Path,
) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'provider-capabilities.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    registration_id = uuid.UUID("00000000-0000-0000-0000-000000000201")

    with session_factory() as session:
        session.add(
            ProviderRegistrationModel(
                id=registration_id,
                provider="qveris",
            )
        )
        session.flush()
        session.add_all(
            [
                ProviderCapabilityModel(
                    registration_id=registration_id,
                    platform="public-web",
                    capability="search",
                    estimated_cost_amount=Decimal("0"),
                    estimated_cost_unit="credits",
                ),
                ProviderCapabilityModel(
                    registration_id=registration_id,
                    tool_id="search-a",
                    platform="public-web",
                    capability="search",
                    estimated_cost_amount=Decimal("1.00000000"),
                    estimated_cost_unit="credits",
                ),
                ProviderCapabilityModel(
                    registration_id=registration_id,
                    tool_id="search-b",
                    platform="public-web",
                    capability="search",
                    estimated_cost_amount=Decimal("2.00000000"),
                    estimated_cost_unit="credits",
                ),
            ]
        )
        session.commit()

    with engine.connect() as connection:
        stored_tool_ids = (
            connection.execute(
                text(
                    "SELECT tool_id FROM provider_capabilities "
                    "ORDER BY tool_id IS NOT NULL, tool_id"
                )
            )
            .scalars()
            .all()
        )
    assert stored_tool_ids == [None, "search-a", "search-b"]

    with session_factory() as session:
        session.add(
            ProviderCapabilityModel(
                registration_id=registration_id,
                platform="public-web",
                capability="search",
                estimated_cost_amount=Decimal("0"),
                estimated_cost_unit="credits",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()

    with session_factory() as session:
        session.add(
            ProviderCapabilityModel(
                registration_id=registration_id,
                tool_id="search-a",
                platform="public-web",
                capability="search",
                estimated_cost_amount=Decimal("1.00000000"),
                estimated_cost_unit="credits",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_governance_models_reject_missing_workspace_foreign_key(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'governance-foreign-key.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)

    with session_factory() as session:
        session.add(
            BudgetPolicyModel(
                workspace_id=uuid.uuid4(),
                period="month",
                limit_amount=Decimal("1.00000000"),
                unit="credits",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_cost_ledger_external_id_is_unique_only_when_present(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'cost-ledger-unique.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000501")
    first_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000502")
    second_tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000503")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        session.add_all(
            [
                ToolCallModel(
                    id=first_tool_call_id,
                    workspace_id=workspace_id,
                    provider="qveris",
                    platform="public-web",
                    capability="search",
                ),
                ToolCallModel(
                    id=second_tool_call_id,
                    workspace_id=workspace_id,
                    provider="qveris",
                    platform="public-web",
                    capability="search",
                ),
            ]
        )
        session.flush()
        session.add_all(
            [
                CostLedgerModel(
                    workspace_id=workspace_id,
                    tool_call_id=first_tool_call_id,
                    provider="qveris",
                    cost_type="actual",
                    amount=Decimal("1.00000000"),
                    unit="credits",
                    external_ledger_id=None,
                ),
                CostLedgerModel(
                    workspace_id=workspace_id,
                    tool_call_id=second_tool_call_id,
                    provider="qveris",
                    cost_type="actual",
                    amount=Decimal("1.00000000"),
                    unit="credits",
                    external_ledger_id=None,
                ),
                CostLedgerModel(
                    workspace_id=workspace_id,
                    tool_call_id=first_tool_call_id,
                    provider="qveris",
                    cost_type="actual",
                    amount=Decimal("1.00000000"),
                    unit="credits",
                    external_ledger_id="reservation:one",
                ),
            ]
        )
        session.commit()

    with session_factory() as session:
        session.add(
            CostLedgerModel(
                workspace_id=workspace_id,
                tool_call_id=second_tool_call_id,
                provider="qveris",
                cost_type="actual",
                amount=Decimal("1.00000000"),
                unit="credits",
                external_ledger_id="reservation:one",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()


def test_cost_reservation_rejects_second_row_for_same_tool_call(tmp_path: Path) -> None:
    engine = build_engine(f"sqlite:///{tmp_path / 'reservation-tool-call-unique.db'}")
    Base.metadata.create_all(engine)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000511")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000512")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.flush()
        session.add(
            ToolCallModel(
                id=tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                platform="public-web",
                capability="search",
            )
        )
        session.flush()
        session.add(
            CostReservationModel(
                workspace_id=workspace_id,
                tool_call_id=tool_call_id,
                idempotency_key="first",
                reserved_amount=Decimal("1.00000000"),
                unit="credits",
            )
        )
        session.commit()

    with session_factory() as session:
        session.add(
            CostReservationModel(
                workspace_id=workspace_id,
                tool_call_id=tool_call_id,
                idempotency_key="second",
                reserved_amount=Decimal("1.00000000"),
                unit="credits",
            )
        )
        with pytest.raises(IntegrityError):
            session.commit()
