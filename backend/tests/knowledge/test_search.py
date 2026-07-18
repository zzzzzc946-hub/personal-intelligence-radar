from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, select

from pir.db.models.workspace import WorkspaceModel
from pir.db.session import build_session_factory
from pir.knowledge.models import (
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeSourceModel,
)
from pir.knowledge.search import EmptySearchQueryError, search_chunks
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


def test_search_chunks_returns_exact_ranked_hits_and_snippets(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    (root / "a.md").write_text("# A\n\nsignal", encoding="utf-8")
    (root / "b.md").write_text("# B\n\nsignal", encoding="utf-8")
    session, source = _session_for_source(tmp_path, root)
    sync_source(session, source.id)

    documents = {
        document.relative_path: document
        for document in session.scalars(select(KnowledgeDocumentModel))
    }
    chunks = {chunk.document_id: chunk for chunk in session.scalars(select(KnowledgeChunkModel))}

    hits = search_chunks(session, "signal", limit=10)

    expected_hits = [
        (documents["a.md"].id, chunks[documents["a.md"].id].id),
        (documents["b.md"].id, chunks[documents["b.md"].id].id),
    ]
    expected_hits.sort(key=lambda item: str(item[0]))
    assert [(hit.document_id, hit.chunk_id) for hit in hits] == expected_hits
    assert all("[signal]" in hit.snippet.lower() for hit in hits)
    assert hits[0].rank <= hits[1].rank


def test_search_chunks_rejects_empty_queries() -> None:
    with pytest.raises(EmptySearchQueryError, match="query"):
        search_chunks(None, "   ")  # type: ignore[arg-type]


def test_search_excludes_documents_marked_missing(tmp_path: Path) -> None:
    root = tmp_path / "knowledge"
    root.mkdir()
    document_path = root / "temporary.md"
    document_path.write_text("# Temporary\n\nsearchable", encoding="utf-8")
    session, source = _session_for_source(tmp_path, root)
    sync_source(session, source.id)
    assert len(search_chunks(session, "searchable")) == 1

    document_path.unlink()
    sync_source(session, source.id)

    assert search_chunks(session, "searchable") == []
    assert session.scalar(select(KnowledgeDocumentModel)).status == "missing"
    assert session.scalar(select(KnowledgeChunkModel)) is not None
