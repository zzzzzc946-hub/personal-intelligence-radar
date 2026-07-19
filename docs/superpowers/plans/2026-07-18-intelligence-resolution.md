# Intelligence Resolution Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Normalize Provider candidates into canonical accounts, content, and events with deterministic deduplication, field-level provenance, conflict preservation, relevance scoring, and user feedback.

**Architecture:** Workstream `06` consumes merged ProviderResult and observation interfaces from public trends and content platforms plus confirmed ProjectProfile data. It owns canonical identity and scoring but imports no Provider-private adapter models. Phase 0 resolution is deterministic and local; no cloud model is required.

**Tech Stack:** Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite, hashlib, unicodedata, Decimal, pytest

## Global Constraints

- Implementation starts only after `0006_content_platforms` is merged to main.
- Migration slot: `0007_intelligence_resolution`, directly after `0006_content_platforms`.
- Work only in `backend/src/pir/intelligence`, `backend/tests/intelligence`, named API/migration files, and the approved ORM registry entry.
- Consume shared `EventCandidate`, `ContentCandidate`, `AccountCandidate`, ProviderResult JSON, RawPayload references, and confirmed ProjectProfile data.
- Do not import `pir.trends` or `pir.platforms` adapter internals.
- Never discard source evidence or overwrite conflicting values without retaining both source-qualified values.
- Canonical identity rules are deterministic, versioned, and behavior-tested.
- Scoring is local and explainable; cloud AI and embeddings are outside this plan.
- Feedback does not rewrite source evidence or confirmed ProjectProfile data.
- Store UTC offset-zero timestamps at service boundaries and Decimal scores/cost-adjacent values without float conversion.
- Do not modify `CURRENT_STATE.md`, `NEXT_STEPS.md`, Core contracts, Provider adapters, governance, or operations internals.

---

### Task 1: Canonical Intelligence Persistence

**Files:**
- Create: `backend/src/pir/intelligence/__init__.py`
- Create: `backend/src/pir/intelligence/models.py`
- Create: `backend/src/pir/intelligence/repository.py`
- Create: `backend/migrations/versions/0007_intelligence_resolution.py`
- Create: `backend/tests/intelligence/test_intelligence_migration.py`
- Modify by 00-approved registry exception: `backend/src/pir/db/models/__init__.py`

**Interfaces:**
- Consumes: `WorkspaceModel`, `RawPayloadModel`, confirmed `ProfileDraftModel`, revision `0006_content_platforms`
- Produces: canonical account/content/event, evidence, conflict, score, and feedback models

- [ ] **Step 1: Write exact migration tests**

Add these seven tables:

```text
canonical_accounts
canonical_contents
intelligence_events
evidence_links
field_conflicts
relevance_scores
feedback_records
```

Assert exact application table set after filtering only FTS5 shadows, revision
`0007_intelligence_resolution`, downgrade/re-upgrade, workspace/raw/profile
foreign keys, and named uniqueness constraints.

- [ ] **Step 2: Implement canonical models**

```python
class CanonicalAccountModel(Base):
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    platform: Mapped[str]
    canonical_key: Mapped[str]
    display_name: Mapped[str | None]
    profile_url: Mapped[str | None]
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]


class CanonicalContentModel(Base):
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    platform: Mapped[str]
    canonical_key: Mapped[str]
    content_type: Mapped[str]
    author_id: Mapped[uuid.UUID | None]
    title: Mapped[str | None]
    description: Mapped[str | None]
    source_url: Mapped[str | None]
    published_at: Mapped[datetime | None]
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]


class IntelligenceEventModel(Base):
    id: Mapped[uuid.UUID]
    workspace_id: Mapped[uuid.UUID]
    canonical_key: Mapped[str]
    title: Mapped[str]
    summary: Mapped[str | None]
    category: Mapped[str | None]
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
```

Also implement:

```text
EvidenceLinkModel:
  workspace_id, entity_kind, entity_id, provider, raw_payload_id,
  candidate_kind, source_external_id, observed_at, field_values_json
FieldConflictModel:
  workspace_id, entity_kind, entity_id, field_name, values_json,
  detected_at, resolved_at
RelevanceScoreModel:
  workspace_id, entity_kind, entity_id, profile_draft_id,
  score Decimal(5,2), components_json, rules_version, scored_at
FeedbackRecordModel:
  workspace_id, entity_kind, entity_id, idempotency_key,
  action, reason, created_at
```

