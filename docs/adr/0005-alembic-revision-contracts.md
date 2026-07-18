# ADR 0005: Alembic Revision Contracts

- Status: Accepted
- Date: 2026-07-18

## Context

The initial migration plan named its produced revision
`0001_shared_core`, while the generation command used `--rev-id 0001`.
Renaming only the Python file left the migration's internal `revision` and the
database `alembic_version.version_num` as `0001`. Future migrations could then
choose different `down_revision` values depending on whether they followed the
interface declaration, file name, or stored revision.

## Decision

- The initial migration's actual Alembic revision ID is
  `0001_shared_core`.
- The revision file name is `0001_shared_core.py`.
- The migration module's `revision` value and the database
  `alembic_version.version_num` must both equal `0001_shared_core`.
- Every later migration uses the exact preceding internal revision ID as its
  `down_revision`.
- Initial migration tests assert the exact table set, stored revision ID,
  downgrade to base, empty version state, and successful re-upgrade to head.

## Consequences

- Migration dependency chains have one authoritative identifier.
- File names, interfaces, tests, and persisted Alembic state remain aligned.
- Unexpected tables and incomplete downgrade behavior fail the migration
  contract test.
- Revision IDs are treated as immutable after merge.

## Rejected

- Treating `0001_shared_core` as only a semantic file name while storing `0001`.
- Subset-only table assertions that allow unplanned schema objects.
- Testing upgrade without proving downgrade and re-upgrade.
