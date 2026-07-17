# Product Charter

## Product

`Personal Intelligence Radar` / `个人全网情报与灵感雷达`

## Mission

Build a local-first intelligence system that helps an individual or small team discover valuable public information across industries without losing source traceability, personal relevance, cost control, or knowledge-base safety.

## Primary Modes

### General Configuration

Users explicitly configure industry, project, audience, goals, long-term topics, keywords, exclusions, benchmark accounts, platforms, intended use, scoring rules, and budgets.

### Personal Brain

Users connect read-only Markdown sources such as Obsidian folders, ordinary Markdown folders, and GitHub Markdown repositories. The system derives a draft ProjectProfile and suggestions, but human-confirmed rules remain authoritative.

The final retrieval basis is:

```text
explicit configuration
+ confirmed knowledge-base understanding
+ current signals
+ historical feedback
```

## Product Principles

1. Capability union: keep distinct Provider capabilities even when labels overlap.
2. Result deduplication: merge duplicate entities in the canonical layer, not by deleting Providers.
3. Source traceability: preserve every discovery path and source record.
4. Conflict visibility: never silently overwrite conflicting values.
5. Local-first privacy: original Markdown remains local by default.
6. Cost before depth: estimate and reserve budget before optional deep collection.
7. Stable operations: idempotency, recovery, retry, limits, backups, and health are Phase 0 concerns.
8. Vertical slices: finish a useful end-to-end loop before multiplying pages.

## Scope

### V0.1

- Multiple Workspace support.
- Read-only Markdown indexing with FTS5.
- Confirmed ProjectProfile draft.
- Fixed keywords, exclusions, accounts, platforms, and budgets.
- Public hotlists and RSS.
- Optional TikHub deep search.
- Unified ToolCall, RawPayload, canonical entities, deduplication, event resolution, relevance scoring, and feedback.
- Today Radar, material pool, run history, Provider health, and cost visibility.

### Explicitly Out Of Scope For V0.1

- SaaS, multi-tenancy, subscriptions, billing, or complex permissions.
- Kubernetes, Redis, Kafka, or microservices.
- Automatic knowledge-base write-back.
- Tauri or Electron packaging.
- Unattended high-volume platform scraping.
- Automatic purchase of credits or cloud services.

## Success Criteria

V0.1 succeeds when one Workspace can connect a small read-only knowledge source, confirm a profile, run at least one free public-signal path plus a mocked or explicitly budgeted content-platform path, produce deduplicated traceable intelligence, accept feedback, and expose run/cost/error state after an application restart.

## First Workspace

MAX is the first validation Workspace. MAX-specific rules must live in Workspace configuration, confirmed ProjectProfile data, and rule files. They must not be hard-coded into generic modules.
