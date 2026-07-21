# PIR First-run Onboarding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 让新用户无需手填 UUID 即可创建或发现 Workspace、只读知识源、confirmed Profile 与免费 RSS 来源，并从四步向导进入今日情报。

**Architecture:** 新增 `pir.setup` 应用服务和 loopback-only setup router，复用现有 `0007` 数据表，以稳定 UUID 和阶段式持久化实现可重试 bootstrap。React 在现有 SettingsProvider 外增加 SetupGate，所有 DTO 继续来自 OpenAPI；跨平台 Python 启动器统一 setup/dev/verify 命令。

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2, SQLite, Pydantic 2, React 19, TypeScript, TanStack Query, Vitest, Playwright, uv, pnpm.

## Global Constraints

- 不新增 Alembic revision，不修改 canonical intelligence、评分、预算或 Provider 核心合同。
- bootstrap 不发起任何 HTTP 请求；TikHub、QVeris、TrendRadar 与所有付费 Provider 保持关闭。
- 用户 Markdown 只读；只有未提供路径时可在 `PIR_DATA_DIR` 创建一次 app-owned profile 文件，且绝不覆盖。
- `UtcDatetime` 继续只接受 UTC offset zero；Decimal 合同不变。
- 前端只使用生成 OpenAPI 类型，不手写重复 backend DTO。
- API 仅允许 loopback bind 与 loopback client。
- 所有 Task 使用 TDD，测试 warning 视为 error；每个 Task 单独提交。
- 修改代码后在分支收尾执行 `graphify update .`；`graphify-out/` 不提交。

---

### Task 1: Setup Catalog And Discovery Contract

**Files:**
- Create: `backend/src/pir/setup/__init__.py`
- Create: `backend/src/pir/setup/catalog.py`
- Create: `backend/src/pir/setup/state.py`
- Create: `backend/src/pir/api/routes/setup.py`
- Create: `backend/tests/setup/test_state.py`
- Create: `backend/tests/integration/api/test_setup.py`
- Modify: `backend/src/pir/core/settings.py`
- Modify: `backend/src/pir/main.py`
- Modify: `backend/tests/contract/test_openapi.py`

**Interfaces:**
- Consumes: `WorkspaceModel`, `KnowledgeSourceModel`, `ProfileDraftModel`, `TrendSourceModel`, `PlatformSourceModel`, request app version, SQLite `alembic_version`.
- Produces: `FREE_FEED_CATALOG`, `SetupState`, `load_setup_state(session, api_version)`, operation IDs `get_setup_catalog` and `get_setup_state`.

- [ ] **Step 1: Write failing catalog and empty-state tests**

Create `backend/tests/setup/test_state.py` with a temporary SQLite engine that creates `Base.metadata`, then assert:

```python
def test_empty_setup_state_is_unconfigured(session: Session) -> None:
    state = load_setup_state(session, api_version="0.1.0")
    assert state.ready is False
    assert state.workspaces == ()
    assert state.database_revision is None
    assert state.paid_providers_enabled is False


def test_catalog_is_static_https_and_disabled_by_default() -> None:
    assert {item.key for item in FREE_FEED_CATALOG} == {
        "world",
        "technology",
        "ai-development",
    }
    assert all(item.url.startswith("https://") for item in FREE_FEED_CATALOG)
    assert all(item.enabled_by_default is False for item in FREE_FEED_CATALOG)
```

Create `backend/tests/integration/api/test_setup.py` and assert GET catalog/state return 200 without external transport calls.

- [ ] **Step 2: Run RED**

Run:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest \
  backend/tests/setup/test_state.py \
  backend/tests/integration/api/test_setup.py -q -W error
```

Expected: collection fails with `ModuleNotFoundError: No module named 'pir.setup'`.

- [ ] **Step 3: Add settings and catalog types**

Add to `Settings`:

```python
data_dir: Path = Path("./data")
```

Define immutable catalog entries:

```python
@dataclass(frozen=True, slots=True)
class FreeFeed:
    key: str
    name: str
    category: str
    url: str
    language: str
    enabled_by_default: bool = False


