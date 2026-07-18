# ADR 0008: Alembic SQLite Directory Bootstrap

- Status: Accepted
- Date: 2026-07-18

## Context

The default database URL is `sqlite:///./data/pir.db`, while `data/` is
ignored by Git and therefore absent in a fresh checkout. The README's first
database command is `uv run alembic upgrade head`, so relying on a manually
created directory makes the documented bootstrap fail on a clean clone.

## Decision

- The Alembic online migration environment creates the parent directory for
  SQLite file URLs before opening the Engine.
- The migration test uses a missing nested SQLite parent directory.
- In-memory SQLite URLs are not treated as filesystem paths.
- Application startup and Alembic migration bootstrap both remain able to
  create their own local SQLite parent directories.

## Consequences

- A fresh clone can run the documented migration command without a manual
  `mkdir`.
- Local runtime data remains ignored and never enters Git.
- Future non-SQLite migration URLs are unaffected.

## Rejected

- Requiring every user or deployment script to create `data/` first.
- Tracking an empty `data/` directory in the repository.
