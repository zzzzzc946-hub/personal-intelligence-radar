# Public Trends And RSS Radar Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Validate public trend ingestion through TrendRadar MCP, read-only exports, NewsNow, and direct RSS while preserving source observations and Sidecar isolation.

**Architecture:** Workstream `03` owns protocol clients and public trend persistence. TrendRadar remains a separate GPL-3.0 process; the core imports only HTTP MCP responses or read-only exported data. The module produces `EventCandidate` values through the merged `ProviderEnvelope` contract.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, httpx2, `xml.etree.ElementTree`, pytest, deterministic transport fakes

## Global Constraints

- Starting `main` baseline: `ac41781269a2eb86fc36516d1d97c2562a1db2c1`.
- Do not copy, import, vendor, or modify TrendRadar source in the core repository.
- No live external call is allowed in tests; use fixture responses and transport fakes.
- All timestamps entering candidates use UTC offset zero.
- Raw source observations remain available; do not flatten hotlists into canonical truth.
- Sidecar unavailable, malformed response, timeout, and schema mismatch are explicit states.
- Migration slot: `0003_public_trends`, created only after `0002_knowledge_profile` is merged.
- Do not modify Core contracts, `CURRENT_STATE.md`, `NEXT_STEPS.md`, or TikHub/QVeris internals.

---

### Task 1: Public Trend Persistence Migration

**Files:**
- Create: `backend/src/pir/trends/__init__.py`
- Create: `backend/src/pir/trends/models.py`
- Create: `backend/migrations/versions/0003_public_trends.py`
- Create: `backend/tests/trends/test_trends_migration.py`

**Interfaces:**
- Consumes: `Base`, `WorkspaceModel`, `EventCandidate`, revision `0002_knowledge_profile`
- Produces: `TrendSourceModel`, `TrendObservationModel`, `PublicEventModel`, `SidecarHealthModel`

- [ ] **Step 1: Write exact migration tests**

Upgrade a temporary database from head. Filter SQLite FTS5 shadow tables whose
names start with `knowledge_fts_`, then assert the application tables are
exactly:

```python
expected = {
    "alembic_version",
    "workspaces", "raw_payloads", "tool_calls", "cost_ledger", "jobs",
    "knowledge_sources", "knowledge_documents", "knowledge_chunks",
    "knowledge_fts", "profile_drafts",
    "trend_sources", "trend_observations", "public_events", "sidecar_health",
}
application_tables = {
    name
    for name in inspect(engine).get_table_names()
    if not name.startswith("knowledge_fts_")
}
assert application_tables == expected
```

Assert downgrade to `0002_knowledge_profile` removes only the four trend
tables.

- [ ] **Step 2: Implement trend models**

Use:

```python
class TrendSourceModel(Base):
    __tablename__ = "trend_sources"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    provider: Mapped[str]
    source_key: Mapped[str]
    source_kind: Mapped[str]  # "trendradar", "newsnow", "rss"
    enabled: Mapped[bool]
    config_json: Mapped[dict[str, Any]]


class TrendObservationModel(Base):
    __tablename__ = "trend_observations"
    id: Mapped[uuid.UUID]
    trend_source_id: Mapped[uuid.UUID]
    observed_at: Mapped[datetime]
    rank: Mapped[int | None]
    title: Mapped[str]
    url: Mapped[str | None]
    source_item_id: Mapped[str | None]
    raw_payload_id: Mapped[uuid.UUID | None]
    observation_hash: Mapped[str]


class PublicEventModel(Base):
    __tablename__ = "public_events"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    external_key: Mapped[str | None]
    title: Mapped[str]
    summary: Mapped[str | None]
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    latest_rank: Mapped[int | None]


class SidecarHealthModel(Base):
    __tablename__ = "sidecar_health"
    id: Mapped[uuid.UUID]
    provider: Mapped[str]
    checked_at: Mapped[datetime]
    status: Mapped[str]  # "healthy", "degraded", "unavailable"
    version: Mapped[str | None]
    error_code: Mapped[str | None]
```

- [ ] **Step 3: Run migration tests and commit**

```bash
uv run pytest backend/tests/trends/test_trends_migration.py -q
uv run alembic check
git add backend/src/pir/trends backend/migrations/versions/0003_public_trends.py backend/tests/trends/test_trends_migration.py
git commit -m "feat: add public trend persistence"
```

Do not merge this migration before workstream `02` has merged
`0002_knowledge_profile`.

### Task 2: Adapter Protocol And TrendRadar Sidecar Client

**Files:**
- Create: `backend/src/pir/trends/protocol.py`
- Create: `backend/src/pir/trends/trendradar.py`
- Create: `backend/tests/trends/test_trendradar_adapter.py`
- Create: `backend/tests/fixtures/trends/trendradar_latest.json`
- Create: `backend/tests/fixtures/trends/trendradar_unavailable.json`

**Interfaces:**
- Consumes: configured HTTP MCP endpoint and read-only export path
- Produces: `TrendAdapter`, `TrendFetchResult`, `ProviderResult`

