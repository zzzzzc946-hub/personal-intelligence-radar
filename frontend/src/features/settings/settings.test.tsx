import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { SettingsPage } from "./SettingsPage";
import { readSettings, WORKBENCH_SETTINGS_KEY } from "./settings";

describe("workbench settings", () => {
  beforeEach(() => localStorage.clear());

  it("whitelists local fields and rejects malformed stored values", () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, "null");
    expect(readSettings()).toEqual({
      workspaceId: "",
      profileDraftId: "",
      theme: "system",
      radarDensity: "comfortable",
      radarSort: "recommended",
      radarMinScore: 0,
    });
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId: "workspace", profileDraftId: "profile", apiKey: "secret" }));
    expect(readSettings()).toEqual({
      workspaceId: "workspace",
      profileDraftId: "profile",
      knowledgeSourceId: undefined,
      platformSourceId: undefined,
      theme: "system",
      radarDensity: "comfortable",
      radarSort: "recommended",
      radarMinScore: 0,
    });
    expect(readSettings()).not.toHaveProperty("apiKey");
  });

  it("whitelists persisted view preferences and clamps the score", () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({
      workspaceId: "workspace",
      profileDraftId: "profile",
      theme: "dark",
      radarDensity: "compact",
      radarSort: "latest",
      radarMinScore: 120,
    }));
    expect(readSettings()).toMatchObject({
      theme: "dark",
      radarDensity: "compact",
      radarSort: "latest",
      radarMinScore: 100,
    });
    expect(readSettings()).toMatchObject({
      theme: "dark",
      radarDensity: "compact",
    });

    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({
      theme: "neon",
      radarDensity: "dense",
      radarSort: "oldest",
      radarMinScore: -1,
    }));
    expect(readSettings()).toMatchObject({
      theme: "system",
      radarDensity: "comfortable",
      radarSort: "recommended",
      radarMinScore: 0,
    });
  });

  it("moves a rejected connection test to failure", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("connection refused"));
    renderWorkbench(<SettingsPage />);
    await userEvent.click(screen.getByRole("button", { name: "测试连接" }));
    expect(await screen.findByText("失败")).toBeVisible();
  });
});
