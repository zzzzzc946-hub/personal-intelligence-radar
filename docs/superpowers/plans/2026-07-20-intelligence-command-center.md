# PIR Intelligence Command Center Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the current Today Radar table with the approved card-based intelligence command center, responsive detail drawer, and complete timeline/analysis routes while preserving all existing local-only contracts.

**Architecture:** Keep the implementation frontend-owned. A pure presentation module maps existing `RadarItemResponse` values into purpose categories, stable sort orders, and time groups; React components consume that model without changing canonical data. The current intelligence endpoints remain the source of truth, and missing source media falls back to category visuals rather than private-field parsing or fabricated imagery.

**Tech Stack:** React 19, TypeScript 5.8, TanStack Query 5, React Router 7, lucide-react, CSS, Vitest, Testing Library, Playwright.

## Global Constraints

- Implementation must run in an isolated `codex/` branch/worktree created from commit `8c0b296` or a later controller-approved descendant.
- Do not modify Core ProviderResult, provider adapters, governance, budget, scheduler, backup, or Alembic migrations.
- Do not add or modify backend API fields in this plan; the approved first release uses current typed responses and category-visual fallbacks.
- Never parse arbitrary `provider_fields`, raw payloads, or unknown evidence JSON to invent a source URL or image.
- Use only canonical `EntityDetailResponse.fields.source_url` or `fields.profile_url` after strict `http:`/`https:` validation.
- Missing or failed media must use the stable category visual; never generate a fake news image.
- Purpose classification is presentation-only and must not write to the database.
- Purpose precedence is `conflict_count > 0`, then `score >= 90`, then `account`, then `event`, then `content`.
- Default card order is score descending, `last_seen_at` descending, then `entity_id` ascending.
- The live pulse always contains the latest eight items by `last_seen_at` and does not inherit recommendation sorting.
- Desktop detail uses a right drawer; mobile detail uses the same accessible dialog rendered as a bottom sheet through CSS.
- Existing feedback idempotency, partial-detail behavior, focus trap, Escape close, and focus restoration must remain intact.
- The application remains loopback/local-first. Tests must not issue live or paid Provider calls.
- Support system/light/dark appearance, comfortable/compact density, `prefers-reduced-motion`, 320px minimum width, and no horizontal page overflow.
- Use existing dependencies and lucide-react icons; do not add a UI framework, animation package, or chart library.

---

### Task 1: Presentation Model and Persisted View Preferences

**Files:**
- Create: `frontend/src/features/radar/presentation.ts`
- Create: `frontend/src/features/radar/presentation.test.ts`
- Modify: `frontend/src/features/settings/settings.ts`
- Modify: `frontend/src/features/settings/settings.test.tsx`
- Modify: `frontend/src/features/settings/SettingsPage.tsx`

**Interfaces:**
- Consumes: generated `RadarItem` type from `frontend/src/features/radar/api.ts`.
- Produces: `PurposeCategory`, `RadarSort`, `RadarViewModel`, `classifyPurpose(item)`, `sortRadarItems(items, sort)`, `filterRadarItems(items, filters)`, `latestPulse(items, limit)`, `groupRadarByTime(items, now)`.
- Produces persisted `WorkbenchSettings.theme`, `radarDensity`, `radarSort`, and `radarMinScore` defaults.

- [ ] **Step 1: Write failing presentation tests**

Add table-driven tests proving purpose precedence, score/date/id ordering, score filtering, latest-eight pulse ordering, and local-day grouping:

```ts
import { describe, expect, it } from "vitest";

import type { RadarItem } from "./api";
import {
  classifyPurpose,
  filterRadarItems,
  groupRadarByTime,
  latestPulse,
  sortRadarItems,
} from "./presentation";

const item = (overrides: Partial<RadarItem>): RadarItem => ({
  entity_kind: "content",
  entity_id: crypto.randomUUID(),
  title: "Signal",
  summary: null,
  score: "75.00",
  score_components: {},
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T10:00:00Z",
  ...overrides,
});

describe("radar presentation", () => {
  it.each([
    [item({ conflict_count: 1, score: "99.00" }), "risk"],
    [item({ score: "90.00" }), "must"],
    [item({ entity_kind: "account" }), "account"],
    [item({ entity_kind: "event" }), "event"],
    [item({ entity_kind: "content" }), "idea"],
  ] as const)("classifies purpose with fixed precedence", (value, expected) => {
    expect(classifyPurpose(value)).toBe(expected);
  });

  it("sorts recommendation by score, time, then id", () => {
    const values = [
      item({ entity_id: "00000000-0000-4000-8000-000000000003", score: "80.00" }),
      item({ entity_id: "00000000-0000-4000-8000-000000000002", score: "90.00", last_seen_at: "2026-07-20T09:00:00Z" }),
      item({ entity_id: "00000000-0000-4000-8000-000000000001", score: "90.00", last_seen_at: "2026-07-20T09:00:00Z" }),
    ];
    expect(sortRadarItems(values, "recommended").map((value) => value.entity_id)).toEqual([
      "00000000-0000-4000-8000-000000000001",
      "00000000-0000-4000-8000-000000000002",
      "00000000-0000-4000-8000-000000000003",
    ]);
  });

  it("filters without mutating the source and limits pulse to latest eight", () => {
    const values = Array.from({ length: 10 }, (_, index) => item({
      score: String(60 + index),
      last_seen_at: `2026-07-20T${String(index).padStart(2, "0")}:00:00Z`,
    }));
    expect(filterRadarItems(values, { purpose: "all", minScore: 65 })).toHaveLength(5);
    expect(latestPulse(values, 8)).toHaveLength(8);
    expect(values).toHaveLength(10);
  });

  it("groups current local day into now, afternoon, morning, and earlier", () => {
    const groups = groupRadarByTime(
      [item({ last_seen_at: "2026-07-20T10:00:00Z" })],
      new Date("2026-07-20T12:00:00Z"),
    );
    expect(groups.flatMap((group) => group.items)).toHaveLength(1);
  });
});
```

- [ ] **Step 2: Run the tests to verify RED**

Run: `pnpm --dir frontend test -- --run src/features/radar/presentation.test.ts`

Expected: FAIL because `./presentation` does not exist.

- [ ] **Step 3: Implement the pure presentation model**

Create typed, immutable helpers. The key implementation must use numeric score parsing only at the presentation boundary:

```ts
import type { RadarItem } from "./api";

export type PurposeCategory = "must" | "idea" | "account" | "event" | "risk";
export type RadarSort = "recommended" | "latest";
export type PurposeFilter = "all" | PurposeCategory;

export type RadarFilters = {
  purpose: PurposeFilter;
  minScore: number;
};

export type RadarViewModel = RadarItem & {
  purpose: PurposeCategory;
  numericScore: number;
};

export function classifyPurpose(item: RadarItem): PurposeCategory {
  if (item.conflict_count > 0) return "risk";
  if (Number(item.score) >= 90) return "must";
  if (item.entity_kind === "account") return "account";
  if (item.entity_kind === "event") return "event";
  return "idea";
}

export function toRadarViewModel(item: RadarItem): RadarViewModel {
  return { ...item, purpose: classifyPurpose(item), numericScore: Number(item.score) };
}

export function sortRadarItems(items: readonly RadarItem[], sort: RadarSort): RadarViewModel[] {
  return items.map(toRadarViewModel).sort((left, right) => {
    const time = Date.parse(right.last_seen_at) - Date.parse(left.last_seen_at);
    if (sort === "latest") return time || left.entity_id.localeCompare(right.entity_id);
    return right.numericScore - left.numericScore || time || left.entity_id.localeCompare(right.entity_id);
  });
}

export function filterRadarItems(items: readonly RadarItem[], filters: RadarFilters): RadarViewModel[] {
  return items.map(toRadarViewModel).filter((item) =>
    item.numericScore >= filters.minScore &&
    (filters.purpose === "all" || item.purpose === filters.purpose),
  );
}

export function latestPulse(items: readonly RadarItem[], limit = 8): RadarViewModel[] {
  return sortRadarItems(items, "latest").slice(0, limit);
}
```

