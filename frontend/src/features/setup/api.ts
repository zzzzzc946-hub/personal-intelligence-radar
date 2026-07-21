import { apiClient } from "../../api/client";
import type { components } from "../../api/schema";

export type SetupState = components["schemas"]["SetupStateResponse"];
export type SetupWorkspace = components["schemas"]["WorkspaceSetupResponse"];
export type FreeFeed = components["schemas"]["FreeFeedResponse"];
export type BootstrapRequest = components["schemas"]["BootstrapRequest"];
export type BootstrapResult = components["schemas"]["BootstrapResponse"];

function failureMessage(error: unknown, fallback: string) {
  if (!error || typeof error !== "object") return fallback;
  const detail = (error as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object") {
    const record = detail as { failed_stage?: unknown; message?: unknown };
    const stage = typeof record.failed_stage === "string" ? record.failed_stage : "setup";
    const message = typeof record.message === "string" ? record.message : fallback;
    return `${stage}: ${message}`;
  }
  return fallback;
}

export async function getSetupState() {
  const { data, error } = await apiClient.GET("/api/v1/setup/state");
  if (error || !data) throw new Error(failureMessage(error, "无法读取本地配置"));
  return data;
}

export async function getSetupCatalog() {
  const { data, error } = await apiClient.GET("/api/v1/setup/catalog");
  if (error || !data) throw new Error(failureMessage(error, "无法读取免费来源目录"));
  return data;
}

export async function bootstrapSetup(body: BootstrapRequest) {
  const { data, error } = await apiClient.POST("/api/v1/setup/bootstrap", { body });
  if (error || !data) throw new Error(failureMessage(error, "创建本地雷达失败"));
  return data;
}
