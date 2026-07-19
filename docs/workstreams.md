# Workstreams And Codex Tasks

## Governance

The current Codex task is:

`00｜PIR 项目总控与文档`

It is the only task that owns product-wide documents, shared architecture decisions, release state, and merge ordering.

## Planned Tasks

| ID | Task title | Primary ownership | Must not change |
|---|---|---|---|
| 01 | PIR 核心平台与统一合同 | Workspace, canonical contracts, shared migrations, OpenAPI generation | Provider implementations and product-state docs |
| 02 | PIR 知识库与项目画像 | Markdown scan, FTS5, sync, ProjectProfile draft | source Markdown and shared contracts |
| 03 | PIR 公共热点与 RSS 雷达 | TrendRadar Sidecar, NewsNow, RSS, ranking history | TikHub and canonical resolution internals |
| 04 | PIR 内容平台与账号雷达 | TikHub, searches, accounts, posts, comments, pagination | public-trend and core-contract internals |
| 05 | PIR 工具路由、费用与审计 | Registry, QVeris, ToolCall, CostLedger, Provider health | canonical event resolution |
| 06 | PIR 情报解析与价值判断 | normalization, dedup, event merge, scoring, feedback | Provider-private code |
| 07 | PIR 任务调度与长期运行 | Job, scheduler, retry, limits, circuit breaker, backup, logs | Provider business mapping |
| 08 | PIR 本地 Web 工作台 | React UX and generated API client | backend business rules and manual duplicate types |

## Waves

1. `01`
2. `02`, `03`, `05`, `07`
3. `04`, `06`
4. `08`

Tasks may be created together after the baseline commit, but implementation follows these waves.

## Wave 2 Migration Order

Wave 2 feature code may be prepared in parallel, but Alembic migrations use one
linear chain and merge in this order:

```text
0001_shared_core
→ 0002_knowledge_profile      (02)
→ 0003_public_trends          (03)
→ 0004_tool_governance        (05)
→ 0005_operations             (07)
```

The next migration workstream must synchronize from `main` after the previous
migration merge. No Wave 2 task may create a second Alembic head.

## Wave 3 Migration Order

Wave 3 is dependency-ordered:

```text
0005_operations
→ 0006_content_platforms          (04)
→ 0007_intelligence_resolution    (06)
```

Workstream `04` persists Provider-private sources and observations.
Workstream `06` creates canonical entities only after `04` merges. No Wave
3 task may create a second Alembic head or import another workstream's adapter
internals.

## Git Rules

- Every task runs in an independent Codex worktree.
- Branch names use `codex/module-XX-short-name`.
- A workstream edits only its owned files.
- Shared-contract changes start as an ADR in `00`.
- Each task synchronizes from `main` before final verification.
- Each task opens a PR and does not merge itself.
- `00` updates `CURRENT_STATE.md`, `NEXT_STEPS.md`, and the roadmap after integration.

## Completion Report

Every workstream reports:

1. Scope completed.
2. Files changed.
3. Contract version consumed or changed.
4. Tests run and exact result.
5. Known failures or deferred capability.
6. Data migration impact.
7. Cost or external-call impact.
8. Suggested merge order.
