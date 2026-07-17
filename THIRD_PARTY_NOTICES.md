# Third-Party Notices

This file records investigated dependencies and external services. Inclusion here does not mean a dependency is already shipped.

## TrendRadar

- Source: `https://github.com/sansan0/TrendRadar`
- Snapshot: `8ee26026ba6c11dec41a95fb3895a7162876caa1`
- License: GNU General Public License v3.0
- Planned use: independent Sidecar process/container accessed through a stable protocol or read-only export.
- Boundary: TrendRadar source must not be copied into the Apache-2.0 core.

## NewsNow

- Source: `https://github.com/ourongxing/newsnow`
- Snapshot: `2173126f804bec0201769f59d933add6c4632d17`
- License: MIT
- Planned use: candidate self-hosted public-hotlist source or upstream used through TrendRadar.
- Service note: a public deployment is not treated as an unlimited or guaranteed API.

## TikHub Python SDK

- Source: `https://github.com/TikHub/TikHub-API-Python-SDK`
- Snapshot: `2d92927332e1ff0fdc2d05b46381218a0f5a3511`
- Repository license file: Apache License 2.0
- Package metadata: declares MIT
- Planned use: external SDK dependency behind `TikHubAdapter`.
- Boundary: do not copy generated SDK source into the core while the metadata conflict remains unresolved.
- Service note: API access is authenticated and may consume paid balance.

## QVeris Agent Toolkit

- Source: `https://github.com/QVerisAI/qveris-agent-toolkit`
- Snapshot: `a042999d5d4babb800e47249266c93447882afea`
- License: MIT
- Planned use: optional SDK/Provider for dynamic tool discovery and execution.
- Service note: Discover and Inspect are documented as free; Call can consume credits.

## Future Updates

Before adding or upgrading a dependency, verify its current LICENSE, NOTICE, service terms, data redistribution rules, and pricing. Update this file and `docs/licenses-and-services.md` in the same change.