- [ ] **Step 1: Write failing protocol tests**

Define:

```python
class TrendAdapter(Protocol):
    def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult: ...
    def health(self) -> SidecarHealth: ...
```

Test a fixture response into `EventCandidate` values, preserve source rank,
and reject a response missing the required title or UTC observation time.

- [ ] **Step 2: Implement HTTP MCP adapter**

Implement `TrendRadarAdapter` with:

```python
def fetch_latest(self, source_key: str, limit: int = 50) -> ProviderResult: ...
def health(self) -> SidecarHealth: ...
```

Use an injected `httpx2.Client` transport. Set bounded timeout, no retry for
schema errors, one bounded retry for timeout/502/503, and return an explicit
unavailable result after failure. Never import TrendRadar Python modules.

- [ ] **Step 3: Add read-only fallback contract tests**

Feed a deterministic SQLite/export fixture to `ReadOnlyTrendImport` and
assert it produces the same candidate shape without opening a write
connection. Assert Sidecar unavailable does not prevent fallback selection.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/trends/test_trendradar_adapter.py -q -W error
uv run ruff check backend/src/pir/trends backend/tests/trends
git add backend/src/pir/trends/protocol.py backend/src/pir/trends/trendradar.py backend/tests/trends/test_trendradar_adapter.py backend/tests/fixtures/trends
git commit -m "feat: add TrendRadar sidecar adapter"
```

### Task 3: NewsNow And RSS Adapters

**Files:**
- Create: `backend/src/pir/trends/newsnow.py`
- Create: `backend/src/pir/trends/rss.py`
- Test: `backend/tests/trends/test_newsnow_adapter.py`
- Test: `backend/tests/trends/test_rss_adapter.py`
- Create: `backend/tests/fixtures/trends/newsnow_response.json`
- Create: `backend/tests/fixtures/trends/sample_feed.xml`

**Interfaces:**
- Consumes: NewsNow JSON and RSS/Atom XML
- Produces: `ProviderResult` with `EventCandidate` values and source metadata

- [ ] **Step 1: Test NewsNow mapping**

Assert source ID, rank, URL, title, collected time, and observation hash are
preserved. A malformed item becomes a warning and does not discard valid
items in the same response.

- [ ] **Step 2: Implement NewsNow adapter**

Implement `NewsNowAdapter.fetch_latest(source_key, limit)` with injected
transport, bounded timeout, response-size limit, and no external side effects.

- [ ] **Step 3: Test and implement RSS/Atom**

Parse `guid` first, then canonical URL, then a stable content hash. Normalize
published timestamps to UTC. Missing publication time is allowed but must be
represented as `None` in source metadata and never fabricated.

- [ ] **Step 4: Commit adapters**

```bash
uv run pytest backend/tests/trends/test_newsnow_adapter.py backend/tests/trends/test_rss_adapter.py -q -W error
git add backend/src/pir/trends/newsnow.py backend/src/pir/trends/rss.py backend/tests/trends backend/tests/fixtures/trends
git commit -m "feat: add NewsNow and RSS adapters"
```

### Task 4: Observation Ingestion, Ranking History, And Health API

**Files:**
- Create: `backend/src/pir/trends/ingest.py`
- Create: `backend/src/pir/trends/ranking.py`
- Create: `backend/src/pir/api/routes/trends.py`
- Test: `backend/tests/trends/test_ingest.py`
- Test: `backend/tests/integration/api/test_trends.py`

**Interfaces:**
- Consumes: adapter results, `RawPayloadModel`, trend models
- Produces: idempotent observation storage, ranking history, trend health endpoints

- [ ] **Step 1: Test idempotent ingestion**

Insert the same `ProviderResult` twice and assert one observation row per
source item, while rank changes create a new observation timestamp without
duplicating the source item identity.

- [ ] **Step 2: Implement ingestion and ranking**

Implement:

```python
def ingest_trend_result(session: Session, result: ProviderResult) -> IngestSummary: ...
def rank_history(session: Session, source_id: uuid.UUID, limit: int = 100) -> list[RankPoint]: ...
```

Persist RawPayload before observations. Keep provider and source keys on every
row. Do not create canonical IntelligenceEvent records in this workstream.

- [ ] **Step 3: Add read-only operational routes**

Expose:

```text
POST /api/v1/trends/sources/{source_id}/fetch
GET  /api/v1/trends/sources/{source_id}/health
GET  /api/v1/trends/sources/{source_id}/history
```

All routes return explicit partial/unavailable states and stable OpenAPI
operation IDs.

- [ ] **Step 4: Verify and report**

```bash
uv run pytest backend/tests/trends backend/tests/integration/api/test_trends.py -q -W error
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run alembic upgrade head
uv run alembic check
```

Report the exact sidecar boundary, fallback behavior, migration revision,
tests, external-call count, and merge order to `00`. Do not merge or edit
project-state documents.
