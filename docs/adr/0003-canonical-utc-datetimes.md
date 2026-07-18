# ADR 0003: Canonical UTC Datetimes

- Status: Accepted
- Date: 2026-07-18

## Context

The Core Platform plan requires UTC-aware datetimes, but its initial validator
only rejected naive values. That implementation would also accept non-zero
offsets such as `2026-07-18T16:00:00+08:00`, allowing equivalent instants to
cross shared contracts with different serialized representations.

## Decision

- Canonical contract datetimes must have a UTC offset exactly equal to zero.
- Naive datetimes and aware datetimes with non-zero offsets are rejected.
- Provider adapters convert source timestamps to UTC before constructing
  canonical contracts.
- The shared contract validator does not silently normalize inputs.
- The public contract type is named `UtcDatetime`.

## Consequences

- Serialized canonical timestamps have one unambiguous offset convention.
- Deduplication, hashing, fixtures, logs, and cross-module comparisons do not
  need to account for equivalent timestamps with different offsets.
- Provider adapters retain responsibility for interpreting source time zones.
- Tests must cover naive input, non-zero-offset input, raw discriminated
  candidate dictionaries, forbidden extra fields, and excluded Provider-private
  serialization fields.

## Rejected

- Accept every timezone-aware value without enforcing UTC.
- Silently convert non-zero offsets inside the canonical contract validator.
