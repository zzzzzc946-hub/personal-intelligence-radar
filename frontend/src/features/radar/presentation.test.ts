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
