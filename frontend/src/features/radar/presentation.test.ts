import { describe, expect, it } from "vitest";

import type { RadarItem } from "./api";
import {
  classifyPurpose,
  filterRadarItems,
  groupRadarByTime,
  latestPulse,
  summarizeRadarResponse,
  sortRadarItems,
} from "./presentation";

const item = (overrides: Partial<RadarItem>): RadarItem => ({
  entity_kind: "content",
  entity_id: "00000000-0000-4000-8000-000000000000",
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

  it("filters without mutating the source and returns the latest eight in descending time order", () => {
    const values = Array.from({ length: 10 }, (_, index) => item({
      entity_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
      score: String(60 + index),
      last_seen_at: new Date(2026, 6, 20, index, 0).toISOString(),
    }));
    expect(filterRadarItems(values, { purpose: "all", minScore: 65 })).toHaveLength(5);
    expect(latestPulse(values, 8).map((value) => value.entity_id)).toEqual([
      "00000000-0000-4000-8000-000000000010",
      "00000000-0000-4000-8000-000000000009",
      "00000000-0000-4000-8000-000000000008",
      "00000000-0000-4000-8000-000000000007",
      "00000000-0000-4000-8000-000000000006",
      "00000000-0000-4000-8000-000000000005",
      "00000000-0000-4000-8000-000000000004",
      "00000000-0000-4000-8000-000000000003",
    ]);
    expect(values).toHaveLength(10);
  });

  it("groups items by local time buckets and preserves each boundary", () => {
    const now = new Date(2026, 6, 20, 17, 30);
    const groups = groupRadarByTime(
      [
        item({ entity_id: "now", last_seen_at: new Date(2026, 6, 20, 17, 0).toISOString() }),
        item({ entity_id: "afternoon", last_seen_at: new Date(2026, 6, 20, 12, 0).toISOString() }),
        item({ entity_id: "morning", last_seen_at: new Date(2026, 6, 20, 0, 0).toISOString() }),
        item({ entity_id: "earlier", last_seen_at: new Date(2026, 6, 19, 23, 59).toISOString() }),
      ],
      now,
    );
    expect(groups.map((group) => group.id)).toEqual(["now", "afternoon", "morning", "earlier"]);
    expect(Object.fromEntries(groups.map((group) => [group.id, group.items.map((value) => value.entity_id)]))).toEqual({
      now: ["now"],
      afternoon: ["afternoon"],
      morning: ["morning"],
      earlier: ["earlier"],
    });
  });

  it("summarizes only the current response against local calendar boundaries", () => {
    const now = new Date(2026, 6, 20, 12, 0);
    const values = [
      item({ score: "90.00", feedback_state: [], last_seen_at: new Date(2026, 6, 20, 0, 0).toISOString() }),
      item({ score: "89.99", feedback_state: ["saved"], last_seen_at: new Date(2026, 6, 19, 23, 59).toISOString() }),
      item({ score: "99.00", feedback_state: [], last_seen_at: new Date(2026, 6, 21, 0, 0).toISOString() }),
    ];

    expect(summarizeRadarResponse(values, now)).toEqual({
      todayAdded: 1,
      highRelevance: 2,
      pendingTracking: 2,
    });
  });
});
