# Phase 0 Program Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Validate the core contracts, external Provider boundaries, local knowledge path, persistent operations, and one traceable end-to-end intelligence flow before V0.1 feature expansion.

**Architecture:** The core is a Python/FastAPI modular monolith with SQLite and a React client. TrendRadar runs as a GPL Sidecar; TikHub and QVeris are external Providers behind adapters. Workstreams are implemented in dependency waves and merge only through shared contracts from `main`.

**Tech Stack:** Python 3.12, uv, FastAPI 0.139.x, Pydantic 2.x, SQLAlchemy 2.0.x, Alembic 1.18.x, SQLite/FTS5/WAL, pytest, Ruff, mypy, React, TypeScript, Vite, Vitest, Playwright, Docker Compose

## Global Constraints

- Default network bind is `127.0.0.1`.
- The core repository is Apache-2.0.
- TrendRadar GPL-3.0 source never enters the core source tree.
- Original Markdown is read-only by default.
- Paid external calls require explicit user-provided credentials and an explicit spend cap.
- Provider-private response fields remain in `RawPayload`.
- Every external call produces a `ToolCall` and cost record.
- Persistent jobs use SQLite; no Redis, Kafka, or external queue.
- All feature branches use independent worktrees and merge through PR review.
- `CURRENT_STATE.md` and `NEXT_STEPS.md` are owned by workstream `00`.

---

### Task 1: Wave 1 Core Contracts

**Files:**
- Follow plan: `docs/superpowers/plans/2026-07-18-core-platform-contracts.md`
- Create: `pyproject.toml`
- Create: `backend/src/pir/core/`
- Create: `backend/src/pir/db/`
- Create: `backend/src/pir/api/`
- Create: `backend/migrations/`
- Test: `backend/tests/`

**Interfaces:**
- Consumes: approved design in `docs/superpowers/specs/2026-07-17-personal-intelligence-radar-design.md`
- Produces: `ProviderEnvelope`, candidate contracts, shared operation enums, SQLite engine, shared tables, migration baseline, health API, OpenAPI schema

- [ ] **Step 1: Execute the Wave 1 plan**

Run every checkbox in:

```text
docs/superpowers/plans/2026-07-18-core-platform-contracts.md
```

- [ ] **Step 2: Verify the Wave 1 merge gate**

Run:

```bash
uv sync --all-groups
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run pytest backend/tests -q
uv run alembic upgrade head
uv run alembic check
```

Expected: every command exits `0`; the migration creates a SQLite database with WAL and foreign keys enabled.

- [ ] **Step 3: Merge through the project-control task**

The `01` task reports its commit and tests to `00`. Workstream `00` reviews the contract and merges before any Wave 2 implementation begins.

---

### Task 2: Wave 2 Independent Validation Plans

**Files:**
- Create later: `docs/superpowers/plans/2026-07-18-knowledge-profile.md`
- Create later: `docs/superpowers/plans/2026-07-18-public-trends.md`
- Create later: `docs/superpowers/plans/2026-07-18-tool-governance.md`
- Create later: `docs/superpowers/plans/2026-07-18-persistent-operations.md`

**Interfaces:**
- Consumes: merged Wave 1 contracts and initial migration
- Produces: four independently testable Phase 0 validations

- [ ] **Step 1: Freeze the merged contract version**

After Wave 1 merges, run `git rev-parse HEAD`. Each Wave 2 plan's first
metadata paragraph must state the exact 40-character commit returned by that
command.

- [ ] **Step 2: Write the Knowledge plan**

The plan must produce a read-only Markdown scan, file-hash incremental sync, SQLite FTS5 search, ProjectProfile draft, and source-hash preservation test.

- [ ] **Step 3: Write the Public Trends plan**

The plan must compare TrendRadar HTTP MCP, read-only SQLite/export import, and direct NewsNow/RSS. It must include a Sidecar-down contract test.

- [ ] **Step 4: Write the Tool Governance plan**

