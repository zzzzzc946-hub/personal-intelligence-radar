import { useState } from "react";

import { apiClient } from "../../api/client";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "./SettingsContext";
import { DEFAULT_WORKBENCH_SETTINGS, UUID_PATTERN } from "./settings";
import type { WorkbenchSettings } from "./settings";

export function SettingsPage() {
  const { settings, save, clear } = useSettings();
  const [draft, setDraft] = useState(settings);
  const [connection, setConnection] = useState("idle");
  const requiredValid = UUID_PATTERN.test(draft.workspaceId) && UUID_PATTERN.test(draft.profileDraftId);
  const optionalValid = [draft.knowledgeSourceId, draft.platformSourceId].every(
    (value) => !value || UUID_PATTERN.test(value),
  );

  async function testConnection() {
    setConnection("running");
    try {
      const { error } = await apiClient.GET("/api/v1/health");
      setConnection(error ? "failure" : "success");
    } catch {
      setConnection("failure");
    }
  }

  return (
    <>
      <PageHeader title="设置" actions={connection !== "idle" && <StatusBadge status={connection} />} />
      <form
        className="settings-form"
        onSubmit={(event) => {
          event.preventDefault();
          if (requiredValid && optionalValid) save(draft);
        }}
      >
        <label>Workspace ID<input value={draft.workspaceId} onChange={(e) => setDraft({ ...draft, workspaceId: e.target.value.trim() })} aria-invalid={draft.workspaceId !== "" && !UUID_PATTERN.test(draft.workspaceId)} /></label>
        <label>Profile Draft ID<input value={draft.profileDraftId} onChange={(e) => setDraft({ ...draft, profileDraftId: e.target.value.trim() })} aria-invalid={draft.profileDraftId !== "" && !UUID_PATTERN.test(draft.profileDraftId)} /></label>
        <label>Knowledge Source ID（可选）<input value={draft.knowledgeSourceId ?? ""} onChange={(e) => setDraft({ ...draft, knowledgeSourceId: e.target.value.trim() || undefined })} /></label>
        <label>Platform Source ID（可选）<input value={draft.platformSourceId ?? ""} onChange={(e) => setDraft({ ...draft, platformSourceId: e.target.value.trim() || undefined })} /></label>
        <label>外观<select value={draft.theme} onChange={(e) => setDraft({ ...draft, theme: e.target.value as WorkbenchSettings["theme"] })}><option value="system">跟随系统</option><option value="light">浅色</option><option value="dark">深色</option></select></label>
        <label>雷达密度<select value={draft.radarDensity} onChange={(e) => setDraft({ ...draft, radarDensity: e.target.value as WorkbenchSettings["radarDensity"] })}><option value="comfortable">舒适</option><option value="compact">紧凑</option></select></label>
        <div className="button-row">
          <button className="button-primary" type="submit" disabled={!requiredValid || !optionalValid}>保存设置</button>
          <button type="button" onClick={testConnection}>测试连接</button>
          <button type="button" className="button-danger" onClick={() => { clear(); setDraft(DEFAULT_WORKBENCH_SETTINGS); }}>清除</button>
        </div>
      </form>
    </>
  );
}
