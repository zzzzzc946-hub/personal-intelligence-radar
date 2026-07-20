# ADR 0010: Phase 0 Provider Decisions

- Status: Accepted
- Date: 2026-07-20

## Context

Phase 0 implemented and contract-tested the Provider boundaries without using
live credentials, paid calls, automatic purchases, or broad collection. The
engineering results are sufficient to choose default integration roles, but
they do not constitute live service acceptance or establish real-world cost
and reliability measurements.

## Decision

### TrendRadar

- Primary interface: isolated GPL-3.0 Sidecar over its HTTP MCP contract.
- Fallback: read-only export ingestion when the Sidecar endpoint is
  unavailable or unsuitable.
- Independent free/base path: NewsNow and RSS/Atom adapters remain usable
  without TrendRadar.
- TrendRadar source code is not copied, vendored, imported, or linked into the
  Apache-2.0 core repository.

### TikHub

- Retain TikHub as the fixed content-platform Provider behind the pinned
  21-operation Phase 0 manifest.
- Selected families cover bounded search, account content, detail, comments,
  hot/trending, and related pagination needs for Douyin, Xiaohongshu,
  Bilibili, and YouTube.
- Every live call requires credentials, a fresh Decimal quote, an explicit
  spend cap/confirmation, durable ToolCall admission, and post-call cost
  settlement. Mock and dry-run paths remain the default.

### QVeris

- Retain QVeris only as an optional dynamic capability Provider.
- Do not depend on QVeris for fixed recurring retrieval or application health.
- Missing credentials, unavailable service, unknown price, malformed credit
  data, or tool identity mismatch must degrade explicitly without breaking
  unrelated Providers.

### Retrieval And Embeddings

- Use deterministic local retrieval for Phase 0: Markdown hashing/chunking,
  SQLite FTS5/BM25, NFKC normalization, deterministic identity, and
  explainable `phase0-v1` scoring.
- Do not add cloud or local embeddings until deterministic retrieval has real
  integrated acceptance evidence and an embedding-specific privacy, cost,
  migration, and versioning decision is approved.

### Cost And Reliability Evidence

- Current actual Provider cost is zero; all automated Provider traffic uses
  fixtures or injected transports.
- Live TikHub and QVeris prices, quotas, latency, and reliability remain
  unknown until separately approved probes are performed.
- Retry is limited to timeout/network, HTTP 429, and HTTP
  500/502/503/504. Authentication, permission, invalid parameters, and other
  permanent failures do not retry.
- Rate and circuit state are keyed by Provider, platform, capability, and
  optional tool ID. Unknown price is unavailable, and non-zero costs with
  different units are not compared.

## Consequences

- The local system can complete mock/free engineering paths while every paid
  Provider remains disabled.
- Provider-private schemas and license obligations remain outside canonical
  intelligence contracts.
- The Phase 0 engineering baseline may merge and be published before live
  Provider acceptance, provided project status continues to state that gap.
- A future live-validation ADR or amendment must record credentials handling,
  approved spend caps, observed cost, failure evidence, and the final retain or
  reject decision for each service.

## Rejected

- Embedding-first retrieval in Phase 0.
- Directly importing TrendRadar GPL source into the core repository.
- Letting QVeris become a mandatory dependency for recurring collection.
- Allowing TikHub or QVeris calls without quote, admission, explicit budget,
  audit, and settlement.
- Treating mock/contract tests as proof of live Provider reliability.
