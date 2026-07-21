import type { BrowserContext, Route } from "@playwright/test";

import type { components } from "../../src/api/schema";

export const ids = {
  workspace: "00000000-0000-4000-8000-000000000001",
  profile: "00000000-0000-4000-8000-000000000002",
  source: "00000000-0000-4000-8000-000000000003",
  entity: "00000000-0000-4000-8000-000000000010",
  riskEntity: "00000000-0000-4000-8000-000000000011",
  savedIdeaEntity: "00000000-0000-4000-8000-000000000012",
  accountEntity: "00000000-0000-4000-8000-000000000013",
  eventEntity: "00000000-0000-4000-8000-000000000014",
  tiedEarlierEntity: "00000000-0000-4000-8000-000000000015",
  tiedLaterEntity: "00000000-0000-4000-8000-000000000016",
  noSummaryEntity: "00000000-0000-4000-8000-000000000017",
  longTitleEntity: "00000000-0000-4000-8000-000000000018",
  partialEntity: "00000000-0000-4000-8000-000000000019",
  evidence: "00000000-0000-4000-8000-000000000011",
  conflict: "00000000-0000-4000-8000-000000000012",
  operation: "00000000-0000-4000-8000-000000000013",
  job: "00000000-0000-4000-8000-000000000014",
  toolCall: "00000000-0000-4000-8000-000000000015",
} as const;

