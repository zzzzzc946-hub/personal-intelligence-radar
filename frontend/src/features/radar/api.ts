import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import type { components } from "../../api/schema";
import type { WorkbenchSettings } from "../settings/settings";
import { hasRadarSettings } from "../settings/settings";

export type RadarItem = components["schemas"]["RadarItemResponse"];
export type FreeFeedFetchResult = components["schemas"]["FreeFeedFetchResponse"];
export type EntityKind = RadarItem["entity_kind"];
export type EntityIdentity = Pick<RadarItem, "entity_kind" | "entity_id">;
export type EntityDetailData = {
  detail: components["schemas"]["EntityDetailResponse"] | null;
  evidence: components["schemas"]["EvidenceResponse"][];
  conflicts: components["schemas"]["ConflictResponse"][];
  partial: boolean;
};
type FeedbackAction = components["schemas"]["FeedbackRequest"]["action"];

export function safeCanonicalSourceUrl(fields: Record<string, unknown>): string | null {
  for (const key of ["source_url", "profile_url"] as const) {
    const value = fields[key];
    if (typeof value !== "string") continue;
    try {
      const url = new URL(value);
      if (url.protocol === "http:" || url.protocol === "https:") return url.toString();
    } catch {
      continue;
    }
  }
  return null;
}

export function useRadar(settings: WorkbenchSettings) {
  return useQuery({
    queryKey: ["radar", settings.workspaceId, settings.profileDraftId],
    enabled: hasRadarSettings(settings),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/intelligence/radar", {
        params: { query: { workspace_id: settings.workspaceId, profile_draft_id: settings.profileDraftId, limit: 100 } },
      });
      if (error || !data) throw new Error("无法加载今日雷达");
      return data;
    },
  });
}

export function useFreeFeedFetch(settings: WorkbenchSettings) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      if (!settings.workspaceId) throw new Error("尚未配置 Workspace");
      const { data, error } = await apiClient.POST("/api/v1/trends/free-feeds/fetch", {
        body: { workspace_id: settings.workspaceId, idempotency_key: crypto.randomUUID() },
      });
      if (error || !data) throw new Error("免费来源抓取失败");
      return data;
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({
        queryKey: ["radar", settings.workspaceId, settings.profileDraftId],
      });
    },
  });
}

export function useEntityDetail(settings: WorkbenchSettings, identity: EntityIdentity | null) {
  return useQuery({
    queryKey: ["entity", settings.workspaceId, settings.profileDraftId, identity?.entity_kind, identity?.entity_id],
    enabled: Boolean(identity && hasRadarSettings(settings)),
    queryFn: async () => {
      if (!identity) throw new Error("未选择情报实体");
      const path = { entity_kind: identity.entity_kind, entity_id: identity.entity_id };
      const [detailResult, evidenceResult, conflictsResult] = await Promise.allSettled([
        apiClient.GET("/api/v1/intelligence/{entity_kind}/{entity_id}", { params: { path, query: { workspace_id: settings.workspaceId, profile_draft_id: settings.profileDraftId } } }),
        apiClient.GET("/api/v1/intelligence/{entity_kind}/{entity_id}/evidence", { params: { path, query: { workspace_id: settings.workspaceId } } }),
        apiClient.GET("/api/v1/intelligence/{entity_kind}/{entity_id}/conflicts", { params: { path, query: { workspace_id: settings.workspaceId } } }),
      ]);
      const detail = detailResult.status === "fulfilled" ? detailResult.value.data : undefined;
      const evidence = evidenceResult.status === "fulfilled" ? evidenceResult.value.data : undefined;
      const conflicts = conflictsResult.status === "fulfilled" ? conflictsResult.value.data : undefined;
      if (!detail && !evidence && !conflicts) throw new Error("无法加载情报详情");
      return {
        detail: detail ?? null,
        evidence: evidence ?? [],
        conflicts: conflicts ?? [],
        partial: !detail || !evidence || !conflicts,
      } satisfies EntityDetailData;
    },
  });
}

const feedbackKeys = new Map<string, string>();

export function useFeedback(settings: WorkbenchSettings, identity: EntityIdentity | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (action: FeedbackAction) => {
      if (!identity) throw new Error("未选择情报实体");
      const feedbackIdentity = `${settings.workspaceId}:${settings.profileDraftId}:${identity.entity_kind}:${identity.entity_id}:${action}`;
      let key = feedbackKeys.get(feedbackIdentity);
      if (!key) {
        key = crypto.randomUUID();
        feedbackKeys.set(feedbackIdentity, key);
      }
      const { data, error } = await apiClient.POST("/api/v1/intelligence/{entity_kind}/{entity_id}/feedback", {
        params: { path: identity },
        body: { workspace_id: settings.workspaceId, profile_draft_id: settings.profileDraftId, idempotency_key: key, action },
      });
      if (error || !data) throw new Error("反馈提交失败");
      return data;
    },
    onSuccess: (response) => {
      if (!identity) return;
      const radarKey = ["radar", settings.workspaceId, settings.profileDraftId] as const;
      const entityKey = ["entity", settings.workspaceId, settings.profileDraftId, identity.entity_kind, identity.entity_id] as const;
      const feedbackFields = {
        feedback_state: response.feedback_state,
        score: response.score,
        score_components: response.score_components,
      };

      queryClient.setQueryData<RadarItem[]>(radarKey, (items) => items?.map((item) => (
        item.entity_kind === identity.entity_kind && item.entity_id === identity.entity_id
          ? { ...item, ...feedbackFields }
          : item
      )));
      queryClient.setQueryData<EntityDetailData>(entityKey, (current) => current?.detail
        ? { ...current, detail: { ...current.detail, ...feedbackFields } }
        : current);

      void queryClient.invalidateQueries({ queryKey: radarKey });
      void queryClient.invalidateQueries({ queryKey: entityKey, refetchType: "none" });
    },
  });
}
