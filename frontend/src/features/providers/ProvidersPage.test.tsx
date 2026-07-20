import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { ProvidersPage } from "./ProvidersPage";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

beforeEach(() => localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId: "00000000-0000-4000-8000-000000000001", profileDraftId: "00000000-0000-4000-8000-000000000002", platformSourceId: "00000000-0000-4000-8000-000000000003" })));

it("keeps Decimal costs as strings and exposes dry-run only", async () => {
  const fetchBodies: Array<Record<string, unknown>> = [];
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    const url = request.url;
    if (request.method === "POST") { fetchBodies.push((await request.clone().json()) as Record<string, unknown>); return json({ operation_id: "00000000-0000-4000-8000-000000000040", source_id: "00000000-0000-4000-8000-000000000003", status: "success", inserted_count: 0, duplicate_count: 0, warning_count: 0, output_location: "platform-fetch://40", error_code: null }); }
    if (url.endsWith("/providers/health")) return json([{ provider: "tikhub", enabled: true, status: "degraded", checked_at: "2026-07-20T02:00:00Z" }]);
    if (url.endsWith("/capabilities")) return json([{ provider: "tikhub", tool_id: null, platform: "douyin", capability: "search", estimated_cost_amount: "0.02000000", estimated_cost_unit: "usd", requires_credentials: true, enabled: true }]);
    if (url.includes("/budget")) return json({ workspace_id: "00000000-0000-4000-8000-000000000001", policies: [{ period: "day", limit_amount: "1.00000000", unit: "usd", enabled: true }], reserved_by_unit: { usd: "0.02000000" }, settled_by_unit: { usd: "0.01000000" }, released_by_unit: { usd: "0.00000000" } });
    if (url.includes("/tool-calls")) return json([{ id: "00000000-0000-4000-8000-000000000030", workspace_id: "00000000-0000-4000-8000-000000000001", provider: "tikhub", tool_id: null, platform: "douyin", capability: "search", status: "failed", requested_at: "2026-07-20T01:00:00Z", completed_at: "2026-07-20T01:01:00Z", parameter_keys: ["query"], retry_count: 1, latency_ms: 1000, result_count: null, provider_request_id: null, error_code: "provider_timeout" }]);
    if (url.includes("/platforms/sources?")) return json([]);
    if (url.includes("/observations?")) return json([]);
    if (url.endsWith("/platforms/tikhub/health")) return json({ provider: "tikhub", status: "degraded", enabled: true, checked_at: "2026-07-20T02:00:00Z", detail: "mock only" });
    throw new Error(`Unexpected request ${url}`);
  });
  renderWorkbench(<ProvidersPage />);
  expect((await screen.findAllByText("0.02000000 usd"))[0]).toBeVisible();
  expect(screen.getByText("provider_timeout")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "执行 dry-run" }));
  expect(await screen.findByText("platform-fetch://40")).toBeVisible();
  expect(fetchBodies).toHaveLength(1);
  expect(fetchBodies[0]).toMatchObject({ mode: "dry_run" });
  expect(fetchBodies[0]).not.toHaveProperty("live_permit");
  expect(screen.queryByText(/live/i)).not.toBeInTheDocument();
});

it("reports an aggregate failure when one governance request fails", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = (input as Request).url;
    if (url.endsWith("/capabilities")) return json({ detail: "unavailable" }, 503);
    if (url.endsWith("/providers/health")) return json([]);
    if (url.includes("/budget")) return json({ workspace_id: "00000000-0000-4000-8000-000000000001", policies: [], reserved_by_unit: {}, settled_by_unit: {}, released_by_unit: {} });
    if (url.includes("/tool-calls")) return json([]);
    if (url.includes("/platforms/sources?")) return json([]);
    if (url.includes("/observations?")) return json([]);
    if (url.endsWith("/platforms/tikhub/health")) return json({ provider: "tikhub", status: "unavailable", enabled: false, checked_at: null, detail: null });
    throw new Error(url);
  });
  renderWorkbench(<ProvidersPage />);
  expect(await screen.findByText("Provider 或费用状态加载失败。")).toBeVisible();
  await waitFor(() => expect(screen.getAllByText("失败").length).toBeGreaterThan(0));
});