const radar = [{
  entity_kind: "content",
  entity_id: ids.entity,
  title: "供应链出现新的结构性信号",
  summary: "多来源信号在本周形成一致趋势。",
  score: "96.00",
  score_components: {
    keyword_title: { score: "25.00", matches: ["AI", "供应链"] },
    source_diversity: { score: "10.00", providers: ["rss", "trendradar"] },
    recency: { score: "10.00", last_seen_at: "2026-07-20T04:00:00+00:00" },
    total: { score: "96.00" },
  },
  provenance_count: 3,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T09:30:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.riskEntity,
  title: "高优先级供应风险需要复核",
  summary: "两个来源对发布日期给出不同结论。",
  score: "95.00",
  score_components: { total: { score: "95.00" } },
  provenance_count: 2,
  conflict_count: 2,
  feedback_state: [],
  last_seen_at: "2026-07-20T09:15:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.savedIdeaEntity,
  title: "社区正在讨论新的创作工作流",
  summary: "适合整理为下一轮内容实验。",
  score: "76.00",
  score_components: { total: { score: "76.00" } },
  provenance_count: 2,
  conflict_count: 0,
  feedback_state: ["saved"],
  last_seen_at: "2026-07-20T08:45:00Z",
}, {
  entity_kind: "account",
  entity_id: ids.accountEntity,
  title: "重点账号发布了新的系列主题",
  summary: "账号动态与当前关键词高度相关。",
  score: "74.00",
  score_components: { total: { score: "74.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T08:15:00Z",
}, {
  entity_kind: "event",
  entity_id: ids.eventEntity,
  title: "行业例行更新",
  summary: "低于九十分阈值的对照实体。",
  score: "67.00",
  score_components: { total: { score: "67.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T07:45:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.tiedEarlierEntity,
  title: "并列推荐的较早信号",
  summary: "用于验证同分排序的时间次序。",
  score: "88.00",
  score_components: { total: { score: "88.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T06:00:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.tiedLaterEntity,
  title: "并列推荐的较晚信号",
  summary: "同分时应优先显示较晚观测。",
  score: "88.00",
  score_components: { total: { score: "88.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T06:30:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.noSummaryEntity,
  title: "缺少摘要但仍可追溯的线索",
  summary: null,
  score: "83.00",
  score_components: { total: { score: "83.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T05:30:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.longTitleEntity,
  title: "这是一条用于验证窄屏断行与卡片布局不会水平溢出的超长情报标题其中包含多个连续的主题关键词和需要保持可读性的补充说明",
  summary: "长标题应保持完整可读，不覆盖卡片中的分类、时间或来源统计。",
  score: "82.00",
  score_components: { total: { score: "82.00" } },
  provenance_count: 3,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T05:00:00Z",
}, {
  entity_kind: "content",
  entity_id: ids.partialEntity,
  title: "部分详情不可用且来源地址无效",
  summary: "用于验证详情降级和安全来源回退。",
  score: "70.00",
  score_components: { total: { score: "70.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T04:30:00Z",
}] satisfies components["schemas"]["RadarItemResponse"][];

export function expectedRadarHeader(now = new Date()) {
  const todayAdded = radar.filter((item) => {
    const observed = new Date(item.last_seen_at);
    return observed.getFullYear() === now.getFullYear()
      && observed.getMonth() === now.getMonth()
      && observed.getDate() === now.getDate();
  }).length;
  return {
    localDate: new Intl.DateTimeFormat("zh-CN", { year: "numeric", month: "long", day: "numeric" }).format(now),
    todayAdded,
    highRelevance: radar.filter((item) => Number(item.score) >= 90).length,
    pendingTracking: radar.filter((item) => item.feedback_state.length === 0).length,
  };
}

const detailFields: Record<string, Record<string, unknown>> = {
  [ids.entity]: { source_url: "https://example.test/reports/supply-chain?source=fixture" },
  [ids.partialEntity]: { source_url: "javascript:alert('invalid-fixture-url')" },
};

const json = (route: Route, body: unknown, status = 200) => route.fulfill({
  status,
  contentType: "application/json",
  body: JSON.stringify(body),
});

const allowedFrontendResourceTypes = new Set([
  "document",
  "stylesheet",
  "script",
  "image",
  "font",
  "media",
  "manifest",
]);

export async function installApiFixture(
  context: BrowserContext,
  options: { setup?: "ready" | "empty" } = {},
) {
  const requests: Array<{ method: string; path: string; body: unknown }> = [];
  const blockedRequests: string[] = [];
  const escapedRequests: string[] = [];
  let frontendOrigin: string | undefined;
  let feedbackState: string[] = [];
  let setupReady = options.setup !== "empty";
  await context.route("**/*", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    if (!frontendOrigin && request.isNavigationRequest() && request.resourceType() === "document" && url.hostname === "127.0.0.1") frontendOrigin = url.origin;
    if (!frontendOrigin || url.origin !== frontendOrigin) {
      blockedRequests.push(url.toString());
      return route.abort();
    }
    if (!url.pathname.startsWith("/api/")) {
      if (allowedFrontendResourceTypes.has(request.resourceType())) return route.continue();
      escapedRequests.push(url.toString());
      return route.abort();
    }
    const body = request.method() === "POST" ? request.postDataJSON() : null;
    requests.push({ method: request.method(), path: `${url.pathname}${url.search}`, body });

    if (url.pathname === "/api/v1/setup/catalog") return json(route, [
      { key: "world", name: "BBC World", category: "国际新闻", url: "https://feeds.example.test/world.xml", language: "en", enabled_by_default: false },
      { key: "technology", name: "TechCrunch", category: "科技", url: "https://feeds.example.test/technology.xml", language: "en", enabled_by_default: false },
      { key: "ai-development", name: "Hacker News", category: "AI 与开发", url: "https://feeds.example.test/ai.xml", language: "en", enabled_by_default: false },
    ] satisfies components["schemas"]["FreeFeedResponse"][]);
    if (url.pathname === "/api/v1/setup/state") return json(route, {
      api_version: "0.1.0",
      database_revision: "0007_intelligence_resolution",
      paid_providers_enabled: false,
      ready: setupReady,
      workspaces: setupReady ? [{
        id: ids.workspace,
        name: "我的内容雷达",
        industry: "内容科技",
        profile_draft_id: ids.profile,
        knowledge_sources: [{ id: ids.source, kind: "markdown_file", name: "profile.md", enabled: true }],
        rss_sources: [{ id: ids.source, kind: "rss", name: "BBC World", enabled: true }],
        platform_sources: [{ id: ids.source, kind: "fixture", name: "tiktok", enabled: true }],
        ready: true,
        needs_profile: false,
        needs_sources: false,
      }] : [],
    } satisfies components["schemas"]["SetupStateResponse"]);
    if (url.pathname === "/api/v1/setup/bootstrap") {
      setupReady = true;
      return json(route, {
        workspace_id: ids.workspace,
        knowledge_source_id: ids.source,
        profile_draft_id: ids.profile,
        rss_source_ids: [ids.source],
        completed_stages: ["workspace", "knowledge", "profile", "sources"],
        indexed_count: 1,
        unchanged_count: 0,
        missing_count: 0,
        unreadable_count: 0,
        warnings: [],
        ready: true,
      } satisfies components["schemas"]["BootstrapResponse"]);
    }
    if (url.pathname === "/api/v1/health") return json(route, { application: "ok", database: "ok", status: "ok" } satisfies components["schemas"]["HealthResponse"]);
    if (url.pathname === "/api/v1/trends/free-feeds/fetch") return json(route, {
      operation_id: ids.job,
      status: "partially_succeeded",
      sources: [
        {
          source_id: ids.source,
          name: "BBC World",
          status: "succeeded",
          inserted_count: 1,
          duplicate_count: 0,
          warning_count: 0,
        },
        {
          source_id: ids.operation,
          name: "TechCrunch",
          status: "failed",
          inserted_count: 0,
          duplicate_count: 0,
          warning_count: 0,
          error_code: "timeout",
        },
      ],
    } satisfies components["schemas"]["FreeFeedFetchResponse"]);
    if (url.pathname === "/api/v1/intelligence/radar") return json(route, radar.map((item) => item.entity_id === ids.entity ? { ...item, feedback_state: feedbackState } : item));
    if (url.pathname.endsWith(`/${ids.partialEntity}/evidence`)) return json(route, { detail: "Fixture detail endpoint unavailable" }, 503);
    if (url.pathname.endsWith(`/${ids.entity}/evidence`)) return json(route, [{ id: ids.evidence, raw_payload_id: ids.operation, provider: "local-fixture", source_external_id: "source-001", candidate_kind: "content", field_values: { title: "verified" }, observed_at: "2026-07-20T03:00:00Z" }] satisfies components["schemas"]["EvidenceResponse"][]);
    if (url.pathname.endsWith(`/${ids.riskEntity}/conflicts`)) return json(route, [{ id: ids.conflict, field_name: "published_at", values: [{ provider: "a" }, { provider: "b" }], detected_at: "2026-07-20T03:30:00Z", resolved_at: null }] satisfies components["schemas"]["ConflictResponse"][]);
    if (url.pathname.includes("/intelligence/") && (url.pathname.endsWith("/evidence") || url.pathname.endsWith("/conflicts"))) return json(route, []);
    if (url.pathname.endsWith(`/${ids.entity}/feedback`)) {
      const action = body && typeof body === "object" && "action" in body && typeof body.action === "string" ? body.action : "saved";
      feedbackState = [action];
      return json(route, { operation_id: ids.operation, created: true, feedback_state: feedbackState, score: "91.00", score_components: radar[0].score_components, output_location: `feedback://${ids.operation}` } satisfies components["schemas"]["FeedbackResponse"]);
    }
    const detailItem = radar.find((item) => url.pathname.endsWith(`/${item.entity_id}`));
    if (detailItem) return json(route, { ...detailItem, feedback_state: detailItem.entity_id === ids.entity ? feedbackState : detailItem.feedback_state, fields: detailFields[detailItem.entity_id] ?? { public_note: "可公开验证" } } satisfies components["schemas"]["EntityDetailResponse"]);
    if (url.pathname.endsWith(`/knowledge/sources/${ids.source}/status`)) return json(route, { source_id: ids.source, workspace_id: ids.workspace, root_path: "/knowledge", source_kind: "markdown_directory", enabled: true, documents: [{ relative_path: "notes/radar.md", absolute_path: "/knowledge/notes/radar.md", status: "indexed", content_hash: "fixture", byte_size: 128, modified_at: "2026-07-20T02:00:00Z", indexed_at: "2026-07-20T02:05:00Z" }] } satisfies components["schemas"]["KnowledgeSourceStatusResponse"]);
    if (url.pathname === "/api/v1/operations/health") return json(route, { status: "degraded", scheduler: "in_process", storage: "sqlite", expired_running_leases: 1, jobs_by_status: { partially_succeeded: 1 } } satisfies components["schemas"]["OperationsHealthResponse"]);
    if (url.pathname === "/api/v1/operations/jobs") return json(route, [{ id: ids.job, workspace_id: ids.workspace, job_type: "radar_refresh", status: "partially_succeeded", scheduled_for: null, attempt_count: 2, lease_expires_at: null, progress: { completed: 8, total: 10 }, result_summary: { output_location: `job://${ids.job}` }, error_code: "provider_partial_with_a_deliberately_long_but_wrappable_error_code", created_at: "2026-07-20T01:00:00Z", updated_at: "2026-07-20T02:00:00Z" }] satisfies components["schemas"]["JobResponse"][]);
    if (url.pathname === "/api/v1/governance/providers/health") return json(route, [{ provider: "local-fixture", enabled: true, status: "healthy", checked_at: "2026-07-20T03:00:00Z" }] satisfies components["schemas"]["ProviderHealthResponse"][]);
    if (url.pathname === "/api/v1/governance/capabilities") return json(route, [{ provider: "local-fixture", platform: "tiktok", capability: "content_search", tool_id: "fixture.search", enabled: true, requires_credentials: false, estimated_cost_amount: "0.00125000", estimated_cost_unit: "USD" }] satisfies components["schemas"]["CapabilityResponse"][]);
    if (url.pathname.endsWith(`/workspaces/${ids.workspace}/budget`)) return json(route, { workspace_id: ids.workspace, policies: [{ period: "day", limit_amount: "2.00000000", unit: "USD", enabled: true }], reserved_by_unit: { USD: "0.12500000" }, settled_by_unit: { USD: "0.50000000" }, released_by_unit: { USD: "0.00000000" } } satisfies components["schemas"]["BudgetSummaryResponse"]);
    if (url.pathname === "/api/v1/governance/tool-calls") return json(route, [{ id: ids.toolCall, workspace_id: ids.workspace, provider: "local-fixture", platform: "tiktok", capability: "content_search", tool_id: "fixture.search", status: "failed", requested_at: "2026-07-20T01:00:00Z", completed_at: "2026-07-20T01:00:01Z", provider_request_id: null, parameter_keys: ["query"], result_count: null, retry_count: 2, latency_ms: 430, error_code: "fixture_provider_unavailable_with_a_deliberately_long_error_code" }] satisfies components["schemas"]["ToolCallHistoryResponse"][]);
    if (url.pathname === "/api/v1/platforms/sources") return json(route, [{ id: ids.source, workspace_id: ids.workspace, source_key: "fixture-tiktok", source_kind: "search", platform: "tiktok", provider: "local-fixture", capability: "content_search", enabled: true, created_at: "2026-07-20T01:00:00Z", updated_at: "2026-07-20T01:00:00Z" }] satisfies components["schemas"]["PlatformSourceResponse"][]);
    if (url.pathname.endsWith(`/platforms/sources/${ids.source}/observations`)) return json(route, [{ id: ids.evidence, source_id: ids.source, candidate_kind: "content", external_id: "video-001", observation_hash: "fixture-hash", candidate_json: {}, observed_at: "2026-07-20T02:00:00Z" }] satisfies components["schemas"]["PlatformObservationResponse"][]);
    if (url.pathname === "/api/v1/platforms/tikhub/health") return json(route, { provider: "tikhub", enabled: false, status: "unavailable", checked_at: null } satisfies components["schemas"]["ProviderHealthResponse"]);
    if (url.pathname.endsWith(`/platforms/sources/${ids.source}/fetch`)) return json(route, { operation_id: ids.operation, source_id: ids.source, status: "success", inserted_count: 0, duplicate_count: 0, warning_count: 0, output_location: `platform-fetch://${ids.operation}`, error_code: null } satisfies components["schemas"]["PlatformFetchResponse"]);
    return json(route, { detail: `Unhandled local fixture route: ${request.method()} ${url.pathname}` }, 501);
  });
  return {
    requests,
    blockedRequests,
    escapedRequests,
    get frontendOrigin() { return frontendOrigin; },
  };
}
