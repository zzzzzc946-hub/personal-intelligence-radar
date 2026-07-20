import { useState } from "react";

import { apiClient } from "../../api/client";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "./SettingsContext";
import { UUID_PATTERN } from "./settings";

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
        <div className="button-row">
          <button className="button-primary" type="submit" disabled={!requiredValid || !optionalValid}>保存设置</button>
          <button type="button" onClick={testConnection}>测试连接</button>
          <button type="button" className="button-danger" onClick={() => { clear(); setDraft({ workspaceId: "", profileDraftId: "" }); }}>清除</button>
        </div>
      </form>
    </>
  );
}
