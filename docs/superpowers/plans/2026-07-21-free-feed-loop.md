# 免费 RSS/Atom 数据闭环 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans or `superpowers:subagent-driven-development` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让已配置且启用的免费 RSS/Atom 来源只能由用户显式触发进行 SSRF-safe 抓取，并以 durable Job、canonical resolution 和首页可观察结果完成闭环。

**Architecture:** 新增可注入 resolver/连接绑定 transport 的 free-feed 服务，复用 `TrendSourceModel`、`RawPayloadModel`、`TrendObservationModel`、`resolve_provider_result` 与 `JobModel`。HTTP API 先持久化 Job，再由 scheduler handler 在数据库 transaction 外执行外部调用；React RadarHeader 使用生成的 OpenAPI 类型触发并刷新 radar。

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, httpx2-compatible protocol, Pydantic 2, React 19, TypeScript, TanStack Query, Vitest, Playwright, uv, pnpm.

## Global Constraints

- 只抓 `provider=rss`、`source_kind=feed`、`enabled=True` 的当前 workspace 来源；无 scheduler/boot 网络请求。
- HTTPS only；credentials/fragment 禁止；每跳 DNS/IP 验证且连接绑定解析地址；最多 3 redirects、10 seconds、2,000,000 bytes、50 entries/source。
- 不能读取 secrets、调用 TikHub/QVeris/TrendRadar 或创建 ToolCall、budget、ledger；费用为 0。
- 无新表、无 Alembic migration；不修改 canonical intelligence schema、评分、`CURRENT_STATE.md` 或 `NEXT_STEPS.md`。
- 所有 Task 先 RED 再 GREEN；每项单独 commit，并在 commit 前执行该项 targeted tests/lint/typecheck。
- **窄合同裁决前置条件：** 总控必须批准 `JobExecutionResult`/`Scheduler` 传播 `partially_succeeded` 终态；未批准不得写生产代码。

---

### Task 1: 安全的解析-连接绑定 RSS Transport

**Files:**
- Create: `backend/src/pir/trends/free_feed.py`
- Create: `backend/tests/trends/test_free_feed_transport.py`
- Modify: `backend/src/pir/trends/rss.py`
- Modify: `backend/src/pir/trends/__init__.py`

**Interfaces:**
- Produces `Resolver`, `BoundTransport`, `SafeFeedFetcher.fetch(endpoint: str) -> bytes` and `FreeFeedFetchError(error_code: str)`.
- Consumes `RSSAdapter` XML mapping via a controlled bytes response, never `RSSAdapter`-owned DNS.

- [ ] **Step 1: Write RED tests** for `https://example.test/feed` with injected resolver/transport: public A/AAAA succeeds; credentials, fragment, HTTP and `127.0.0.1`/RFC1918/link-local/multicast/unspecified/reserved fail; redirect target is revalidated; a transport assertion proves it receives the validated address rather than hostname DNS.
- [ ] **Step 2: Run RED.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/trends/test_free_feed_transport.py -q -W error`
  Expected: collection fails because `pir.trends.free_feed` does not exist.
- [ ] **Step 3: Implement minimum safe fetcher.** Parse with `urllib.parse.urlsplit`; reject invalid authority; resolve every hop; filter `ipaddress.ip_address(value).is_global`; pass `(hostname, validated_ip, port=443)` to `BoundTransport`; cap streamed chunks before XML; enforce `follow_redirects=False`, 3 hops, and 10-second total timeout.
- [ ] **Step 4: Extend RED suite** for response cap, timeout, HTTP status, invalid XML, Atom identity and `limit=50`; implement the smallest adapter boundary that maps fetched bytes without a second request.
- [ ] **Step 5: Run GREEN and quality checks.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/trends/test_free_feed_transport.py backend/tests/trends/test_rss_adapter.py -q -W error`
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend/src/pir/trends backend/tests/trends && UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend/src/pir/trends backend/tests/trends`
- [ ] **Step 6: Commit.**
  `git add backend/src/pir/trends backend/tests/trends/test_free_feed_transport.py && git commit -m "feat: add safe free feed transport"`

### Task 2: Durable Job Handler And Intelligence Ingestion

**Files:**
- Create: `backend/src/pir/trends/free_feed_job.py`
- Create: `backend/tests/trends/test_free_feed_job.py`
- Modify: `backend/src/pir/operations/runner.py`
- Modify: `backend/src/pir/operations/scheduler.py`
- Modify: `backend/tests/operations/test_scheduler.py`

**Interfaces:**
- Consumes `JobContext`, enabled `TrendSourceModel`, `SafeFeedFetcher`, `ingest_trend_result`, `resolve_provider_result`.
- Produces `run_free_feed_job(context) -> JobExecutionResult`, `FreeFeedRunSummary` with source results and terminal `succeeded|partially_succeeded|failed`.

- [ ] **Step 1: Write RED tests** using a session factory plus mock resolver/transport: the handler starts after Job is committed; a source failure does not block another source; successful source creates RawPayload, TrendObservation and canonical event/content; same Job is replay-safe and does not duplicate data; no ToolCall/CostLedger rows exist.
- [ ] **Step 2: Add the narrow operations RED test.** A handler returning `JobExecutionResult(summary={}, terminal_status="partially_succeeded")` leads to a fenced job row with `partially_succeeded` status and attempt outcome `succeeded`, while omitted status remains existing `succeeded`; runtime rejects any other terminal status.
- [ ] **Step 3: Run RED.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/trends/test_free_feed_job.py backend/tests/operations/test_scheduler.py -q -W error`
  Expected: missing free-feed job module and `terminal_status` argument.
