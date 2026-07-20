import type { Page, Route } from "@playwright/test";

import type { components } from "../../src/api/schema";

export const ids = {
  workspace: "00000000-0000-4000-8000-000000000001",
  profile: "00000000-0000-4000-8000-000000000002",
  source: "00000000-0000-4000-8000-000000000003",
  entity: "00000000-0000-4000-8000-000000000010",
  lowScoreEntity: "00000000-0000-4000-8000-000000000016",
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
  score: "91.00",
  score_components: {
    keyword_title: { score: "25.00", matches: ["AI", "供应链"] },
    source_diversity: { score: "10.00", providers: ["rss", "trendradar"] },
    recency: { score: "10.00", last_seen_at: "2026-07-20T04:00:00+00:00" },
    total: { score: "91.00" },
  },
  provenance_count: 3,
  conflict_count: 1,
  feedback_state: [],
  last_seen_at: "2026-07-20T04:00:00Z",
}, {
  entity_kind: "event",
  entity_id: ids.lowScoreEntity,
  title: "行业例行更新",
  summary: "低于九十分阈值的对照实体。",
  score: "42.00",
  score_components: { total: { score: "42.00" } },
  provenance_count: 1,
  conflict_count: 0,
  feedback_state: [],
  last_seen_at: "2026-07-20T03:00:00Z",
}] satisfies components["schemas"]["RadarItemResponse"][];

const json = (route: Route, body: unknown, status = 200) => route.fulfill({
  status,
  contentType: "application/json",
  body: JSON.stringify(body),
});

export async function installApiFixture(page: Page) {
  const requests: Array<{ method: string; path: string; body: unknown }> = [];
  let feedbackState: string[] = [];
  await page.route(/^http:\/\/127\.0\.0\.1:5173\/api\/.*/, async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const body = request.method() === "POST" ? request.postDataJSON() : null;
    requests.push({ method: request.method(), path: `${url.pathname}${url.search}`, body });

    if (url.pathname === "/api/v1/health") return json(route, { application: "ok", database: "ok", status: "ok" } satisfies components["schemas"]["HealthResponse"]);
    if (url.pathname === "/api/v1/intelligence/radar") return json(route, radar.map((item) => ({ ...item, feedback_state: feedbackState })));
    if (url.pathname.endsWith(`/${ids.entity}/evidence`)) return json(route, [{ id: ids.evidence, raw_payload_id: ids.operation, provider: "local-fixture", source_external_id: "source-001", candidate_kind: "content", field_values: { title: "verified" }, observed_at: "2026-07-20T03:00:00Z" }] satisfies components["schemas"]["EvidenceResponse"][]);
    if (url.pathname.endsWith(`/${ids.entity}/conflicts`)) return json(route, [{ id: ids.conflict, field_name: "published_at", values: [{ provider: "a" }, { provider: "b" }], detected_at: "2026-07-20T03:30:00Z", resolved_at: null }] satisfies components["schemas"]["ConflictResponse"][]);
    if (url.pathname.endsWith(`/${ids.entity}/feedback`)) {
      const action = body && typeof body === "object" && "action" in body && typeof body.action === "string" ? body.action : "saved";
      feedbackState = [action];
      return json(route, { operation_id: ids.operation, created: true, feedback_state: feedbackState, score: "91.00", score_components: radar[0].score_components, output_location: `feedback://${ids.operation}` } satisfies components["schemas"]["FeedbackResponse"]);
    }
    if (url.pathname.endsWith(`/${ids.entity}`)) return json(route, { ...radar[0], feedback_state: feedbackState, fields: { public_note: "可公开验证" } } satisfies components["schemas"]["EntityDetailResponse"]);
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
  return requests;
}
