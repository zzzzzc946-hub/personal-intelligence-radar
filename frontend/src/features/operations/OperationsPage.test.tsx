import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import { renderWorkbench } from "../../test/render";
import { WORKBENCH_SETTINGS_KEY } from "../settings/settings";
import { OperationsPage } from "./OperationsPage";

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });

beforeEach(() => {
  localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify({ workspaceId: "00000000-0000-4000-8000-000000000001", profileDraftId: "00000000-0000-4000-8000-000000000002" }));
});

it("reports health and backup failures without a success result", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const request = input as Request;
    if (request.method === "POST") return json({ detail: "backup unavailable" }, 503);
    if (request.url.endsWith("/operations/health")) return json({ detail: "scheduler unavailable" }, 503);
    if (request.url.includes("/operations/jobs")) return json([]);
    throw new Error(request.url);
  });
  renderWorkbench(<OperationsPage />);
  expect(await screen.findByText("运行状态加载失败。")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "创建备份" }));
  expect(await screen.findByText("备份失败，未生成输出。")).toBeVisible();
  expect(screen.queryByText("/backups/pir.db")).not.toBeInTheDocument();
});

it("shows partial job state, guarded output location, and backup result", async () => {
  vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url = (input as Request).url;
    if (url.endsWith("/operations/health")) return json({ status: "degraded", scheduler: "in_process", storage: "sqlite", jobs_by_status: { partially_succeeded: 1 }, expired_running_leases: 0 });
    if (url.includes("/operations/jobs")) return json([{ id: "00000000-0000-4000-8000-000000000020", workspace_id: "00000000-0000-4000-8000-000000000001", job_type: "radar_refresh", status: "partially_succeeded", scheduled_for: null, attempt_count: 2, lease_expires_at: null, progress: { completed: 8, total: 10 }, result_summary: { output_location: "sqlite://jobs/20", retry_reason: "must-not-render" }, error_code: "provider_partial", created_at: "2026-07-20T01:00:00Z", updated_at: "2026-07-20T02:00:00Z" }]);
    if (url.endsWith("/operations/backup")) return json({ output_location: "/backups/pir.db", checksum_sha256: "a".repeat(64), revision: "0011", size_bytes: 4096, table_counts: { jobs: 1 } });
    throw new Error(`Unexpected request ${url}`);
  });
  renderWorkbench(<OperationsPage />);
  expect(await screen.findByText("部分完成")).toBeVisible();
  expect(screen.getByText("sqlite://jobs/20")).toBeVisible();
  expect(screen.getByText(/2 次 · provider_partial/)).toBeVisible();
  expect(screen.queryByText("must-not-render")).not.toBeInTheDocument();
  await userEvent.click(screen.getByRole("button", { name: "创建备份" }));
  expect(await screen.findByText("/backups/pir.db")).toBeVisible();
  expect(screen.getByText("0011")).toBeVisible();
});
