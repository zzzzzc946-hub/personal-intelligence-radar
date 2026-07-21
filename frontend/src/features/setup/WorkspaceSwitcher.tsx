import { Boxes } from "lucide-react";

import { useSettings } from "../settings/SettingsContext";
import { useSetupDiscovery } from "./SetupDiscoveryContext";

export function WorkspaceSwitcher() {
  const { settings, selectWorkspace } = useSettings();
  const state = useSetupDiscovery();
  const ready = state?.workspaces.filter((workspace) => workspace.ready) ?? [];
  if (!ready.length) return null;
  return (
    <label className="workspace-switcher">
      <Boxes aria-hidden="true" size={16} />
      <span className="sr-only">当前工作空间</span>
      <select value={settings.workspaceId} onChange={(event) => { const next = ready.find((workspace) => workspace.id === event.target.value); if (next) selectWorkspace(next); }}>
        {ready.map((workspace) => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}
      </select>
    </label>
  );
}