The plan must produce ProviderRegistry, QVeris optional adapter, ToolCall audit, cost reservation, settlement reconciliation, and disabled-QVeris tests.

- [ ] **Step 5: Write the Persistent Operations plan**

The plan must produce SQLite jobs, leases, idempotency, retries, rate limits, circuit breakers, restart recovery, structured logs, and backup proof.

- [ ] **Step 6: Approve each plan in workstream 00**

No Wave 2 task starts code until its exact plan is committed to `main`.

---

### Task 3: Wave 3 Provider And Intelligence Plans

**Files:**
- Create later: `docs/superpowers/plans/2026-07-18-tikhub-content-platforms.md`
- Create later: `docs/superpowers/plans/2026-07-18-intelligence-resolution.md`

**Interfaces:**
- Consumes: Wave 1 contracts plus the merged audit/operations interfaces
- Produces: TikHub contract implementation and canonical intelligence resolution

- [ ] **Step 1: Write the TikHub plan**

The plan must use mocks first and cover Douyin, Xiaohongshu, Bilibili, and YouTube capability families. Live calls require:

```text
TIKHUB_API_KEY present
explicit spend cap recorded
pricing endpoint checked
user confirmation recorded
```

- [ ] **Step 2: Write the Intelligence Resolution plan**

The plan must implement content, account, and event deduplication; provenance-aware merge; conflict preservation; relevance scoring; and feedback.

- [ ] **Step 3: Require cross-module fixtures**

TikHub, TrendRadar, RSS, and knowledge fixtures must all enter the same candidate contracts without Provider-private fields leaking into canonical models.

---

### Task 4: Wave 4 Web Workbench Plan

**Files:**
- Create later: `docs/superpowers/plans/2026-07-18-local-web-workbench.md`
- Create later: `frontend/`

**Interfaces:**
- Consumes: stable FastAPI OpenAPI schema and merged Phase 0 APIs
- Produces: Today Radar, material pool, knowledge status, runs, Provider health, and cost visibility

- [ ] **Step 1: Generate the frontend client**

The frontend plan must generate TypeScript types and API calls from FastAPI OpenAPI. Handwritten duplicate backend DTOs are prohibited.

- [ ] **Step 2: Build observable workflows**

Every user action shows pending, running, partial, success, failure, and output-location state.

- [ ] **Step 3: Verify desktop and mobile**

Use Playwright screenshots and interaction tests for the primary paths.

---

### Task 5: Phase 0 Integrated Exit Gate

**Files:**
- Modify: `CURRENT_STATE.md`
- Modify: `NEXT_STEPS.md`
- Modify: `CHANGELOG.md`
- Create: `docs/adr/0008-phase-0-provider-decisions.md`

**Interfaces:**
- Consumes: all merged Phase 0 workstreams
- Produces: one verified V0.1-ready vertical slice and explicit Provider decisions

- [ ] **Step 1: Run the integrated smoke path**

```text
Workspace
→ confirmed ProjectProfile fixture
→ free public signal
→ RawPayload and ToolCall
→ candidate
→ normalization and deduplication
→ relevance result
→ Today Radar API
```

- [ ] **Step 2: Run restart recovery**

Interrupt a running job after a checkpoint, restart the backend, and verify the job resumes without duplicate canonical data.

- [ ] **Step 3: Run budget degradation**

Set optional-depth budget to zero and verify free/base collection continues while comments/details are skipped with an explicit reason.

- [ ] **Step 4: Run Provider outage degradation**

Disable TrendRadar, TikHub, and QVeris one at a time. Verify the application reports degraded health and keeps unrelated paths operational.

- [ ] **Step 5: Record Phase 0 decisions**

Document:

```text
TrendRadar primary interface
TrendRadar fallback
TikHub selected endpoint families
QVeris retained or rejected roles
embedding mode decision
known costs
known reliability limits
```

- [ ] **Step 6: Update project state and commit**

```bash
git add CURRENT_STATE.md NEXT_STEPS.md CHANGELOG.md docs/adr
git commit -m "docs: record phase 0 validation outcome"
```
