# Roadmap

## Phase 0: Validation

- Project baseline, contracts, license boundaries, and worktrees.
- TrendRadar, TikHub, QVeris, NewsNow/RSS, and Markdown validation.
- Persistent Job and CostLedger proof.
- One thin end-to-end integration.
- Local Web workbench: card command center, current-Radar timeline, detail drawer/full analysis,
  safe canonical-source fallback, and locally stored theme/density preferences. Browser acceptance
  uses deterministic loopback fixtures only; it does not validate live Provider ingestion, media,
  paid calls, or deployment.

Exit: adopted interfaces have contract evidence and rejected paths have ADRs.

## V0.1: Minimum Complete Radar

- Multiple Workspace support.
- Read-only local Markdown and FTS5.
- Confirmed ProjectProfile.
- Keywords, exclusions, accounts, platforms, scoring, and budgets.
- Public trends and RSS.
- TikHub mock plus optional live Provider.
- Canonical event, content, account, provenance, cost, and feedback data.
- Today Radar, material pool, runs, Provider health, and cost center.
- Manual run, schedule, restart recovery, backup, and smoke test.

Exit: one Workspace completes the full loop with traceable results.

## V0.2: Better Discovery

- Account monitoring.
- Knowledge-driven dynamic queries.
- Hotspot-triggered deep search.
- Related-content expansion.
- Stronger event resolution and conflict UI.
- Optional local embeddings.

## V0.3: Operations And Delivery

- Notification channels.
- Daily and weekly reports.
- Export and restore UI.
- Provider comparison and fallback tuning.
- Richer feedback learning.

## Later

- GitHub Markdown knowledge sources.
- Confirmed manual knowledge-base write-back suggestions.
- Tauri desktop packaging.
- Optional cloud deployment.
- Team or multi-user capabilities only after a separate product decision.

## Capability Preservation

Unimplemented TrendRadar, TikHub, and QVeris capabilities remain in the generated inventories and capability matrix. Deferral changes timing, not architectural visibility.
