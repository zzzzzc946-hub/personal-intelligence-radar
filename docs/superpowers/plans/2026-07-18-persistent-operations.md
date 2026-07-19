# Persistent Jobs And Long-Running Operations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add durable job execution, leases, retries, rate limits, circuit breakers, structured operation logs, restart recovery, and verified backups.

**Architecture:** Workstream `07` owns execution policy around the merged `JobModel` and `ToolCallModel`. It uses SQLite transactions and an in-process scheduler; no Redis, Kafka, external queue, or unattended Provider collection is introduced. Provider-specific mapping remains outside this workstream.

**Tech Stack:** Python 3.12, SQLAlchemy, SQLite WAL, Alembic, asyncio, `logging`, `tarfile`/SQLite backup API, pytest

## Global Constraints

- Starting `main` baseline: `cd466780261b8a6e6fa5b04e6ae21a81f133432d`.
- Only local durable SQLite state is used.
- Job claims are atomic and lease-based.
- Every retry decision records a reason and next attempt time.
- Retry only timeout, network, 429, and transient 5xx failures.
- Invalid parameters, most permanent 4xx errors, authentication failures, and permission failures do not retry.
- Circuit breakers are closed/open/half-open and scoped per Provider capability.
- Recovery tests must simulate process restart with a new Session and scheduler instance.
- Migration slot: `0005_operations`, created only after `0004_tool_governance` is merged.
- Do not modify Provider adapters, Core contracts, `CURRENT_STATE.md`, or `NEXT_STEPS.md`.

---

### Task 1: Operations Migration And State Repository

**Files:**
- Create: `backend/src/pir/operations/__init__.py`
- Create: `backend/src/pir/operations/models.py`
- Create: `backend/src/pir/operations/repository.py`
- Create: `backend/migrations/versions/0005_operations.py`
- Create: `backend/tests/operations/test_operations_migration.py`

**Interfaces:**
- Consumes: `JobModel`, `ToolCallModel`, `WorkspaceModel`, revision `0004_tool_governance`
- Produces: `JobRepository`, `JobLease`, durable attempt and checkpoint records

- [ ] **Step 1: Write migration tests**

Add only operation-owned tables. Filter SQLite FTS5 shadow tables whose names
start with `knowledge_fts_`, then assert the exact application table set:

```python
expected = {
    "alembic_version", "workspaces", "raw_payloads", "tool_calls",
    "cost_ledger", "jobs", "trend_sources", "trend_observations",
    "public_events", "sidecar_health", "provider_registrations",
    "provider_capabilities", "budget_policies", "cost_reservations",
    "knowledge_sources", "knowledge_documents", "knowledge_chunks",
    "knowledge_fts", "profile_drafts", "job_attempts", "job_checkpoints",
}
application_tables = {
    name
    for name in inspect(engine).get_table_names()
    if not name.startswith("knowledge_fts_")
}
assert application_tables == expected
```

Assert `job_attempts.job_id` and `job_checkpoints.job_id` foreign keys,
unique `(job_id, attempt_number)`, and downgrade to `0004_tool_governance`.

- [ ] **Step 2: Implement models and repository**

Use:

```python
class JobAttemptModel(Base):
    __tablename__ = "job_attempts"
    id: Mapped[uuid.UUID]
    job_id: Mapped[uuid.UUID]
    attempt_number: Mapped[int]
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    outcome: Mapped[str]  # running/succeeded/failed/retryable
    error_code: Mapped[str | None]
    error_message: Mapped[str | None]


class JobCheckpointModel(Base):
    __tablename__ = "job_checkpoints"
    id: Mapped[uuid.UUID]
    job_id: Mapped[uuid.UUID]
    checkpoint_key: Mapped[str]
    cursor_json: Mapped[dict[str, Any]]
    updated_at: Mapped[datetime]
```

Implement:

```python
def claim_next(session: Session, owner: str, now: datetime) -> JobLease | None: ...
def renew(session: Session, lease: JobLease, now: datetime) -> bool: ...
def complete(session: Session, lease: JobLease, summary: dict[str, Any]) -> None: ...
def fail(session: Session, lease: JobLease, error_code: str, message: str) -> None: ...
```

Claim only pending jobs whose `scheduled_for` is null or due, and reclaim
running jobs whose lease has expired.

- [ ] **Step 3: Test and commit repository**

```bash
uv run pytest backend/tests/operations/test_operations_migration.py -q
uv run ruff check backend/src/pir/operations backend/tests/operations
git add backend/src/pir/operations backend/migrations/versions/0005_operations.py backend/tests/operations/test_operations_migration.py
git commit -m "feat: add durable job operation records"
```

Do not merge this migration before workstream `05` has merged
`0004_tool_governance`.

### Task 2: Retry, Rate Limit, And Circuit Policies

