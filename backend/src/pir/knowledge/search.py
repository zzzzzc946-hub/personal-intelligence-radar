import uuid
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.orm import Session


class EmptySearchQueryError(ValueError):
    """Raised when a chunk search query contains no searchable text."""


@dataclass(frozen=True, slots=True)
class SearchHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    heading_path: str
    snippet: str
    rank: float


def search_chunks(session: Session, query: str, limit: int = 20) -> list[SearchHit]:
    normalized_query = query.strip()
    if not normalized_query:
        raise EmptySearchQueryError("query must contain searchable text")
    if limit < 1:
        raise ValueError("limit must be positive")

    rows = session.execute(
        text(
            """
            SELECT
                chunk_id,
                document_id,
                heading_path,
                snippet(knowledge_fts, 3, '[', ']', '...', 12) AS snippet,
                bm25(knowledge_fts) AS rank
            FROM knowledge_fts
            WHERE knowledge_fts MATCH :query
            ORDER BY rank ASC, document_id ASC, chunk_id ASC
            LIMIT :limit
            """
        ),
        {"query": normalized_query, "limit": limit},
    ).mappings()

    return [
        SearchHit(
            chunk_id=uuid.UUID(row["chunk_id"]),
            document_id=uuid.UUID(row["document_id"]),
            heading_path=row["heading_path"],
            snippet=row["snippet"],
            rank=float(row["rank"]),
        )
        for row in rows
    ]
