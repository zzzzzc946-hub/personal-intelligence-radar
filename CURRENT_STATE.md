# Current State

Last updated: 2026-07-23

## Status

`Phase 0 v0.1.1 public hotfix published; packaged Markdown acceptance completed`

A runnable local backend and Web workbench baseline now exists. No external
paid calls, purchases, cloud resources, or API credits have been created by
this project.

## Completed

- Confirmed this directory is an independent empty Git repository.
- Confirmed the project will be published as open source on the user's GitHub account.
- Selected a modular-monolith architecture with Provider adapters and GPL Sidecar isolation.
- Selected bounded-capability workstreams instead of provider silos or technical-layer silos.
- Inspected pinned snapshots of TrendRadar, TikHub SDK, QVeris Agent Toolkit, and NewsNow.
- Generated complete machine-readable endpoint/tool inventories under `docs/research/`.
- Defined the Phase 0 validation order and V0.1 minimum complete loop.
- Received written approval for the project design baseline.
- Added the Phase 0 program plan and the detailed Wave 1 Core Platform plan.
- Created isolated Codex worktree tasks `01` through `08` from plan commit `99c7864`.
- Merged workstreams `01` through `08` in the approved dependency order. The
  backend migration chain ends at `0007_intelligence_resolution`, and the
  generated-OpenAPI React workbench is now present on `main`.
- Accepted ADR 0003: canonical contract datetimes require UTC offset zero; Provider adapters perform source-time conversion before contract construction.
- Accepted ADR 0004: shared SQLite status columns persist lowercase string values and require real persistence round-trip contract tests.
- Accepted ADR 0005: Alembic revision IDs, file names, stored version values, and downstream migration references must match exactly.
- Accepted ADR 0006: Starlette TestClient uses `httpx2`; dependency declarations and `uv.lock` are committed atomically.
- Accepted ADR 0007: FastAPI lifespan resources use local ownership and `try/finally` cleanup across normal and exceptional shutdown.
- Accepted ADR 0008: Alembic creates missing parent directories for SQLite file URLs during CLI migration bootstrap.
- Accepted ADR 0009: Wave 2 migrations use one ordered Alembic chain: `02` → `03` → `05` → `07`.
- Accepted ADR 0010: Phase 0 retains TrendRadar as an isolated Sidecar,
  TikHub as an explicitly gated fixed Provider, QVeris as optional dynamic
  capability, and deterministic local retrieval without embeddings.
- Accepted ADR 0011: Wave 3 migrations continue the single chain as `04`
  then `06`, while canonical intelligence remains outside Provider adapters.
- Completed a retained local acceptance run against `data/pir.db`: upgraded
  `0005 -> 0007`, indexed the public project `README.md` read-only, confirmed
  a ProjectProfile, resolved three zero-cost fixture Provider results into two
  scored Radar entities, applied idempotent feedback, and exposed a mock
  partially-succeeded platform Job and observation through the Web workbench.
- Completed Workstream `09` first-run discovery/bootstrap, four-step onboarding,
  Workspace switching, read-only advanced IDs, and the cross-platform
  `scripts/pir.py setup|dev|verify` launcher without enabling external Providers.
- Completed and merged Workstream `10` with explicit user-triggered, SSRF-safe
  RSS/Atom retrieval, durable Job recovery, source-level partial results,
  RawPayload/TrendObservation persistence, canonical intelligence resolution,
  and Radar refresh. Bootstrap and application startup still perform no feed
  fetches.
- Accepted one real free RSS end-to-end run against
  `https://hnrss.org/frontpage`: HTTP 200, 13 observations, 13 canonical events,
  one RawPayload, zero ToolCalls, and zero CostLedger rows. Seven malformed or
  incomplete source items produced warnings, so the durable Job correctly
  finished as `partially_succeeded` rather than hiding partial quality.
- Workstream `10` final merge commit is `d119ddb`; final feature HEAD is
  `25b722cd9b65f4b3cd774a72a65d03f3838a1375`. Final branch verification reported
  backend `315 passed`, frontend `75 passed`, and Playwright `18 passed` across
  1440x900, 1024x768, and 390x844. The controller independently reran the 45
  free-feed, scheduler, API, and OpenAPI tests successfully.
- Completed and merged Workstream `11` release readiness. The installed wheel
  now contains the backend, fixed Alembic migration chain, CLI, and compiled
  local workbench; the sdist/wheel audit rejects missing, duplicate, private-path,
  database, Codex, worktree, Graphify, browser-report, and generated dependency
  content. A source-free temporary installation upgraded a fresh SQLite database,
  served loopback health, and returned the packaged static application.
