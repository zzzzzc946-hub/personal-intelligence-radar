# Next Steps

Last updated: 2026-07-20

## Immediate Gate

1. Run a user-driven local Phase 0 smoke path against one retained SQLite
   database, one Workspace, and one non-sensitive Markdown source. The
   equivalent temporary-database automated acceptance suite already passes.
2. Confirm a ProjectProfile and verify the no-paid-call loop: knowledge sync,
   fixture/mock candidate, resolution/scoring, Today Radar, feedback, and
   job/cost visibility.
3. Re-run restart recovery, zero-budget degradation, and Provider outage
   degradation as an integrated acceptance suite.
4. Keep TikHub and QVeris live calls disabled until credentials, pricing, and
   an explicit spend cap are separately approved.
5. Decide which local Graphify artifacts belong in the public repository or
   `.gitignore`, then configure the GitHub remote and public Git author.

## Phase 0 Execution Order

1. Establish Core Contracts and migration skeleton in workstream `01`.
2. Validate TrendRadar Sidecar and read-only fallback in workstream `03`.
3. Validate read-only Markdown scanning and FTS5 in workstream `02`.
4. Validate internal Registry, audit, budget, and QVeris degradation in workstream `05`.
5. Validate persistent Job execution and restart recovery in workstream `07`.
6. Validate TikHub with mocks first, then user-provided credentials and explicit budget in workstream `04`.
7. Validate normalization, deduplication, event resolution, and relevance scoring in workstream `06`.
8. Build the first operational Web workbench only after API contracts stabilize in workstream `08`.

## User Inputs Needed Before Live Validation

- GitHub repository owner/name and permission to create or connect the remote.
- Public Git author name and email before the first GitHub push.
- GitHub repository owner/name before creating the remote or opening a pull request.
- Permission to install Docker Desktop or an alternative Docker runtime.
- TikHub account with verified email and a locally configured `TIKHUB_API_KEY`.
- QVeris account and locally configured `QVERIS_API_KEY`.
- Explicit maximum spend for each live Provider validation.
- One small read-only Markdown test file or folder that does not contain sensitive material.
- Initial MAX Workspace configuration inputs when the generic V0.1 path is ready.

## Prohibited Until Confirmation

- Purchasing credits or subscriptions.
- Creating paid cloud resources.
- Uploading private Markdown.
- Running broad platform collection.
- Creating all feature implementations in the project-control task.

## Later Product Gaps

- Workspace/source discovery and creation UI/API; current Settings use manual UUIDs.
- Full schedule management rather than job observation only.
- Standalone persisted `retry_reason` in the operations API.
- TrendRadar Docker/Sidecar real-machine validation.
- Live TikHub and QVeris contract/cost validation.
- Notifications, reports, restore UI, Tauri packaging, and optional cloud deployment.
