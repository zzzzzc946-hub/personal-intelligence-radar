import { useMutation, useQuery } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { UUID_PATTERN } from "../settings/settings";

function outputLocation(summary: Record<string, unknown>) {
  return typeof summary.output_location === "string" ? summary.output_location : null;
}

export function OperationsPage() {
  const { settings } = useSettings();
  const configured = UUID_PATTERN.test(settings.workspaceId);
  const jobs = useQuery({
    queryKey: ["jobs", settings.workspaceId],
    enabled: configured,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/operations/jobs", { params: { query: { workspace_id: settings.workspaceId, limit: 100 } } });
      if (error || !data) throw new Error("任务列表加载失败");
      return data.filter((job) => job.workspace_id === settings.workspaceId);
    },
  });
  const health = useQuery({
    queryKey: ["operations-health"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/operations/health");
      if (error || !data) throw new Error("运行健康加载失败");
      return data;
    },
  });
  const backup = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/v1/operations/backup");
      if (error || !data) throw new Error("备份失败");
      return data;
    },
  });
  if (!configured) return <><PageHeader title="运行" /><EmptyState title="尚未配置 Workspace"><p>请先配置 Workspace ID。</p></EmptyState></>;
  return (
    <><PageHeader title="运行" actions={<StatusBadge status={health.isError ? "failure" : health.data?.status ?? "running"} />} />
      <div className="button-row action-bar"><button className="button-primary" onClick={() => backup.mutate()} disabled={backup.isPending}>创建备份</button></div>
      {jobs.isError || health.isError ? <p role="alert">运行状态加载失败。</p> : null}
      {health.data ? <section className="summary-band"><div><span>调度</span><strong>{health.data.scheduler}</strong></div><div><span>存储</span><strong>{health.data.storage}</strong></div><div><span>过期租约</span><strong>{health.data.expired_running_leases}</strong></div></section> : null}
      <div className="data-table" role="table" aria-label="任务运行"><div className="table-head" role="row"><span>任务</span><span>状态</span><span>进度</span><span>重试/错误</span><span>更新时间</span></div>{(jobs.data ?? []).map((job) => { const location = outputLocation(job.result_summary); return <div className="table-row jobs-row" role="row" key={job.id}><strong>{job.job_type}</strong><StatusBadge status={job.status} /><span>{Object.entries(job.progress).map(([key, value]) => `${key}: ${String(value)}`).join(" · ") || "-"}</span><span>{job.attempt_count} 次{job.error_code ? ` · ${job.error_code}` : ""}</span><span><time>{new Date(job.updated_at).toLocaleString("zh-CN")}</time>{location ? <code>{location}</code> : null}</span></div>; })}</div>
      {backup.isPending ? <StatusBadge status="running" /> : null}{backup.isError ? <p role="alert">备份失败，未生成输出。</p> : null}{backup.data ? <div className="operation-result backup-result"><StatusBadge status="success" /><code>{backup.data.output_location}</code><span>SHA-256 {backup.data.checksum_sha256}</span><span>Revision <strong>{backup.data.revision}</strong> · {backup.data.size_bytes} B</span><span>{Object.entries(backup.data.table_counts).map(([table, count]) => `${table}: ${count}`).join(" · ")}</span></div> : null}
    </>
  );
}
