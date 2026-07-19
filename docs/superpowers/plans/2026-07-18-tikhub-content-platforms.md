# TikHub Content Platforms Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add mock-first TikHub search, account, content-detail, comment, and bounded pagination adapters for Douyin, Xiaohongshu, Bilibili, and YouTube with explicit paid-call authorization.

**Architecture:** Workstream `04` owns TikHub protocol compatibility, endpoint selection, Provider candidate mapping, raw observations, and pagination. It consumes merged governance and operations services for capability selection, budget admission, audit, rate/circuit policy, and durable checkpoints. It does not create canonical intelligence entities.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, httpx2, Decimal, pytest, deterministic MockTransport fixtures

## Global Constraints

- Starting merged code baseline: `493eb378dc15329b1a7566bcbf029e435f420061`; implementation starts from the latest main containing this commit and the committed Wave 3 plans.
- Work only in `backend/src/pir/platforms`, `backend/tests/platforms`, TikHub fixtures, the named API route, model registry, and migration files.
- Migration slot: `0006_content_platforms`, directly after `0005_operations`.
- Automated tests perform zero live HTTP calls and use injected transports.
- No call may execute until Provider selection, price quote, spend cap, credential presence, user confirmation, durable ToolCall admission, rate limit, and circuit checks succeed.
- Cost amounts use Decimal with at most eight fractional digits; floats are rejected.
- Raw Provider responses are persisted before candidate observations.
- Provider-private fields stay in RawPayload; serialized canonical candidate JSON excludes `provider_fields`.
- Pagination is bounded by explicit max pages/items and checkpoints through the merged operations interface.
- No SDK source or generated files are copied into the repository.
- Do not modify `CURRENT_STATE.md`, `NEXT_STEPS.md`, Core contracts, canonical resolution code, or public-trend internals.

---

### Task 1: Platform Source And Observation Persistence

**Files:**
- Create: `backend/src/pir/platforms/__init__.py`
- Create: `backend/src/pir/platforms/models.py`
- Create: `backend/src/pir/platforms/repository.py`
- Create: `backend/migrations/versions/0006_content_platforms.py`
- Create: `backend/tests/platforms/test_platform_migration.py`
- Modify by 00-approved registry exception: `backend/src/pir/db/models/__init__.py`

**Interfaces:**
- Consumes: `Base`, `WorkspaceModel`, `RawPayloadModel`, revision `0005_operations`
- Produces: `PlatformSourceModel`, `PlatformObservationModel`, `PlatformRepository`

- [ ] **Step 1: Write the migration contract test**

Upgrade a fresh nested SQLite path to `0006_content_platforms`. Filter only
the known `knowledge_fts_` shadow tables and assert the exact application
table set includes every migration through `0005_operations` plus:

```python
{"platform_sources", "platform_observations"}
```

Assert revision identity, downgrade to `0005_operations`, re-upgrade, foreign
keys, and these uniqueness contracts:

```text
platform_sources:
  (workspace_id, provider, platform, capability, source_kind, source_key)
platform_observations:
  (source_id, observation_hash)
```

- [ ] **Step 2: Implement models and migration**

```python
class PlatformSourceModel(Base):
    __tablename__ = "platform_sources"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    provider: Mapped[str]
    platform: Mapped[str]
    capability: Mapped[str]
    source_kind: Mapped[str]  # search or account
    source_key: Mapped[str]
    config_json: Mapped[dict[str, Any]]
    enabled: Mapped[bool]
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]


class PlatformObservationModel(Base):
    __tablename__ = "platform_observations"
    id: Mapped[uuid.UUID]
    source_id: Mapped[uuid.UUID]
    raw_payload_id: Mapped[uuid.UUID]
    candidate_kind: Mapped[str]
    external_id: Mapped[str | None]
    observation_hash: Mapped[str]
    observed_at: Mapped[datetime]
    candidate_json: Mapped[dict[str, Any]]
```

Register only these two models in `pir.db.models`. Do not change Alembic
`env.py` or existing models.

- [ ] **Step 3: Add persistence round-trip tests**