Implement `groupRadarByTime` with local calendar boundaries and stable group IDs `now`, `afternoon`, `morning`, `earlier`. Do not manually slice ISO strings.

- [ ] **Step 4: Add strict view-preference parsing**

Extend `WorkbenchSettings` with:

```ts
theme: "system" | "light" | "dark";
radarDensity: "comfortable" | "compact";
radarSort: "recommended" | "latest";
radarMinScore: number;
```

`readSettings()` must whitelist valid enum values, clamp `radarMinScore` to `0..100`, default to `system`, `comfortable`, `recommended`, and `0`, and continue stripping unknown keys such as `apiKey`. Add matching settings-page selects for theme and density without weakening UUID validation.

- [ ] **Step 5: Run focused tests and typecheck**

Run: `pnpm --dir frontend test -- --run src/features/radar/presentation.test.ts src/features/settings/settings.test.tsx`

Expected: PASS.

Run: `pnpm --dir frontend typecheck`

Expected: exit 0.

- [ ] **Step 6: Commit Task 1**

```bash
git add frontend/src/features/radar/presentation.ts frontend/src/features/radar/presentation.test.ts frontend/src/features/settings/settings.ts frontend/src/features/settings/settings.test.tsx frontend/src/features/settings/SettingsPage.tsx
git commit -m "feat: add radar presentation model"
```

### Task 2: Card-Based Intelligence Command Center

**Files:**
- Create: `frontend/src/features/radar/RadarCard.tsx`
- Create: `frontend/src/features/radar/RadarFilters.tsx`
- Create: `frontend/src/features/radar/RadarPulse.tsx`
- Create: `frontend/src/features/radar/RadarSkeleton.tsx`
- Create: `frontend/src/features/radar/radar.css`
- Modify: `frontend/src/features/radar/RadarPage.tsx`
- Modify: `frontend/src/features/radar/RadarPage.test.tsx`

**Interfaces:**
- Consumes: Task 1 `RadarViewModel`, `PurposeFilter`, `RadarSort`, `filterRadarItems`, `sortRadarItems`, and `latestPulse`.
- Produces: `RadarCard`, `RadarFilters`, `RadarPulse`, `RadarSkeleton`, and the command-center `RadarPage` selection callback `{ item, trigger }`.

- [ ] **Step 1: Replace row-oriented expectations with failing command-center tests**

Retain all existing request-scope, score privacy, feedback, partial-error, and focus tests. Add assertions for:

```ts
expect(await screen.findByRole("heading", { name: "今日情报" })).toBeVisible();
expect(screen.getByRole("region", { name: "今日重点情报" })).toBeVisible();
expect(screen.getByRole("complementary", { name: "实时脉冲" })).toBeVisible();
expect(screen.getAllByRole("article")).toHaveLength(radarItems.length);

await userEvent.click(screen.getByRole("button", { name: "风险预警" }));
expect(screen.getByText(radarItems[0].title)).toBeVisible();
expect(screen.queryByText(radarItems[1].title)).not.toBeInTheDocument();

fireEvent.change(screen.getByLabelText("推荐强度"), { target: { value: "90" } });
expect(screen.queryByText(radarItems[1].title)).not.toBeInTheDocument();
```

Add ten radar fixtures and assert that the `实时脉冲` list renders exactly eight in latest-first order while cards remain recommendation-first.
Update the Testing Library import to include `fireEvent` for the native range input.

- [ ] **Step 2: Run the radar test to verify RED**

Run: `pnpm --dir frontend test -- --run src/features/radar/RadarPage.test.tsx`

Expected: FAIL because the current page still renders select controls and `.data-row` buttons.

- [ ] **Step 3: Implement cards, filters, pulse, and skeletons**

Use semantic components with no nested cards:

```tsx
export function RadarCard({ item, featured, onOpen }: {
  item: RadarViewModel;
  featured: boolean;
  onOpen: (trigger: HTMLButtonElement) => void;
}) {
  return (
    <article className={`radar-card purpose-${item.purpose}${featured ? " radar-card-featured" : ""}`}>
      <button type="button" className="radar-card-open" onClick={(event) => onOpen(event.currentTarget)}>
        <span className="radar-card-visual" aria-hidden="true"><PurposeIcon purpose={item.purpose} /></span>
        <span className="radar-card-copy">
          <span className="radar-card-meta"><PurposeLabel purpose={item.purpose} /><time dateTime={item.last_seen_at}>{formatRadarTime(item.last_seen_at)}</time></span>
          <strong>{item.title}</strong>
          {featured && item.summary ? <span>{item.summary}</span> : null}
          <span>{item.provenance_count} 个来源 · 推荐 {item.numericScore.toFixed(0)}</span>
        </span>
      </button>
    </article>
  );
}
```

`RadarFilters` must use native buttons, range/select controls, persist `radarSort`, `radarDensity`, and `radarMinScore` through `SettingsContext.save`, and expose a clear-filters command. `RadarPulse` must render an ordered list with buttons that call the same `onOpen` path as cards. `RadarSkeleton` must reserve the featured card, four support cards, and pulse rail dimensions.

- [ ] **Step 4: Recompose `RadarPage` without changing API hooks**

The page must:

```tsx
const sorted = useMemo(
  () => sortRadarItems(filterRadarItems(radar.data ?? [], { purpose, minScore }), settings.radarSort),
  [radar.data, purpose, minScore, settings.radarSort],
);
const pulse = useMemo(() => latestPulse(radar.data ?? [], 8), [radar.data]);
```

Render one featured card, a support grid, the pulse rail, stable skeletons, distinct backend-empty and filtered-empty states, and the existing selected-item detail path. Do not fetch item details until a card or pulse item is selected.

- [ ] **Step 5: Implement responsive card CSS from the approved preview**

Use a two-column desktop command-center grid and one-column mobile flow. Set stable media/card dimensions, five purpose tokens, real focus states, `overflow-wrap`, and a 320px breakpoint. Use only system fonts and existing icon assets. No gradients, decorative blobs, oversized radii, or looping animation.

- [ ] **Step 6: Verify Task 2**

Run: `pnpm --dir frontend test -- --run src/features/radar/RadarPage.test.tsx`

Expected: PASS.

Run: `pnpm --dir frontend lint && pnpm --dir frontend typecheck`

Expected: both exit 0.

- [ ] **Step 7: Commit Task 2**

```bash
git add frontend/src/features/radar/RadarCard.tsx frontend/src/features/radar/RadarFilters.tsx frontend/src/features/radar/RadarPulse.tsx frontend/src/features/radar/RadarSkeleton.tsx frontend/src/features/radar/radar.css frontend/src/features/radar/RadarPage.tsx frontend/src/features/radar/RadarPage.test.tsx
git commit -m "feat: build intelligence command center"
```

### Task 3: Accessible Detail Drawer and Full Analysis Page

**Files:**
- Create: `frontend/src/features/radar/ScoreComponents.tsx`
- Create: `frontend/src/features/radar/FeedbackActions.tsx`
- Create: `frontend/src/features/radar/EntityDrawer.tsx`
- Create: `frontend/src/features/radar/IntelligenceDetailPage.tsx`
- Create: `frontend/src/features/radar/IntelligenceDetailPage.test.tsx`
- Modify: `frontend/src/features/radar/api.ts`
- Modify: `frontend/src/features/radar/RadarPage.tsx`
- Modify: `frontend/src/features/radar/RadarPage.test.tsx`
- Modify: `frontend/src/app/router.tsx`
- Modify: `frontend/src/features/radar/radar.css`

**Interfaces:**
- Consumes: `EntityIdentity = Pick<RadarItem, "entity_kind" | "entity_id">` and current detail/evidence/conflict endpoints.
- Produces: `EntityDrawer`, `IntelligenceDetailPage`, `safeCanonicalSourceUrl(fields): string | null`, and route `/intelligence/:entityKind/:entityId`.

