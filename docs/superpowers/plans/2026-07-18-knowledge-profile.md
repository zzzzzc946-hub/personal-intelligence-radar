# Knowledge Base And Project Profile Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a read-only Markdown index, incremental hash synchronization, SQLite FTS5 search, and human-confirmable ProjectProfile drafts.

**Architecture:** Workstream `02` owns filesystem discovery, document state, chunking, FTS5, and profile drafts. Original Markdown is never modified. The module consumes the merged Core contracts and adds its own migration `0002_knowledge_profile` with `down_revision="0001_shared_core"`.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite FTS5, pathlib, hashlib, pytest

## Global Constraints

- Starting `main` baseline: `2045f8354590dcfa19319c47e23ad5a46a304d2b`.
- Work only in `backend/src/pir/knowledge`, `backend/tests/knowledge`, and the knowledge migration/API files named in this plan, plus the approved shared migration registration exception below.
- Read-only source behavior is mandatory; no write-back, rename, move, or delete operation is allowed.
- Store UTC timestamps with `UtcDatetime` at the service boundary.
- Preserve source path, file hash, byte size, modification time, and sync result.
- FTS5 is the required retrieval mode; embeddings are not part of this plan.
- A ProjectProfile draft never changes retrieval rules until explicitly confirmed.
- Migration slot: `0002_knowledge_profile`, directly after `0001_shared_core`.
- Approved shared migration registration exception: modify
  `backend/src/pir/db/models/__init__.py` only to register and export the four
  workstream `02` ORM models, and modify `backend/migrations/env.py` only to
  ignore the `knowledge_fts` virtual table and `knowledge_fts_` shadow tables
  during Alembic autogenerate. No other shared model or migration behavior may
  change.
- Do not modify `CURRENT_STATE.md`, `NEXT_STEPS.md`, Core contracts, or another workstream's models.

---

### Task 1: Knowledge Persistence Migration

**Files:**
- Create: `backend/src/pir/knowledge/__init__.py`
- Create: `backend/src/pir/knowledge/models.py`
- Create: `backend/src/pir/knowledge/repository.py`
- Create: `backend/migrations/versions/0002_knowledge_profile.py`
- Modify, approved shared migration registration exception:
  `backend/src/pir/db/models/__init__.py`
- Modify, approved shared migration registration exception:
  `backend/migrations/env.py`
- Create: `backend/tests/knowledge/test_knowledge_migration.py`

**Interfaces:**
- Consumes: `Base`, `WorkspaceModel`, `UtcDatetime`, `0001_shared_core`
- Produces: `KnowledgeSourceModel`, `KnowledgeDocumentModel`, `KnowledgeChunkModel`, `ProfileDraftModel`

- [ ] **Step 1: Write the migration contract test**

Use a temporary SQLite URL whose parent directory does not exist. Upgrade to
head. SQLite FTS5 creates implementation-owned shadow tables, so compare the
exact application table set after filtering names prefixed with
`knowledge_fts_`:

```python
expected = {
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
application_tables = {
    name
    for name in inspect(engine).get_table_names()
    if not name.startswith("knowledge_fts_")
}
assert application_tables == expected
```

Assert `knowledge_sources.workspace_id` and `profile_drafts.workspace_id`
reference `workspaces.id`. Query `sqlite_schema` to assert `knowledge_fts` is a
virtual table using FTS5 and its shadow tables exist. Assert downgrade to
`0001_shared_core` removes the four relational knowledge tables, the FTS5
virtual table, and all `knowledge_fts_` shadow tables.

- [ ] **Step 2: Implement models and migration**

Use these fields:

```python
class KnowledgeSourceModel(Base):
    __tablename__ = "knowledge_sources"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    root_path: Mapped[str]
    source_kind: Mapped[str]  # "markdown_directory" or "markdown_file"
    enabled: Mapped[bool]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class KnowledgeDocumentModel(Base):
    __tablename__ = "knowledge_documents"
    id: Mapped[uuid.UUID]
    source_id: Mapped[uuid.UUID]
    relative_path: Mapped[str]
    absolute_path: Mapped[str]
    content_hash: Mapped[str]
    byte_size: Mapped[int]
    modified_at: Mapped[datetime]
    status: Mapped[str]  # "indexed", "missing", "unreadable"
    indexed_at: Mapped[datetime | None]


class KnowledgeChunkModel(Base):
    __tablename__ = "knowledge_chunks"
    id: Mapped[uuid.UUID]
    document_id: Mapped[uuid.UUID]
    ordinal: Mapped[int]
    heading_path: Mapped[str]
    content: Mapped[str]
    content_hash: Mapped[str]


class ProfileDraftModel(Base):
    __tablename__ = "profile_drafts"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    source_hash: Mapped[str]
    profile_json: Mapped[dict[str, Any]]
    status: Mapped[str]  # "draft", "confirmed", "rejected"
    created_at: Mapped[datetime]
    confirmed_at: Mapped[datetime | None]
```

Create `knowledge_fts` as an FTS5 virtual table over chunk content and
`heading_path`, with triggers or an explicit repository rebuild method.

- [ ] **Step 3: Run the migration test and commit**

```bash
uv run pytest backend/tests/knowledge/test_knowledge_migration.py -q
uv run alembic check
git add backend/src/pir/knowledge backend/migrations/versions/0002_knowledge_profile.py backend/tests/knowledge/test_knowledge_migration.py
git commit -m "feat: add knowledge profile persistence"
```

Expected: migration test passes and Alembic reports no new operations.
This migration must merge before workstream `03` creates its migration.

### Task 2: Read-Only Scanner And Incremental Sync

**Files:**
- Create: `backend/src/pir/knowledge/scanner.py`
- Create: `backend/src/pir/knowledge/sync.py`
- Test: `backend/tests/knowledge/test_scanner.py`
- Test: `backend/tests/knowledge/test_sync.py`

**Interfaces:**
- Consumes: `KnowledgeSourceModel`, configured root path
- Produces: `ScanResult`, `SyncResult`, SHA-256 source hashes

- [ ] **Step 1: Add failing scanner tests**

Test Markdown-only discovery, deterministic relative paths, ignored hidden
directories, unreadable-file status, and protection against symlink escape:

```python
result = scan_source(root)
assert [item.relative_path for item in result.documents] == ["01/topic.md"]
assert result.documents[0].content_hash == sha256_bytes(original_bytes)
assert result.writes_source_files is False
```

- [ ] **Step 2: Implement scanner**

Implement:

```python
def scan_source(root: Path) -> ScanResult: ...
def sha256_bytes(content: bytes) -> str: ...
def read_markdown(path: Path, root: Path) -> bytes: ...
```

Accept only `.md` and `.markdown`, resolve the candidate path, and reject
anything outside the resolved root. Never open files for writing.

- [ ] **Step 3: Add incremental sync tests**

Run sync twice without changing a file and assert the second run has
`unchanged_count == 1` and creates no duplicate chunks. Change one file,
assert only that document is re-indexed, and delete one file to assert status
`missing` without deleting its historical row.

- [ ] **Step 4: Implement sync service and commit**

Implement:

```python
def sync_source(session: Session, source_id: uuid.UUID) -> SyncResult: ...
```

Use content hash as the idempotency key, keep prior hashes in the database,
and commit one sync transaction per source. Run:

```bash
uv run pytest backend/tests/knowledge/test_scanner.py backend/tests/knowledge/test_sync.py -q
uv run ruff check backend/src/pir/knowledge backend/tests/knowledge
git add backend/src/pir/knowledge/scanner.py backend/src/pir/knowledge/sync.py backend/tests/knowledge/test_scanner.py backend/tests/knowledge/test_sync.py
git commit -m "feat: add read-only knowledge sync"
```

### Task 3: Markdown Chunking And FTS5 Search

