import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppRoutes } from "../../app/router";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { RadarPage } from "./RadarPage";
import { renderWorkbench } from "../../test/render";

const workspaceId = "00000000-0000-4000-8000-000000000001";
const profileDraftId = "00000000-0000-4000-8000-000000000002";

const radarItems = [
  {
    entity_kind: "content",
    entity_id: "00000000-0000-4000-8000-000000000010",
    title: "供应链出现新的结构性信号",
    summary: "多来源信号在本周形成一致趋势。",
    score: "91.00",
    score_components: {
      keyword_title: { score: "25.00", matches: ["AI", "供应链"], raw_payload_body: "must-not-render", provider_private_field: "must-not-render" },
      source_diversity: { score: "10.00", providers: ["rss", "trendradar"] },
      recency: { score: "10.00", last_seen_at: "2026-07-20T04:00:00+00:00" },
      total: { score: "91.00" },
    },
    provenance_count: 3,
    conflict_count: 1,
    feedback_state: ["saved"],
    last_seen_at: "2026-07-20T04:00:00Z",
  },
  {
    entity_kind: "event",
    entity_id: "00000000-0000-4000-8000-000000000011",
    title: "行业例行更新",
    summary: null,
    score: "42.00",
    score_components: {},
    provenance_count: 1,
    conflict_count: 0,
    feedback_state: ["not_relevant"],
    last_seen_at: "2026-07-20T03:00:00Z",
  },
];

async function findRadarCards() {
  return screen.findByRole("region", { name: "今日重点情报" });
}

