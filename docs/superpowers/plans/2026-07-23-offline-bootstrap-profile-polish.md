# Offline Bootstrap and Profile Polish Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Allow a safe offline Markdown-only PIR workspace, surface Profile extraction limits clearly, and serve a favicon from packaged releases.

**Architecture:** Bootstrap accepts an empty RSS tuple and state readiness is based on local knowledge plus a confirmed Profile. Profile parsing receives only explicit heading aliases, while the Knowledge UI reports empty extraction rather than guessing. Vite copies the new public favicon into both development and packaged workbench assets.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy, pytest, React, TypeScript, Vite, Vitest.

## Global Constraints

- User Markdown is read-only; no path write, move, rename, or delete is allowed.
- Bootstrap, startup, and background work must not fetch external RSS.
- TikHub, QVeris, and TrendRadar runtime behavior remains unchanged.
- No schema migration or generated OpenAPI contract change is needed.

---

### Task 1: Offline Bootstrap Readiness

**Files:**
- Modify: `backend/src/pir/setup/bootstrap.py:140-170`
- Modify: `backend/src/pir/setup/state.py:104-130`
- Modify: `backend/tests/setup/test_bootstrap.py`
- Modify: `backend/tests/setup/test_state.py`

**Interfaces:**
- Consumes: `BootstrapInput.rss_catalog_keys`, `BootstrapInput.custom_rss_urls`
- Produces: `BootstrapResult.rss_source_ids == ()` and ready setup state for a confirmed Markdown workspace without RSS.

- [ ] **Step 1: Write the failing backend tests**

```python
def test_bootstrap_accepts_markdown_only_workspace_without_rss(tmp_path: Path) -> None:
    with _session() as session:
        result = bootstrap_workspace(
            session, _request(rss_catalog_keys=(), custom_rss_urls=()), data_dir=tmp_path / "data"
        )
    assert result.rss_source_ids == ()
    assert result.ready is True
    assert _count(session, TrendSourceModel) == 0
```

```python
def test_setup_state_marks_confirmed_markdown_workspace_ready_without_rss() -> None:
    state = load_setup_state(session, api_version="0.1.1")
    assert state.workspaces[0].ready is True
    assert state.workspaces[0].needs_sources is False
```

- [ ] **Step 2: Run test to verify it fails**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup/test_bootstrap.py backend/tests/setup/test_state.py -q -W error`

Expected: `test_bootstrap_accepts_markdown_only_workspace_without_rss` fails with `at least one RSS source is required`.

- [ ] **Step 3: Write minimal implementation**

Remove only the empty-feed rejection from `_validate_feeds()`. In setup state,
use `not needs_profile and bool(workspace_knowledge)` for `ready` and set
`needs_sources` false because RSS is optional.

- [ ] **Step 4: Run test to verify it passes**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup/test_bootstrap.py backend/tests/setup/test_state.py -q -W error`

Expected: selected tests pass without network activity.

- [ ] **Step 5: Commit**

Run: `git add backend/src/pir/setup/bootstrap.py backend/src/pir/setup/state.py backend/tests/setup/test_bootstrap.py backend/tests/setup/test_state.py && git commit -m "feat: allow offline markdown bootstrap"`

### Task 2: Explicit Profile Headings and Empty Guidance

**Files:**
- Modify: `backend/src/pir/knowledge/profile.py:15-130`
- Modify: `backend/tests/knowledge/test_profile.py`
- Modify: `frontend/src/features/knowledge/KnowledgePage.tsx`
- Modify: `frontend/src/features/knowledge/KnowledgePage.test.tsx`

**Interfaces:**
- Consumes: `KnowledgeChunkModel.heading_path` and draft `profile_json`
- Produces: deterministic alias extraction and a visible empty-draft guidance block.

- [ ] **Step 1: Write failing tests**

```python
def test_build_profile_draft_accepts_explicit_chinese_heading_aliases(...) -> None:
    assert draft.profile_json["industry"] == ["AI"]
    assert draft.profile_json["goals"] == ["发布"]
    assert draft.profile_json["keywords"] == ["local-first"]
```