- Workstream `11` final feature HEAD is
  `78a862ee8120828cdbcbae142864cb784c720fe1`; local merge commit is `5132866`.
  Pre-merge controller verification returned backend `327 passed`, frontend
  `75 passed`, Playwright `18 passed` across 1440x900, 1024x768, and 390x844,
  plus Ruff, format, mypy, OpenAPI drift, Vite build, artifact audit, clean-install,
  and temporary-database Alembic drift success. Post-merge verification returned
  backend `327 passed`, frontend `75 passed`, and mypy success for 95 source files.
  At the Workstream 11 merge point, no remote, push, tag, PyPI upload, credential
  read, paid call, or cloud resource had been created.
- Public repository `zzzzzc946-hub/personal-intelligence-radar` is now created and
  public. Accepted `main` is pushed at merge commit `7096919`
  (`70969197bca2959ecad1f7ef60575e5eee5079d4`). The first two CI runs exposed
  and then isolated a timezone-dependent frontend fixture and a broad sdist
  artifact glob; both fixes were reviewed and merged. CI run `29916607662` is
  green: backend tests, Ruff, format, mypy, frontend tests/lint/typecheck/build,
  OpenAPI drift, `uv build`, release artifact audit, and source-free clean install
  all passed. Before the later V0.1.0 release, no tag, GitHub Release, PyPI upload,
  credential read, paid call, or cloud resource had been created.
- Published the public GitHub Release `v0.1.0` from annotated tag
  `v0.1.0` at `f70b10223920fa396fac9fe605abf79fb44d45d4`. The release contains
  the audited wheel, sdist, and `SHA256SUMS`; its source and assets remain
  GitHub-only, with no PyPI upload. The release verification confirmed the tag
  target, public non-draft/non-prerelease visibility, and matching asset digests.
- Published public hotfix `v0.1.1` from annotated tag `v0.1.1` at
  `d804cfb3b7716e55a9c8bb0cb06d7c38de2c92e7`. It recursively packages all
  Vite index-referenced JavaScript, CSS, and modulepreload assets, and adds
  archive plus source-free HTTP/MIME checks so a static JSON fallback cannot
  pass release verification. The installed wheel passed loopback browser
  rendering with React and static assets returning HTTP 200. Release `v0.1.0`
  remains available for audit history but is visibly marked as superseded by
  `v0.1.1`; neither release is uploaded to PyPI.
- Accepted the public `v0.1.1` wheel against the read-only
  `docs/product-charter.md` without changing its SHA-256. A source-free
  temporary installation migrated a fresh SQLite database to
  `0007_intelligence_resolution`, indexed one document, and reported an
  unchanged second sync. SQLite recorded nine knowledge chunks and nine FTS
  rows, with expected lexical hits. The packaged React workbench rendered on
  loopback with JavaScript and CSS assets returning HTTP 200 and correct MIME
  types. Browser traffic remained loopback-only; ToolCall, CostLedger,
  RawPayload, trend/platform observations, sources, and public events all
  remained zero. Known product gaps are: Markdown-only bootstrap still returns
  HTTP 422 without an RSS configuration; documents without recognized profile
  headings yield empty profile-field arrays; and `/favicon.ico` returns a
  non-blocking 404.
- Workstream `12` is integrated on `main` at merge commit `261612d` and addresses the
  three known daily-use gaps without changing Provider gates: a confirmed
  Markdown workspace is now ready with zero RSS sources; Profile extraction
  accepts exact Chinese aliases for the five supported headings and the
  workbench explains an empty draft instead of guessing; and the packaged
  workbench references and serves `/favicon.svg`. Branch verification returned
  backend `59 passed`, frontend `76 passed`, Ruff, mypy, lint, typecheck, Vite
  build, and release artifact audit success. The local source-free installer
  was blocked before dependency installation because the restricted environment
  could not resolve PyPI; the unpacked wheel nevertheless served index plus
  favicon with HTTP 200 and `image/svg+xml`. GitHub CI `29977872360` then
  completed successfully on merged `main`, including full backend/frontend
  verification, artifact audit, and source-free clean install. This integration
  does not create a new public release; `v0.1.1` remains the current release.

## Active Workstream Evidence

### Workstream 01

