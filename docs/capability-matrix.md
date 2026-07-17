# Capability Matrix

## Snapshot Basis

This matrix is based on pinned source snapshots dated 2026-07-17. Complete machine-readable inventories are stored in:

- `docs/research/trendradar-mcp-tools.csv`
- `docs/research/tikhub-resource-summary.csv`
- `docs/research/tikhub-endpoints.csv`
- `docs/research/qveris-rest-operations.csv`

The generated inventory is the completeness source. This document groups capabilities into maintainable product families.

## Provider Summary

| Provider | Platforms | Capability families | Input | Output | Cost | Key | Stability | License/service boundary | Phase 0 |
|---|---|---|---|---|---|---|---|---|---|
| TrendRadar Sidecar | Configured public hotlists and RSS | current lists, incremental discovery, ranking history, date queries, trend analysis, cross-platform aggregation, reports, notifications, storage status | configured platform IDs, RSS feeds, keywords, date ranges | MCP JSON, SQLite, HTML/Markdown reports | software free; optional AI/storage costs | no key for local core; downstream services may require keys | medium; active project and explicit MCP, but contract must be pinned | GPL-3.0 independent process | yes |
| NewsNow | Many public hotlist sources | hotlist retrieval, caching, self-hosted source adapters | source ID | normalized hotlist response | self-hosting cost; public instance not guaranteed | deployment-dependent | medium | MIT; public service has no unlimited-use guarantee | yes |
| RSS | Arbitrary RSS/Atom | feed polling, GUID/URL dedup, publication metadata | feed URL | feed items | normally free | usually no | high per valid feed; source-specific | feed terms remain source-specific | yes |
| TikHub | 16+ social/content platforms in pinned spec | search, accounts, posts, details, comments, replies, rankings, recommendations, commerce, subtitles, streams, analytics | endpoint-specific parameters | Provider JSON | dynamic per endpoint; paid balance possible | required | medium; broad API with versioned and deprecated endpoints | SDK license metadata conflict; service terms and data rights apply | yes |
| QVeris | Dynamic tool/provider network | Discover, Inspect, Call, provider listing, usage audit, credits ledger | natural-language capability query, tool ID, schema parameters | tool metadata and execution results | Discover/Inspect free; Call may consume credits | required | medium; cloud dependency | MIT client toolkit; cloud service is optional | yes |
| Local Markdown | Obsidian and Markdown folders | read-only scan, hash sync, FTS5, profile drafts, suggestions | filesystem path | indexed documents and drafts | local/free | no | high | user-owned local data | yes |

## TrendRadar Capability Families

The pinned source registers 27 MCP tools.

| Family | Capabilities retained in product blueprint | Planned integration |
|---|---|---|
| Query | latest news, date query, unified search, RSS query | MCP first; read-only import fallback |
| Incremental intelligence | first/last seen, crawl count, current list, new items, ranking history | preserve source observations, do not flatten to title-only records |
| Analysis | trending topics, topic lifecycle, sentiment, period comparison, related news | optional secondary signals; core keeps its own event resolution |
| Aggregation | cross-platform aggregation and report generation | ingest as source evidence, not canonical truth |
| Operations | trigger crawl, system status, version, storage status, available dates | health and Phase 0 compatibility probes |
| Content reading | single/batch article reading | optional; bounded rate and source terms |
| Notification | channel status, format guide, send | roadmap; not core V0.1 dependency |

## TikHub Platform Inventory

The pinned OpenAPI file has 52 resource tags and 1010 unique operations. One operation repeats the same tag in its `tags` array, so inventory generation deduplicates tag assignments per operation.

| Platform group | Resource coverage | Endpoint count |
|---|---|---:|
| Douyin | Web, App V3, Search, Billboard, Creator, Creator V2, Xingtu, Xingtu V2 | 246 |
| Xiaohongshu | App, App V2, Web, Web V2, Web V3 | 79 |
| Bilibili | App, Web | 41 |
| YouTube | Web, Web V2 | 40 |
| TikTok | App V3, Web, Creator, Interaction, Shop, Ads, Analytics | 205 |
| Instagram | V1, V2, V3 | 88 |
| Weibo | App, Web, Web V2 | 64 |
| Kuaishou | App, Web | 33 |
| WeChat | Channels, Media Platform Web | 20 |
| Other social/content | Reddit, Threads, Twitter, LinkedIn, Zhihu, Lemon8, Toutiao, Xigua, Pipixia | 134 |
| Utilities and specialty | user/pricing, health, hybrid parsing, demo, downloader, iOS shortcut, temp mail, Sora2 | 60 |

The complete operation-level list, including method, path, tag, summary, and deprecated flag, is in `docs/research/tikhub-endpoints.csv`.

### Priority Platform Families

| Platform | Search | Account/posts | Detail | Comments/replies | Native trends | Related/recommendation | Subtitle/media | Commerce |
|---|---|---|---|---|---|---|---|---|
| Douyin | yes | yes | yes | yes | yes | yes | play URLs | products, live commerce, Xingtu |
| Xiaohongshu | yes | yes | yes | yes | yes | yes | images/video metadata | products and reviews |
| Bilibili | yes | yes | yes | yes | hot search | home/popular feeds | subtitles and play URLs | limited in priority scope |
| YouTube | yes | channels/videos | yes | yes | trending videos | related videos | captions and streams | not Phase 0 priority |

## QVeris Public API Families

The pinned public OpenAPI exposes 19 operations.

| Family | Operations | Cost behavior | Product role |
|---|---|---|---|
| Discover | `/search`, provider listing and categories | Discover documented as free | dynamic capability discovery |
| Inspect | `/tools/by-ids` | documented as free | schema, examples, quality and cost signals |
| Call | `/tools/execute` | may consume credits | optional complex or cross-tool tasks |
| Audit | usage history, summaries, exports | read-only account data | reconcile outcome and actual cost |
| Credits | balance, ledger, entries, exports, readiness | read-only account data | external balance reconciliation |
| Account/meta | token verification, metadata, settlement history | service-defined | diagnostics |

## Overlaps That Must Not Be Removed

- TrendRadar hotlists and TikHub platform-native hotlists can represent different lists, fields, refresh rates, and evidence.
- TrendRadar event-level signal and TikHub content-level signal should coexist on one IntelligenceEvent.
- NewsNow direct access remains a fallback even when TrendRadar uses NewsNow upstream.
- QVeris-discovered TikHub capability does not replace the fixed TikHubAdapter for recurring tasks.
- Local FTS5 and optional embeddings are complementary retrieval modes.
