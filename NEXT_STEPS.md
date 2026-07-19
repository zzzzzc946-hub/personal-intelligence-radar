# Next Steps

Last updated: 2026-07-20

## Immediate Gate

1. Synchronize workstream `04` from the main commit containing the approved Wave 3 plans.
2. Execute `0006_content_platforms` and the mock-first TikHub plan; live calls remain separately gated.
3. Keep workstream `06` waiting until `04` merges, then execute `0007_intelligence_resolution`.
4. Keep workstream `08` at its OpenAPI stability gate until `04` and `06` are merged.
5. Do not run live TikHub/QVeris calls or purchase credits without a new explicit confirmation and recorded spend cap.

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
