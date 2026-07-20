# Next Steps

Last updated: 2026-07-20

## Immediate Gate

1. Synchronize workstream `08` from main merge
   `0f645d7d3cb1cd36b40193ef69347680d70fa07e`.
2. Freeze the current backend OpenAPI contract and generate the frontend
   client; do not hand-write duplicate backend DTOs.
3. Implement the first operational local Web workbench against the merged
   `01` through `07` APIs, with browser verification at desktop and mobile
   viewports.
4. Keep all Provider live calls disabled during frontend implementation.
5. Do not run live TikHub/QVeris calls or purchase credits without a new
   explicit confirmation and recorded spend cap.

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
- One small read-only Markdown test folder that does not contain sensitive material.
- Initial MAX Workspace configuration inputs when the generic V0.1 path is ready.

## Prohibited Until Confirmation

- Purchasing credits or subscriptions.
- Creating paid cloud resources.
- Uploading private Markdown.
- Running broad platform collection.
- Creating all feature implementations in the project-control task.
