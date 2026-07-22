# Changelog

All notable changes to this project will be documented in this file.

## [Unreleased]

## [0.1.1] - 2026-07-23

### Fixed

- Rebuilt the local web workbench package so Vite index-referenced JavaScript
  and CSS assets are included in release wheels and clean installs no longer
  fall back to JSON responses for static assets.

## [0.1.0] - 2026-07-22

### Added

- Established the project charter and modular-monolith architecture.
- Defined eight bounded workstreams plus one project-control workstream.
- Recorded TrendRadar, TikHub, QVeris, and NewsNow research snapshots.
- Generated complete reference inventories for TikHub OpenAPI, TrendRadar MCP, and QVeris REST.
- Defined the Phase 0 validation sequence, V0.1 vertical slice, licensing boundary, and Git coordination rules.
- Added the complete linear SQLite/Alembic backend from `0001_shared_core` to
  `0007_intelligence_resolution`.
- Added read-only Markdown/FTS5 knowledge sync and confirmed ProjectProfile
  workflows.
- Added public trends, RSS/Atom, gated TikHub platform ingestion, canonical
  intelligence resolution, deterministic scoring, provenance, conflicts, and
  feedback.
- Added Provider governance, Decimal budgets, ToolCall/cost audit, durable job
  scheduling, retry/rate/circuit policies, restart recovery, backup, and
  loopback-only operational APIs.
- Added a React/TypeScript local workbench generated from FastAPI OpenAPI with
  Today Radar, material pool, knowledge, operations, Provider/cost, settings,
  and mock/dry-run platform workflows.
- Added desktop and mobile Playwright coverage at `1440x900`, `1024x768`, and
  `390x844`.
- Accepted a retained local no-paid-call loop through the real Web workbench
  and loopback API: read-only Markdown sync, confirmed profile, zero-cost
  fixture resolution/scoring, Radar feedback, observable ToolCalls, and mock
  platform Job/observation.

### Security

- Kept all Provider credentials out of the frontend and repository.
- Kept live paid Provider calls, purchases, and broad collection disabled by
  default; all current Provider tests use fixtures or injected transports.