FREE_FEED_CATALOG = (
    FreeFeed("world", "BBC World", "国际新闻", "https://feeds.bbci.co.uk/news/world/rss.xml", "en"),
    FreeFeed("technology", "TechCrunch", "科技", "https://techcrunch.com/feed/", "en"),
    FreeFeed("ai-development", "Hacker News", "AI 与开发", "https://hnrss.org/frontpage", "en"),
)
```

- [ ] **Step 4: Implement setup state projection**

Create frozen dataclasses in `state.py`:

```python
@dataclass(frozen=True, slots=True)
class SourceSummary:
    id: uuid.UUID
    kind: str
    name: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class WorkspaceSetupState:
    id: uuid.UUID
    name: str
    industry: str | None
    profile_draft_id: uuid.UUID | None
    knowledge_sources: tuple[SourceSummary, ...]
    rss_sources: tuple[SourceSummary, ...]
    platform_sources: tuple[SourceSummary, ...]
    ready: bool
    needs_profile: bool
    needs_sources: bool


@dataclass(frozen=True, slots=True)
class SetupState:
    api_version: str
    database_revision: str | None
    paid_providers_enabled: bool
    ready: bool
    workspaces: tuple[WorkspaceSetupState, ...]
```

`load_setup_state()` must use deterministic ordering by name/id, select the latest confirmed Profile by `confirmed_at DESC, id DESC`, expose no payloads or secrets, and read revision with:

```python
revision = session.execute(text("SELECT version_num FROM alembic_version")).scalar_one_or_none()
```

Catch `OperationalError` only for test databases without the version table and return `None`.

- [ ] **Step 5: Add loopback router and response models**

In `routes/setup.py`, define `require_loopback_setup()` using the same bind/client checks as operations and response models mirroring the dataclasses. Routes:

```python
@router.get("/catalog", operation_id="get_setup_catalog", response_model=list[FreeFeedResponse])
def get_setup_catalog(_: None = Depends(require_loopback_setup)) -> list[FreeFeedResponse]:
    return [FreeFeedResponse.model_validate(asdict(item)) for item in FREE_FEED_CATALOG]


@router.get("/state", operation_id="get_setup_state", response_model=SetupStateResponse)
def get_setup_state(request: Request, session: Session = session_dependency) -> SetupStateResponse:
    state = load_setup_state(session, api_version=request.app.version)
    return SetupStateResponse.from_state(state)
```

Register `setup_router` under `/api/v1` in `create_app()`.

- [ ] **Step 6: Extend OpenAPI contract test and run GREEN**

Assert exact operation IDs. Run targeted tests, Ruff, format and mypy:

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup backend/tests/integration/api/test_setup.py backend/tests/contract/test_openapi.py -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend/src/pir/setup backend/src/pir/api/routes/setup.py backend/tests/setup backend/tests/integration/api/test_setup.py
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend/src/pir/setup backend/src/pir/api/routes/setup.py backend/tests/setup backend/tests/integration/api/test_setup.py
UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src
```

Expected: all pass, no warnings.

- [ ] **Step 7: Commit Task 1**

```bash
git add backend/src/pir/setup backend/src/pir/api/routes/setup.py backend/src/pir/core/settings.py backend/src/pir/main.py backend/tests/setup backend/tests/integration/api/test_setup.py backend/tests/contract/test_openapi.py
git commit -m "feat: add setup discovery api"
```

---

### Task 2: Idempotent Bootstrap Service

**Files:**
- Create: `backend/src/pir/setup/bootstrap.py`
- Create: `backend/tests/setup/test_bootstrap.py`
- Modify: `backend/src/pir/setup/__init__.py`
- Modify: `backend/src/pir/api/routes/setup.py`
- Modify: `backend/tests/integration/api/test_setup.py`
- Modify: `backend/tests/contract/test_openapi.py`

**Interfaces:**
- Consumes: `FREE_FEED_CATALOG`, existing knowledge scanner/sync/profile services and current ORM models.
- Produces: `BootstrapInput`, `BootstrapResult`, `bootstrap_workspace(session, request, data_dir)`, `POST /api/v1/setup/bootstrap`, operation ID `bootstrap_setup`.

- [ ] **Step 1: Write failing idempotency and no-network tests**

Create tests that patch `httpx2.Client.send` to raise if called and execute:

```python
request = BootstrapInput(
    idempotency_key=uuid.UUID("00000000-0000-4000-8000-000000000099"),
    workspace_name="我的情报雷达",
    industry="内容科技",
    knowledge_path=None,
    rss_catalog_keys=("world",),
    custom_rss_urls=(),
)
first = bootstrap_workspace(session, request, data_dir=tmp_path / "data")
second = bootstrap_workspace(session, request, data_dir=tmp_path / "data")
assert first.workspace_id == second.workspace_id
assert first.knowledge_source_id == second.knowledge_source_id
assert first.profile_draft_id == second.profile_draft_id
assert first.rss_source_ids == second.rss_source_ids
assert first.indexed_count == 1
assert second.unchanged_count == 1
assert first.ready is True
assert second.ready is True
assert session.scalar(select(func.count()).select_from(WorkspaceModel)) == 1
assert session.scalar(select(func.count()).select_from(KnowledgeSourceModel)) == 1
assert session.scalar(select(func.count()).select_from(ProfileDraftModel)) == 1
assert session.scalar(select(func.count()).select_from(TrendSourceModel)) == 1
```

Also assert the app-owned `profile.md` contains only submitted name/industry headings and is unchanged after retry.

- [ ] **Step 2: Write failing user-path and validation tests**

Tests must cover:

- existing Markdown file and directory are byte/hash/mtime identical before and after bootstrap;
- missing path, non-Markdown file, catalog key not found, `http`, URL credentials, fragments, and empty host fail before creating RSS sources;
- same idempotency key with a different workspace name returns `BootstrapConflictError`;
- an injected failure after Workspace creation leaves a discoverable partial state and retry completes without duplicates;
- two custom URLs that normalize to the same URL create one source.

- [ ] **Step 3: Run RED**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup/test_bootstrap.py -q -W error
```

Expected: import fails because `pir.setup.bootstrap` is absent.

- [ ] **Step 4: Implement validation and stable identities**

Use a fixed namespace and helpers:

```python
SETUP_NAMESPACE = uuid.UUID("b9fe7cf3-23cd-4f55-b35c-6f6a3051d75b")


def workspace_id_for(key: uuid.UUID) -> uuid.UUID:
    return uuid.uuid5(SETUP_NAMESPACE, f"workspace:{key}")


def source_id_for(workspace_id: uuid.UUID, kind: str, identity: str) -> uuid.UUID:
    return uuid.uuid5(SETUP_NAMESPACE, f"{workspace_id}:{kind}:{identity}")
```

Normalize feed URLs with `urlsplit`; require `https`, hostname, no username/password/fragment, lowercase hostname, default port removal, empty fragment and path `/` when missing. Store normalized URL in `config_json["endpoint"]`; derive `source_key` from SHA-256 URL digest.

Resolve knowledge path strictly. Files must use `.md` or `.markdown`; directories pass through to the existing scanner. App-owned path is `<data_dir>/workspaces/<workspace-id>/profile.md` and is created with mode `x` after parent creation. Existing app-owned files are read, never overwritten.

- [ ] **Step 5: Implement staged bootstrap**

Use `BootstrapInput` and `BootstrapResult` frozen dataclasses. `BootstrapResult` has `workspace_id`, `knowledge_source_id`, `profile_draft_id`, `rss_source_ids`, `completed_stages`, `indexed_count`, `unchanged_count`, `missing_count`, `unreadable_count`, `warnings` and `ready`. Stages:

```python
workspace = _get_or_create_workspace(session, request)
knowledge_source = _get_or_create_knowledge_source(
    session,
    workspace=workspace,
    request=request,
    data_dir=data_dir,
)
sync_result = sync_source(session, knowledge_source.id)
profile = _get_or_create_confirmed_profile(
    session,
    workspace_id=workspace.id,
    source_id=knowledge_source.id,
)
rss_sources = _get_or_create_rss_sources(
    session,
    workspace_id=workspace.id,
    request=request,
)
return BootstrapResult(
    workspace_id=workspace.id,
    knowledge_source_id=knowledge_source.id,
    profile_draft_id=profile.id,
    rss_source_ids=tuple(source.id for source in rss_sources),
    completed_stages=("workspace", "knowledge", "profile", "sources"),
    indexed_count=sync_result.indexed_count,
    unchanged_count=sync_result.unchanged_count,
    missing_count=sync_result.missing_count,
    unreadable_count=sync_result.unreadable_count,
    warnings=(),
    ready=True,
)
```

Each existing service commit is accepted as a durable stage. Before creating a new confirmed draft, find confirmed drafts for the Workspace with identical `profile_json["source_ids"]`; call `confirm_profile_draft()` to validate its current source hash. If stale, create and confirm a new draft. Never downgrade or delete old drafts.

Convert expected validation failures to `BootstrapValidationError(stage, message)` and identity mismatch to `BootstrapConflictError`. Unexpected exceptions rollback only the current Session transaction and propagate.

- [ ] **Step 6: Add POST route and structured errors**

Request model:

```python
class BootstrapRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    idempotency_key: uuid.UUID
    workspace_name: str = Field(min_length=1, max_length=200)
    industry: str | None = Field(default=None, max_length=200)
    knowledge_path: str | None = None
    rss_catalog_keys: list[str] = Field(default_factory=list, max_length=20)
    custom_rss_urls: list[str] = Field(default_factory=list, max_length=20)
