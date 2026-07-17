# ADR 0001: Modular Monolith And Provider Boundaries

- Status: Accepted
- Date: 2026-07-17

## Context

The product combines local knowledge indexing, public trends, social-platform APIs, dynamic tools, event resolution, scheduling, and a Web UI. Splitting by Provider would duplicate core services; splitting by technical layer would make each feature span many independently edited branches.

## Decision

Use a modular monolith organized by bounded business capability. Expose external systems through adapters. Run TrendRadar as an independent Sidecar because of GPL-3.0 and lifecycle separation.

## Consequences

- Shared contracts must be designed before parallel module implementation.
- Provider-specific fields remain behind adapter boundaries.
- Modules can be tested independently.
- The core remains operational when optional Providers are unavailable.
- Deployment remains simple enough for a local application.

## Rejected

- Provider-first silos.
- Frontend/backend/database workstreams as the primary decomposition.
- Microservices in Phase 1.