**Files:**
- Create: `backend/src/pir/operations/retry.py`
- Create: `backend/src/pir/operations/limits.py`
- Create: `backend/src/pir/operations/circuit.py`
- Test: `backend/tests/operations/test_retry.py`
- Test: `backend/tests/operations/test_limits.py`
- Test: `backend/tests/operations/test_circuit.py`

**Interfaces:**
- Consumes: HTTP status/error categories, Provider capability key
- Produces: `RetryDecision`, `RateLimitDecision`, `CircuitState`

- [ ] **Step 1: Test retry classification**

Assert timeout/network/429/500/502/503 are retryable, 400/401/403/404 are
permanent, `Retry-After` wins over exponential delay, and max attempts produce
`stop`.

- [ ] **Step 2: Implement retry policy**

```python
def classify_failure(error_code: str | None, status_code: int | None) -> str: ...
def next_retry(now: datetime, attempt: int, retry_after_seconds: float | None) -> RetryDecision: ...
```

Use bounded exponential backoff with deterministic jitter injected by a
callable; tests use a fixed jitter function.

- [ ] **Step 3: Test and implement limits**

Implement an in-memory token bucket keyed by `(provider, platform,
capability)` with explicit capacity, refill rate, and `Retry-After` output.
Assert concurrent admissions never exceed capacity.

- [ ] **Step 4: Test and implement circuit breaker**

Implement closed/open/half-open transitions with failure threshold,
open-duration clock injection, and one half-open probe. Authentication and
permission failures open immediately; successful probes close the circuit.

- [ ] **Step 5: Verify and commit**

```bash
uv run pytest backend/tests/operations/test_retry.py backend/tests/operations/test_limits.py backend/tests/operations/test_circuit.py -q
git add backend/src/pir/operations/retry.py backend/src/pir/operations/limits.py backend/src/pir/operations/circuit.py backend/tests/operations
git commit -m "feat: add operation reliability policies"
```

### Task 3: Scheduler And Restart Recovery

**Files:**
- Create: `backend/src/pir/operations/scheduler.py`
- Create: `backend/src/pir/operations/runner.py`
- Test: `backend/tests/operations/test_scheduler.py`
- Test: `backend/tests/integration/operations/test_restart_recovery.py`

**Interfaces:**
- Consumes: `JobRepository`, retry/limit/circuit policies, injected handler
- Produces: `Scheduler`, `JobHandler`, observable run results

- [ ] **Step 1: Write scheduler tests**

Use an injected fake clock and handler. Assert due pending jobs are claimed
once, duplicate idempotency keys are not executed twice, lease renewal works,
and completion stores a summary.

- [ ] **Step 2: Implement scheduler**

Implement:

```python
class Scheduler:
    def __init__(self, session_factory: Callable[[], Session], owner: str, clock: Callable[[], datetime]): ...
    def run_once(self) -> RunResult: ...
    def stop(self) -> None: ...
```

`run_once` claims one job, executes the injected handler, records outcome,
and never silently swallows an exception.

- [ ] **Step 3: Add restart recovery test**

Create a running job with an expired lease using scheduler A, close its
Session, construct scheduler B with a later clock, and assert B reclaims and
completes it. Assert checkpoint JSON survives the restart.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/operations backend/tests/integration/operations -q
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
git add backend/src/pir/operations/scheduler.py backend/src/pir/operations/runner.py backend/tests/operations backend/tests/integration/operations
git commit -m "feat: add durable job scheduler and recovery"
```

### Task 4: Structured Logs, Backup Proof, And Operations API

**Files:**
- Create: `backend/src/pir/operations/logging.py`
- Create: `backend/src/pir/operations/backup.py`
- Create: `backend/src/pir/api/routes/operations.py`
- Test: `backend/tests/operations/test_backup.py`
- Test: `backend/tests/integration/api/test_operations.py`

**Interfaces:**
- Consumes: repository and scheduler state
- Produces: JSON operation logs, verified backup artifact, read-only operations API

- [ ] **Step 1: Test backup and restore**

Insert a workspace and job, create a SQLite backup to a temporary path using
the SQLite backup API, open the backup read-only, and assert the workspace,
job, and Alembic revision are present.

- [ ] **Step 2: Implement backup and structured logging**

Implement:

```python
def backup_database(source_url: str, destination: Path) -> BackupResult: ...
def operation_logger(event: str, **fields: object) -> None: ...
```

Never log API keys, raw payload bodies, or full private filesystem paths.

- [ ] **Step 3: Add operations routes**

Expose local operations endpoints:

```text
GET /api/v1/operations/jobs
GET /api/v1/operations/health
POST /api/v1/operations/backup
```

The backup route returns output location and checksum, not file contents.

- [ ] **Step 4: Full verification and report**

```bash
uv run pytest backend/tests/operations backend/tests/integration/api/test_operations.py -q -W error
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run alembic upgrade head
uv run alembic check
git diff --check
```

Report restart evidence, retry matrix, circuit transitions, backup checksum,
API contract changes, migration revision, and merge order. Do not edit
project-state documents or merge the branch.
