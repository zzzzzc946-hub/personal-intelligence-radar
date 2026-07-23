import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { useSettings } from "../settings/SettingsContext";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { KnowledgePage } from "./KnowledgePage";

beforeEach(() => localStorage.clear());

it("does not guess a knowledge source when none is configured", () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId: "00000000-0000-4000-8000-000000000001", profileDraftId: "00000000-0000-4000-8000-000000000002" }));
  const fetchSpy = vi.spyOn(globalThis, "fetch");
  renderWorkbench(<KnowledgePage />);
  expect(screen.getByRole("heading", { name: "未配置 Knowledge Source" })).toBeVisible();
  expect(fetchSpy).not.toHaveBeenCalled();
});

const workspaceId = "00000000-0000-4000-8000-000000000001";
const existingDraftId = "00000000-0000-4000-8000-000000000002";
const sourceId = "00000000-0000-4000-8000-000000000003";
const createdDraftId = "00000000-0000-4000-8000-000000000004";
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

it("confirms only a draft created in this session for the current workspace", async () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId: existingDraftId, knowledgeSourceId: sourceId }));
  const confirmUrls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return json({ source_id: sourceId, workspace_id: workspaceId, root_path: "/knowledge", source_kind: "markdown_directory", enabled: true, documents: [] });
    if (request.url.endsWith("/knowledge/profile/drafts")) return json({ id: createdDraftId, workspace_id: workspaceId, source_hash: "hash", profile_json: {}, status: "draft", created_at: "2026-07-20T01:00:00Z", confirmed_at: null });
    if (request.url.includes("/confirm")) { confirmUrls.push(request.url); return json({ id: createdDraftId, workspace_id: workspaceId, source_hash: "hash", profile_json: {}, status: "confirmed", created_at: "2026-07-20T01:00:00Z", confirmed_at: "2026-07-20T02:00:00Z" }); }
    return json({ source_id: sourceId, indexed_count: 0, unchanged_count: 0, missing_count: 0, unreadable_count: 0 });
  });
  const view = renderWorkbench(<KnowledgePage />);
  const confirm = screen.getByRole("button", { name: "确认新建 Profile" });
  expect(confirm).toBeDisabled();
  await waitFor(() => expect(screen.getByRole("button", { name: "创建 Profile Draft" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "创建 Profile Draft" }));
  await waitFor(() => expect(confirm).toBeEnabled());
  await userEvent.click(confirm);
  await waitFor(() => expect(confirmUrls).toHaveLength(1));
  expect(confirmUrls[0]).toContain(createdDraftId);
  expect(confirmUrls[0]).not.toContain(existingDraftId);
  view.unmount();
  renderWorkbench(<KnowledgePage />);
  expect(screen.getByRole("button", { name: "确认新建 Profile" })).toBeDisabled();
});

it("shows heading guidance for an empty profile draft", async () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId: existingDraftId, knowledgeSourceId: sourceId }));
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return json({ source_id: sourceId, workspace_id: workspaceId, root_path: "/knowledge", source_kind: "markdown_directory", enabled: true, documents: [] });
    return json({
      id: createdDraftId,
      workspace_id: workspaceId,
      source_hash: "hash",
      profile_json: { industry: [], audience: [], goals: [], keywords: [], exclusions: [] },
      status: "draft",
      created_at: "2026-07-20T01:00:00Z",
      confirmed_at: null,
    });
  });

  renderWorkbench(<KnowledgePage />);
  await waitFor(() => expect(screen.getByRole("button", { name: "创建 Profile Draft" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "创建 Profile Draft" }));

  expect(await screen.findByText(/未识别到可用的 Profile 标题/)).toBeVisible();
  expect(screen.getByText(/industry \/ 行业/)).toBeVisible();
  expect(screen.getByText(/keywords \/ 关键词/)).toBeVisible();
});

it("blocks writes when the source belongs to another workspace", async () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId: existingDraftId, knowledgeSourceId: sourceId }));
  const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ source_id: sourceId, workspace_id: "00000000-0000-4000-8000-000000000099", root_path: "/other", source_kind: "markdown_directory", enabled: true, documents: [] }));
  renderWorkbench(<KnowledgePage />);
  expect(await screen.findByRole("alert")).toHaveTextContent("不属于当前 Workspace");
  expect(screen.getByRole("button", { name: "同步知识源" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "创建 Profile Draft" })).toBeDisabled();
  expect(screen.getByRole("button", { name: "确认新建 Profile" })).toBeDisabled();
  expect(fetchSpy.mock.calls.every(([request]) => (request as Request).method === "GET")).toBe(true);
});

it("does not grant confirm eligibility after a cross-workspace create response", async () => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId: existingDraftId, knowledgeSourceId: sourceId }));
  const postUrls: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return json({ source_id: sourceId, workspace_id: workspaceId, root_path: "/knowledge", source_kind: "markdown_directory", enabled: true, documents: [] });
    postUrls.push(request.url);
    return json({ id: createdDraftId, workspace_id: "00000000-0000-4000-8000-000000000099", source_hash: "hash", profile_json: {}, status: "draft", created_at: "2026-07-20T01:00:00Z", confirmed_at: null });
  });
  renderWorkbench(<KnowledgePage />);
  await waitFor(() => expect(screen.getByRole("button", { name: "创建 Profile Draft" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "创建 Profile Draft" }));
  expect(await screen.findByText("知识操作失败，未变更当前确认状态。")).toBeVisible();
  expect(screen.getByRole("button", { name: "确认新建 Profile" })).toBeDisabled();
  expect(postUrls).toHaveLength(1);
  expect(postUrls[0]).not.toContain("/confirm");
});

it("revokes session confirm eligibility when the workspace changes", async () => {
  const otherWorkspaceId = "00000000-0000-4000-8000-000000000099";
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId: existingDraftId, knowledgeSourceId: sourceId }));
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    const requestedWorkspace = request.url.includes(otherWorkspaceId) ? otherWorkspaceId : workspaceId;
    if (request.method === "GET") return json({ source_id: sourceId, workspace_id: requestedWorkspace, root_path: "/knowledge", source_kind: "markdown_directory", enabled: true, documents: [] });
    return json({ id: createdDraftId, workspace_id: workspaceId, source_hash: "hash", profile_json: {}, status: "draft", created_at: "2026-07-20T01:00:00Z", confirmed_at: null });
  });

  function WorkspaceHarness() {
    const { settings, save } = useSettings();
    return <>
      <button onClick={() => save({ ...settings, workspaceId: otherWorkspaceId })}>切换 Workspace</button>
      <button onClick={() => save({ ...settings, workspaceId })}>切回 Workspace</button>
      <KnowledgePage />
    </>;
  }

  renderWorkbench(<WorkspaceHarness />);
  await waitFor(() => expect(screen.getByRole("button", { name: "创建 Profile Draft" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "创建 Profile Draft" }));
  await waitFor(() => expect(screen.getByRole("button", { name: "确认新建 Profile" })).toBeEnabled());
  await userEvent.click(screen.getByRole("button", { name: "切换 Workspace" }));
  await userEvent.click(screen.getByRole("button", { name: "切回 Workspace" }));
  expect(screen.getByRole("button", { name: "确认新建 Profile" })).toBeDisabled();
});