- [ ] **Step 1: Add failing drawer and analysis-page tests**

Cover desktop dialog semantics, close focus restoration, private score suppression, partial detail, canonical source validation, feedback state, and full-analysis navigation:

```ts
expect(await screen.findByRole("dialog", { name: radarItems[0].title })).toBeVisible();
expect(screen.getByRole("link", { name: "打开主来源" })).toHaveAttribute("href", "https://example.com/story");
expect(screen.getByRole("link", { name: "打开主来源" })).toHaveAttribute("rel", "noreferrer noopener");
expect(screen.queryByText("javascript:alert(1)")).not.toBeInTheDocument();
await userEvent.click(screen.getByRole("link", { name: "完整分析" }));
expect(await screen.findByRole("heading", { name: radarItems[0].title })).toBeVisible();
```

Add a route test for invalid `entityKind` or UUID that renders a safe not-found state and performs no fetch.

- [ ] **Step 2: Run focused tests to verify RED**

Run: `pnpm --dir frontend test -- --run src/features/radar/RadarPage.test.tsx src/features/radar/IntelligenceDetailPage.test.tsx`

Expected: FAIL because the drawer and route components do not exist.

- [ ] **Step 3: Refactor detail loading around identity**

Change `useEntityDetail` to accept `EntityIdentity | null`, preserving all three `Promise.allSettled` requests. Export:

```ts
export type EntityIdentity = Pick<RadarItem, "entity_kind" | "entity_id">;

export function safeCanonicalSourceUrl(fields: Record<string, unknown>): string | null {
  for (const key of ["source_url", "profile_url"] as const) {
    const value = fields[key];
    if (typeof value !== "string") continue;
    try {
      const url = new URL(value);
      if (url.protocol === "http:" || url.protocol === "https:") return url.toString();
    } catch {
      continue;
    }
  }
  return null;
}
```

Do not inspect evidence `field_values` for links or images.

- [ ] **Step 4: Extract the score renderer and implement `EntityDrawer`**

Move the existing private-key filtering unchanged into `ScoreComponents.tsx`. `EntityDrawer` must render, in order: header, summary, score components, primary source, evidence source stack, chronology ordered by `observed_at`, conflicts, feedback actions, and full-analysis link.

Keep the existing document-level Escape/Tab focus trap and focus restoration. Use `role="dialog"`, `aria-modal="true"`, and an `aria-labelledby` title. CSS renders `.entity-drawer` on desktop and `.entity-drawer` as a bottom sheet under 720px.

- [ ] **Step 5: Implement the complete analysis route**

Validate route params with the existing UUID regex and entity-kind union, then call `useEntityDetail`. The page displays the same typed sections unframed at full width and includes a back-to-radar link. Put feedback mutation rendering in `FeedbackActions.tsx`; both `EntityDrawer` and `IntelligenceDetailPage` must consume that component rather than duplicate feedback logic.

- [ ] **Step 6: Verify Task 3**

Run: `pnpm --dir frontend test -- --run src/features/radar/RadarPage.test.tsx src/features/radar/IntelligenceDetailPage.test.tsx`

Expected: PASS with no private/raw field leakage.

Run: `pnpm --dir frontend typecheck`

Expected: exit 0.

- [ ] **Step 7: Commit Task 3**

```bash
git add frontend/src/features/radar/ScoreComponents.tsx frontend/src/features/radar/FeedbackActions.tsx frontend/src/features/radar/EntityDrawer.tsx frontend/src/features/radar/IntelligenceDetailPage.tsx frontend/src/features/radar/IntelligenceDetailPage.test.tsx frontend/src/features/radar/api.ts frontend/src/features/radar/RadarPage.tsx frontend/src/features/radar/RadarPage.test.tsx frontend/src/features/radar/radar.css frontend/src/app/router.tsx
git commit -m "feat: add intelligence detail workflows"
```

### Task 4: Full Timeline, Navigation, Theme, and Density

