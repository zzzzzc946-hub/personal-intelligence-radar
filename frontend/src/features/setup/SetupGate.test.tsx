import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { readSettings, WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import type { SetupWorkspace } from "./api";
import { SetupGate } from "./SetupGate";

const ids = {
  workspace: "00000000-0000-4000-8000-000000000001",
  secondWorkspace: "00000000-0000-4000-8000-000000000002",
  profile: "00000000-0000-4000-8000-000000000011",
  secondProfile: "00000000-0000-4000-8000-000000000012",
  knowledge: "00000000-0000-4000-8000-000000000021",
};

function workspace(
  id = ids.workspace,
  name = "内容科技雷达",
  profileDraftId: string | null = ids.profile,
): SetupWorkspace {
  return {
    id,
    name,
    industry: "内容科技",
    profile_draft_id: profileDraftId,
    knowledge_sources: profileDraftId
      ? [{ id: ids.knowledge, kind: "markdown_file", name: "profile.md", enabled: true }]
      : [],
    rss_sources: profileDraftId
      ? [{ id: "00000000-0000-4000-8000-000000000031", kind: "rss", name: "BBC World", enabled: true }]
      : [],
    platform_sources: [],
    ready: profileDraftId !== null,
    needs_profile: profileDraftId === null,
    needs_sources: profileDraftId === null,
  };
}

function state(workspaces: ReturnType<typeof workspace>[]) {
  return {
    api_version: "0.1.0",
    database_revision: "0007_intelligence_resolution",
    paid_providers_enabled: false,
    ready: workspaces.some((item) => item.ready),
    workspaces,
  };
}

function mockSetupState(payload: ReturnType<typeof state>) {
  vi.spyOn(globalThis, "fetch").mockResolvedValue(
    new Response(JSON.stringify(payload), {
      status: 200,
      headers: { "content-type": "application/json" },
    }),
  );
}

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

it("shows onboarding when no workspace exists", async () => {
  mockSetupState(state([]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByRole("heading", { name: "创建你的情报雷达" })).toBeVisible();
});

it("auto-selects the single ready workspace", async () => {
  mockSetupState(state([workspace()]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByText("工作台")).toBeVisible();
  await waitFor(() => expect(readSettings().workspaceId).toBe(ids.workspace));
  expect(readSettings().profileDraftId).toBe(ids.profile);
  expect(readSettings().knowledgeSourceId).toBe(ids.knowledge);
  expect(readSettings().rssSourceIds).toEqual(["00000000-0000-4000-8000-000000000031"]);
});

it("supplements source identities from refreshed discovery", async () => {
  const ready = workspace();
  const platformId = "00000000-0000-4000-8000-000000000041";
  ready.platform_sources = [{ id: platformId, kind: "fixture", name: "tiktok", enabled: true }];
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({
    workspaceId: ids.workspace,
    profileDraftId: ids.profile,
    knowledgeSourceId: ids.knowledge,
  }));
  mockSetupState(state([ready]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByText("工作台")).toBeVisible();
  await waitFor(() => expect(readSettings().platformSourceId).toBe(platformId));
});

it("asks the user to choose when multiple workspaces exist", async () => {
  const second = workspace(ids.secondWorkspace, "品牌观察", ids.secondProfile);
  second.rss_sources = [];
  mockSetupState(state([
    workspace(),
    second,
  ]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByRole("heading", { name: "选择工作空间" })).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: /品牌观察/ }));
  expect(await screen.findByText("工作台")).toBeVisible();
  expect(readSettings().workspaceId).toBe(ids.secondWorkspace);
  expect(readSettings().rssSourceIds).toEqual([]);
});

it("refreshes persisted multi-workspace RSS source availability", async () => {
  const selected = workspace(ids.secondWorkspace, "品牌观察", ids.secondProfile);
  selected.rss_sources = [];
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({
    workspaceId: ids.secondWorkspace,
    profileDraftId: ids.secondProfile,
    knowledgeSourceId: ids.knowledge,
  }));
  mockSetupState(state([workspace(), selected]));

  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);

  expect(await screen.findByText("工作台")).toBeVisible();
  await waitFor(() => expect(readSettings().rssSourceIds).toEqual([]));
});

it("opens a partial workspace from the chooser instead of mixing both surfaces", async () => {
  mockSetupState(state([
    workspace(),
    workspace(ids.secondWorkspace, "待继续空间", null),
  ]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByRole("heading", { name: "选择工作空间" })).toBeVisible();
  expect(screen.queryByRole("heading", { name: "继续配置待继续空间" })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: /待继续空间/ }));
  expect(screen.getByRole("heading", { name: "继续配置待继续空间" })).toBeVisible();
});

it("resumes onboarding for a partial workspace", async () => {
  mockSetupState(state([workspace(ids.workspace, "未完成雷达", null)]));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByRole("heading", { name: "继续配置未完成雷达" })).toBeVisible();
  expect(screen.getByRole("heading", { name: "连接你的知识" })).toBeVisible();
});

it("keeps saved settings usable when setup discovery is unavailable", async () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({
    workspaceId: ids.workspace,
    profileDraftId: ids.profile,
  }));
  vi.spyOn(globalThis, "fetch").mockRejectedValue(new Error("connection refused"));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(await screen.findByText("工作台")).toBeVisible();
  expect(screen.getByRole("alert")).toHaveTextContent("无法刷新配置");
  expect(readSettings().workspaceId).toBe(ids.workspace);
});

it("shows a stable loading state while discovery is pending", () => {
  vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise(() => undefined));
  renderWorkbench(<SetupGate><div>工作台</div></SetupGate>);
  expect(screen.getByText("正在检查本地雷达配置")).toBeVisible();
});
