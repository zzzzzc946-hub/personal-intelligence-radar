# Tool Routing, Cost, And Audit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a Provider registry, capability metadata, budget admission, ToolCall audit, cost settlement, and an optional degraded QVeris adapter.

**Architecture:** Workstream `05` owns provider selection and financial/audit policy around the shared `ToolCallModel`, `RawPayloadModel`, and `CostLedgerModel`. QVeris is an optional discovery/execution provider; fixed recurring adapters remain first-class and do not depend on QVeris.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, httpx2, Decimal, pytest

## Global Constraints

- Starting `main` baseline: `98d885bcba3804c828d71ea61ff15da912d66424`.
- No real QVeris or paid Provider call in tests.
- Cost amounts use `Decimal`; floats are rejected at every public boundary.
- Budget reservation occurs before an external call; settlement is idempotent.
- Every attempted external call creates one ToolCall audit record.
- QVeris unavailable, invalid credentials, quota exhaustion, and schema mismatch degrade explicitly.
- Migration slot: `0004_tool_governance`, created only after `0003_public_trends` is merged.
- Do not modify `pir/core/contracts`, existing shared models, `CURRENT_STATE.md`, or another workstream's adapters.

---

### Task 1: Governance Persistence Migration

**Files:**
- Create: `backend/src/pir/governance/__init__.py`
- Create: `backend/src/pir/governance/models.py`
- Create: `backend/migrations/versions/0004_tool_governance.py`
- Create: `backend/tests/governance/test_governance_migration.py`

**Interfaces:**
- Consumes: `Base`, `WorkspaceModel`, `ToolCallModel`, `CostLedgerModel`, revision `0003_public_trends`
- Produces: `ProviderRegistrationModel`, `ProviderCapabilityModel`, `BudgetPolicyModel`, `CostReservationModel`

- [ ] **Step 1: Write migration tests**

Filter SQLite FTS5 shadow tables whose names start with `knowledge_fts_`, then
assert the exact application table set:

```python
expected = {
    "alembic_version", "workspaces", "raw_payloads", "tool_calls",
    "cost_ledger", "jobs", "trend_sources", "trend_observations",
    "public_events", "sidecar_health", "provider_registrations",
    "provider_capabilities", "budget_policies", "cost_reservations",
    "knowledge_sources", "knowledge_documents", "knowledge_chunks",
    "knowledge_fts", "profile_drafts",
}
application_tables = {
    name
    for name in inspect(engine).get_table_names()
    if not name.startswith("knowledge_fts_")
}
assert application_tables == expected
```

Assert unique `provider` registrations, unique
`(registration_id, platform, capability)` rows, reservation idempotency keys,
and workspace foreign keys. Downgrade to `0003_public_trends` must remove only
governance tables.

- [ ] **Step 2: Implement models**

Use:

```python
class ProviderRegistrationModel(Base):
    __tablename__ = "provider_registrations"
    id: Mapped[uuid.UUID]
    provider: Mapped[str]  # unique
    enabled: Mapped[bool]
    health_status: Mapped[str]  # healthy/degraded/unavailable
    config_json: Mapped[dict[str, Any]]
    checked_at: Mapped[datetime | None]


class ProviderCapabilityModel(Base):
    __table_args__ = (
        UniqueConstraint(
            "registration_id",
            "platform",
            "capability",
            name="uq_provider_capability",
        ),
    )
    __tablename__ = "provider_capabilities"
    id: Mapped[uuid.UUID]
    registration_id: Mapped[uuid.UUID]
    platform: Mapped[str]
    capability: Mapped[str]
    estimated_cost_amount: Mapped[Decimal | None]
    estimated_cost_unit: Mapped[str | None]
    requires_credentials: Mapped[bool]
    enabled: Mapped[bool]


class BudgetPolicyModel(Base):
    __tablename__ = "budget_policies"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    period: Mapped[str]  # request/day/month
    limit_amount: Mapped[Decimal]
    unit: Mapped[str]
    enabled: Mapped[bool]


class CostReservationModel(Base):
    __tablename__ = "cost_reservations"
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    tool_call_id: Mapped[uuid.UUID]
    idempotency_key: Mapped[str]
    reserved_amount: Mapped[Decimal]
    settled_amount: Mapped[Decimal | None]
    unit: Mapped[str]
    status: Mapped[str]  # reserved/settled/released/failed
    created_at: Mapped[datetime]
    settled_at: Mapped[datetime | None]
```

- [ ] **Step 3: Run and commit migration**

```bash
uv run pytest backend/tests/governance/test_governance_migration.py -q
uv run alembic check
git add backend/src/pir/governance backend/migrations/versions/0004_tool_governance.py backend/tests/governance/test_governance_migration.py
git commit -m "feat: add tool governance persistence"
```

Do not merge this migration before workstream `03` has merged
`0003_public_trends`.

### Task 2: Provider Registry And Capability Selection

**Files:**
- Create: `backend/src/pir/governance/registry.py`
- Create: `backend/src/pir/governance/schemas.py`
- Test: `backend/tests/governance/test_registry.py`

**Interfaces:**
- Consumes: provider registration rows and adapter metadata
- Produces: `ProviderRegistry`, `CapabilityDescriptor`, `ProviderSelection`

