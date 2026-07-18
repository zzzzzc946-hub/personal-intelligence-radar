# ADR 0009: Wave 2 Migration Sequencing

- Status: Accepted
- Date: 2026-07-18

## Context

Wave 2 feature code is independently owned by workstreams `02`, `03`, `05`,
and `07`, but Alembic uses one linear migration history. Letting each
worktree create a revision from `0001_shared_core` would create multiple heads
and make later `down_revision` choices ambiguous.

## Decision

Use one ordered migration chain:

```text
0001_shared_core
→ 0002_knowledge_profile
→ 0003_public_trends
→ 0004_tool_governance
→ 0005_operations
```

Feature code and non-migration tests may be prepared in parallel. A migration
task may be created and merged only after its preceding migration is present
on `main`. Each workstream synchronizes from `main` before migration
generation and final verification.

## Consequences

- The repository has one Alembic head.
- Worktrees can remain independently owned without producing migration forks.
- Wave 2 merge order is part of the technical contract, not an optional
  release preference.
- A delayed migration merge can delay only the dependent migration step, not
  all non-schema preparation.

## Rejected

- Four parallel migration revisions based on `0001_shared_core`.
- Multiple Alembic heads without a deliberate merge migration.
- Assigning revision IDs only at merge time without updating the plan.