- Task 2 shared Provider contracts are implemented on branch `codex/module-01-core-platform`.
- Initial contract commit: `e535b16`.
- ADR 0003 correction commit: `14a1268143bda27a07cc022db93700cd2d3bbd00`.
- Verified from the workstream checkout on 2026-07-18:
  `uv run pytest backend/tests/unit/core/test_provider_contracts.py -q`
  returned `8 passed in 0.01s`.
- Task 2 review is approved with no Critical or Important findings.
- Task 3 initial persistence commit: `4fba5ee`.
- Task 3 review-artifact cleanup commit: `100fc11`.
- ADR 0004 persistence correction commit:
  `bbe57655baaab7733621a98420ad08d22e68f636`.
- Verified from the workstream checkout on 2026-07-18:
  `uv run pytest backend/tests/integration/db/test_sqlite_engine.py backend/tests/integration/db/test_operation_persistence.py backend/tests/unit/db/test_operation_models.py -q`
  returned `4 passed in 0.16s`.
- Task 3 review is approved with no Critical, Important, or Minor findings.
- Task 3's net implementation scope contains nine backend files and no project-control documents.
- Task 4 initial migration commit:
  `5adc51afb81fe9e667c19d605ba431d7106857ca`.
- Task 4 Ruff formatting commit:
  `40510a9cad532822250cf073712d2eac44b8a5e9`.
- ADR 0005 revision correction commit:
  `9228b4d5a21b22c6f793525750e44b71637479bf`.
- Verified from the workstream checkout on 2026-07-18:
  the migration test returned `1 passed in 0.20s`; Ruff check passed;
  Ruff reported `3 files already formatted`; Alembic current reported
  `0001_shared_core (head)`; Alembic check reported no new upgrade operations.
- Task 4 covers the exact six-table schema, stored revision ID, downgrade to an
  empty base version state, re-upgrade, `VARCHAR(32)` status columns, and the
  jobs idempotency unique constraint.
- Task 4 review is approved with no findings.
- The one-time correction of the old empty local runtime database version was
  local state maintenance and introduced no tracked source change.
- Task 5 API and OpenAPI commit:
  `2b499ae136ef05c5f9051325a16476a25bb1a6ed`.
- ADR 0006 TestClient dependency and atomic lockfile commit:
  `679454e4fccadedd0f6af645067b922f156426cd`.
- ADR 0007 exception-safe lifespan commit:
  `26e88241846deba0249cdd96dfa0c85d298eaaad`.
- Verified from the workstream checkout on 2026-07-18:
  `uv sync --all-groups` and `uv lock --check` passed; the API and OpenAPI
  suite returned `3 passed in 0.57s` with warnings treated as errors; Ruff
  passed with seven files already formatted; mypy found no issues in five
  source files.
- Task 5 review is approved with no Critical or Important findings.
- Task 5's net scope contains the API implementation, API tests,
  `pyproject.toml`, and the atomically committed `uv.lock`.
- Task 6 provider fixture commit:
  `6e09e1b01f921548bee6908ab577b32d427f8bd5`.
- Verified from the workstream checkout on 2026-07-18:
  the contract suite returned `4 passed in 0.25s` with warnings treated as
  errors; Ruff check passed; Ruff reported one file already formatted; all
  three JSON fixtures passed `jq` parsing.
- Task 6 net scope is exactly four files: one contract test and three Provider
  result fixtures. No production code or protected project-control documents
  changed.
- Task 6 review is approved with no Critical or Important findings. The
  fixtures preserve UTC `Z` timestamps, ProviderResult discrimination, and
  exclusion of `provider_fields` from JSON serialization.
- Task 7 backend workflow documentation commit:
  `14f608d7792d3f3da09a251615e391dd226e7646`.
- Task 7 final branch status correction commit:
  `1b6e9fa60717cd38d3d4c8243016f1e87329be00`.
- Final workstream `01` HEAD is
  `1b6e9fa60717cd38d3d4c8243016f1e87329be00`, based on
  `99c7864f32ff9710e228ce74f05c9064b5dc5dab`, with 40 changed files.
- Final independent verification on 2026-07-18:
  `uv lock --check`, Ruff check/format, and mypy passed; `21 passed` with 99%
  coverage; Alembic reported `0001_shared_core (head)` with no new operations;
  the live health endpoint returned HTTP 200 with application and database
  status `ok`; the API shut down cleanly.
- Workstream `01` final review is approved with no Critical or Important
  findings and is ready for a separate merge review.
- Workstream `01` was merged locally into `main` with merge commit `ec0dff4`;
  its original worktree and branch remain retained for traceability.
