import { Check, Copy } from "lucide-react";
import { useState } from "react";

import { apiClient } from "../../api/client";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "./SettingsContext";
import { DEFAULT_WORKBENCH_SETTINGS } from "./settings";
import type { WorkbenchSettings } from "./settings";

export function SettingsPage() {
  const { settings, save, clear } = useSettings();
  const [draft, setDraft] = useState(settings);
  const [connection, setConnection] = useState("idle");
  const [copied, setCopied] = useState("");

  async function testConnection() {
    setConnection("running");
    try {
      const { error } = await apiClient.GET("/api/v1/health");
      setConnection(error ? "failure" : "success");
    } catch {
      setConnection("failure");
    }
  }

  async function copyId(label: string, value: string | undefined) {
    if (!value) return;
    await navigator.clipboard.writeText(value);
    setCopied(label);
  }

  return (
    <>
      <PageHeader title="设置" actions={connection !== "idle" && <StatusBadge status={connection} />} />
      <form
        className="settings-form"
        onSubmit={(event) => {
          event.preventDefault();
          save(draft);
        }}
      >
        <label>外观<select value={draft.theme} onChange={(e) => setDraft({ ...draft, theme: e.target.value as WorkbenchSettings["theme"] })}><option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option></select></label>
        <label>雷达密度<select value={draft.radarDensity} onChange={(e) => setDraft({ ...draft, radarDensity: e.target.value as WorkbenchSettings["radarDensity"] })}><option value="comfortable">舒适</option><option value="compact">紧凑</option></select></label>
        <details className="advanced-settings">
          <summary>高级信息</summary>
          <p className="muted">这些标识由首次配置自动管理，仅用于诊断与 API 集成。</p>
          {([
            ["Workspace ID", draft.workspaceId],
            ["Profile Draft ID", draft.profileDraftId],
            ["Knowledge Source ID", draft.knowledgeSourceId],
            ["Platform Source ID", draft.platformSourceId],
          ] satisfies Array<[string, string | undefined]>).map(([label, value]) => (
            <div className="readonly-id" key={label}>
              <span>{label}</span>
              <code>{value || "未配置"}</code>
              <button className="icon-button" type="button" aria-label={`复制 ${label}`} title={`复制 ${label}`} disabled={!value} onClick={() => void copyId(label, value)}>
                {copied === label ? <Check aria-hidden="true" size={16} /> : <Copy aria-hidden="true" size={16} />}
              </button>
            </div>
          ))}
        </details>
        <div className="button-row">
          <button className="button-primary" type="submit">保存设置</button>
          <button type="button" onClick={testConnection}>测试连接</button>
          <button type="button" className="button-danger" onClick={() => { clear(); setDraft(DEFAULT_WORKBENCH_SETTINGS); }}>清除</button>
        </div>
      </form>
    </>
  );
}
