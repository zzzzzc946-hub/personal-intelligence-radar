import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import type { components } from "../../api/schema";
import type { WorkbenchSettings } from "../settings/settings";
import { hasRadarSettings } from "../settings/settings";

export type RadarItem = components["schemas"]["RadarItemResponse"];
export type EntityKind = RadarItem["entity_kind"];
type FeedbackAction = components["schemas"]["FeedbackRequest"]["action"];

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

export function useEntityDetail(settings: WorkbenchSettings, item: RadarItem | null) {
  return useQuery({
    queryKey: ["entity", settings.workspaceId, settings.profileDraftId, item?.entity_kind, item?.entity_id],
    enabled: Boolean(item && hasRadarSettings(settings)),
    queryFn: async () => {
      if (!item) throw new Error("未选择情报实体");
      const path = { entity_kind: item.entity_kind, entity_id: item.entity_id };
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
      };
    },
  });
}

const feedbackKeys = new Map<string, string>();

export function useFeedback(settings: WorkbenchSettings, item: RadarItem | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (action: FeedbackAction) => {
      if (!item) throw new Error("未选择情报实体");
      const identity = `${settings.workspaceId}:${settings.profileDraftId}:${item.entity_kind}:${item.entity_id}:${action}`;
      let key = feedbackKeys.get(identity);
      if (!key) {
        key = crypto.randomUUID();
        feedbackKeys.set(identity, key);
      }
      const { data, error } = await apiClient.POST("/api/v1/intelligence/{entity_kind}/{entity_id}/feedback", {
        params: { path: { entity_kind: item.entity_kind, entity_id: item.entity_id } },
        body: { workspace_id: settings.workspaceId, profile_draft_id: settings.profileDraftId, idempotency_key: key, action },
      });
      if (error || !data) throw new Error("反馈提交失败");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["radar", settings.workspaceId, settings.profileDraftId] }),
  });
}
