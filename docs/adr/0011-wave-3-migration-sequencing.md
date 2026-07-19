# ADR 0011: Wave 3 Migration Sequencing

- Status: Accepted
- Date: 2026-07-20

## Context

Workstream `04` persists TikHub sources and Provider observations. Workstream
`06` consumes those observations together with public trends and knowledge
evidence to create canonical intelligence entities. Both modules extend the
single Alembic history completed by Wave 2.

## Decision

Use one ordered Wave 3 migration chain:

```text
0005_operations
→ 0006_content_platforms
→ 0007_intelligence_resolution
```

Workstream `04` merges before workstream `06` creates its migration.
Workstream `06` may not import TikHub adapter internals; it consumes shared
ProviderResult fixtures and persisted observation interfaces.

## Consequences

- The repository retains one Alembic head.
- Provider-private persistence remains separate from canonical intelligence.
- TikHub mapping changes cannot silently redefine deduplication or scoring.
- Workstream `06` synchronizes from main after `0006_content_platforms`
  merges.

## Rejected

- Creating `0006_content_platforms` and
  `0007_intelligence_resolution` independently from `0005_operations`.
- Storing canonical entities directly in the TikHub adapter module.
- Letting Intelligence Resolution import Provider-private response models.
