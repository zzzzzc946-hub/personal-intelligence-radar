# ADR 0006: Test Client And Lockfile Policy

- Status: Accepted
- Date: 2026-07-18

## Context

FastAPI 0.139.2 resolved to Starlette 1.3.1. Starlette's `TestClient`
prefers `httpx2` and emits a deprecation warning when it falls back to legacy
`httpx`. The project declared only `httpx`, so otherwise passing API tests
produced a stable warning. The generated `uv.lock` was also scheduled for a
later documentation task, which would allow dependency declarations and the
committed lock state to diverge.

## Decision

- Replace the development dependency `httpx>=0.28,<1` with
  `httpx2>=2,<3`.
- Do not suppress the Starlette fallback warning.
- API contract tests run with warnings treated as errors.
- Every dependency change commits `pyproject.toml` and `uv.lock` together.
- Task 5 owns the first committed lockfile because it changes the TestClient
  dependency.
- Task 7 verifies the lockfile with `uv lock --check` but does not defer or
  recreate dependency state.

## Consequences

- FastAPI and Starlette tests use the supported TestClient path without a
  compatibility warning.
- A checked-out commit has a reproducible dependency graph.
- Future dependency upgrades cannot land as declaration-only changes.
- Warning filters remain reserved for confirmed third-party issues without a
  supported dependency migration.

## Rejected

- Keeping legacy `httpx` and filtering the deprecation warning.
- Committing `pyproject.toml` before its corresponding `uv.lock`.
- Treating the lockfile as documentation owned only by the final handoff task.
