import uuid
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

import pir.main as main_module
from pir.core.settings import Settings
from pir.db.models import ToolCallModel, WorkspaceModel
from pir.db.session import build_engine, build_session_factory
from pir.governance.models import (
    BudgetPolicyModel,
    CostReservationModel,
    ProviderCapabilityModel,
    ProviderRegistrationModel,
)


def _seed_governance(database_url: str) -> tuple[uuid.UUID, uuid.UUID]:
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = build_engine(database_url)
    session_factory = build_session_factory(engine)
    workspace_id = uuid.UUID("00000000-0000-0000-0000-000000000701")
    registration_id = uuid.UUID("00000000-0000-0000-0000-000000000702")
    tool_call_id = uuid.UUID("00000000-0000-0000-0000-000000000703")

    with session_factory() as session:
        session.add(WorkspaceModel(id=workspace_id, name="MAX"))
        session.add(
            ProviderRegistrationModel(
                id=registration_id,
                provider="qveris",
                enabled=True,
                health_status="degraded",
                config_json={"api_key": "must-never-leak"},
                checked_at=datetime(2026, 7, 20, 8, 0, tzinfo=UTC),
            )
        )
        session.flush()
        session.add(
            ProviderCapabilityModel(
                registration_id=registration_id,
                tool_id="web-search",
                platform="public-web",
                capability="search",
                estimated_cost_amount=Decimal("1.00000000"),
                estimated_cost_unit="credits",
                requires_credentials=True,
                enabled=True,
            )
        )
        session.add(
            BudgetPolicyModel(
                workspace_id=workspace_id,
                period="month",
                limit_amount=Decimal("10.00000000"),
                unit="credits",
            )
        )
        session.add(
            ToolCallModel(
                id=tool_call_id,
                workspace_id=workspace_id,
                provider="qveris",
                tool_id="web-search",
                platform="public-web",
                capability="search",
                status="failed",
                parameters_summary={"query": "AI", "api_key": "summary-secret"},
                error_code="provider_timeout",
                error_message="Bearer error-secret request timed out",
                completed_at=datetime(2026, 7, 20, 8, 1, tzinfo=UTC),
            )
        )
        session.flush()
        session.add(
            CostReservationModel(
                workspace_id=workspace_id,
                tool_call_id=tool_call_id,
                idempotency_key="api-fixture",
                reserved_amount=Decimal("1.00000000"),
                unit="credits",
                status="released",
            )
        )
        session.commit()
    engine.dispose()
    return workspace_id, tool_call_id


def test_governance_read_routes_expose_health_cost_and_audit_without_secrets(
    tmp_path: Path,
) -> None:
    database_url = f"sqlite:///{tmp_path / 'governance-api.db'}"
    workspace_id, tool_call_id = _seed_governance(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        health_response = client.get("/api/v1/governance/providers/health")
        capability_response = client.get("/api/v1/governance/capabilities")
        budget_response = client.get(f"/api/v1/governance/workspaces/{workspace_id}/budget")
        audit_response = client.get(f"/api/v1/governance/tool-calls?workspace_id={workspace_id}")
        schema = client.get("/openapi.json").json()

    assert health_response.status_code == 200
    assert health_response.json() == [
        {
            "provider": "qveris",
            "enabled": True,
            "status": "degraded",
            "checked_at": "2026-07-20T08:00:00Z",
        }
    ]
    assert "must-never-leak" not in health_response.text
    assert capability_response.status_code == 200
    assert capability_response.json()[0]["tool_id"] == "web-search"
    assert capability_response.json()[0]["estimated_cost_amount"] == "1.00000000"
    assert "api_key" not in capability_response.text
    assert budget_response.status_code == 200
    assert budget_response.json()["workspace_id"] == str(workspace_id)
    assert budget_response.json()["policies"][0]["limit_amount"] == "10.00000000"
    assert budget_response.json()["released_by_unit"] == {"credits": "1.00000000"}
    assert audit_response.status_code == 200
    assert audit_response.json()[0]["id"] == str(tool_call_id)
    assert audit_response.json()[0]["status"] == "failed"
    assert audit_response.json()[0]["tool_id"] == "web-search"
    assert audit_response.json()[0]["error_code"] == "provider_timeout"
    assert audit_response.json()[0]["parameter_keys"] == ["api_key", "query"]
    assert "parameters_summary" not in audit_response.json()[0]
    assert "error_message" not in audit_response.json()[0]
    assert "summary-secret" not in audit_response.text
    assert "error-secret" not in audit_response.text
    assert (
        schema["paths"]["/api/v1/governance/providers/health"]["get"]["operationId"]
        == "list_provider_health"
    )
    assert (
        schema["paths"]["/api/v1/governance/capabilities"]["get"]["operationId"]
        == "list_provider_capabilities"
    )
    assert (
        schema["paths"]["/api/v1/governance/workspaces/{workspace_id}/budget"]["get"]["operationId"]
        == "get_workspace_budget_summary"
    )
    assert (
        schema["paths"]["/api/v1/governance/tool-calls"]["get"]["operationId"] == "list_tool_calls"
    )


def test_governance_routes_reject_non_loopback_bind_configuration(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'governance-nonlocal.db'}"
    _seed_governance(database_url)
    app = main_module.create_app(
        Settings(app_host="0.0.0.0", database_url=database_url, _env_file=None)
    )

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        response = client.get("/api/v1/governance/providers/health")

    assert response.status_code == 403
    assert response.json()["detail"] == "governance API requires loopback bind"


def test_governance_routes_require_workspace_scope_and_loopback_client(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'governance-scope.db'}"
    _seed_governance(database_url)
    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))

    with TestClient(app, client=("127.0.0.1", 50000)) as local_client:
        missing_scope = local_client.get("/api/v1/governance/tool-calls")
    with TestClient(app, client=("203.0.113.10", 50000)) as remote_client:
        remote_response = remote_client.get("/api/v1/governance/providers/health")

    assert missing_scope.status_code == 422
    assert remote_response.status_code == 403
    assert remote_response.json()["detail"] == "governance API requires loopback bind"


def test_governance_routes_reject_remote_client_when_bound_to_localhost(tmp_path: Path) -> None:
    database_url = f"sqlite:///{tmp_path / 'governance-localhost.db'}"
    _seed_governance(database_url)
    app = main_module.create_app(
        Settings(app_host="localhost", database_url=database_url, _env_file=None)
    )

    with TestClient(app, client=("203.0.113.10", 50000)) as remote_client:
        response = remote_client.get("/api/v1/governance/providers/health")

    assert response.status_code == 403
    assert response.json()["detail"] == "governance API requires loopback bind"