- Post-merge clean-checkout fix `d29f8f6` makes Alembic create a missing
  SQLite parent directory before opening the migration connection.
- Workstream `01` implementation is complete. Dedicated Wave 2 plans for
  `02`, `03`, `05`, and `07` are frozen under the single migration sequence in
  ADR 0009; no Wave 2 feature implementation has started.

### Workstream 02

- Workstream `02` final feature HEAD:
  `c5c98735f25136a159e789959cfeb7d677ee3fd3`.
- Task commits:
  `40adc0a7abfb09cb4400855c30b95514333e3515`,
  `d339cc058d26a8038b0263b0688a17373022ece9`,
  `24aa2eb2c00f6bf3a7894c79d280eb45ede38423`, and
  `81b4cf4438bf59a2fa82027b5e68189287fe6ba8`.
- Final review correction:
  `c5c98735f25136a159e789959cfeb7d677ee3fd3`, adding single-file Markdown
  sources and removing missing/unreadable documents from FTS results while
  retaining their historical document and chunk rows.
- Workstream `02` was merged locally into `main` with merge commit
  `ac41781269a2eb86fc36516d1d97c2562a1db2c1`.
- The merged module provides read-only Markdown scanning, SHA-256 incremental
  synchronization, deterministic chunking, SQLite FTS5 search, source-bound
  ProjectProfile drafts, explicit confirmation, and observable local API
  routes.
- Post-merge verification on 2026-07-18: `38 passed` with warnings treated as
  errors; Ruff check/format, mypy, and `uv lock --check` passed; Alembic
  reported `0002_knowledge_profile (head)` and no new upgrade operations.
- Workstream `02` final review found no Critical or Important issues. Source
  Markdown has no write, move, rename, or delete path, and no external or paid
  call was performed.

### Workstream 03

- Workstream `03` final feature commits:
  `3dd6f08aba42b9bf2f84bdcc8bf56483b1aa926c`,
  `167c08501239051d0e8df68d9f85463b0b47667b`,
  `7b023bd9fe49d6aa84064579145cfca2d90cc402`, and
  `15cd6e388266905bcdbd44c98108dc2f2c63b0e9`.
- The branch was synchronized with the 00 Core test compatibility fix
  `ddedbfa78e25f59f42c3e454d744b3eeb0db016d` and merged locally with merge
  commit `98d885bcba3804c828d71ea61ff15da912d66424`.
- Workstream `03` adds the `0003_public_trends` migration, TrendRadar HTTP
  MCP and read-only export adapters, NewsNow and RSS/Atom adapters, raw
  observation ingestion, rank history, Sidecar health, and local trend API
  routes.
- TrendRadar remains an independent GPL-3.0 Sidecar; no TrendRadar source was
  copied, vendored, imported, or modified. Tests use injected transports and
  fixtures only.
- Post-merge verification on 2026-07-19: `53 passed` with warnings treated as
  errors; Ruff check/format, mypy, `uv lock --check`, Alembic upgrade/current,
  and Alembic drift check passed. Current head is
  `0003_public_trends`.
- Workstream `03` final review found no Critical or Important issues and did
  not modify protected project-state documents, Core contracts, or 02 files.

### Workstream 05

- Workstream `05` final HEAD:
  `7e4f177e980cf7bb6f8ba384f515aa26702cb050`.
- Task commits cover governance persistence and tool identity correction,
  Provider registry, budget/audit/UoW, optional QVeris degradation, and
  first-class ToolCall `tool_id`; the 03 migration-test compatibility fix was
  integrated as `751f2f1` without modifying the 03 implementation.
- Workstream `05` was merged locally into `main` with merge commit
  `cd466780261b8a6e6fa5b04e6ae21a81f133432d`.
- The merged module provides deterministic capability selection, Decimal-only
  budget admission, durable ToolCall audit, idempotent settlement, SQLite
  admission serialization, QVeris degraded health, and loopback-only local
  governance routes.
- Post-merge verification on 2026-07-20: `114 passed` with warnings treated
  as errors; Ruff check/format, mypy, and fresh SQLite migration upgrade/check
  passed. Current head is `0004_tool_governance`.
- Tool identity is first-class on ToolCall; tool mismatch fails durably before
  settlement. No live QVeris, paid call, credential, or automatic credit
  purchase was used.
- Workstream `05` final review found no Critical, Important, P1, or P2 issues.

### Workstream 07

- Workstream `07` final HEAD:
  `1d252e2fa5cae219b727152e3e38aa9bbef60bc8`.