```tsx
it("shows heading guidance for an empty profile draft", async () => {
  await userEvent.click(screen.getByRole("button", { name: "创建 Profile Draft" }));
  expect(await screen.findByText("未识别到可用的 Profile 标题")).toBeVisible();
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/knowledge/test_profile.py -q -W error && pnpm --dir frontend test -- --run src/features/knowledge/KnowledgePage.test.tsx`

Expected: the Chinese-heading assertion and empty-guidance assertion fail.

- [ ] **Step 3: Write minimal implementation**

Add `PROFILE_FIELD_ALIASES` with only `industry/行业`, `audience/受众`,
`goals/目标`, `keywords/关键词`, and `exclusions/排除项`. Replace the exact
field check with a helper that maps aliases. Render guidance only when all five
arrays in `profile_json` are empty; preserve confirmation and workspace checks.

- [ ] **Step 4: Run tests to verify they pass**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/knowledge/test_profile.py -q -W error && pnpm --dir frontend test -- --run src/features/knowledge/KnowledgePage.test.tsx`

Expected: selected backend and frontend tests pass.

- [ ] **Step 5: Commit**

Run: `git add backend/src/pir/knowledge/profile.py backend/tests/knowledge/test_profile.py frontend/src/features/knowledge/KnowledgePage.tsx frontend/src/features/knowledge/KnowledgePage.test.tsx && git commit -m "feat: guide empty profile extraction"`

### Task 3: Packaged Workbench Favicon

**Files:**
- Create: `frontend/public/favicon.svg`
- Modify: `frontend/index.html:3-9`
- Modify: `scripts/verify_clean_install.py`
- Modify: `scripts/audit_release_artifacts.py`
- Modify: `backend/tests/release/test_clean_install.py`
- Modify: `backend/tests/release/test_artifacts.py`

**Interfaces:**
- Consumes: Vite public assets and `frontend/index.html`
- Produces: `/favicon.svg` in the built `pir/web` package and an index reference.

- [ ] **Step 1: Write a failing test**

Add a clean-install fixture whose index contains `rel="icon" href="/favicon.svg"`
and assert that the verifier requests the icon with `image/svg+xml`. Add an
artifact fixture whose wheel index references the icon but omits its file, then
assert the audit reports `pir/web/favicon.svg` missing.

- [ ] **Step 2: Run test to verify it fails**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_clean_install.py backend/tests/release/test_artifacts.py -q -W error`

Expected: existing reference parsers ignore the icon and both assertions fail.

- [ ] **Step 3: Add the public asset and index reference**

Create a small ASCII-only `frontend/public/favicon.svg` with a PIR mark and add
`<link rel="icon" type="image/svg+xml" href="/favicon.svg" />` to `frontend/index.html`.

- [ ] **Step 4: Run build and test to verify they pass**

Run: `pnpm --dir frontend build && UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/release/test_clean_install.py backend/tests/release/test_artifacts.py -q -W error`

Expected: Vite emits `favicon.svg` and the selected release runtime tests pass.

- [ ] **Step 5: Commit**

Run: `git add frontend/public/favicon.svg frontend/index.html backend/tests/release/test_runtime.py && git commit -m "fix: serve workbench favicon"`

### Task 4: Integration Verification and Handoff

**Files:**
- Modify: `CURRENT_STATE.md`
- Modify: `NEXT_STEPS.md`

- [ ] **Step 1: Run focused suite and static checks**

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests/setup backend/tests/knowledge/test_profile.py backend/tests/integration/api/test_setup.py backend/tests/release/test_runtime.py -q -W error && pnpm --dir frontend test -- --run src/features/setup/OnboardingPage.test.tsx src/features/setup/SetupGate.test.tsx src/features/knowledge/KnowledgePage.test.tsx && pnpm --dir frontend lint && pnpm --dir frontend typecheck && pnpm --dir frontend build`

Expected: all focused checks pass.

- [ ] **Step 2: Update state documents and commit**

Record branch evidence, offline invariants, and remaining Sidecar/paid-provider gates. Do not claim public release until a separate controller merge, CI, tag, and release verification complete.

## Plan Self-Review

- Coverage: Tasks 1-3 implement every design requirement; Task 4 separates evidence from public-release claims.
- No placeholders: each task identifies exact paths, tests, commands, and interfaces.
- Contract consistency: no API schema or migration change; `rss_source_ids` remains the existing empty-or-list response contract.
