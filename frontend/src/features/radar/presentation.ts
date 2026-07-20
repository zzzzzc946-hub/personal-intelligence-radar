import type { RadarItem } from "./api";

export type PurposeCategory = "must" | "idea" | "account" | "event" | "risk";
export type RadarSort = "recommended" | "latest";
export type PurposeFilter = "all" | PurposeCategory;
export type RadarTimeGroupId = "now" | "afternoon" | "morning" | "earlier";

export type RadarFilters = {
  purpose: PurposeFilter;
  minScore: number;
};

export type RadarViewModel = RadarItem & {
  purpose: PurposeCategory;
  numericScore: number;
};

export type RadarTimeGroup = {
  id: RadarTimeGroupId;
  items: RadarViewModel[];
};

export type RadarResponseSummary = {
  todayAdded: number;
  highRelevance: number;
  pendingTracking: number;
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

function isSameLocalCalendarDay(value: string, now: Date) {
  const observed = new Date(value);
  return observed.getFullYear() === now.getFullYear()
    && observed.getMonth() === now.getMonth()
    && observed.getDate() === now.getDate();
}

export function summarizeRadarResponse(items: readonly RadarItem[], now = new Date()): RadarResponseSummary {
  return items.reduce<RadarResponseSummary>((summary, item) => ({
    todayAdded: summary.todayAdded + Number(isSameLocalCalendarDay(item.last_seen_at, now)),
    highRelevance: summary.highRelevance + Number(Number(item.score) >= 90),
    pendingTracking: summary.pendingTracking + Number(item.feedback_state.length === 0),
  }), { todayAdded: 0, highRelevance: 0, pendingTracking: 0 });
}

function localTime(now: Date, hours: number) {
  return new Date(now.getFullYear(), now.getMonth(), now.getDate(), hours).getTime();
}

function timeGroupId(lastSeenAt: string, now: Date): RadarTimeGroupId {
  const timestamp = Date.parse(lastSeenAt);
  const lastSeen = new Date(timestamp);
  const dayStart = localTime(now, 0);
  const currentHourStart = localTime(now, now.getHours());

  if (
    lastSeen.getFullYear() !== now.getFullYear() ||
    lastSeen.getMonth() !== now.getMonth() ||
    lastSeen.getDate() !== now.getDate()
  ) return "earlier";
  if (timestamp >= currentHourStart) return "now";
  if (timestamp >= localTime(now, 12)) return "afternoon";
  if (timestamp >= dayStart) return "morning";
  return "earlier";
}

export function groupRadarByTime(items: readonly RadarItem[], now = new Date()): RadarTimeGroup[] {
  const groups: Record<RadarTimeGroupId, RadarViewModel[]> = {
    now: [],
    afternoon: [],
    morning: [],
    earlier: [],
  };

  for (const item of sortRadarItems(items, "latest")) {
    groups[timeGroupId(item.last_seen_at, now)].push(item);
  }

  return (Object.keys(groups) as RadarTimeGroupId[]).map((id) => ({ id, items: groups[id] }));
}
