import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../../app/router";
import { renderWorkbench } from "../../test/render";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";

const workspaceId = "00000000-0000-4000-8000-000000000001";
const profileDraftId = "00000000-0000-4000-8000-000000000002";
const entityId = "00000000-0000-4000-8000-000000000010";
const title = "供应链出现新的结构性信号";

describe("Intelligence detail page", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("navigates from a drawer to the complete analysis page", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      if (url.includes("/intelligence/radar")) {
        return new Response(JSON.stringify([{
          entity_kind: "content", entity_id: entityId, title, summary: "摘要", score: "91.00", score_components: {},
          provenance_count: 1, conflict_count: 0, feedback_state: [], last_seen_at: "2026-07-20T04:00:00Z",
        }]), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/evidence")) return new Response(JSON.stringify([
        { id: "evidence-late", provider: "late-provider", candidate_kind: "content", source_external_id: "late", observed_at: "2026-07-20T06:00:00Z" },
        { id: "evidence-early", provider: "early-provider", candidate_kind: "content", source_external_id: "early", observed_at: "2026-07-20T02:00:00Z" },
        { id: "evidence-middle", provider: "middle-provider", candidate_kind: "content", source_external_id: "middle", observed_at: "2026-07-20T04:00:00Z" },
      ]), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({
        entity_kind: "content", entity_id: entityId, title, summary: "摘要", score: "91.00", score_components: {},
        provenance_count: 1, conflict_count: 0, feedback_state: [], last_seen_at: "2026-07-20T04:00:00Z", fields: {},
      }), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<AppRoutes />);
    const cards = await screen.findByRole("region", { name: "今日重点情报" });
    await userEvent.click(within(cards).getByRole("button", { name: new RegExp(title) }));
    await userEvent.click(await screen.findByRole("link", { name: "完整分析" }));

    expect(await screen.findByRole("heading", { name: title })).toBeVisible();
    expect(screen.getByRole("link", { name: "返回今日情报" })).toHaveAttribute("href", "/");
    expect(screen.getAllByRole("listitem").map((item) => item.querySelector("time")?.dateTime)).toEqual([
      "2026-07-20T02:00:00Z",
      "2026-07-20T04:00:00Z",
      "2026-07-20T06:00:00Z",
    ]);
  });

  it("renders a safe not-found state without fetching invalid route parameters", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    renderWorkbench(<AppRoutes />, "/intelligence/unknown/not-a-uuid");

    expect(screen.getByRole("heading", { level: 1, name: "未找到情报" })).toBeVisible();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("accepts RFC 9562 version 8 UUID route parameters through the shared validator", async () => {
    const version8EntityId = "00000000-0000-8000-8000-000000000010";
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({
        entity_kind: "content", entity_id: version8EntityId, title, summary: "摘要", score: "91.00", score_components: {},
        provenance_count: 1, conflict_count: 0, feedback_state: [], last_seen_at: "2026-07-20T04:00:00Z", fields: {},
      }), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<AppRoutes />, `/intelligence/content/${version8EntityId}`);

    expect(await screen.findByRole("heading", { name: title })).toBeVisible();
    expect(fetchSpy).toHaveBeenCalledTimes(3);
  });
});
