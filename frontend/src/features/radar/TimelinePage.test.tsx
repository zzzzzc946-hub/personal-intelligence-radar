import { screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { TimelinePage } from "./TimelinePage";

const workspaceId = "00000000-0000-4000-8000-000000000001";
const profileDraftId = "00000000-0000-4000-8000-000000000002";

describe("Full Timeline", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date(2026, 6, 20, 19, 30));
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it("shows the shared timeline scope without fetching when Workspace settings are absent", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");

    renderWorkbench(<TimelinePage />);

    expect(fetchSpy).not.toHaveBeenCalled();
    expect(screen.getByRole("heading", { name: "完整时间线" })).toBeVisible();
    expect(screen.getByText("当前雷达返回范围 · 最多 100 条")).toBeVisible();
    expect(screen.getByRole("heading", { name: "尚未配置 Workspace" })).toBeVisible();
  });

  it("groups the radar feed into semantic timeline bands using only radar fields", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify([
      {
        entity_kind: "content",
        entity_id: "00000000-0000-4000-8000-000000000010",
        title: "供应链出现新的结构性信号",
        summary: "This field must not appear in the timeline.",
        score: "91.00",
        score_components: {},
        provenance_count: 3,
        conflict_count: 1,
        feedback_state: ["saved", "dismissed", "not_relevant"],
        last_seen_at: new Date(2026, 6, 20, 18, 42).toISOString(),
      },
    ]), { status: 200, headers: { "content-type": "application/json" } }));

    renderWorkbench(<TimelinePage />);

    expect(await screen.findByRole("heading", { name: "完整时间线" })).toBeVisible();
    expect(screen.getByText("当前雷达返回范围 · 最多 100 条")).toBeVisible();
    const afternoon = screen.getByRole("heading", { name: "下午" }).closest("section");
    expect(afternoon).not.toBeNull();
    expect(within(afternoon!).getAllByRole("article")[0]).toHaveTextContent("18:42");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("风险预警");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("推荐 91");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("3 个来源");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("1 个冲突");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("已保存");
    expect(within(afternoon!).getByRole("article")).toHaveTextContent("已保存、已忽略、已忽略");
    expect(screen.queryByText("This field must not appear in the timeline.")).not.toBeInTheDocument();
  });
});
