# Personal Intelligence Radar Design

## Approval Record

Design approved in four sections on 2026-07-17:

1. Modular monolith and Provider boundaries.
2. Module ownership, canonical data, and multi-worktree consistency.
3. Persistent jobs, recovery, cost control, and testing.
4. Phase 0, V0.1, workstream waves, and GitHub governance.

## Objective

Create a long-lived local intelligence application that combines explicit Workspace rules, read-only personal knowledge, public trends, social-platform data, and feedback while preserving provenance, budget control, privacy, and recoverability.

## Selected Approach

Use bounded business-capability modules around a shared core contract. Avoid Provider silos and technical-layer silos. Keep external Providers replaceable and optional.

## Core Shape

- React + TypeScript frontend.
- Python 3.12 + FastAPI backend.
- SQLite with WAL, migrations, FTS5, and persistent jobs.
- Docker Compose and Windows local launch support.
- Default bind address `127.0.0.1`.
- Apache-2.0 core.
- TrendRadar GPL-3.0 Sidecar.

## Module Boundaries

The project uses workstreams `00` through `08` defined in `docs/workstreams.md`. Shared contracts are owned by `01`; product-wide decisions and project-state documents are owned by `00`.

## Canonical Data

Canonical entities include Workspace, KnowledgeSource, ProjectProfile, Keyword, SourceAccount, IntelligenceEvent, EventSource, ContentItem, ContentSourceRecord, Account, Job, ToolCall, CostLedger, Feedback, and RawPayload.

Adapters emit ProviderEnvelope plus EventCandidate, ContentCandidate, or AccountCandidate. Provider-private fields never become implicit core fields.

## Deduplication

- Content: platform + original ID, canonical URL, then content fingerprint.
- Account: platform + user ID, then canonical profile URL.
- Event: normalized title, time window, entities, keywords, links, and optional semantic similarity.

One canonical event can retain TrendRadar macro evidence and TikHub content evidence. Conflicting values remain source-qualified.

## Operations

Jobs are persistent, idempotent, leased, checkpointed, retry-aware, rate-limited, and recoverable after restart. Provider circuit breakers use closed, open, and half-open states. RawPayload survives parse failures.

## Cost

Every external call records provider, platform, capability, parameters summary, timing, success, latency, retries, item count, estimate, actual cost, request ID, and error. Budget checks occur before optional depth. QVeris final charges reconcile against usage history and its credits ledger.

## Knowledge Safety

Markdown is read-only by default. The system records hashes and sync state, generates drafts and suggestions, and requires confirmation before a ProjectProfile affects retrieval. Automatic write-back is not part of V0.1.

## Provider Decisions

- TrendRadar: validate HTTP MCP and read-only import; keep direct NewsNow/RSS fallback.
- TikHub: fixed recurring tasks use a direct adapter; validate with mocks before paid calls.
- QVeris: optional dynamic Provider; never the core recurring path.
- Embeddings: pluggable and optional; FTS5-only mode remains supported.

## V0.1

The minimum complete loop is:

```text
Workspace
→ read-only knowledge source
→ confirmed ProjectProfile
→ keywords, sources, and budget
→ public signal
→ optional platform deep search
→ normalization and deduplication
→ event and relevance result
→ Today Radar and material pool
→ user feedback
→ visible run, source, cost, and error state
```

## Testing

Unit tests cover rules, normalization, deduplication, event merging, costs, hashes, Markdown chunks, and state transitions. Provider contract tests use mocks. Integration tests cover SQLite, scheduler, knowledge sync, Provider flow, ingestion, migrations, failures, restart recovery, and the V0.1 smoke path.

## Open Questions Reserved For Phase 0

These are validation outcomes, not design placeholders:

- Whether TrendRadar HTTP MCP or read-only import is the primary production path.
- Exact TikHub endpoints selected per priority platform after live price and response checks.
- Whether any QVeris capability materially improves the fixed Provider set.
- Which local embedding implementation, if any, is worth enabling after FTS5 validation.

## References

The detailed product, architecture, capability, validation, license, roadmap, and workstream documents in `docs/` are normative companions to this design.
