# Offline Bootstrap and Profile Polish Design

## Goal

Make a Markdown-only PIR workspace usable without an RSS source, make
recognized Profile headings work in Chinese and English, and remove the
packaged workbench favicon 404.

## Scope

- An empty RSS selection is valid for bootstrap when all supplied RSS values
  are otherwise valid. Bootstrap remains local-only and does not fetch feeds.
- A confirmed Profile plus a Markdown knowledge source makes a workspace ready;
  RSS remains optional and is still required only for the explicit free-feed
  refresh action.
- Profile extraction recognizes explicit, unambiguous Chinese and English
  heading aliases for `industry`, `audience`, `goals`, `keywords`, and
  `exclusions`. It never infers a field from prose or an ambiguous heading.
- The Knowledge page exposes an actionable empty state when a newly created
  draft has no extracted Profile values.
- The frontend ships an actual favicon referenced by `index.html`.

## Non-Goals

- No external RSS retrieval during bootstrap, startup, or background work.
- No changes to TikHub, QVeris, TrendRadar, migrations, Provider costs, or
  user-supplied Markdown files.
- No attempt to synthesize Profile values from `docs/product-charter.md`.

## Design

`_validate_feeds()` returns a deterministic empty tuple instead of rejecting an
empty selection. Bootstrap persists no `TrendSourceModel` rows in that case and
returns an empty `rss_source_ids` list. Setup state derives readiness from a
confirmed Profile and at least one enabled Markdown source; `needs_sources`
therefore remains false for an offline workspace. The Radar free-feed control
continues to use the existing empty-RSS check and stays disabled.

Profile extraction normalizes each heading segment with `casefold()` and maps
only a fixed alias table. Canonical English fields and their Chinese labels are
accepted; unmatched headings are ignored. The UI treats a draft as empty when
all five profile arrays are empty, explains the supported headings, and does
not claim that content was inferred.

`frontend/public/favicon.svg` is copied by Vite and the existing recursive
wheel inclusion copies it into `pir/web`. `index.html` references it with a
root-relative icon link.

## Verification

- Backend RED/GREEN tests prove empty RSS bootstrap is idempotent, ready, has
  no RSS rows, and does not issue HTTP.
- Profile tests prove Chinese aliases extract values and unmatched headings
  remain empty.
- Frontend tests prove offline onboarding persists an empty RSS selection and
  the Knowledge-page empty-state guidance is visible.
- Build/release tests confirm the favicon is emitted and served from the
  packaged workbench.