Use these exact uniqueness contracts:

```text
canonical_accounts:
  (workspace_id, platform, canonical_key)
canonical_contents:
  (workspace_id, platform, canonical_key)
intelligence_events:
  (workspace_id, canonical_key)
evidence_links:
  (workspace_id, entity_kind, entity_id, provider, raw_payload_id,
   candidate_kind, source_external_id)
relevance_scores:
  (workspace_id, entity_kind, entity_id, profile_draft_id, rules_version)
feedback_records:
  (workspace_id, idempotency_key)
```

Add Decimal persistence round-trip tests for relevance scores.

- [ ] **Step 3: Register models and verify**

Register only 06 models in `pir.db.models`. Fresh SQLite must pass
`0006_content_platforms → 0007_intelligence_resolution →
0006_content_platforms → head`, one head, and Alembic drift check.

- [ ] **Step 4: Commit**

```bash
uv run pytest backend/tests/intelligence/test_intelligence_migration.py -q -W error
uv run ruff check backend/src/pir/intelligence backend/tests/intelligence
uv run mypy backend/src/pir/intelligence
git add backend/src/pir/intelligence backend/migrations/versions/0007_intelligence_resolution.py backend/tests/intelligence/test_intelligence_migration.py backend/src/pir/db/models/__init__.py
git commit -m "feat: add canonical intelligence persistence"
```

### Task 2: Normalization, Deduplication, And Provenance Merge

**Files:**
- Create: `backend/src/pir/intelligence/normalize.py`
- Create: `backend/src/pir/intelligence/identity.py`
- Create: `backend/src/pir/intelligence/resolve.py`
- Create: `backend/tests/intelligence/test_normalize.py`
- Create: `backend/tests/intelligence/test_resolution.py`

**Interfaces:**
- Consumes: shared candidates and RawPayload references
- Produces: `NormalizedCandidate`, `CanonicalIdentity`, `ResolutionResult`

- [ ] **Step 1: Test deterministic normalization**

Normalize text with Unicode NFKC, trim/collapse whitespace, casefold only for
identity, normalize URLs by lowercase scheme/host and removing fragments, and
preserve original display values as evidence. Do not strip meaningful query
parameters without an explicit per-platform rule.

- [ ] **Step 2: Implement versioned identity rules**

```python
IDENTITY_RULES_VERSION = "phase0-v1"

def account_key(candidate: AccountCandidate, platform: str) -> str: ...
def content_key(candidate: ContentCandidate, platform: str) -> str: ...
def event_key(candidate: EventCandidate) -> str: ...
```

Rules:

```text
account = platform + platform_account_id
content = platform + platform_content_id
event:
  canonical normalized URL when present
  otherwise normalized title + UTC calendar date + normalized category
```

An event without URL requires exact normalized title/date/category equality;
similarity alone never merges in Phase 0. Missing event date is invalid because
`EventCandidate.observed_at` is required.

- [ ] **Step 3: Test provenance-aware merge**

Ingest repeated and cross-provider candidates. Assert:

```text
same account/content identity → one canonical row, multiple evidence rows
same event key from TrendRadar/TikHub/RSS → one event, all evidence retained
different non-empty field values → conflict row, no silent overwrite
replay same evidence → idempotent
provider_fields → absent from canonical/evidence JSON
raw_payload_id/provider/source_external_id → retained
```

- [ ] **Step 4: Implement resolution service and commit**

```python
def resolve_provider_result(
    session: Session,
    workspace_id: uuid.UUID,
    result: ProviderResult,
    raw_payload_id: uuid.UUID,
) -> ResolutionResult: ...
```

Perform one transaction per ProviderResult. Use database uniqueness plus
conflict-safe retry for idempotency.

```bash
uv run pytest backend/tests/intelligence/test_normalize.py backend/tests/intelligence/test_resolution.py -q -W error
git add backend/src/pir/intelligence backend/tests/intelligence
git commit -m "feat: normalize and resolve intelligence evidence"
```

### Task 3: Explainable Relevance Scoring And Feedback

**Files:**
- Create: `backend/src/pir/intelligence/scoring.py`
- Create: `backend/src/pir/intelligence/feedback.py`
- Create: `backend/tests/intelligence/test_scoring.py`
- Create: `backend/tests/intelligence/test_feedback.py`

