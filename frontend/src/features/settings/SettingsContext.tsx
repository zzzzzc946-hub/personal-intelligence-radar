import { createContext, useContext, useMemo, useState } from "react";
import type { ReactNode } from "react";

import type { SetupWorkspace } from "../setup/api";
import { DEFAULT_WORKBENCH_SETTINGS, readSettings, WORKBENCH_SETTINGS_KEY } from "./settings";
import type { WorkbenchSettings } from "./settings";

const SettingsContext = createContext<{
  settings: WorkbenchSettings;
  save: (next: WorkbenchSettings) => void;
  selectWorkspace: (workspace: SetupWorkspace) => void;
  clear: () => void;
} | null>(null);

export function SettingsProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState(readSettings);
  const value = useMemo(
    () => ({
      settings,
      save(next: WorkbenchSettings) {
        localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify(next));
        setSettings(next);
      },
      selectWorkspace(workspace: SetupWorkspace) {
        const next = {
          ...settings,
          workspaceId: workspace.id,
          profileDraftId: workspace.profile_draft_id ?? "",
          knowledgeSourceId: workspace.knowledge_sources[0]?.id,
          platformSourceId: workspace.platform_sources[0]?.id,
          rssSourceIds: workspace.rss_sources
            .filter((source) => source.enabled)
            .map((source) => source.id),
        };
        localStorage.setItem(WORKBENCH_SETTINGS_KEY, JSON.stringify(next));
        setSettings(next);
      },
      clear() {
        localStorage.removeItem(WORKBENCH_SETTINGS_KEY);
        setSettings(DEFAULT_WORKBENCH_SETTINGS);
      },
    }),
    [settings],
  );
  return <SettingsContext.Provider value={value}>{children}</SettingsContext.Provider>;
}

export function useSettings() {
  const context = useContext(SettingsContext);
  if (!context) throw new Error("useSettings must be used inside SettingsProvider");
  return context;
}