```

Trim text in a model validator and reject empty names. Map validation errors to 422 with `{failed_stage, message}` and conflicts to 409. Response contains IDs, completed stages, sync counts, warnings, and `ready`.

- [ ] **Step 7: Run GREEN and full backend regression**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup backend/tests/integration/api/test_setup.py backend/tests/contract/test_openapi.py -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend
UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src
UV_CACHE_DIR=/tmp/pir-uv-cache uv run alembic check
```

Expected: all pass; Alembic remains `0007_intelligence_resolution`, no drift.

- [ ] **Step 8: Commit Task 2**

```bash
git add backend/src/pir/setup backend/src/pir/api/routes/setup.py backend/tests/setup backend/tests/integration/api/test_setup.py backend/tests/contract/test_openapi.py
git commit -m "feat: bootstrap local workspace"
```

---

### Task 3: Onboarding UI And Workspace Discovery

**Files:**
- Create: `frontend/src/features/setup/api.ts`
- Create: `frontend/src/features/setup/SetupGate.tsx`
- Create: `frontend/src/features/setup/SetupGate.test.tsx`
- Create: `frontend/src/features/setup/OnboardingPage.tsx`
- Create: `frontend/src/features/setup/OnboardingPage.test.tsx`
- Create: `frontend/src/features/setup/WorkspaceSwitcher.tsx`
- Create: `frontend/src/features/setup/setup.css`
- Modify: `frontend/src/app/App.tsx`
- Modify: `frontend/src/app/Shell.tsx`
- Modify: `frontend/src/features/settings/SettingsContext.tsx`
- Modify: `frontend/src/features/settings/SettingsPage.tsx`
- Modify: `frontend/src/features/settings/settings.ts`
- Modify: `frontend/src/test/render.tsx`
- Modify: `frontend/openapi.json`
- Modify: `frontend/src/api/schema.d.ts`

**Interfaces:**
- Consumes: generated `SetupStateResponse`, `FreeFeedResponse`, `BootstrapRequest`, `BootstrapResponse`.
- Produces: automatic settings selection, four-step onboarding, Workspace switcher, read-only advanced IDs.

- [ ] **Step 1: Regenerate OpenAPI and verify generated-only diff**

```bash
pnpm --dir frontend api:generate
git diff -- frontend/openapi.json frontend/src/api/schema.d.ts
```

Expected: setup paths and schemas only; no manually authored DTO.

- [ ] **Step 2: Write SetupGate RED tests**

Mock `apiClient.GET` and assert:

```tsx
it("shows onboarding when no workspace exists", async () => {
  mockState({ ready: false, workspaces: [] });
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByRole("heading", { name: "创建你的情报雷达" })).toBeVisible();
});

it("auto-selects the single ready workspace", async () => {
  mockState(singleReadyWorkspace);
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByText("工作台")).toBeVisible();
  expect(readSettings().workspaceId).toBe(ids.workspace);
  expect(readSettings().profileDraftId).toBe(ids.profile);
});
```

