import { useQuery } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { formatDecimal } from "../costs/format";
import { PlatformPanel } from "../platforms/PlatformPanel";
import { useSettings } from "../settings/SettingsContext";
import { UUID_PATTERN } from "../settings/settings";

export function ProvidersPage() {
  const { settings } = useSettings();
  const configured = UUID_PATTERN.test(settings.workspaceId);
  const health = useQuery({ queryKey: ["provider-health"], enabled: configured, queryFn: async () => { const result = await apiClient.GET("/api/v1/governance/providers/health"); if (!result.data) throw new Error("Provider 健康加载失败"); return result.data; } });
  const capabilities = useQuery({ queryKey: ["provider-capabilities"], enabled: configured, queryFn: async () => { const result = await apiClient.GET("/api/v1/governance/capabilities"); if (!result.data) throw new Error("能力加载失败"); return result.data; } });
  const budget = useQuery({ queryKey: ["budget", settings.workspaceId], enabled: configured, queryFn: async () => { const result = await apiClient.GET("/api/v1/governance/workspaces/{workspace_id}/budget", { params: { path: { workspace_id: settings.workspaceId } } }); if (!result.data || result.data.workspace_id !== settings.workspaceId) throw new Error("预算加载失败"); return result.data; } });
  const calls = useQuery({ queryKey: ["tool-calls", settings.workspaceId], enabled: configured, queryFn: async () => { const result = await apiClient.GET("/api/v1/governance/tool-calls", { params: { query: { workspace_id: settings.workspaceId, limit: 100 } } }); if (!result.data) throw new Error("ToolCall 加载失败"); return result.data.filter((call) => call.workspace_id === settings.workspaceId); } });
  if (!configured) return <><PageHeader title="Provider 与费用" /><EmptyState title="尚未配置 Workspace"><p>请先配置 Workspace ID。</p></EmptyState></>;
  const failed = health.isError || capabilities.isError || budget.isError || calls.isError;
  const loading = health.isLoading || capabilities.isLoading || budget.isLoading || calls.isLoading;
  return (
    <><PageHeader title="Provider 与费用" actions={<StatusBadge status={failed ? "failure" : loading ? "running" : "success"} />} />
      {failed ? <p role="alert">Provider 或费用状态加载失败。</p> : null}
      <section className="section-band"><div className="section-title"><div><span className="eyebrow">HEALTH</span><h2>Provider 状态</h2></div></div><div className="provider-grid">{(health.data ?? []).map((provider) => <article className="provider-item" key={provider.provider}><strong>{provider.provider}</strong><StatusBadge status={provider.enabled ? provider.status : "unavailable"} /><time>{provider.checked_at ? new Date(provider.checked_at).toLocaleString("zh-CN") : "未检查"}</time></article>)}</div></section>
      <section className="section-band"><div className="section-title"><div><span className="eyebrow">COST</span><h2>能力与预算</h2></div></div><div className="data-table"><div className="table-head"><span>Provider</span><span>平台/能力</span><span>估算费用</span><span>凭证</span></div>{(capabilities.data ?? []).map((capability) => <div className="table-row capability-row" key={`${capability.provider}:${capability.platform}:${capability.capability}:${capability.tool_id ?? "fixed"}`}><strong>{capability.provider}</strong><span>{capability.platform} / {capability.capability}</span><code>{formatDecimal(capability.estimated_cost_amount, capability.estimated_cost_unit)}</code><span>{capability.requires_credentials ? "需要" : "不需要"}</span></div>)}</div>{budget.data ? <div className="budget-strip"><div><span>额度</span><strong>{budget.data.policies.map((policy) => `${policy.period}: ${formatDecimal(policy.limit_amount, policy.unit)}`).join(" · ") || "未设置"}</strong></div><div><span>预留</span><strong>{Object.entries(budget.data.reserved_by_unit).map(([unit, amount]) => formatDecimal(amount, unit)).join(" · ") || "0"}</strong></div><div><span>结算</span><strong>{Object.entries(budget.data.settled_by_unit).map(([unit, amount]) => formatDecimal(amount, unit)).join(" · ") || "0"}</strong></div></div> : null}</section>
      <section className="section-band"><div className="section-title"><div><span className="eyebrow">AUDIT</span><h2>ToolCall</h2></div></div><div className="data-table"><div className="table-head"><span>Provider</span><span>能力</span><span>状态</span><span>重试/耗时</span><span>错误</span></div>{(calls.data ?? []).map((call) => <div className="table-row tool-row" key={call.id}><strong>{call.provider}</strong><span>{call.platform} / {call.capability}</span><StatusBadge status={call.status} /><span>{call.retry_count} 次 · {call.latency_ms ?? "-"} ms</span><code>{call.error_code ?? "-"}</code></div>)}</div></section>
      <PlatformPanel settings={settings} />
    </>
  );
}
