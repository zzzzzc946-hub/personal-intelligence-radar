import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "../../api/client";
import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { UUID_PATTERN } from "../settings/settings";
import type { WorkbenchSettings } from "../settings/settings";

const PROFILE_FIELDS = ["industry", "audience", "goals", "keywords", "exclusions"] as const;

function profileIsEmpty(profile: unknown) {
  if (!profile || typeof profile !== "object") return true;
  const values = profile as Record<string, unknown>;
  return PROFILE_FIELDS.every((field) => !Array.isArray(values[field]) || values[field].length === 0);
}

export function KnowledgePage() {
  const { settings } = useSettings();
  return <KnowledgeWorkspace key={settings.workspaceId} settings={settings} />;
}

function KnowledgeWorkspace({ settings }: { settings: WorkbenchSettings }) {
  const queryClient = useQueryClient();
  const sourceId = settings.knowledgeSourceId ?? "";
  const sourceConfigured = UUID_PATTERN.test(sourceId);
  const status = useQuery({
    queryKey: ["knowledge", settings.workspaceId, sourceId],
    enabled: sourceConfigured,
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/api/v1/knowledge/sources/{source_id}/status", { params: { path: { source_id: sourceId } } });
      if (error || !data || data.workspace_id !== settings.workspaceId) throw new Error("知识源不可用或不属于当前 Workspace");
      return data;
    },
  });
  const sync = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/v1/knowledge/sources/{source_id}/sync", { params: { path: { source_id: sourceId } } });
      if (error || !data) throw new Error("知识同步失败");
      return data;
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["knowledge", settings.workspaceId, sourceId] }),
  });
  const createProfile = useMutation({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/api/v1/knowledge/profile/drafts", { body: { workspace_id: settings.workspaceId, source_ids: [sourceId] } });
      if (error || !data || data.workspace_id !== settings.workspaceId) throw new Error("Profile Draft 创建失败");
      return data;
    },
  });
  const confirmProfile = useMutation({
    mutationFn: async () => {
      if (!createProfile.data || createProfile.data.workspace_id !== settings.workspaceId) throw new Error("Profile Draft 归属未验证");
      const { data, error } = await apiClient.POST("/api/v1/knowledge/profile/drafts/{draft_id}/confirm", { params: { path: { draft_id: createProfile.data.id } } });
      if (error || !data || data.workspace_id !== settings.workspaceId) throw new Error("Profile Draft 确认失败");
      return data;
    },
  });

  if (!sourceConfigured) return <><PageHeader title="知识" /><EmptyState title="未配置 Knowledge Source"><p>请在设置中填写明确的 Knowledge Source ID。</p></EmptyState></>;
  const anyPending = sync.isPending || createProfile.isPending || confirmProfile.isPending;
  const sourceVerified = status.data?.workspace_id === settings.workspaceId;
  const operation = anyPending ? "running" : sync.isError || createProfile.isError || confirmProfile.isError ? "failure" : sync.isSuccess || createProfile.isSuccess || confirmProfile.isSuccess ? "success" : status.isLoading ? "running" : status.isError ? "failure" : "success";
  return (
    <><PageHeader title="知识" actions={<StatusBadge status={operation} />} />
      <div className="button-row action-bar"><button onClick={() => sync.mutate()} disabled={anyPending || !sourceVerified}>同步知识源</button><button onClick={() => createProfile.mutate()} disabled={anyPending || !sourceVerified}>创建 Profile Draft</button><button className="button-primary" onClick={() => confirmProfile.mutate()} disabled={anyPending || !createProfile.data || createProfile.data.workspace_id !== settings.workspaceId}>确认新建 Profile</button></div>
      {status.isError ? <p role="alert">知识源不可用或不属于当前 Workspace。</p> : null}
      {sync.isError || createProfile.isError || confirmProfile.isError ? <p role="alert">知识操作失败，未变更当前确认状态。</p> : null}
      {status.data ? <><section className="summary-band"><div><span>来源类型</span><strong>{status.data.source_kind}</strong></div><div><span>文档</span><strong>{status.data.documents.length}</strong></div><div><span>状态</span><strong>{status.data.enabled ? "启用" : "停用"}</strong></div></section><div className="data-table" role="table" aria-label="知识文档"><div className="table-head" role="row"><span>路径</span><span>状态</span><span>大小</span><span>索引时间</span></div>{status.data.documents.map((document) => <div className="table-row" role="row" key={document.relative_path}><strong>{document.relative_path}</strong><StatusBadge status={document.status} /><span>{document.byte_size} B</span><time>{document.indexed_at ? new Date(document.indexed_at).toLocaleString("zh-CN") : "未索引"}</time></div>)}</div></> : null}
      {sync.data ? <div className="operation-result"><StatusBadge status={sync.data.unreadable_count || sync.data.missing_count ? "partial" : "success"} /><span>索引 {sync.data.indexed_count} · 未变 {sync.data.unchanged_count} · 缺失 {sync.data.missing_count} · 不可读 {sync.data.unreadable_count}</span><code>knowledge-source://{sync.data.source_id}</code></div> : null}
      {createProfile.data ? <div className="operation-result"><StatusBadge status={createProfile.data.status} /><span>Draft {createProfile.data.id}</span><code>profile-draft://{createProfile.data.id}</code>{profileIsEmpty(createProfile.data.profile_json) ? <p>未识别到可用的 Profile 标题。可使用：industry / 行业、audience / 受众、goals / 目标、keywords / 关键词、exclusions / 排除项。</p> : null}</div> : null}
      {confirmProfile.data ? <div className="operation-result"><StatusBadge status="success" /><span>Profile 已确认</span><code>profile-draft://{confirmProfile.data.id}</code></div> : null}
    </>
  );
}
