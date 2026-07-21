export const WORKBENCH_SETTINGS_KEY = "pir.workbench.settings.v1";

export type WorkbenchSettings = {
  workspaceId: string;
  profileDraftId: string;
  knowledgeSourceId?: string;
  platformSourceId?: string;
  rssSourceIds?: string[];
  theme: "system" | "light" | "dark";
  radarDensity: "comfortable" | "compact";
  radarSort: "recommended" | "latest";
  radarMinScore: number;
};

export const DEFAULT_WORKBENCH_SETTINGS: WorkbenchSettings = {
  workspaceId: "",
  profileDraftId: "",
  theme: "system",
  radarDensity: "comfortable",
  radarSort: "recommended",
  radarMinScore: 0,
};

export const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export function readSettings(): WorkbenchSettings {
  try {
    const raw = localStorage.getItem(WORKBENCH_SETTINGS_KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    if (!parsed || typeof parsed !== "object") return DEFAULT_WORKBENCH_SETTINGS;
    const values = parsed as Record<string, unknown>;
    const rssSourceIds = Array.isArray(values.rssSourceIds)
      ? values.rssSourceIds.filter((value): value is string => typeof value === "string")
      : undefined;
    return {
      ...DEFAULT_WORKBENCH_SETTINGS,
      workspaceId: typeof values.workspaceId === "string" ? values.workspaceId : "",
      profileDraftId: typeof values.profileDraftId === "string" ? values.profileDraftId : "",
      knowledgeSourceId: typeof values.knowledgeSourceId === "string" ? values.knowledgeSourceId : undefined,
      platformSourceId: typeof values.platformSourceId === "string" ? values.platformSourceId : undefined,
      ...(rssSourceIds === undefined ? {} : { rssSourceIds }),
      theme: values.theme === "light" || values.theme === "dark" ? values.theme : "system",
      radarDensity: values.radarDensity === "compact" ? "compact" : "comfortable",
      radarSort: values.radarSort === "latest" ? "latest" : "recommended",
      radarMinScore: typeof values.radarMinScore === "number" && Number.isFinite(values.radarMinScore)
        ? Math.min(100, Math.max(0, values.radarMinScore))
        : 0,
    };
  } catch {
    return DEFAULT_WORKBENCH_SETTINGS;
  }
}

export function hasRadarSettings(settings: WorkbenchSettings) {
  return UUID_PATTERN.test(settings.workspaceId) && UUID_PATTERN.test(settings.profileDraftId);
}
