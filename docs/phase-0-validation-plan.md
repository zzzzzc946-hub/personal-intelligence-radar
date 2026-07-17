# Phase 0 Validation Plan

## Goal

Validate long-term interfaces, cost boundaries, license isolation, failure behavior, and one thin data path before committing to production implementation.

## Global Rules

- Use mocks before paid calls.
- Do not purchase credits or services automatically.
- Record source commit/spec hashes and validation dates.
- Save raw responses locally with secret redaction.
- Define pass/fail evidence before each probe.
- Stop on authentication, CAPTCHA, permission, or budget errors.

## P0-A Environment And Baseline

### Checks

- Install or provide Python 3.12 through `uv`.
- Install Docker Desktop or an approved compatible runtime.
- Confirm Node and pnpm versions supported by the frontend scaffold.
- Confirm SQLite FTS5 and WAL.
- Establish `.env.example`, secret redaction, structured logging schema, and test commands.

### Pass

A documented local setup can reproduce the same versions without using system Python.

## P0-B TrendRadar

### Validate

- Independent local or Docker execution.
- HTTP MCP endpoint and tool discovery.
- Current hotlists.
- RSS ingestion.
- Incremental and ranking history behavior.
- Available-date and storage-status behavior.
- SQLite file structure and read-only import feasibility.
- Failure behavior when the Sidecar is down or schema changes.

### Compare Integration Options

1. HTTP MCP adapter.
2. Read-only SQLite/export importer.
3. Direct NewsNow/RSS implementation.

### Pass

At least one stable machine interface passes contract tests, and the core continues to operate when TrendRadar is unavailable.

## P0-C TikHub

### Prerequisites

- User-created and verified TikHub account.
- Local `TIKHUB_API_KEY`.
- Explicit maximum validation spend.

### Validate

- Health and user/pricing endpoints.
- Endpoint price lookup and usage reporting.
- Douyin keyword search, account posts, detail, comments, and hotlists.
- Xiaohongshu search, account notes, detail, comments, and hotlists.
- Bilibili search, account videos, detail, comments, and subtitles.
- YouTube search, channel videos, detail, comments, captions, and trending.
- Pagination, 429, timeouts, invalid keys, deprecated endpoints, empty results, partial-page failure, and request IDs.

### Pass

Mocks cover the Provider contract; approved live probes produce traceable ToolCall, RawPayload, candidate, latency, retry, and cost records.

## P0-D QVeris

### Prerequisites

- User-created QVeris account.
- Local `QVERIS_API_KEY`.
- Explicit maximum Call spend.

### Validate

- Discover and Inspect.
- Current cost and quality signals.
- TikHub capability coverage.
- One explicitly approved Call if needed.
- Usage history and credits-ledger reconciliation.
- 429, timeout, insufficient credits, and service-unavailable behavior.

### Pass

QVeris works as an optional Provider, and disabling it does not break fixed recurring retrieval.

## P0-E Knowledge Base

### Validate

- Read-only Markdown folder connection.
- Path, hash, modified time, title hierarchy, chunk, index version, and error state.
- Incremental add/change/delete detection.
- SQLite FTS5 search.
- ProjectProfile draft.
- Keyword, exclusion, and retrieval-direction suggestions.
- No write to source files.

### Pass

Repeated scans are idempotent, changed files alone are reprocessed, and source file hashes remain unchanged.

## P0-F Thin Integration

Run one mock or free end-to-end path:

```text
Workspace
→ confirmed profile
→ public signal
→ RawPayload and ToolCall
→ candidate
→ normalization
→ event/content deduplication
→ relevance score
→ Today Radar API response
```

### Pass

The run survives an application restart, exposes source/cost/error state, and produces no duplicate canonical item when repeated.

## Required Evidence

- Commands and versions.
- Contract fixtures.
- Redacted raw responses.
- Database rows and migrations.
- Test output.
- Cost before/after snapshots.
- Provider failure screenshots or logs where relevant.
- ADRs for adopted and rejected integration paths.