- [ ] **Step 4: Implement minimum handler and narrow Scheduler propagation.** Load only matching enabled sources sorted by id; fetch with no Session transaction open; for each successful ProviderResult open a short session, call `ingest_trend_result`, locate its raw payload, then call `resolve_provider_result`; serialize source-safe counts/errors into job summary. Scheduler must fence and persist `partially_succeeded` exactly like other terminal outcomes.
- [ ] **Step 5: Run GREEN.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/trends/test_free_feed_job.py backend/tests/trends/test_ingest.py backend/tests/intelligence/test_resolution.py backend/tests/operations/test_scheduler.py -q -W error`
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src`
- [ ] **Step 6: Commit.**
  `git add backend/src/pir/trends/free_feed_job.py backend/src/pir/operations backend/tests/trends/test_free_feed_job.py backend/tests/operations/test_scheduler.py && git commit -m "feat: run free feeds as durable jobs"`

### Task 3: Loopback API And Generated Contract

**Files:**
- Modify: `backend/src/pir/api/routes/trends.py`
- Modify: `backend/src/pir/main.py`
- Create: `backend/tests/integration/api/test_free_feed_loop.py`
- Modify: `backend/tests/contract/test_openapi.py`
- Modify: `frontend/openapi.json`
- Modify: `frontend/src/api/schema.d.ts`

**Interfaces:**
- Produces `POST /api/v1/trends/free-feeds/fetch` and `GET /api/v1/trends/free-feeds/jobs/{job_id}`, generated operation IDs `fetch_free_feeds` and `get_free_feed_job`.
- Request: `{workspace_id: UUID, idempotency_key: UUID}`; response carries operation id, overall status, source result list and no raw endpoints/payload.

- [ ] **Step 1: Write RED API tests** for missing/cross-workspace job 404, loopback 403, disabled sources skipped, idempotency returns same Job, success/partial/failure wire status and source error codes; use injected mock fetcher only.
- [ ] **Step 2: Run RED.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/integration/api/test_free_feed_loop.py backend/tests/contract/test_openapi.py -q -W error`
- [ ] **Step 3: Implement router DTOs.** Commit Job before executing `Scheduler.run_once`; authenticate loopback with existing route convention; store no endpoint in response or Job progress; provide status retrieval from persisted summary.
- [ ] **Step 4: Generate OpenAPI types and run GREEN.**
  `cd frontend && pnpm api:generate && pnpm test -- --run src/api/client.test.ts`
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/integration/api/test_free_feed_loop.py backend/tests/contract/test_openapi.py -q -W error`
- [ ] **Step 5: Commit.**
  `git add backend/src/pir/api/routes/trends.py backend/src/pir/main.py backend/tests/integration/api/test_free_feed_loop.py backend/tests/contract/test_openapi.py frontend/openapi.json frontend/src/api/schema.d.ts && git commit -m "feat: expose free feed fetch api"`

### Task 4: Radar Command And Source Results

**Files:**
- Modify: `frontend/src/features/radar/api.ts`
- Modify: `frontend/src/features/radar/RadarPage.tsx`
- Modify: `frontend/src/features/radar/radar.css`
- Modify: `frontend/src/features/radar/RadarPage.test.tsx`

**Interfaces:**
- Consumes generated `fetch_free_feeds` response and `WorkbenchSettings`.
- Produces `useFreeFeedFetch(settings)` and an accessible RadarHeader command with source-level status surface.

- [ ] **Step 1: Write RED Vitest cases**: configured page renders enabled command; click emits one POST with UUID idempotency key, disables while pending, renders source-level completion results, then invalidates/refetches `["radar", workspaceId, profileDraftId]`; disabled/no-source and failure leave Radar content intact.
- [ ] **Step 2: Run RED.**
  `cd frontend && pnpm test -- --run src/features/radar/RadarPage.test.tsx`
- [ ] **Step 3: Implement smallest mutation/UI.** Use `apiClient.POST` and TanStack Query mutation; maintain a request key per workspace; icon plus command text; use semantic live region; map response status/error codes without exposing endpoint; apply bounded grid/wrapping CSS at mobile width.
- [ ] **Step 4: Run GREEN.**
  `cd frontend && pnpm test -- --run src/features/radar/RadarPage.test.tsx src/features/radar/presentation.test.ts`
  `cd frontend && pnpm lint && pnpm typecheck && pnpm build`
- [ ] **Step 5: Commit.**
  `git add frontend/src/features/radar && git commit -m "feat: add free feed refresh to radar"`

### Task 5: End-to-End Verification And Review

**Files:** no production changes expected.

- [ ] **Step 1: Re-read the spec and map each requirement to Tasks 1-4; record any gap before running gates.**
- [ ] **Step 2: Run targeted backend suite.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/trends/test_free_feed_transport.py backend/tests/trends/test_free_feed_job.py backend/tests/integration/api/test_free_feed_loop.py -q -W error`
- [ ] **Step 3: Run backend gate.**
  `UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend && UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend && UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src && UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error`
- [ ] **Step 4: Run frontend gate.**
  `cd frontend && pnpm lint && pnpm typecheck && pnpm test -- --run && pnpm build`
- [ ] **Step 5: Run Playwright three viewport acceptance** (`1440x900`, `1024x768`, `390x844`) using only mock/local transport; assert button behavior, source results, refreshed radar and no horizontal overflow. This is a higher-cost browser gate and must be explicitly reported with screenshots/evidence.
- [ ] **Step 6: Run `graphify --update .`; verify `graphify-out/` remains untracked.**
- [ ] **Step 7: Independent review, inspect full diff/status and commits, then report SHA-256 hashes, commands/results and merge recommendation. Do not push or merge.**