describe("Today Radar", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("shows a structured unconfigured state without fetching", () => {
    const fetchSpy = vi.spyOn(globalThis, "fetch");
    renderWorkbench(<RadarPage />);
    expect(screen.getByRole("heading", { name: "尚未配置 Workspace" })).toBeVisible();
    expect(screen.getByText("本地服务")).toBeVisible();
    expect(screen.getByText("不可用")).toBeVisible();
    expect(screen.queryByText("成功")).not.toBeInTheDocument();
    expect(fetchSpy).not.toHaveBeenCalled();
  });

  it("scopes the request and supports command-center filters", async () => {
    localStorage.setItem(
      WORKBENCH_SETTINGS_KEY,
      JSON.stringify({ workspaceId, profileDraftId }),
    );
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));

    renderWorkbench(<RadarPage />);
    expect(await screen.findByRole("heading", { name: "今日情报" })).toBeVisible();
    const cards = await findRadarCards();
    expect(cards).toBeVisible();
    expect(screen.getByRole("complementary", { name: "实时脉冲" })).toBeVisible();
    expect(screen.getAllByRole("article")).toHaveLength(radarItems.length);
    const requestedUrl = (fetchSpy.mock.calls[0][0] as Request).url;
    expect(requestedUrl).toContain(`workspace_id=${workspaceId}`);
    expect(requestedUrl).toContain(`profile_draft_id=${profileDraftId}`);

    await userEvent.click(screen.getByRole("button", { name: "风险预警" }));
    expect(within(cards).getByText(radarItems[0].title)).toBeVisible();
    expect(within(cards).queryByText(radarItems[1].title)).not.toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("推荐强度"), { target: { value: "90" } });
    expect(within(cards).queryByText(radarItems[1].title)).not.toBeInTheDocument();
  });

  it("fetches free feeds explicitly and refreshes radar after partial completion", async () => {
    localStorage.setItem(
      WORKBENCH_SETTINGS_KEY,
      JSON.stringify({ workspaceId, profileDraftId, rssSourceIds: ["00000000-0000-4000-8000-000000000101"] }),
    );
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = (input as Request).url;
      if ((init?.method === "POST" || (input as Request).method === "POST") && url.includes("/free-feeds/fetch")) {
        return new Response(JSON.stringify({
          operation_id: "00000000-0000-4000-8000-000000000099",
          status: "partially_succeeded",
          sources: [
            { source_id: "00000000-0000-4000-8000-000000000101", name: "RSS One", status: "succeeded" },
            { source_id: "00000000-0000-4000-8000-000000000102", name: "RSS Two", status: "failed", error_code: "timeout" },
          ],
        }), { status: 200, headers: { "content-type": "application/json" } });
      }
      return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<RadarPage />);
    await findRadarCards();
    await userEvent.click(screen.getByRole("button", { name: "抓取免费来源" }));

    expect(await screen.findByText("RSS One")).toBeVisible();
    expect(screen.getByText("RSS Two")).toBeVisible();
    expect(fetchSpy.mock.calls.some(([input]) => (input as Request).url.includes("/free-feeds/fetch"))).toBe(true);
    await waitFor(() => expect(fetchSpy.mock.calls.filter(([input]) => (input as Request).url.includes("/intelligence/radar")).length).toBeGreaterThan(1));
  });

  it("disables free-feed fetch when the current workspace has no enabled RSS sources", async () => {
    localStorage.setItem(
      WORKBENCH_SETTINGS_KEY,
      JSON.stringify({ workspaceId, profileDraftId, rssSourceIds: [] }),
    );
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }),
    );

    renderWorkbench(<RadarPage />);
    await findRadarCards();

    expect(screen.getByRole("button", { name: "抓取免费来源" })).toBeDisabled();
    expect(screen.getByText("当前工作空间没有启用的 RSS 来源")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "抓取免费来源" }));
    expect(fetchSpy.mock.calls.some(([input]) => (input as Request).url.includes("/free-feeds/fetch"))).toBe(false);
  });

  it("labels the current local date and deterministic current-response counts", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    vi.setSystemTime(new Date(2026, 6, 20, 12, 0));
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));

    renderWorkbench(<RadarPage />);

    await findRadarCards();
    expect(screen.getByText("2026年7月20日")).toBeVisible();
    const responseStats = screen.getByRole("group", { name: "当前响应统计" });
    expect(within(responseStats).getByText("今日新增").parentElement).toHaveTextContent("今日新增2");
    expect(within(responseStats).getByText("高相关").parentElement).toHaveTextContent("高相关1");
    expect(within(responseStats).getByText("待跟踪").parentElement).toHaveTextContent("待跟踪0");
    expect(screen.getByText("本地服务")).toBeVisible();
  });

  it("uses the backend 0 to 100 score scale for minimum score filters", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));
    renderWorkbench(<RadarPage />);

    const cards = await findRadarCards();
    expect(within(cards).getByText(radarItems[0].title)).toBeVisible();
    fireEvent.change(screen.getByLabelText("推荐强度"), { target: { value: "90" } });
    expect(within(cards).getByText(radarItems[0].title)).toBeVisible();
    expect(within(cards).queryByText(radarItems[1].title)).not.toBeInTheDocument();
  });

  it("persists radar preferences through filter and view interactions", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));
    const user = userEvent.setup();
    renderWorkbench(<RadarPage />);

    await findRadarCards();
    const advancedToggle = screen.getByRole("button", { name: "高级筛选" });
    expect(advancedToggle).toHaveAttribute("aria-expanded", "false");
    expect(advancedToggle).toHaveAttribute("aria-controls", "radar-advanced-filters");
    expect(screen.getByLabelText("排序")).not.toBeVisible();
    expect(screen.getByRole("button", { name: "清除筛选" })).toBeVisible();
    await user.click(advancedToggle);
    expect(advancedToggle).toHaveAttribute("aria-expanded", "true");
    for (const label of ["相关度", "热度", "新鲜度", "来源可信度", "来源平台"]) {
      expect(screen.getByLabelText(label)).toBeDisabled();
    }
    fireEvent.change(screen.getByLabelText("推荐强度"), { target: { value: "90" } });
    await user.selectOptions(screen.getByLabelText("排序"), "latest");
    await user.selectOptions(screen.getByLabelText("密度"), "compact");

    expect(JSON.parse(localStorage.getItem(WORKBENCH_SETTINGS_KEY) ?? "{}")).toMatchObject({
      radarMinScore: 90,
      radarSort: "latest",
      radarDensity: "compact",
    });
  });

  it("renders the latest eight pulse items independently from recommendation cards", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const pulseItems = Array.from({ length: 10 }, (_, index) => ({
      ...radarItems[0],
      conflict_count: 0,
      entity_id: `00000000-0000-4000-8000-${String(index + 20).padStart(12, "0")}`,
      title: `脉冲情报 ${index + 1}`,
      score: String(100 - index),
      last_seen_at: new Date(Date.UTC(2026, 6, 20, index)).toISOString(),
    }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(pulseItems), { status: 200, headers: { "content-type": "application/json" } }));

    renderWorkbench(<RadarPage />);

    const cards = await findRadarCards();
    expect(within(cards).getAllByRole("article")[0]).toHaveTextContent("脉冲情报 1");
    const pulse = screen.getByRole("complementary", { name: "实时脉冲" });
    expect(within(pulse).getAllByRole("listitem")).toHaveLength(8);
    expect(within(pulse).getAllByRole("listitem").map((item) => item.textContent)).toEqual([
      expect.stringContaining("脉冲情报 10"),
      expect.stringContaining("脉冲情报 9"),
      expect.stringContaining("脉冲情报 8"),
      expect.stringContaining("脉冲情报 7"),
      expect.stringContaining("脉冲情报 6"),
      expect.stringContaining("脉冲情报 5"),
      expect.stringContaining("脉冲情报 4"),
      expect.stringContaining("脉冲情报 3"),
    ]);
    expect(within(pulse).getAllByRole("listitem")[0]).toHaveTextContent("3 个来源");
    expect(within(pulse).getByRole("link", { name: "查看完整时间线" })).toHaveAttribute("href", "/timeline");
  });

  it("exposes an accessible pulse collapse control without changing the latest-eight items", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));
    const user = userEvent.setup();
    renderWorkbench(<RadarPage />);

    const pulse = await screen.findByRole("complementary", { name: "实时脉冲" });
    const toggle = within(pulse).getByRole("button", { name: "收起实时脉冲" });
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(toggle).toHaveAttribute("aria-controls", "radar-pulse-items");
    expect(within(pulse).getAllByRole("listitem")).toHaveLength(2);

    await user.click(toggle);

    expect(within(pulse).getByRole("button", { name: "展开实时脉冲" })).toHaveAttribute("aria-expanded", "false");
    expect(within(pulse).queryAllByRole("listitem")).toHaveLength(0);
  });

  it("does not request details, evidence, or conflicts before an item is selected", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const fetchSpy = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));
    renderWorkbench(<RadarPage />);

    await findRadarCards();
    const requestedUrls = fetchSpy.mock.calls.map(([input]) => (input as Request).url);
    expect(requestedUrls).toHaveLength(1);
    expect(requestedUrls.some((url) => /\/intelligence\/(?:content|event)\/|\/evidence|\/conflicts/.test(url))).toBe(false);
  });

  it("opens the shared detail dialog from a pulse item and restores pulse focus after close", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({ ...radarItems[1], fields: {} }), { status: 200, headers: { "content-type": "application/json" } });
    });
    const user = userEvent.setup();
    renderWorkbench(<RadarPage />);

    const pulse = await screen.findByRole("complementary", { name: "实时脉冲" });
    const pulseTrigger = within(pulse).getByRole("button", { name: /行业例行更新/ });
    await user.click(pulseTrigger);
    expect(await screen.findByRole("dialog")).toHaveTextContent(radarItems[1].title);
    await user.click(screen.getByRole("button", { name: "关闭详情" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(pulseTrigger).toHaveFocus());
  });

  it("keeps the latest-eight pulse unchanged when filters empty the card area", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } }));
    renderWorkbench(<RadarPage />);

    await findRadarCards();
    const pulse = screen.getByRole("complementary", { name: "实时脉冲" });
    const pulseTitles = within(pulse).getAllByRole("listitem").map((item) => item.textContent);
    fireEvent.change(screen.getByLabelText("推荐强度"), { target: { value: "100" } });

    expect(await screen.findByRole("heading", { name: "当前筛选无结果" })).toBeVisible();
    expect(screen.getByRole("complementary", { name: "实时脉冲" })).toBe(pulse);
    expect(within(pulse).getAllByRole("listitem").map((item) => item.textContent)).toEqual(pulseTitles);
  });

  it("renders an accessible drawer with safe source links and private score suppression", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({
        ...radarItems[0],
        fields: { source_url: "javascript:alert(1)", profile_url: "https://example.com/story" },
      }), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<RadarPage />);
    await userEvent.click(within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ }));
    const dialog = await screen.findByRole("dialog", { name: radarItems[0].title });
    expect(dialog).toHaveTextContent("keyword_title");
    expect(dialog).toHaveTextContent("25.00");
    expect(dialog).toHaveTextContent("AI、供应链");
    expect(dialog).toHaveTextContent("rss、trendradar");
    expect(dialog).not.toHaveTextContent("[object Object]");
    expect(dialog).not.toHaveTextContent("must-not-render");
    expect(dialog).toHaveTextContent("风险预警");
    expect(dialog).toHaveTextContent("推荐分 91");
    expect(dialog.querySelector('time[datetime="2026-07-20T04:00:00Z"]')).toBeVisible();
    expect(screen.getByRole("link", { name: "打开主来源" })).toHaveAttribute("href", "https://example.com/story");
    expect(screen.getByRole("link", { name: "打开主来源" })).toHaveAttribute("rel", "noreferrer noopener");
    expect(screen.getByRole("link", { name: "打开主来源" })).toHaveTextContent("example.com");
    expect(screen.queryByText("javascript:alert(1)")).not.toBeInTheDocument();
  });

  it("portals the dialog outside inert background content and contains programmatic focus", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({ ...radarItems[0], fields: {} }), { status: 200, headers: { "content-type": "application/json" } });
    });
    const user = userEvent.setup();
    renderWorkbench(<AppRoutes />);
    const appHeader = document.querySelector<HTMLElement>(".app-header")!;
    const workspace = document.querySelector<HTMLElement>(".workspace")!;
    appHeader.setAttribute("inert", "");
    const row = within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ });

    await user.click(row);

    const dialog = await screen.findByRole("dialog");
    const closeButton = screen.getByRole("button", { name: "关闭详情" });
    expect(dialog.closest(".workspace")).toBeNull();
    expect(appHeader).toHaveAttribute("inert");
    expect(workspace).toHaveAttribute("inert");
    screen.getByRole("link", { name: "时间线" }).focus();
    await waitFor(() => expect(closeButton).toHaveFocus());

    await user.click(screen.getByTestId("entity-modal-backdrop"));

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(appHeader).toHaveAttribute("inert");
    expect(workspace).not.toHaveAttribute("inert");
    expect(row).toHaveFocus();
  });

  it("reports API failures without presenting success", async () => {
    localStorage.setItem(
      WORKBENCH_SETTINGS_KEY,
      JSON.stringify({ workspaceId, profileDraftId }),
    );
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ detail: "database unavailable" }), { status: 503, headers: { "content-type": "application/json" } }),
    );
    renderWorkbench(<RadarPage />);
    await waitFor(() =>
      expect(screen.getByRole("alert")).toHaveTextContent("无法加载今日雷达"),
    );
    expect(screen.queryByText("已完成")).not.toBeInTheDocument();
  });

  it("renders loading, backend empty, and filtered empty states", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    let resolveRadar!: (response: Response) => void;
    vi.spyOn(globalThis, "fetch").mockReturnValue(new Promise((resolve) => { resolveRadar = resolve; }));
    const view = renderWorkbench(<RadarPage />);
    expect(screen.getByText("正在读取本地情报...")).toBeVisible();
    resolveRadar(new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } }));
    expect(await screen.findByRole("heading", { name: "暂无今日情报" })).toBeVisible();
    view.unmount();
  });

  it("sorts equal input deterministically by score then entity id", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const reversed = [radarItems[1], radarItems[0]];
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(reversed), { status: 200, headers: { "content-type": "application/json" } }));
    renderWorkbench(<RadarPage />);
    const rows = within(await findRadarCards()).getAllByRole("button", { name: /供应链出现新的结构性信号|行业例行更新/ });
    expect(rows[0]).toHaveTextContent("供应链出现新的结构性信号");
  });

  it("keeps successful detail data when evidence is unavailable", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const requestedUrls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = (input as Request).url;
      requestedUrls.push(url);
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.endsWith("/evidence?workspace_id=" + workspaceId)) return new Response(JSON.stringify({ detail: "temporarily unavailable" }), { status: 503, headers: { "content-type": "application/json" } });
      if (url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({ ...radarItems[0], fields: { public_note: "visible", raw_payload_body: "must-not-render" } }), { status: 200, headers: { "content-type": "application/json" } });
    });
    renderWorkbench(<RadarPage />);
    await userEvent.click(within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ }));
    expect(await screen.findByText("部分详情暂不可用，已保留成功返回的数据。")).toBeVisible();
    expect(screen.queryByText("must-not-render")).not.toBeInTheDocument();
    expect(requestedUrls.some((url) => url.includes(`workspace_id=${workspaceId}`) && url.includes(`profile_draft_id=${profileDraftId}`))).toBe(true);
    expect(requestedUrls.filter((url) => url.includes("/evidence") || url.includes("/conflicts")).every((url) => url.includes(`workspace_id=${workspaceId}`))).toBe(true);
  });

  it("reuses the feedback idempotency key and disables concurrent actions", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    const bodies: Array<{ idempotency_key: string; workspace_id: string; profile_draft_id: string }> = [];
    let resolveFirstPost!: (response: Response) => void;
    const firstPost = new Promise<Response>((resolve) => { resolveFirstPost = resolve; });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") {
        bodies.push((await request.clone().json()) as { idempotency_key: string; workspace_id: string; profile_draft_id: string });
        const response = new Response(JSON.stringify({ operation_id: "00000000-0000-4000-8000-000000000099", created: bodies.length === 1, feedback_state: ["saved"], score: "91.00", score_components: {}, output_location: "feedback://99" }), { status: 200, headers: { "content-type": "application/json" } });
        return bodies.length === 1 ? firstPost : response;
      }
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({ ...radarItems[0], fields: {} }), { status: 200, headers: { "content-type": "application/json" } });
    });
    renderWorkbench(<RadarPage />);
    await userEvent.click(within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ }));
    const saveButton = await screen.findByRole("button", { name: "保存素材" });
    await userEvent.click(saveButton);
    expect(saveButton).toBeDisabled();
    expect(screen.getByRole("button", { name: "标记相关" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "忽略" })).toBeDisabled();
    resolveFirstPost(new Response(JSON.stringify({ operation_id: "00000000-0000-4000-8000-000000000099", created: true, feedback_state: ["saved"], score: "91.00", score_components: {}, output_location: "feedback://99" }), { status: 200, headers: { "content-type": "application/json" } }));
    expect(await screen.findByText("feedback://99")).toBeVisible();
    await waitFor(() => expect(saveButton).toBeEnabled());
    await userEvent.click(saveButton);
    await waitFor(() => expect(bodies).toHaveLength(2));
    expect(bodies[1].idempotency_key).toBe(bodies[0].idempotency_key);
    expect(bodies[0]).toMatchObject({ workspace_id: workspaceId, profile_draft_id: profileDraftId });
  });

  it("updates entity detail fields immediately after feedback and preserves them in full analysis", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    let feedbackApplied = false;
    const updatedScoreComponents = {
      feedback_adjustment: { score: "6.00", action: "relevant" },
      total: { score: "97.00" },
    };
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") {
        feedbackApplied = true;
        return new Response(JSON.stringify({
          operation_id: "00000000-0000-4000-8000-000000000099",
          created: true,
          feedback_state: ["relevant"],
          score: "97.00",
          score_components: updatedScoreComponents,
          output_location: "feedback://updated-detail",
        }), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/intelligence/radar")) {
        const items = feedbackApplied ? [{ ...radarItems[0], score: "97.00", score_components: updatedScoreComponents, feedback_state: ["relevant"] }, radarItems[1]] : radarItems;
        return new Response(JSON.stringify(items), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      const detail = feedbackApplied
        ? { ...radarItems[0], score: "97.00", score_components: updatedScoreComponents, feedback_state: ["relevant"], fields: {} }
        : { ...radarItems[0], fields: {} };
      return new Response(JSON.stringify(detail), { status: 200, headers: { "content-type": "application/json" } });
    });
    const user = userEvent.setup();
    renderWorkbench(<AppRoutes />);
    await user.click(within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ }));
    expect(await screen.findByText("推荐分 91")).toBeVisible();

    await user.click(screen.getByRole("button", { name: "标记相关" }));

    expect(await screen.findByText("推荐分 97")).toBeVisible();
    expect(screen.getByText("feedback_adjustment")).toBeVisible();
    expect(screen.getByText("action: relevant")).toBeVisible();
    await user.click(screen.getByRole("link", { name: "完整分析" }));
    expect(await screen.findByRole("heading", { name: radarItems[0].title })).toBeVisible();
    expect(screen.getByText("推荐分 97")).toBeVisible();
    expect(screen.getByText("feedback_adjustment")).toBeVisible();
    expect(screen.queryByText("推荐分 91")).not.toBeInTheDocument();
  });

  it("updates the selected radar fallback after feedback when detail data is unavailable", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    let feedbackApplied = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") {
        feedbackApplied = true;
        return new Response(JSON.stringify({
          operation_id: "00000000-0000-4000-8000-000000000099",
          created: true,
          feedback_state: ["relevant"],
          score: "97.00",
          score_components: { feedback_adjustment: { score: "6.00" } },
          output_location: "feedback://fallback-updated",
        }), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/intelligence/radar")) {
        const items = feedbackApplied
          ? [{ ...radarItems[0], score: "97.00", feedback_state: ["relevant"] }, radarItems[1]]
          : radarItems;
        return new Response(JSON.stringify(items), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/evidence") || url.includes("/conflicts")) {
        return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      }
      return new Response(JSON.stringify({ detail: "temporarily unavailable" }), { status: 503, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<RadarPage />);
    await userEvent.click(within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ }));
    expect(await screen.findByText("推荐分 91")).toBeVisible();
    const feedbackButton = screen.getByRole("button", { name: "标记相关" });
    await userEvent.click(feedbackButton);

    expect(await screen.findByText("推荐分 97")).toBeVisible();
    expect(screen.queryByText("推荐分 91")).not.toBeInTheDocument();
    await waitFor(() => expect(feedbackButton).toHaveFocus());
  });

  it("restores focus to the same entity after feedback moves it across card regions", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    let feedbackApplied = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") {
        feedbackApplied = true;
        return new Response(JSON.stringify({
          operation_id: "00000000-0000-4000-8000-000000000099",
          created: true,
          feedback_state: ["relevant"],
          score: "99.00",
          score_components: {},
          output_location: "feedback://reordered",
        }), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/intelligence/radar")) {
        const items = feedbackApplied
          ? [radarItems[0], { ...radarItems[1], score: "99.00", feedback_state: ["relevant"] }]
          : radarItems;
        return new Response(JSON.stringify(items), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/evidence") || url.includes("/conflicts")) {
        return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      }
      const detail = feedbackApplied ? { ...radarItems[1], score: "99.00", fields: {} } : { ...radarItems[1], fields: {} };
      return new Response(JSON.stringify(detail), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<RadarPage />);
    const originalTrigger = within(await findRadarCards()).getByRole("button", { name: /行业例行更新/ });
    await userEvent.click(originalTrigger);
    await screen.findByRole("dialog");
    await userEvent.click(screen.getByRole("button", { name: "标记相关" }));
    expect(await screen.findByText("推荐分 99")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "关闭详情" }));

    const currentTrigger = within(await findRadarCards()).getByRole("button", { name: /行业例行更新/ });
    expect(currentTrigger).not.toBe(originalTrigger);
    await waitFor(() => expect(currentTrigger).toHaveFocus());
  });

  it("restores focus by entity key when the featured card is reused after demotion", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    let feedbackApplied = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") {
        feedbackApplied = true;
        return new Response(JSON.stringify({
          operation_id: "00000000-0000-4000-8000-000000000099",
          created: true,
          feedback_state: ["dismissed"],
          score: "30.00",
          score_components: {},
          output_location: "feedback://demoted",
        }), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/intelligence/radar")) {
        const items = feedbackApplied
          ? [{ ...radarItems[0], score: "30.00", feedback_state: ["dismissed"] }, radarItems[1]]
          : radarItems;
        return new Response(JSON.stringify(items), { status: 200, headers: { "content-type": "application/json" } });
      }
      if (url.includes("/evidence") || url.includes("/conflicts")) {
        return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      }
      const detail = feedbackApplied ? { ...radarItems[0], score: "30.00", fields: {} } : { ...radarItems[0], fields: {} };
      return new Response(JSON.stringify(detail), { status: 200, headers: { "content-type": "application/json" } });
    });

    renderWorkbench(<RadarPage />);
    const originalTrigger = within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ });
    await userEvent.click(originalTrigger);
    await screen.findByRole("dialog");
    await userEvent.click(screen.getByRole("button", { name: "忽略" }));
    expect(await screen.findByText("推荐分 30")).toBeVisible();
    await userEvent.click(screen.getByRole("button", { name: "关闭详情" }));

    const currentTrigger = within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ });
    expect(currentTrigger).not.toBe(originalTrigger);
    await waitFor(() => expect(currentTrigger).toHaveFocus());
    expect(originalTrigger).not.toHaveFocus();
  });

  it("shows feedback failure and restores focus after closing the dialog", async () => {
    localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId, profileDraftId }));
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const request = input as Request;
      const url = request.url;
      if (request.method === "POST") return new Response(JSON.stringify({ detail: "conflict" }), { status: 409, headers: { "content-type": "application/json" } });
      if (url.includes("/intelligence/radar")) return new Response(JSON.stringify(radarItems), { status: 200, headers: { "content-type": "application/json" } });
      if (url.includes("/evidence") || url.includes("/conflicts")) return new Response(JSON.stringify([]), { status: 200, headers: { "content-type": "application/json" } });
      return new Response(JSON.stringify({ ...radarItems[0], fields: {} }), { status: 200, headers: { "content-type": "application/json" } });
    });
    renderWorkbench(<RadarPage />);
    const row = within(await findRadarCards()).getByRole("button", { name: /供应链出现新的结构性信号/ });
    await userEvent.click(row);
    const dialog = await screen.findByRole("dialog");
    expect(screen.getByRole("button", { name: "关闭详情" })).toHaveFocus();
    await userEvent.click(screen.getByRole("button", { name: "保存素材" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("反馈提交失败");
    dialog.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await waitFor(() => expect(row).toHaveFocus());
  });
});
