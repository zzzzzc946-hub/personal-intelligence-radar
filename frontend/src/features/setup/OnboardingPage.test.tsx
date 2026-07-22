import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { readSettings } from "../settings/settings";
import { OnboardingPage } from "./OnboardingPage";

const catalog = [
  { key: "world", name: "BBC World", category: "国际新闻", url: "https://example.test/world.xml", language: "en", enabled_by_default: false },
  { key: "technology", name: "TechCrunch", category: "科技", url: "https://example.test/tech.xml", language: "en", enabled_by_default: false },
];

const result = {
  workspace_id: "00000000-0000-4000-8000-000000000001",
  knowledge_source_id: "00000000-0000-4000-8000-000000000021",
  profile_draft_id: "00000000-0000-4000-8000-000000000011",
  rss_source_ids: ["00000000-0000-4000-8000-000000000031"],
  completed_stages: ["workspace", "knowledge", "profile", "feeds"],
  indexed_count: 1,
  unchanged_count: 0,
  missing_count: 0,
  unreadable_count: 0,
  warnings: [],
  ready: true,
};

beforeEach(() => {
  localStorage.clear();
  vi.restoreAllMocks();
});

it("submits the four-step setup and saves generated identities", async () => {
  const bodies: unknown[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return new Response(JSON.stringify(catalog), { status: 200, headers: { "content-type": "application/json" } });
    bodies.push(await request.clone().json());
    return new Response(JSON.stringify(result), { status: 200, headers: { "content-type": "application/json" } });
  });
  renderWorkbench(<OnboardingPage />);

  await userEvent.clear(screen.getByLabelText("工作空间名称"));
  await userEvent.type(screen.getByLabelText("工作空间名称"), "我的内容雷达");
  await userEvent.type(screen.getByLabelText("关注领域（可选）"), "内容科技");
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  expect(screen.getByRole("heading", { name: "连接你的知识" })).toHaveFocus();
  await userEvent.type(screen.getByLabelText("Markdown 文件或目录（可选）"), "~/Documents/notes");
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: /BBC World/ }));
  await userEvent.type(screen.getByLabelText("自定义 RSS（可选）"), "https://example.test/custom.xml");
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));

  expect(screen.getByRole("heading", { name: "确认你的本地雷达" })).toBeVisible();
  expect(screen.queryByRole("textbox", { name: /UUID|ID/i })).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  expect(await screen.findByText("本地雷达已准备好")).toBeVisible();
  expect(bodies).toHaveLength(1);
  expect(bodies[0]).toMatchObject({
    workspace_name: "我的内容雷达",
    industry: "内容科技",
    knowledge_path: "~/Documents/notes",
    rss_catalog_keys: ["world"],
    custom_rss_urls: ["https://example.test/custom.xml"],
  });
  expect(bodies[0]).toHaveProperty("idempotency_key");
  expect(readSettings().workspaceId).toBe(result.workspace_id);
  expect(readSettings().profileDraftId).toBe(result.profile_draft_id);
});

it("shows backend stage errors and retries with the same draft", async () => {
  let posts = 0;
  const keys: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return new Response(JSON.stringify(catalog), { status: 200, headers: { "content-type": "application/json" } });
    posts += 1;
    const body = await request.clone().json() as { idempotency_key: string };
    keys.push(body.idempotency_key);
    if (posts === 1) return new Response(JSON.stringify({ detail: { failed_stage: "knowledge", message: "路径不可读" } }), { status: 422, headers: { "content-type": "application/json" } });
    return new Response(JSON.stringify(result), { status: 200, headers: { "content-type": "application/json" } });
  });
  renderWorkbench(<OnboardingPage />);
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("knowledge");
  await userEvent.click(screen.getByRole("button", { name: "重试创建" }));
  expect(await screen.findByText("本地雷达已准备好")).toBeVisible();
  expect(keys[0]).toBe(keys[1]);
});

it("disables navigation while bootstrap is pending", async () => {
  let resolvePost: ((response: Response) => void) | undefined;
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return new Response(JSON.stringify(catalog), { status: 200, headers: { "content-type": "application/json" } });
    return new Promise<Response>((resolve) => { resolvePost = resolve; });
  });
  renderWorkbench(<OnboardingPage />);
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  expect(screen.getByRole("button", { name: "正在创建" })).toBeDisabled();
  resolvePost?.(new Response(JSON.stringify(result), { status: 200, headers: { "content-type": "application/json" } }));
  await waitFor(() => expect(readSettings().workspaceId).toBe(result.workspace_id));
});

it("reuses the setup identity after an interrupted browser session", async () => {
  const keys: string[] = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return new Response(JSON.stringify(catalog), { status: 200, headers: { "content-type": "application/json" } });
    const body = await request.clone().json() as { idempotency_key: string };
    keys.push(body.idempotency_key);
    return new Response(JSON.stringify({ detail: { failed_stage: "knowledge", message: "interrupted" } }), { status: 422, headers: { "content-type": "application/json" } });
  });

  const first = renderWorkbench(<OnboardingPage />);
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: /BBC World/ }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  expect(await screen.findByRole("alert")).toHaveTextContent("interrupted");
  first.unmount();

  renderWorkbench(<OnboardingPage />);
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: /BBC World/ }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  await waitFor(() => expect(keys).toHaveLength(2));
  expect(keys[1]).toBe(keys[0]);
});

it("replaces a malformed retained setup identity", async () => {
  localStorage.setItem("pir.setup.idempotency-key.v1", "not-a-uuid");
  let submittedKey = "";
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "GET") return new Response(JSON.stringify(catalog), { status: 200, headers: { "content-type": "application/json" } });
    const body = await request.clone().json() as { idempotency_key: string };
    submittedKey = body.idempotency_key;
    return new Response(JSON.stringify(result), { status: 200, headers: { "content-type": "application/json" } });
  });
  renderWorkbench(<OnboardingPage />);
  await userEvent.click(screen.getByRole("button", { name: "下一步：知识" }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：免费来源" }));
  await userEvent.click(await screen.findByRole("checkbox", { name: /BBC World/ }));
  await userEvent.click(screen.getByRole("button", { name: "下一步：确认" }));
  await userEvent.click(screen.getByRole("button", { name: "创建并进入雷达" }));
  await waitFor(() => expect(submittedKey).not.toBe(""));
  expect(submittedKey).toMatch(/^[0-9a-f-]{36}$/i);
  expect(submittedKey).not.toBe("not-a-uuid");
});