**Interfaces:**
- Consumes: confirmed ProjectProfile, canonical entity, provenance evidence, feedback history
- Produces: `ScoreResult`, `FeedbackResult`

- [ ] **Step 1: Freeze scoring version and weights**

```python
SCORING_RULES_VERSION = "phase0-v1"
WEIGHTS = {
    "keyword_title": Decimal("25"),
    "keyword_summary": Decimal("15"),
    "industry": Decimal("15"),
    "audience_or_goal": Decimal("15"),
    "source_diversity": Decimal("10"),
    "recency": Decimal("10"),
    "positive_feedback": Decimal("10"),
    "exclusion": Decimal("-100"),
}
```

Clamp final score to `0.00..100.00`. Store every component and matched
evidence. Only a confirmed, non-stale ProfileDraft may score.

- [ ] **Step 2: Test deterministic scoring**

Test exact Decimal totals, Unicode/case normalization, exclusions, recency
clock injection, source diversity, missing optional fields, stale/unconfirmed
profile rejection, and repeated scoring idempotency by
`(entity, profile, rules_version)`. No floats.

- [ ] **Step 3: Test and implement feedback**

Allowed actions:

```text
relevant
not_relevant
saved
dismissed
```

Feedback creates append-only records. It may affect the next score through an
explicit component, but never edits source evidence, canonical identity, or
ProjectProfile. Duplicate client idempotency keys reuse one record; conflicting
replay fails.

- [ ] **Step 4: Verify and commit**

```bash
uv run pytest backend/tests/intelligence/test_scoring.py backend/tests/intelligence/test_feedback.py -q -W error
uv run ruff check backend/src/pir/intelligence backend/tests/intelligence
uv run mypy backend/src/pir/intelligence
git add backend/src/pir/intelligence backend/tests/intelligence
git commit -m "feat: add explainable scoring and feedback"
```

### Task 4: Cross-Provider Resolution API And Vertical Slice

**Files:**
- Create: `backend/src/pir/api/routes/intelligence.py`
- Modify: `backend/src/pir/main.py`
- Create: `backend/tests/integration/api/test_intelligence.py`
- Create: `backend/tests/integration/test_intelligence_vertical_slice.py`
- Create: `backend/tests/fixtures/intelligence/tikhub_content.json`
- Create: `backend/tests/fixtures/intelligence/trend_event.json`
- Create: `backend/tests/fixtures/intelligence/rss_event.json`

**Interfaces:**
- Consumes: confirmed profile fixture, TrendRadar/RSS/TikHub ProviderResult fixtures, canonical services
- Produces: Today Radar backend read model, entity detail, conflicts, evidence, and feedback APIs

- [ ] **Step 1: Add the cross-provider vertical-slice test**

```text
Workspace
→ confirmed ProjectProfile
→ TrendRadar + RSS + TikHub ProviderResult fixtures
→ RawPayload
→ canonical resolution and provenance
→ relevance score
→ Today Radar response
→ feedback
→ rescored response
```

Assert TikHub content remains content evidence, matching TrendRadar/RSS event
merges only under the exact event rule, source conflicts remain visible, costs
and ToolCalls remain traceable, and Provider-private fields do not leak.

- [ ] **Step 2: Add read/write APIs**

```text
GET  /api/v1/intelligence/radar
GET  /api/v1/intelligence/{entity_kind}/{entity_id}
GET  /api/v1/intelligence/{entity_kind}/{entity_id}/evidence
GET  /api/v1/intelligence/{entity_kind}/{entity_id}/conflicts
POST /api/v1/intelligence/{entity_kind}/{entity_id}/feedback
```

Scope every query by workspace. Return score components, provenance count,
conflict count, feedback state, and stable operation IDs. Never return raw
payload bodies or secrets.

- [ ] **Step 3: Verify OpenAPI and failure isolation**

Disable each Provider fixture independently and assert unrelated candidates
still resolve. Invalid evidence produces an explicit partial result and
retains RawPayload. Test loopback bind/client behavior for feedback mutation.

- [ ] **Step 4: Full workstream verification**

```bash
uv run pytest backend/tests/intelligence backend/tests/integration/api/test_intelligence.py backend/tests/integration/test_intelligence_vertical_slice.py backend/tests/contract/test_openapi.py -q -W error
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

Report identity/scoring rule versions, merge/conflict counts, feedback effect,
migration revision, OpenAPI changes, tests, and merge order to `00`. Do not
merge or modify protected project-state documents.