- Task commits:
  `1eafed193ccd9355c2cbb96b82f0abf57153d2ec`,
  `5cb04c6e6ef678493c9aca15c6da5d0b29c008bc`,
  `eb2bc4ae708a80627c32de646ec645f35b31d588`,
  `286bdd97814c55c36a70faa8308a4c6d5080b3ed`, and
  `1d252e2fa5cae219b727152e3e38aa9bbef60bc8`.
- Workstream `07` was merged locally into `main` with merge commit
  `493eb378dc15329b1a7566bcbf029e435f420061`.
- The merged module provides atomic lease-based job claims, attempt fencing,
  durable checkpoints, retry/rate/circuit policy, restart recovery, structured
  redacted logs, verified SQLite backup, and loopback-only operations APIs.
- Handler and Provider execution occur outside database transactions. The
  governed runner consumes 05 durable admission/finalization and first-class
  ToolCall `tool_id` rather than duplicating those contracts.
- Post-merge verification on 2026-07-20: `149 passed` with warnings treated
  as errors; Ruff check/format, mypy, `uv lock --check`, Alembic
  upgrade/current/heads/check passed. Current unique head is
  `0005_operations`.
- Workstream `07` final review found no Critical, Important, P1, or P2 issues.
  No live or paid external call was performed.

### Workstream 04

- Workstream `04` final HEAD:
  `6b5509fe876a076db6aa7a8d81665ebfeb0e4cd7`; it was merged locally into
  `main` with merge commit `ad5b2b59e84dde2a8de0543ef8d446cbf31d2823`.
- The merged module adds `0006_content_platforms`, the pinned 21-operation
  TikHub manifest and gated adapter, four-platform candidate mapping, bounded
  pagination/checkpoints, raw observation ingestion, and loopback-only local
  APIs. It does not create canonical intelligence entities.
- Independent verification on 2026-07-20: targeted tests returned `63 passed`;
  the full backend returned `211 passed`; Ruff check/format, mypy,
  `uv lock --check`, migration round-trip, and Alembic drift check passed.
- No live HTTP request, credential, charge, or credit purchase occurred.
  Workstream `04` final review found no Critical, Important, P1, or P2 issues.

### Workstream 06

- Workstream `06` final HEAD:
  `d8f24b304a2ffa0d6b58af044fd43590bdc8a9c1`; it was merged locally into
  `main` with merge commit `0f645d7d3cb1cd36b40193ef69347680d70fa07e`.
- The merged module adds `0007_intelligence_resolution`, deterministic
  `phase0-v1` identity and scoring rules, canonical account/content/event
  persistence, provenance and conflict retention, append-only feedback, and
  workspace-scoped Today Radar/detail/evidence/conflict APIs.
- Independent verification on 2026-07-20: targeted tests returned `30 passed`;
  the full backend returned `240 passed`; Ruff check/format, mypy,
  `uv lock --check`, fresh `0006 -> 0007 -> 0006 -> head`, and Alembic drift
  check passed. The unique migration head is `0007_intelligence_resolution`.
- No external call or actual cost occurred. Workstream `06` final review found
  no Critical, Important, P1, or P2 issues.

### Workstream 08

- Workstream `08` final HEAD is
  `12f9152d6a4d754476f16e0e77f17d0b2c259896`; it was merged locally into
  `main` with merge commit
  `eaa38ef4b561dc0430d17e13dc6d3640efa76965`.
- The merged frontend provides a generated OpenAPI client, local Settings,
  Today Radar and detail views, material pool, knowledge operations,
  job/backup visibility, Provider and budget views, and TikHub mock/dry-run
  controls. It does not collect credentials or enable live Provider calls.
- Review correction `12f9152` aligned the UI with backend score values on the
  `0..100` scale and renders nested score components without exposing raw or
  private fields.
- Independent post-merge verification on 2026-07-20: OpenAPI regeneration had
  no diff; frontend lint, typecheck, build, and `31` unit tests passed; six
  Playwright scenarios passed at `1440x900`, `1024x768`, and `390x844`; the
  backend returned `240 passed`; Ruff, mypy, and both lockfile checks passed.
- Workstream `08` final review found no Critical or Important issues. No live
  Provider request, credential, purchase, or cost occurred.

### Workstream 09

- Workstream `09` adds loopback-only setup catalog/state/bootstrap APIs,
  idempotent staged local bootstrap, and generated OpenAPI setup contracts.
- The React SetupGate discovers existing Workspaces, resumes a locally retained
  partial bootstrap identity, completes a four-step first-run flow, and stores
  generated IDs without exposing editable UUID fields.
