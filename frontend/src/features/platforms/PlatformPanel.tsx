import { useMutation, useQuery } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { StatusBadge } from "../../components/StatusBadge";
import type { WorkbenchSettings } from "../settings/settings";
import { UUID_PATTERN } from "../settings/settings";

export function PlatformPanel({ settings }: { settings: WorkbenchSettings }) {
  const sources = useQuery({
    queryKey: ["platform-sources", settings.workspaceId],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/platforms/sources", { params: { query: { workspace_id: settings.workspaceId } } });
      if (error || !data) throw new Error("平台来源加载失败");
      return data.filter((source) => source.workspace_id === settings.workspaceId);
    },
  });
  const tikhub = useQuery({
    queryKey: ["tikhub-health"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/platforms/tikhub/health");
      if (error || !data) throw new Error("TikHub 健康加载失败");
      return data;
    },
  });
  const sourceId = settings.platformSourceId ?? "";
  const observations = useQuery({
    queryKey: ["platform-observations", settings.workspaceId, sourceId],
    enabled: UUID_PATTERN.test(sourceId),
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/platforms/sources/{source_id}/observations", { params: { path: { source_id: sourceId }, query: { workspace_id: settings.workspaceId, limit: 100 } } });
      if (error || !data) throw new Error("平台观测加载失败");
      return data;
    },
  });
  const dryRun = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/v1/platforms/sources/{source_id}/fetch", { params: { path: { source_id: sourceId } }, body: { workspace_id: settings.workspaceId, idempotency_key: crypto.randomUUID(), mode: "dry_run" } });
      if (error || !data) throw new Error("dry-run 失败");
      return data;
    },
  });
  return (
    <section className="section-band"><div className="section-title"><div><span className="eyebrow">CONTENT PLATFORMS</span><h2>平台来源</h2></div>{tikhub.data ? <StatusBadge status={tikhub.data.status} /> : null}</div>
      <div className="button-row"><button onClick={() => dryRun.mutate()} disabled={!UUID_PATTERN.test(sourceId) || dryRun.isPending}>执行 dry-run</button></div>
      {sources.isError || tikhub.isError || observations.isError ? <p role="alert">平台状态加载失败。</p> : null}
      <div className="data-list">{(sources.data ?? []).map((source) => <article className="data-row platform-row" key={source.id}><strong>{source.platform}</strong><span>{source.provider} · {source.capability}</span><StatusBadge status={source.enabled ? "healthy" : "unavailable"} /></article>)}</div>
      {(observations.data ?? []).length ? <div className="data-table" aria-label="平台观测"><div className="table-head"><span>类型</span><span>外部 ID</span><span>观测时间</span></div>{observations.data?.map((observation) => <div className="table-row observation-row" key={observation.id}><strong>{observation.candidate_kind}</strong><span>{observation.external_id ?? "-"}</span><time>{new Date(observation.observed_at).toLocaleString("zh-CN")}</time></div>)}</div> : null}
      {dryRun.isPending ? <StatusBadge status="running" /> : null}{dryRun.isError ? <p role="alert">dry-run 失败。</p> : null}{dryRun.data ? <div className="operation-result"><StatusBadge status={dryRun.data.status} /><span>Operation {dryRun.data.operation_id}</span><code>{dryRun.data.output_location}</code></div> : null}
    </section>
  );
}
