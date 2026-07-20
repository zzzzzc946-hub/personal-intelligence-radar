import { screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { MaterialsPage } from "./MaterialsPage";

beforeEach(() => {
  localStorage.setItem(
    WORKBENCH_SETTINGS_KEY,
    JSON.stringify({
      workspaceId: "00000000-0000-4000-8000-000000000001",
      profileDraftId: "00000000-0000-4000-8000-000000000002",
    }),
  );
});

it("derives material items from relevant content and accounts only", async () => {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(
      JSON.stringify([
        {
          entity_kind: "account",
          entity_id: "00000000-0000-4000-8000-000000000010",
          title: "重点账号",
          summary: null,
          score: "0.80000000",
          score_components: {},
          provenance_count: 2,
          conflict_count: 0,
          feedback_state: ["relevant"],
          last_seen_at: "2026-07-20T04:00:00Z",
        },
        {
          entity_kind: "event",
          entity_id: "00000000-0000-4000-8000-000000000011",
          title: "不进入素材池的事件",
          summary: null,
          score: "0.70000000",
          score_components: {},
          provenance_count: 1,
          conflict_count: 0,
          feedback_state: ["saved"],
          last_seen_at: "2026-07-20T04:00:00Z",
        },
      ]),
      { status: 200, headers: { "content-type": "application/json" } },
    ),
  );
  renderWorkbench(<MaterialsPage />);
  expect(await screen.findByText("重点账号")).toBeVisible();
  expect(screen.queryByText("不进入素材池的事件")).not.toBeInTheDocument();
});
