# Licenses And External Services

## Core License

The core repository uses Apache License 2.0. This supports open-source collaboration and commercial use while providing an explicit patent grant.

## TrendRadar

- License: GPL-3.0.
- Decision: independent Sidecar, separate image/process, separate configuration and data volume.
- Allowed core interaction: stable HTTP MCP, standard protocol, or read-only exported data.
- Prohibited: copying TrendRadar implementation into the Apache-2.0 core or building shared internal modules from its source.
- Distribution: any bundled TrendRadar image/source reference must retain GPL notices and source availability obligations.

## NewsNow

- License: MIT at pinned commit.
- Direct reimplementation is not required; a self-hosted instance is a candidate fallback.
- Public instances are treated as best-effort external services, not durable contracts.
- Source websites retain their own terms and content rights.

## TikHub

### SDK

The pinned repository has a license inconsistency:

- Root `LICENSE`: Apache License 2.0.
- `pyproject.toml` and classifiers: MIT.

Until clarified:

- consume the SDK as an external dependency;
- do not copy generated SDK files;
- preserve Apache attribution;
- record the exact package version and hashes.

### API Service

- Requires account registration, verified email, and an API Key.
- Endpoint pricing is dynamic and must be queried through current user/pricing endpoints.
- Free trial or sign-in credits are not treated as a permanent free tier.
- Data collection and redistribution rights must be reviewed per platform and intended use.

## QVeris

### Toolkit

- License: MIT.
- SDK, CLI, and MCP clients may be consumed as dependencies.

### Cloud Service

- Requires an API Key.
- Discover and Inspect are documented as free.
- Call can consume credits according to returned billing rules.
- Actual charge is reconciled through usage history and the credits ledger.
- QVeris cannot be a single point of failure for core recurring jobs.

## AI And Embeddings

- Cloud AI is optional and can be disabled.
- Original Markdown is not uploaded by default.
- Only minimal task-relevant snippets may be sent.
- Local embedding, cloud embedding, and FTS5-only modes must remain selectable.
- Model pricing and data-use terms must be recorded when a Provider is enabled.

## Secrets And Public Repository Rules

- `.env` is ignored.
- Frontend APIs never return complete secrets.
- Logs redact Authorization, cookies, tokens, and sensitive query content.
- Real RawPayload, private Markdown, personal paths, and database backups are excluded from Git.
- No automatic purchase, recharge, or subscription activation.

## Review Trigger

Re-review this document when a dependency version, API contract, Provider price, service term, data source, or distribution model changes.