- [ ] **Step 1: Write selection tests**

Register free RSS, paid TikHub, disabled QVeris, and degraded TrendRadar
capabilities. Assert selection filters disabled/credentialless providers,
sorts by health then estimated cost, and returns an explicit
`NoAvailableCapability` error when none qualify.

- [ ] **Step 2: Implement registry**

Implement:

```python
class ProviderRegistry:
    def register(self, descriptor: CapabilityDescriptor) -> None: ...
    def disable(self, provider: str, reason: str) -> None: ...
    def select(self, platform: str, capability: str, *, allow_paid: bool) -> ProviderSelection: ...
```

Registry selection must be deterministic and must not call external services.

- [ ] **Step 3: Verify and commit**

```bash
uv run pytest backend/tests/governance/test_registry.py -q
uv run ruff check backend/src/pir/governance backend/tests/governance
git add backend/src/pir/governance/registry.py backend/src/pir/governance/schemas.py backend/tests/governance/test_registry.py
git commit -m "feat: add provider capability registry"
```

### Task 3: Budget Reservation And ToolCall Audit

**Files:**
- Create: `backend/src/pir/governance/budget.py`
- Create: `backend/src/pir/governance/audit.py`
- Test: `backend/tests/governance/test_budget.py`
- Test: `backend/tests/governance/test_audit.py`

**Interfaces:**
- Consumes: `ProviderEnvelope`, `ToolCallModel`, `CostLedgerModel`, budget policy
- Produces: `BudgetAdmission`, `ToolCallAudit`, `SettlementResult`

- [ ] **Step 1: Test budget admission**

Assert a reservation is created before execution, repeated idempotency keys
reuse the same reservation, limits reject excess cost, and a released
reservation makes capacity available again.

- [ ] **Step 2: Implement reservation service**

Implement:

```python
def reserve(
    session: Session,
    workspace_id: uuid.UUID,
    tool_call_id: uuid.UUID,
    idempotency_key: str,
    estimated_amount: Decimal,
    unit: str,
) -> BudgetAdmission: ...

def settle(
    session: Session,
    reservation_id: uuid.UUID,
    actual_amount: Decimal,
    unit: str,
) -> SettlementResult: ...
```

Use a transaction and unique constraint to make retries safe. Require
settlement in the reservation's stored unit and reject unit mismatches. Never
compare costs using float conversion.

- [ ] **Step 3: Test audit lifecycle**

Assert start creates one ToolCall, success records completion and actual cost,
failure records error code/message, and repeated settlement does not duplicate
ledger rows.

- [ ] **Step 4: Implement audit service and commit**

```python
def start_tool_call(session: Session, selection: ProviderSelection, summary: dict[str, Any]) -> ToolCallAudit: ...
def finish_tool_call(session: Session, tool_call_id: uuid.UUID, result: ProviderResult) -> None: ...
def fail_tool_call(session: Session, tool_call_id: uuid.UUID, error_code: str, message: str) -> None: ...
```

```bash
uv run pytest backend/tests/governance/test_budget.py backend/tests/governance/test_audit.py -q
git add backend/src/pir/governance/budget.py backend/src/pir/governance/audit.py backend/tests/governance/test_budget.py backend/tests/governance/test_audit.py
git commit -m "feat: add budget and tool audit lifecycle"
```

### Task 4: Optional QVeris Adapter And Health

**Files:**
- Create: `backend/src/pir/governance/qveris.py`
- Create: `backend/src/pir/governance/health.py`
- Create: `backend/src/pir/api/routes/governance.py`
- Test: `backend/tests/governance/test_qveris.py`
- Test: `backend/tests/integration/api/test_governance.py`

**Interfaces:**
- Consumes: injected HTTP transport and local credentials
- Produces: degraded `QVerisAdapter`, provider health, audit/cost read models

- [ ] **Step 1: Write QVeris degraded-mode tests**

Mock Discover, Inspect, Call, usage, and credits responses. Assert valid
responses map to capability descriptors; 401, timeout, 429, and malformed
responses produce degraded health without raising into the core request path.
Assert no request is sent when `QVERIS_API_KEY` is absent.

- [ ] **Step 2: Implement adapter**

Implement:

```python
class QVerisAdapter:
    def discover(self, query: str) -> list[CapabilityDescriptor]: ...
    def inspect(self, tool_ids: list[str]) -> list[CapabilityDescriptor]: ...
    def call(self, tool_id: str, parameters: dict[str, Any]) -> ProviderResult: ...
    def usage(self) -> UsageSummary: ...
```

Use injected `httpx2.Client`, bounded timeouts, redacted logs, and no
automatic credit purchase.

- [ ] **Step 3: Add local governance routes and verify**

Expose read-only routes for Provider health, registered capabilities, budget
summary, and ToolCall history. Require local bind and use stable operation IDs.

```bash
uv run pytest backend/tests/governance backend/tests/integration/api/test_governance.py -q -W error
uv run ruff check backend
uv run ruff format --check backend
uv run mypy backend/src
uv run alembic upgrade head
uv run alembic check
git diff --check
```

Report credential requirements, no-live-call evidence, migration revision,
cost semantics, and merge order. Do not edit project-state documents or
merge the branch.