- Bootstrap performs zero HTTP requests, never enables TikHub/QVeris, and
  preserves user Markdown byte/hash/mtime while creating app-owned profile data
  only under `PIR_DATA_DIR` when requested.
- Fresh verification on 2026-07-21: backend `276 passed`; frontend `72 passed`;
  Ruff, format, mypy, lint, typecheck, build and both lock checks passed; all six
  Playwright scenarios passed at `1440x900`, `1024x768`, and `390x844`.
- Alembic remains at the unique `0007_intelligence_resolution (head)` with no
  schema drift. No live Provider request, credential, purchase, or cost occurred.

## Local Environment

Observed on 2026-07-17:

| Tool | Observed |
|---|---|
| macOS | 26.5.1, arm64 |
| Python | 3.9.6 |
| Node.js | 24.16.0 |
| npm | 11.13.0 |
| pnpm | 11.9.0 |
| uv | 0.11.19 |
| Git | 2.54.0 |
| SQLite | 3.51.0 |
| Docker | Not installed |
| Ruff | Not installed globally |

The project will use an isolated Python 3.12 environment managed by `uv`; it will not depend on the system Python. Docker installation is a Phase 0 prerequisite for the recommended TrendRadar Sidecar validation.

## Reference Snapshots

| Project | Commit | Key observation |
|---|---|---|
| TrendRadar | `8ee26026ba6c11dec41a95fb3895a7162876caa1` | v6.10.0, GPL-3.0, Python >=3.12, HTTP MCP and SQLite output |
| TikHub Python SDK | `2d92927332e1ff0fdc2d05b46381218a0f5a3511` | OpenAPI V5.3.2; generated inventory contains 1010 unique operations |
| QVeris Agent Toolkit | `a042999d5d4babb800e47249266c93447882afea` | MIT toolkit; Discover, Inspect, Call, usage audit, and credits ledger |
| NewsNow | `2173126f804bec0201769f59d933add6c4632d17` | MIT, self-hostable source used by TrendRadar |

## Known Issues And Risks

- Docker is not installed.
- TikHub requires a user account, verified email, API Key, and potentially paid balance.
- QVeris requires an API Key; Call may consume credits.
- TikHub's repository `LICENSE` says Apache-2.0 while `pyproject.toml` metadata says MIT. Treat code reuse as license-review-required; prefer consuming the published SDK without copying source.
- TikHub's pinned OpenAPI contains one operation whose `tags` array repeats the same tag. Inventory generation must deduplicate tags per operation.
- TrendRadar's MCP is a useful interface, but its long-term compatibility must be contract-tested before adoption.
- No live Provider validation has been performed.
- The accepted local loop uses the public project README and deterministic
  fixtures/mock ingestion. It is not representative of the user's eventual
  domain knowledge source and is not evidence of live Provider behavior.
- Setup registers free RSS sources but intentionally does not fetch them; the
  real bounded free-feed retrieval loop remains unvalidated.
- The operations API exposes `attempt_count` and `error_code`, but no separate
  `retry_reason` field; the frontend does not infer one.
- GitHub remote creation, public author identity, push, and open-source release
  have not been completed.
- Alembic CLI currently uses the approved `alembic.ini` URL; if future workflows
  allow a non-default `PIR_DATABASE_URL`, the migration command must explicitly
  consume the same environment value.

## Test State

The Workstream `09` candidate has `276` backend tests and `72` frontend unit
tests passing, plus `6` Playwright scenarios across desktop, tablet-width, and
mobile viewports. Ruff, mypy, frontend lint/typecheck/build, OpenAPI drift, and
Python/Node lockfile checks are clean. Alembic remains at the unique revision
`0007_intelligence_resolution (head)` with no migration drift. A focused
automated acceptance run added `12 passed` for Markdown sync/profile,
cross-Provider resolution, Radar/feedback, restart recovery, mock ingestion,
and Provider degradation, plus `3 passed` for budget rejection, zero-cost
selection, and TrendRadar outage behavior. A retained local browser run then
verified Settings/health, Today Radar, knowledge status, operations,
Provider/cost audit, and platform observations against the real loopback API;
feedback changed the event score from `20.00` to `30.00`, three ToolCalls had
actual cost `0`, and the mock Job was `partially_succeeded`. Workstreams `01`
through `08` are merged; Workstream `09` is the verified merge candidate.
Remaining product gates are real bounded free-feed retrieval, public-release
preparation, and optional explicitly approved live-Provider validation.