Also cover multiple Workspace selection, partial state, API failure preserving localStorage, and checking skeleton.

- [ ] **Step 3: Write onboarding RED tests**

Test the four steps with `userEvent`: workspace name, optional knowledge path, feed checkboxes/custom URL, confirmation summary, POST body, pending state, backend stage error, retry, completion save and navigation to `/`.

Assert no UUID input is rendered and advanced IDs are read-only `<code>` values.

- [ ] **Step 4: Run RED**

```bash
pnpm --dir frontend test --run src/features/setup
```

Expected: imports fail because setup components do not exist.

- [ ] **Step 5: Implement setup API helpers and settings selection**

`api.ts` exports typed functions calling generated paths. Extend SettingsContext with:

```ts
selectWorkspace(workspace: SetupWorkspaceResponse) {
  save({
    ...settings,
    workspaceId: workspace.id,
    profileDraftId: workspace.profile_draft_id ?? "",
    knowledgeSourceId: workspace.knowledge_sources[0]?.id,
    platformSourceId: workspace.platform_sources[0]?.id,
  });
}
```

Keep old localStorage parsing backward compatible. `hasRadarSettings()` remains strict so a partial Workspace cannot query Radar.

- [ ] **Step 6: Implement SetupGate and onboarding state machine**

Use TanStack Query for catalog/state and a mutation for bootstrap. `SetupGate` rules:

```tsx
if (state.isPending) return <SetupSkeleton />;
if (state.isError && hasRadarSettings(settings)) return <SetupConnectionBanner>{children}</SetupConnectionBanner>;
if (state.isError) return <SetupUnavailable />;
if (!state.data.workspaces.length) return <OnboardingPage />;
if (state.data.workspaces.length === 1 && state.data.workspaces[0].ready) select once and render children;
return <WorkspaceChooser />;
```

Avoid state updates during render; selection happens in `useEffect` keyed by Workspace identity. Onboarding uses explicit step state `workspace | knowledge | feeds | confirm`, stable buttons, and `crypto.randomUUID()` generated once per draft with `useState` initializer.

- [ ] **Step 7: Add WorkspaceSwitcher and simplify Settings**

Place icon+name switcher in `Shell` header. It displays current Workspace and a native/select menu for known Workspaces. Settings removes editable required UUID fields and adds a `<details>` advanced section containing read-only IDs with copy icon buttons and accessible labels/tooltips.

- [ ] **Step 8: Style and run frontend GREEN**

Add unframed setup page bands, maximum content width, four-step progress, compact source check rows, responsive single-column mobile layout, stable 40px controls, 8px-or-less radii, no gradients/orbs/nested cards, zero negative letter spacing.

Run:

```bash
pnpm --dir frontend test --run
pnpm --dir frontend lint
pnpm --dir frontend typecheck
pnpm --dir frontend build
```

Expected: all pass.

- [ ] **Step 9: Commit Task 3**

```bash
git add frontend
git commit -m "feat(frontend): add first-run onboarding"
```

---

### Task 4: Launcher, Browser Acceptance And Workstream Exit

**Files:**
- Create: `scripts/pir.py`
- Create: `backend/tests/setup/test_launcher.py`
- Modify: `frontend/e2e/fixtures/api.ts`
- Modify: `frontend/e2e/workbench.spec.ts`
- Modify: `README.md`
- Modify: `frontend/README.md`
- Modify: `.env.example`
- Modify: `CURRENT_STATE.md`
- Modify: `NEXT_STEPS.md`

**Interfaces:**
- Consumes: setup API/UI from Tasks 1-3, `uv`, `pnpm`, Alembic, uvicorn and Vite.
- Produces: `python scripts/pir.py setup|dev|verify`, full desktop/tablet/mobile first-run proof.

- [ ] **Step 1: Write launcher RED tests**

Load `scripts/pir.py` with `runpy`/importlib and inject a command runner. Tests assert exact command sequences:

```python
assert setup_commands == [
    ("uv", "sync", "--all-groups", "--locked"),
    ("pnpm", "--dir", "frontend", "install", "--frozen-lockfile"),
    ("uv", "run", "alembic", "upgrade", "head"),
]
assert ("uv", "run", "pytest", "backend/tests", "-q", "-W", "error") in verify_commands
assert ("pnpm", "--dir", "frontend", "build") in verify_commands
```

