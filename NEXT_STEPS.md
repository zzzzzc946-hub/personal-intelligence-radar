# Next Steps

Last updated: 2026-07-22

## Immediate Gate

1. Confirm the GitHub repository owner/name and explicit permission to create or
   connect the remote, then perform the first reviewed push from accepted `main`.
2. Confirm the first GitHub Actions run passes, inspect the public repository for
   accidental private paths or generated artifacts, and publish the reviewed
   sdist/wheel only through an explicitly approved GitHub Release; do not upload
   to PyPI without a separate decision.
3. Replace the public README acceptance source with one small, meaningful,
   non-sensitive user knowledge source for V0.1 configuration acceptance.
4. Decide whether V0.1 formally accepts direct NewsNow/RSS without a real
   TrendRadar container run, or approve a container runtime for Sidecar validation.
5. Keep TikHub and QVeris live calls disabled until credentials, pricing, and
   an explicit spend cap are separately approved.

## Phase 0 Execution Order

1. Establish Core Contracts and migration skeleton in workstream `01`.
2. Validate TrendRadar Sidecar and read-only fallback in workstream `03`.
3. Validate read-only Markdown scanning and FTS5 in workstream `02`.
4. Validate internal Registry, audit, budget, and QVeris degradation in workstream `05`.
5. Validate persistent Job execution and restart recovery in workstream `07`.
6. Validate TikHub with mocks first, then user-provided credentials and explicit budget in workstream `04`.
7. Validate normalization, deduplication, event resolution, and relevance scoring in workstream `06`.
8. Build the first operational Web workbench only after API contracts stabilize in workstream `08`.
9. Add first-run discovery, idempotent local bootstrap, onboarding, and unified
   launcher in workstream `09`.

## User Inputs Needed Before Live Validation

- GitHub repository owner/name and permission to create or connect the remote.
- Public Git author name and email before the first GitHub push (configured locally;
  reconfirm only if the public identity changes).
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

- Full schedule management rather than job observation only.
- Standalone persisted `retry_reason` in the operations API.
- TrendRadar Docker/Sidecar real-machine validation.
- Live TikHub and QVeris contract/cost validation.
- Notifications, reports, restore UI, Tauri packaging, and optional cloud deployment.