Use real `uuid.UUID`, Decimal-free JSON, foreign-key enforcement, raw SQL,
flush/reload, duplicate rejection, and candidate serialization checks. Assert
`provider_fields` is absent from `candidate_json`.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/platforms/test_platform_migration.py -q -W error
uv run ruff check backend/src/pir/platforms backend/tests/platforms
uv run ruff format --check backend/src/pir/platforms backend/tests/platforms
uv run mypy backend/src/pir/platforms
git diff --check
git add backend/src/pir/platforms backend/migrations/versions/0006_content_platforms.py backend/tests/platforms/test_platform_migration.py backend/src/pir/db/models/__init__.py
git commit -m "feat: add content platform persistence"
```

### Task 2: TikHub Endpoint Manifest And Paid-Call Gate

**Files:**
- Create: `backend/src/pir/platforms/protocol.py`
- Create: `backend/src/pir/platforms/tikhub.py`
- Create: `backend/src/pir/platforms/endpoints.py`
- Create: `backend/tests/platforms/test_tikhub_gate.py`
- Create: `backend/tests/fixtures/tikhub/pricing.json`

**Interfaces:**
- Consumes: `ProviderSelection`, `GovernedJobRunner`, `ProviderResult`, injected `httpx2.Client`
- Produces: `TikHubEndpoint`, `TikHubPageResult`, `LiveCallPermit`, `TikHubAdapter`

- [ ] **Step 1: Freeze the Phase 0 endpoint manifest**

Define non-deprecated operations from the pinned inventory:

```text
Douyin:
  /api/v1/douyin/search/fetch_general_search_v2
  /api/v1/douyin/web/fetch_one_video_v2
  /api/v1/douyin/web/fetch_user_post_videos
  /api/v1/douyin/web/fetch_query_user
Xiaohongshu:
  /api/v1/xiaohongshu/web_v3/fetch_search_notes
  /api/v1/xiaohongshu/web_v3/fetch_note_detail
  /api/v1/xiaohongshu/web_v3/fetch_note_comments
  /api/v1/xiaohongshu/web_v3/fetch_user_info
  /api/v1/xiaohongshu/web_v3/fetch_user_notes
Bilibili:
  /api/v1/bilibili/web/fetch_general_search
  /api/v1/bilibili/web/fetch_one_video_v3
  /api/v1/bilibili/web/fetch_video_comments
  /api/v1/bilibili/web/fetch_user_profile
  /api/v1/bilibili/web/fetch_user_post_videos
YouTube:
  /api/v1/youtube/web_v2/get_general_search_v2
  /api/v1/youtube/web_v2/get_video_info
  /api/v1/youtube/web_v2/get_video_comments
  /api/v1/youtube/web_v2/get_channel_description
  /api/v1/youtube/web_v2/get_channel_videos
Pricing:
  /api/v1/tikhub/user/get_endpoint_info
  /api/v1/tikhub/user/calculate_price
```

Tests assert exact method/path/operation key and reject deprecated or
unregistered paths.

- [ ] **Step 2: Define explicit live authorization**

```python
class LiveCallPermit(BaseModel):
    endpoint_key: str
    api_key_present: Literal[True]
    quoted_cost: CostAmount
    spend_cap: CostAmount
    pricing_checked_at: UtcDatetime
    confirmation_id: str


class TikHubTransport(Protocol):
    def request(self, endpoint: TikHubEndpoint, parameters: dict[str, Any]) -> dict[str, Any]: ...
```

Reject missing credentials, quotes older than 15 minutes, mismatched units,
quoted cost above cap, absent confirmation, float amounts, unregistered
endpoint, and endpoint key mismatch before transport invocation. Tests inject
a UTC clock and assert request count remains zero for every rejected permit.
No secret enters logs, summaries, or API responses.

- [ ] **Step 3: Implement injected transport and health mapping**

Use bounded timeout and response-size limits. Map 401/403 to paused
authentication/permission health, 429 and transient 5xx to retryable errors,
and schema mismatch to degraded health. Do not implement automatic recharge.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/platforms/test_tikhub_gate.py -q -W error
uv run ruff check backend/src/pir/platforms backend/tests/platforms
uv run mypy backend/src/pir/platforms
git add backend/src/pir/platforms backend/tests/platforms backend/tests/fixtures/tikhub/pricing.json
git commit -m "feat: add gated TikHub endpoint manifest"
```

### Task 3: Four-Platform Mapping And Bounded Pagination

