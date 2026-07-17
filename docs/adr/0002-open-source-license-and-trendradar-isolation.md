# ADR 0002: Open-Source License And TrendRadar Isolation

- Status: Accepted
- Date: 2026-07-17

## Context

The project will be public on GitHub and should remain friendly to broad reuse and commercial use. TrendRadar is GPL-3.0. TikHub and QVeris client code use permissive licenses, although the pinned TikHub repository contains conflicting Apache/MIT metadata.

## Decision

- License the core repository under Apache-2.0.
- Integrate TrendRadar only through an independent process and stable protocol or read-only export.
- Consume TikHub and QVeris clients as dependencies instead of copying their source.
- Maintain third-party and service notices in the repository.

## Consequences

- TrendRadar packaging and notices require explicit review.
- Core modules do not inherit GPL through copied implementation.
- Dependency and service terms are reviewed independently.
- TikHub SDK source copying is blocked until its metadata conflict is clarified.
