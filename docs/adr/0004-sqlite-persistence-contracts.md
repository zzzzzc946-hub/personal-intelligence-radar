# ADR 0004: SQLite Persistence Contracts

- Status: Accepted
- Date: 2026-07-18

## Context

The initial shared persistence implementation replaced planned string status
columns with SQLAlchemy enums. On SQLite this stored enum member names such as
`PENDING`, changed the generated column widths, and diverged from the canonical
lowercase values such as `pending`. The initial model test also used string UUIDs
without flushing, so it could not detect UUID binding failures, stored-value
drift, Decimal conversion, or foreign-key behavior.

## Decision

- Shared status columns use `String(32)` and persist the lowercase enum
  `.value`.
- SQLAlchemy `Enum` is not used for shared operation status columns.
- Model constructors set status defaults to the lowercase string immediately;
  database defaults retain the same value.
- Database-facing tests use `uuid.UUID` values, not UUID-shaped strings.
- Shared persistence tests include a real SQLite `create_all`, flush or commit,
  reload, raw SQL stored-value assertion, Decimal and UUID round-trip, and
  foreign-key failure proof.
- Lightweight construction tests may remain, but they do not replace
  persistence integration tests.

## Consequences

- SQLite rows, migrations, API values, logs, and future Provider adapters share
  one stable lowercase status representation.
- Tests detect mismatches between Python annotations and actual database bind
  processors.
- Workstreams `05` and `07` can depend on verified persisted operation records.
- Persistence model changes carry a higher test burden because storage behavior
  is part of the shared contract.

## Rejected

- SQLAlchemy enum columns that store enum member names.
- Tests that construct ORM objects without flushing as the only persistence
  guard.