**Files:**
- Create: `frontend/src/features/radar/TimelinePage.tsx`
- Create: `frontend/src/features/radar/TimelinePage.test.tsx`
- Modify: `frontend/src/app/router.tsx`
- Modify: `frontend/src/app/Shell.tsx`
- Modify: `frontend/src/components/AppNav.tsx`
- Create: `frontend/src/components/AppNav.test.tsx`
- Modify: `frontend/src/styles.css`
- Modify: `frontend/src/features/radar/radar.css`

**Interfaces:**
- Consumes: Task 1 `groupRadarByTime`, Task 2 card selection language, current `useRadar` query.
- Produces: `/timeline`, horizontal desktop navigation, responsive navigation, and root `data-theme`/`data-density` attributes.

- [ ] **Step 1: Write failing timeline and navigation tests**

```ts
renderWorkbench(<TimelinePage />);
expect(await screen.findByRole("heading", { name: "完整时间线" })).toBeVisible();
expect(screen.getByRole("heading", { name: "下午" })).toBeVisible();
expect(screen.getAllByRole("article")[0]).toHaveTextContent("18:42");

renderWorkbench(<AppNav />);
expect(screen.getByRole("link", { name: "时间线" })).toHaveAttribute("href", "/timeline");
expect(screen.getByRole("link", { name: "任务" })).toHaveAttribute("href", "/operations");
expect(screen.getByRole("link", { name: "来源与费用" })).toHaveAttribute("href", "/providers");
```

Add settings tests proving `theme=dark` and `radarDensity=compact` survive reload and invalid values fall back to approved defaults.

- [ ] **Step 2: Run tests to verify RED**

Run: `pnpm --dir frontend test -- --run src/features/radar/TimelinePage.test.tsx src/components/AppNav.test.tsx src/features/settings/settings.test.tsx`

Expected: FAIL because the timeline route and new navigation labels do not exist.

- [ ] **Step 3: Implement the evidence-bounded timeline page**

Use `useRadar(settings)` and `groupRadarByTime`. Each time group is a full-width band with an ordered list of semantic articles. The page displays only `last_seen_at`, title, purpose, score, source count, conflict count, and feedback state. It must not claim first-capture or source-join events that the current response does not prove.

- [ ] **Step 4: Convert the shell to the approved workbench header**

Keep every existing real route. Add `/timeline`; relabel `/operations` as `任务` and `/providers` as `来源与费用`. Do not create dead routes. `Shell` reads `settings.theme` and `settings.radarDensity` and applies:

```tsx
<div className="app-shell" data-theme={settings.theme} data-density={settings.radarDensity}>
```

CSS uses `color-scheme`, `prefers-color-scheme`, and explicit `[data-theme="light"]`/`[data-theme="dark"]` token overrides. The top header wraps or scrolls navigation below 720px without causing body overflow.

- [ ] **Step 5: Complete reduced-motion and density styling**

Comfortable and compact modes may change padding and visible summary length but not font scaling. Under `prefers-reduced-motion: reduce`, disable drawer transforms and nonessential transitions. Keep visible focus rings in both themes and verify category colors against both backgrounds.

- [ ] **Step 6: Verify Task 4**

Run: `pnpm --dir frontend test -- --run src/features/radar/TimelinePage.test.tsx src/components/AppNav.test.tsx src/features/settings/settings.test.tsx`

Expected: PASS.

Run: `pnpm --dir frontend lint && pnpm --dir frontend typecheck && pnpm --dir frontend build`

Expected: all exit 0.

- [ ] **Step 7: Commit Task 4**

```bash
git add frontend/src/features/radar/TimelinePage.tsx frontend/src/features/radar/TimelinePage.test.tsx frontend/src/app/router.tsx frontend/src/app/Shell.tsx frontend/src/components/AppNav.tsx frontend/src/components/AppNav.test.tsx frontend/src/styles.css frontend/src/features/radar/radar.css
git commit -m "feat: add responsive intelligence timeline"
```

### Task 5: Browser Acceptance, Regression Gates, and Documentation

**Files:**
- Modify: `frontend/e2e/fixtures/api.ts`
- Modify: `frontend/e2e/workbench.spec.ts`
- Modify: `README.md`
- Modify: `docs/roadmap.md`

