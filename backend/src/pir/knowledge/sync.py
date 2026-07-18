import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from pir.knowledge.chunker import chunk_markdown
from pir.knowledge.models import (
    KnowledgeChunkModel,
    KnowledgeDocumentModel,
    KnowledgeSourceModel,
)
from pir.knowledge.scanner import ScannedDocument, ScanResult, scan_source


@dataclass(frozen=True, slots=True)
class SyncResult:
    indexed_count: int = 0
    unchanged_count: int = 0
    missing_count: int = 0
    unreadable_count: int = 0


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _delete_fts_rows(session: Session, chunk_ids: list[uuid.UUID]) -> None:
    for chunk_id in chunk_ids:
        session.execute(
            text("DELETE FROM knowledge_fts WHERE chunk_id = :chunk_id"),
            {"chunk_id": str(chunk_id)},
        )


def _deactivate_document_search(
    session: Session,
    document: KnowledgeDocumentModel,
) -> None:
    chunk_ids = list(
        session.scalars(
            select(KnowledgeChunkModel.id).where(KnowledgeChunkModel.document_id == document.id)
        )
    )
    _delete_fts_rows(session, chunk_ids)


def _replace_document_content(
    session: Session,
    document: KnowledgeDocumentModel,
    content: str,
) -> None:
    existing_chunks = list(
        session.scalars(
            select(KnowledgeChunkModel).where(KnowledgeChunkModel.document_id == document.id)
        )
    )
    _delete_fts_rows(session, [chunk.id for chunk in existing_chunks])
    session.execute(
        delete(KnowledgeChunkModel).where(KnowledgeChunkModel.document_id == document.id)
    )

    for draft in chunk_markdown(content):
        chunk = KnowledgeChunkModel(
            document_id=document.id,
            ordinal=draft.ordinal,
            heading_path=draft.heading_path,
            content=draft.content,
            content_hash=draft.content_hash,
        )
        session.add(chunk)
        session.flush()
        session.execute(
            text(
                "INSERT INTO knowledge_fts "
                "(chunk_id, document_id, heading_path, content) "
                "VALUES (:chunk_id, :document_id, :heading_path, :content)"
            ),
            {
                "chunk_id": str(chunk.id),
                "document_id": str(document.id),
                "heading_path": chunk.heading_path,
                "content": draft.content,
            },
        )


def _create_or_update_document(
    session: Session,
    source: KnowledgeSourceModel,
    scanned: ScannedDocument,
    existing: KnowledgeDocumentModel | None,
) -> bool:
    if scanned.content is None or scanned.content_hash is None:
        raise ValueError("indexed documents must include content and a content hash")

    try:
        content = scanned.content.decode("utf-8")
    except UnicodeDecodeError:
        if existing is None:
            document = KnowledgeDocumentModel(
                source_id=source.id,
                relative_path=scanned.relative_path,
                absolute_path=str(scanned.absolute_path),
                content_hash="",
                byte_size=scanned.byte_size,
                modified_at=scanned.modified_at,
                status="unreadable",
            )
            session.add(document)
        else:
            _deactivate_document_search(session, existing)
            existing.status = "unreadable"
            existing.byte_size = scanned.byte_size
            existing.modified_at = scanned.modified_at
        return False

    if existing is None:
        existing = KnowledgeDocumentModel(
            source_id=source.id,
            relative_path=scanned.relative_path,
            absolute_path=str(scanned.absolute_path),
            content_hash=scanned.content_hash,
            byte_size=scanned.byte_size,
            modified_at=scanned.modified_at,
            indexed_at=_utc_now(),
            status="indexed",
        )
        session.add(existing)
        session.flush()
        _replace_document_content(session, existing, content)
        return True

    if existing.content_hash == scanned.content_hash and existing.status == "indexed":
        existing.absolute_path = str(scanned.absolute_path)
        existing.byte_size = scanned.byte_size
        existing.modified_at = scanned.modified_at
        return False

    existing.absolute_path = str(scanned.absolute_path)
    existing.content_hash = scanned.content_hash
    existing.byte_size = scanned.byte_size
    existing.modified_at = scanned.modified_at
    existing.indexed_at = _utc_now()
    existing.status = "indexed"
    _replace_document_content(session, existing, content)
    return True


def _record_unreadable(
    session: Session,
    source: KnowledgeSourceModel,
    scanned: ScannedDocument,
    existing: KnowledgeDocumentModel | None,
) -> None:
    if existing is None:
        session.add(
            KnowledgeDocumentModel(
                source_id=source.id,
                relative_path=scanned.relative_path,
                absolute_path=str(scanned.absolute_path),
                content_hash="",
                byte_size=scanned.byte_size,
                modified_at=scanned.modified_at,
                status="unreadable",
            )
        )
        return

    _deactivate_document_search(session, existing)
    existing.absolute_path = str(scanned.absolute_path)
    existing.byte_size = scanned.byte_size
    existing.modified_at = scanned.modified_at
    existing.status = "unreadable"


def _sync_documents(
    session: Session,
    source: KnowledgeSourceModel,
    scan_result: ScanResult,
) -> SyncResult:
    existing_documents = {
        document.relative_path: document
        for document in session.scalars(
            select(KnowledgeDocumentModel).where(KnowledgeDocumentModel.source_id == source.id)
        )
    }
    seen_paths: set[str] = set()
    indexed_count = 0
    unchanged_count = 0
    unreadable_count = 0

    for scanned in scan_result.documents:
        seen_paths.add(scanned.relative_path)
        existing = existing_documents.get(scanned.relative_path)
        if scanned.status == "unreadable":
            _record_unreadable(session, source, scanned, existing)
            unreadable_count += 1
            continue

        changed = _create_or_update_document(session, source, scanned, existing)
        if changed:
            indexed_count += 1
        else:
            unchanged_count += 1

    missing_count = 0
    for relative_path, document in existing_documents.items():
        if relative_path not in seen_paths and document.status != "missing":
            _deactivate_document_search(session, document)
            document.status = "missing"
            missing_count += 1

    return SyncResult(
        indexed_count=indexed_count,
        unchanged_count=unchanged_count,
        missing_count=missing_count,
        unreadable_count=unreadable_count,
    )


def sync_source(session: Session, source_id: uuid.UUID) -> SyncResult:
    source = session.get(KnowledgeSourceModel, source_id)
    if source is None:
        raise ValueError(f"knowledge source not found: {source_id}")

    scan_result = scan_source(Path(source.root_path))
    try:
        result = _sync_documents(session, source, scan_result)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return result