**Files:**
- Create: `backend/src/pir/platforms/mappers.py`
- Create: `backend/src/pir/platforms/pagination.py`
- Create: `backend/tests/platforms/test_tikhub_mapping.py`
- Create: `backend/tests/platforms/test_tikhub_pagination.py`
- Create: `backend/tests/fixtures/tikhub/douyin_page.json`
- Create: `backend/tests/fixtures/tikhub/xiaohongshu_page.json`
- Create: `backend/tests/fixtures/tikhub/bilibili_page.json`
- Create: `backend/tests/fixtures/tikhub/youtube_page.json`

**Interfaces:**
- Consumes: fixture payloads, `ContentCandidate`, `AccountCandidate`, `JobContext.save_checkpoint`
- Produces: `TikHubPageResult`, deterministic Provider candidates and cursor checkpoints

- [ ] **Step 1: Write mapper contract tests**

For each platform assert stable platform content/account IDs, URLs, content
type, author identity, UTC publication time, interaction metrics, request ID,
raw reference, and warning behavior for malformed sibling items. Comments and
replies remain source evidence in RawPayload; they do not become canonical
entities in workstream `04`.

- [ ] **Step 2: Implement strict mapping**

```python
def map_tikhub_page(
    endpoint: TikHubEndpoint,
    payload: dict[str, Any],
    collected_at: datetime,
) -> TikHubPageResult: ...
```

Convert source time to UTC before constructing candidates. Reject missing
required IDs. Never fabricate publication time, author ID, cursor, metrics, or
cost.

- [ ] **Step 3: Test and implement bounded pagination**

```python
def collect_pages(
    fetch_page: Callable[[str | None], TikHubPageResult],
    *,
    max_pages: int,
    max_items: int,
    initial_cursor: str | None,
    save_checkpoint: Callable[[str, dict[str, Any]], None],
) -> ProviderResult: ...
```

Test repeated cursor detection, max-page and max-item boundaries, partial
results, malformed page, restart from checkpoint, and checkpoint after each
successful page. A cursor is Provider-private and never enters canonical
candidate fields.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/platforms/test_tikhub_mapping.py backend/tests/platforms/test_tikhub_pagination.py -q -W error
uv run pytest backend/tests/platforms -q -W error
git add backend/src/pir/platforms backend/tests/platforms backend/tests/fixtures/tikhub
git commit -m "feat: map bounded TikHub platform pages"
```

### Task 4: Observation Ingestion And Local API

**Files:**
- Create: `backend/src/pir/platforms/ingest.py`
- Create: `backend/src/pir/api/routes/platforms.py`
- Modify: `backend/src/pir/main.py`
- Create: `backend/tests/platforms/test_ingest.py`
- Create: `backend/tests/integration/api/test_platforms.py`

**Interfaces:**
- Consumes: `ProviderResult`, `RawPayloadModel`, platform models, `GovernedJobRunner`
- Produces: idempotent observations and loopback-only platform source/status/fetch APIs

- [ ] **Step 1: Test idempotent ingestion**

Persist RawPayload before observations. Re-ingesting the same source/result
creates no duplicate observation; changed metrics produce a new observation
hash. Candidate JSON excludes Provider-private fields.

- [ ] **Step 2: Implement ingestion**

```python
def ingest_platform_result(
    session: Session,
    source_id: uuid.UUID,
    result: ProviderResult,
) -> PlatformIngestSummary: ...
```

Validate provider/platform/capability against the configured source. Preserve
partial warnings and raw references. Do not create canonical events, content,
or accounts.

- [ ] **Step 3: Add local APIs**

```text
GET  /api/v1/platforms/sources
GET  /api/v1/platforms/sources/{source_id}/observations
POST /api/v1/platforms/sources/{source_id}/fetch
GET  /api/v1/platforms/tikhub/health
```

Require loopback bind and loopback client. Scope all source/observation reads
by workspace. Fetch defaults to mock/dry-run; live mode requires a validated
`LiveCallPermit` and merged 05/07 execution path. Return observable pending,
running, partial, success, or failure state and stable operation IDs.

- [ ] **Step 4: Full workstream verification**

```bash
uv run pytest backend/tests/platforms backend/tests/integration/api/test_platforms.py backend/tests/contract/test_openapi.py -q -W error
uv run pytest backend/tests -q -W error
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv lock --check
uv run alembic upgrade head
uv run alembic current
uv run alembic check
git diff --check
```

Report exact endpoint manifest, request count, credential/spend evidence,
migration revision, candidate counts, partial pagination behavior, and merge
order to `00`. Do not perform a live call without a new explicit user
confirmation and recorded spend cap.