**Interfaces:**
- Consumes: all Tasks 1-4 UI routes and stable operation IDs.
- Produces: deterministic browser acceptance for command center, timeline, drawer, mobile sheet, themes, density, long content, and no-overflow constraints.

- [ ] **Step 1: Expand deterministic E2E fixtures**

Add at least ten radar items covering all five purpose categories, equal-score tie breaks, saved feedback, conflicts, missing summary, long title, canonical source URL, invalid source URL, and partial detail failure. All network traffic remains Playwright route mocks to `127.0.0.1`; no Provider endpoint may pass through.

- [ ] **Step 2: Write failing browser scenarios**

Add tests for:

```ts
await expect(page.getByRole("heading", { name: "今日情报" })).toBeVisible();
await expect(page.getByRole("complementary", { name: "实时脉冲" }).getByRole("listitem")).toHaveCount(8);
await page.getByRole("button", { name: "风险预警" }).click();
await expect(page.getByRole("article")).toHaveCount(1);
await page.getByRole("article").first().getByRole("button").click();
await expect(page.getByRole("dialog")).toBeVisible();
await page.getByRole("link", { name: "完整分析" }).click();
await expect(page).toHaveURL(/\/intelligence\/content\//);
```

At 390×844, assert the drawer uses the bottom-sheet layout and the document has `scrollWidth === clientWidth`. Repeat overflow checks at 320px, 1024×768, and 1440×900. Run theme and compact-density scenarios, plus a reduced-motion context.

- [ ] **Step 3: Run Playwright to verify RED, then fix only acceptance defects**

Run: `pnpm --dir frontend playwright test e2e/workbench.spec.ts`

Expected before fixture/assertion alignment: at least one new scenario fails for missing command-center behavior. Fix selectors, fixture routing, and actual layout defects only; do not weaken assertions or add sleeps.

- [ ] **Step 4: Run complete frontend and backend regression gates**

Run: `pnpm --dir frontend test -- --run`

Expected: all Vitest tests pass.

Run: `pnpm --dir frontend lint`

Expected: exit 0.

Run: `pnpm --dir frontend typecheck`

Expected: exit 0.

Run: `pnpm --dir frontend build`

Expected: exit 0.

Run: `pnpm --dir frontend playwright test`

Expected: all Playwright tests pass on Chromium.

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run pytest backend/tests -q -W error`

Expected: all backend tests pass with zero warnings.

Run: `UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff check backend && UV_CACHE_DIR=/tmp/pir-uv-cache uv run ruff format --check backend && UV_CACHE_DIR=/tmp/pir-uv-cache uv run mypy backend/src`

Expected: all backend static gates pass.

- [ ] **Step 5: Perform visual QA with screenshots and pixel checks**

Start the local frontend/backend only after automated gates pass. Capture 1440×900 light/dark, 1024×768, 390×844, and 320px screenshots. Verify images are nonblank, the command center is framed correctly, long text does not overlap, the pulse rail contains eight items, the drawer/sheet is visible, and no page has horizontal overflow. Stop both servers after evidence capture.

- [ ] **Step 6: Update documentation with factual behavior only**

Update README and implementation status to describe the card command center, timeline route, source fallback, appearance/density preferences, and verified commands. Do not claim live external ingestion, provider media, or deployment.

- [ ] **Step 7: Commit Task 5**

```bash
git add frontend/e2e/fixtures/api.ts frontend/e2e/workbench.spec.ts README.md docs/roadmap.md
git commit -m "test: verify intelligence command center"
```

- [ ] **Step 8: Update Graphify and perform final scope review**

Run: `graphify update .`

Expected: graph update exits 0 with no API cost.

Run: `git diff --check 8c0b296...HEAD`

Expected: exit 0.

Review `git diff --name-only 8c0b296...HEAD` and confirm the branch contains only frontend command-center files, approved docs, and no backend migration/provider/governance/operations changes. Request independent code review before merge. Do not push or merge without controller approval.
