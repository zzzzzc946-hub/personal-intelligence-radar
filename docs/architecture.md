# Architecture

## Decision

Use a modular monolith for the core application and independent processes for license- or lifecycle-sensitive Providers.

```text
React Web
   |
FastAPI Application Services
   |
   +-- Knowledge and Project Profile
   +-- Public Trend Adapters
   +-- Social Content Adapters
   +-- Tool Registry, Audit, and Cost
   +-- Normalization, Dedup, and Scoring
   +-- Job Runner and Operations
   |
Core Contracts and SQLite

External:
TrendRadar GPL Sidecar
TikHub API
QVeris API
RSS / NewsNow
Local read-only Markdown
```

## Dependency Rule

All feature modules depend on `Core Contracts`. Feature modules do not import another module's internal implementation. Cross-module behavior is coordinated through application services, canonical entities, events, or explicit interfaces.

## Bounded Modules

### Core Platform

Owns Workspace, canonical IDs, Provider protocol, candidate types, migration registry, common errors, and API-contract generation.

### Knowledge Base

Owns KnowledgeSource, file state, Markdown parsing, chunking, file hashes, sync state, FTS5, ProjectProfile drafts, and suggestion generation. It never edits original Markdown.

### Public Trends

Owns TrendRadarAdapter, NewsNowAdapter, RSSAdapter, ranking observations, public-event candidates, and TrendRadar Sidecar health.

### Content Platforms

Owns TikHubAdapter, platform capability selection, searches, account monitoring, content details, comments, pagination, and Provider-specific compatibility logic.

### Tool Governance

Owns ProviderRegistry, QVerisAdapter, capability metadata, health signals, ToolCall, CostLedger, budget reservations, and audit reconciliation.

### Intelligence Resolution

Owns DataNormalizer, content/account/event deduplication, event merging, relevance scoring, feedback application, and provenance-aware conflict representation.

### Operations

Owns Job, Scheduler, leases, retry policy, rate limits, circuit breakers, structured logs, backups, health aggregation, and recovery.

### Web Workbench

Owns the React user experience. It consumes generated TypeScript API clients and does not duplicate backend business rules.

## Provider Contract

Every adapter returns a `ProviderEnvelope` plus one or more candidates:

```text
ProviderEnvelope
  provider
  platform
  capability
  schema_version
  request_id
  collected_at
  parameters_summary
  raw_payload_reference
  estimated_cost
  actual_cost

EventCandidate | ContentCandidate | AccountCandidate
```

Provider-private fields remain in RawPayload. Canonical entities are created only after normalization.

## Data Flow

```text
Job
→ budget preflight
→ Provider health and rate-limit admission
→ ToolCall starts
→ external response saved as RawPayload
→ adapter emits candidates
→ normalization
→ content/account/event deduplication
→ provenance-aware merge
→ relevance scoring
→ material pool and Today Radar
→ user feedback
```

## Persistent Jobs

States:

```text
pending
running
succeeded
partially_succeeded
failed
cancelled
```

Jobs use an idempotency key and a lease. Expired running leases become recoverable after restart. Successful pages and cursors are checkpointed so partial pagination can resume.

## Reliability

- Retry network errors, timeouts, 429, and transient 5xx responses.
- Honor `Retry-After`.
- Fail fast on invalid parameters and most permanent 4xx responses.
- Pause Providers on authentication or permission failures.
- Use per-Provider concurrency and request budgets.
- Use closed/open/half-open circuit-breaker states.
- Preserve RawPayload when parsing fails.
- Enable SQLite WAL and formal migrations.

## Consistency Across Worktrees

- Shared contracts and shared migrations are owned by workstream `01`.
- Shared changes require an ADR approved in workstream `00`.
- Each source file has one primary owning workstream.
- Frontend types are generated from FastAPI OpenAPI.
- Provider contract tests run before integration.
- Feature work merges through PRs; feature worktrees do not update `CURRENT_STATE.md` or `NEXT_STEPS.md`.

## Deployment

Phase 1 listens on `127.0.0.1` by default. Docker Compose will run the core application and optional TrendRadar containers. Windows receives a local launch script. LAN exposure requires explicit configuration and a later security review.