Test missing executable diagnostics, child failure exit propagation, signal-driven dev shutdown, and that command/log output never includes environment values whose key contains `KEY`, `TOKEN`, `SECRET`, `PASSWORD`, or `CREDENTIAL`.

- [ ] **Step 2: Run launcher RED**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup/test_launcher.py -q -W error
```

Expected: `scripts/pir.py` missing.

- [ ] **Step 3: Implement cross-platform launcher**

Use only Python stdlib. Public interfaces are `setup(runner: Runner = subprocess.run) -> int`, `verify(runner: Runner = subprocess.run) -> int`, `dev(popen: PopenFactory = subprocess.Popen) -> int`, and `main(argv: Sequence[str] | None = None) -> int`. Every function returns the first non-zero child exit code, otherwise zero.

Resolve repository root from `__file__`, set `UV_CACHE_DIR` only when absent, never print full environment, bind services to `127.0.0.1`, and terminate both children on `KeyboardInterrupt` or either child exit. `dev` must run migration first, then:

```text
uv run uvicorn pir.main:app --app-dir backend/src --host 127.0.0.1 --port 8765
pnpm --dir frontend dev --host 127.0.0.1
```

- [ ] **Step 4: Add onboarding Playwright fixture and RED test**

Extend fixture with mutable setup state and routes for catalog/state/bootstrap. Test first-run flow for all three projects, then assert:

- completion reaches Today Radar;
- localStorage contains selected IDs;
- no editable UUID inputs;
- no blocked or escaped network requests;
- no TikHub/QVeris route was requested;
- screenshot has no horizontal overflow or element overlap.

- [ ] **Step 5: Run Playwright GREEN and visual inspection**

```bash
pnpm --dir frontend playwright test
```

Inspect all desktop/mobile screenshots with `view_image`; verify the browser viewport shows non-overlapping progress, source choices, confirmation and final Radar. Fix only onboarding-owned CSS/components and repeat until clean.

- [ ] **Step 6: Update documentation and environment example**

Add `PIR_DATA_DIR=./data`. README quick start becomes:

```bash
python3 scripts/pir.py setup
python3 scripts/pir.py dev
```

Document URLs `http://127.0.0.1:5173` and `http://127.0.0.1:8765/docs`, first-run behavior, no-paid-call boundary, and `python3 scripts/pir.py verify`.

Update state documents only after fresh verification, replacing manual UUID limitation with the verified onboarding evidence. Keep live Provider gaps explicit.

- [ ] **Step 7: Run complete exit gate**

```bash
UV_CACHE_DIR=/tmp/pir-uv-cache uv lock --check
UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend scripts
UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend scripts
UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src
UV_CACHE_DIR=/tmp/pir-uv-cache uv run alembic upgrade head
UV_CACHE_DIR=/tmp/pir-uv-cache uv run alembic current
UV_CACHE_DIR=/tmp/pir-uv-cache uv run alembic check
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend test --run
pnpm --dir frontend lint
pnpm --dir frontend typecheck
pnpm --dir frontend build
pnpm --dir frontend playwright test
python3 scripts/pir.py verify
git diff --check main...HEAD
```

Expected: unique revision `0007_intelligence_resolution`, no drift, all tests and builds pass, zero external Provider calls.

- [ ] **Step 8: Update Graphify and inspect scope**

```bash
graphify update .
git status --short
git diff --stat main...HEAD
git diff --name-only main...HEAD
```

Ensure `graphify-out/`, local databases, screenshots, `.env`, credentials and paid Provider configuration are not staged.

- [ ] **Step 9: Commit Task 4**

```bash
git add scripts/pir.py backend/tests/setup/test_launcher.py frontend/e2e README.md frontend/README.md .env.example CURRENT_STATE.md NEXT_STEPS.md
git commit -m "feat: complete local first-run workflow"
```

- [ ] **Step 10: Independent workstream review**

Review `main...HEAD` for Critical/Important findings, contract drift, path writes, URL validation, idempotency, focus behavior, unbounded requests and accidental Provider activation. Fix findings with RED/GREEN tests and separate commits before merge.
