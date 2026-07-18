from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, func, select

from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.knowledge.models import KnowledgeChunkModel, KnowledgeDocumentModel, KnowledgeSourceModel
from pir.knowledge.sync import sync_source


def _session_for_source(tmp_path: Path, root: Path):
    database_path = tmp_path / "db" / "knowledge.db"
    database_url = f"sqlite:///{database_path}"
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(config, "head")
    engine = create_engine(database_url)
    session = build_session_factory(engine)()
    workspace = WorkspaceModel(name="Test workspace")
    session.add(workspace)
    session.flush()
    source = KnowledgeSourceModel(
        workspace_id=workspace.id,
        root_path=str(root),
        source_kind="markdown_directory",
    )
    session.add(source)
    session.commit()
    return session, source


def test_sync_is_incremental_and_does_not_duplicate_chunks(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    first_path = root / "first.md"
    second_path = root / "second.md"
    first_path.write_text("# First\n\none", encoding="utf-8")
    second_path.write_text("# Second\n\ntwo", encoding="utf-8")
    session, source = _session_for_source(tmp_path, root)

    first_result = sync_source(session, source.id)
    first_chunk_count = session.scalar(select(func.count(KnowledgeChunkModel.id)))

    second_result = sync_source(session, source.id)
    second_chunk_count = session.scalar(select(func.count(KnowledgeChunkModel.id)))

    assert first_result.indexed_count == 2
    assert first_chunk_count == 2
    assert second_result.unchanged_count == 2
    assert second_chunk_count == 2

    first_path.write_text("# First\n\nchanged", encoding="utf-8")
    changed_result = sync_source(session, source.id)

    assert changed_result.indexed_count == 1
    assert changed_result.unchanged_count == 1
    assert session.scalar(select(func.count(KnowledgeChunkModel.id))) == 2


def test_sync_marks_deleted_documents_missing_without_deleting_history(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    document_path = root / "retained.md"
    document_path.write_text("# Retained\n\ncontent", encoding="utf-8")
    session, source = _session_for_source(tmp_path, root)

    sync_source(session, source.id)
    document = session.scalar(select(KnowledgeDocumentModel))
    assert document is not None
    document_id = document.id
    document_path.unlink()

    result = sync_source(session, source.id)

    refreshed_document = session.get(KnowledgeDocumentModel, document_id)
    assert result.missing_count == 1
    assert refreshed_document is not None
    assert refreshed_document.status == "missing"