**Files:**
- Create: `backend/src/pir/knowledge/chunker.py`
- Create: `backend/src/pir/knowledge/search.py`
- Test: `backend/tests/knowledge/test_chunker.py`
- Test: `backend/tests/knowledge/test_search.py`

**Interfaces:**
- Consumes: UTF-8 Markdown and `KnowledgeChunkModel`
- Produces: deterministic chunks and ranked `SearchHit` values

- [ ] **Step 1: Write chunk tests**

Assert heading paths, stable ordinal order, blank-line handling, and a fixed
maximum chunk size without splitting a UTF-8 code point:

```python
chunks = chunk_markdown("# A\n\none\n\n## B\n\ntwo", max_chars=20)
assert [(chunk.ordinal, chunk.heading_path) for chunk in chunks] == [
    (0, "A"),
    (1, "A > B"),
]
```

- [ ] **Step 2: Implement deterministic chunking**

Implement:

```python
def chunk_markdown(markdown: str, max_chars: int = 1200) -> list[ChunkDraft]: ...
```

Preserve heading path and source order. Hash each chunk with SHA-256.

- [ ] **Step 3: Write and implement FTS tests**

Insert two documents, search `fts5`, and assert exact document/chunk IDs,
snippet text, and deterministic rank ordering. Search terms must be passed as
bound parameters; reject empty queries with a typed validation error.

Implement:

```python
def search_chunks(session: Session, query: str, limit: int = 20) -> list[SearchHit]: ...
```

- [ ] **Step 4: Run and commit**

```bash
uv run pytest backend/tests/knowledge/test_chunker.py backend/tests/knowledge/test_search.py -q
uv run pytest backend/tests/knowledge -q
git add backend/src/pir/knowledge/chunker.py backend/src/pir/knowledge/search.py backend/tests/knowledge/test_chunker.py backend/tests/knowledge/test_search.py
git commit -m "feat: add markdown chunks and fts search"
```

### Task 4: ProjectProfile Drafts And API

**Files:**
- Create: `backend/src/pir/knowledge/profile.py`
- Create: `backend/src/pir/api/routes/knowledge.py`
- Test: `backend/tests/knowledge/test_profile.py`
- Test: `backend/tests/integration/api/test_knowledge.py`

**Interfaces:**
- Consumes: search results, source hashes, `ProfileDraftModel`
- Produces: `ProjectProfileDraft`, read-only source status API, draft confirmation API

- [ ] **Step 1: Write profile tests**

Given deterministic Markdown sections titled `industry`, `audience`,
`goals`, `keywords`, and `exclusions`, assert a draft contains normalized
lists, source hash, evidence paths, and status `draft`. Confirming a draft
must create a confirmed status without changing source files.

- [ ] **Step 2: Implement profile service**

Implement:

```python
def build_profile_draft(
    session: Session,
    workspace_id: uuid.UUID,
    source_ids: list[uuid.UUID],
) -> ProfileDraft: ...

def confirm_profile_draft(
    session: Session,
    draft_id: uuid.UUID,
) -> ProfileDraft: ...
```

The service must refuse confirmation when the source hash no longer matches
the indexed documents. Return an explicit conflict error instead of silently
confirming stale content.

- [ ] **Step 3: Add API routes**

Expose:

```text
POST /api/v1/knowledge/sources/{source_id}/sync
GET  /api/v1/knowledge/sources/{source_id}/status
POST /api/v1/knowledge/profile/drafts
POST /api/v1/knowledge/profile/drafts/{draft_id}/confirm
```

Use Pydantic response models, stable operation IDs, and the existing
`get_session` dependency. Do not add source write endpoints.

- [ ] **Step 4: Verify complete workstream and report**

```bash
uv run pytest backend/tests/knowledge backend/tests/integration/api/test_knowledge.py -q -W error
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run alembic upgrade head
uv run alembic check
git diff --check
```

Expected: all tests pass, no warnings, no migration drift. Report the exact
migration revision, source-hash behavior, files changed, and merge order to
workstream `00`. Do not edit project-state documents or merge the branch.
