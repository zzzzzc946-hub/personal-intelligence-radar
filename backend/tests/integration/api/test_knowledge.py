from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

import pir.main as main_module
from pir.core.settings import Settings
from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.knowledge.models import KnowledgeSourceModel


def test_knowledge_api_exposes_observable_read_only_workflow(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    (root / "profile.md").write_text(
        "# Project\n\n## industry\n- AI tools\n\n## keywords\n- local-first\n",
        encoding="utf-8",
    )
    database_url = f"sqlite:///{tmp_path / 'api.db'}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    session = build_session_factory(engine)()
    workspace = WorkspaceModel(name="API workspace")
    session.add(workspace)
    session.flush()
    source = KnowledgeSourceModel(
        workspace_id=workspace.id,
        root_path=str(root),
        source_kind="markdown_directory",
    )
    session.add(source)
    session.commit()

    app = main_module.create_app(Settings(database_url=database_url, _env_file=None))
    with TestClient(app) as client:
        sync_response = client.post(f"/api/v1/knowledge/sources/{source.id}/sync")
        status_response = client.get(f"/api/v1/knowledge/sources/{source.id}/status")
        draft_response = client.post(
            "/api/v1/knowledge/profile/drafts",
            json={
                "workspace_id": str(workspace.id),
                "source_ids": [str(source.id)],
            },
        )
        draft_id = draft_response.json()["id"]
        confirm_response = client.post(f"/api/v1/knowledge/profile/drafts/{draft_id}/confirm")
        schema = client.get("/openapi.json").json()

    assert sync_response.status_code == 200
    assert sync_response.json()["indexed_count"] == 1
    assert status_response.status_code == 200
    assert status_response.json()["documents"][0]["relative_path"] == "profile.md"
    assert status_response.json()["documents"][0]["status"] == "indexed"
    assert draft_response.status_code == 200
    assert draft_response.json()["status"] == "draft"
    assert draft_response.json()["profile_json"]["industry"] == ["AI tools"]
    assert confirm_response.status_code == 200
    assert confirm_response.json()["status"] == "confirmed"
    assert (
        schema["paths"]["/api/v1/knowledge/sources/{source_id}/sync"]["post"]["operationId"]
        == "sync_knowledge_source"
    )
    assert (
        schema["paths"]["/api/v1/knowledge/sources/{source_id}/status"]["get"]["operationId"]
        == "get_knowledge_source_status"
    )
    assert (
        schema["paths"]["/api/v1/knowledge/profile/drafts"]["post"]["operationId"]
        == "create_profile_draft"
    )
    assert (
        schema["paths"]["/api/v1/knowledge/profile/drafts/{draft_id}/confirm"]["post"][
            "operationId"
        ]
        == "confirm_profile_draft"
    )
    assert "/api/v1/knowledge/sources" not in schema["paths"]
