import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, CircleGauge } from "lucide-react";
import { useEffect, useState } from "react";
import type { ReactNode } from "react";

import { hasRadarSettings } from "../settings/settings";
import { useSettings } from "../settings/SettingsContext";
import { getSetupState } from "./api";
import type { SetupWorkspace } from "./api";
import { OnboardingPage } from "./OnboardingPage";
import { SetupDiscoveryContext } from "./SetupDiscoveryContext";

function SetupFrame({ children }: { children: ReactNode }) {
  const { settings } = useSettings();
  return <div className="app-shell setup-only-shell" data-theme={settings.theme} data-density={settings.radarDensity}><main className="setup-workspace">{children}</main></div>;
}

function WorkspaceChooser({ workspaces, onSelect }: { workspaces: SetupWorkspace[]; onSelect: (workspace: SetupWorkspace) => void }) {
  const partial = workspaces.length === 1 && !workspaces[0].ready ? workspaces[0] : undefined;
  const [selectedPartial, setSelectedPartial] = useState<SetupWorkspace | null>(null);
  if (partial) return <OnboardingPage partialWorkspace={partial} />;
  if (selectedPartial) return <OnboardingPage partialWorkspace={selectedPartial} />;
  return (
    <section className="workspace-chooser">
      <p className="eyebrow">WORKSPACES</p>
      <h1>选择工作空间</h1>
      <p>选择一个已配置空间进入工作台，未完成的空间可继续配置。</p>
      <div className="workspace-choice-list">
        {workspaces.map((workspace) => (
          <button key={workspace.id} type="button" onClick={() => workspace.ready ? onSelect(workspace) : setSelectedPartial(workspace)}>
            <span><strong>{workspace.name}</strong><small>{workspace.industry || "未设置领域"}</small></span>
            <span className={workspace.ready ? "workspace-ready" : "workspace-partial"}>{workspace.ready ? "进入" : "继续"}</span>
          </button>
        ))}
      </div>
    </section>
  );
}

export function SetupGate({ children }: { children: ReactNode }) {
  const { settings, selectWorkspace } = useSettings();
  const state = useQuery({ queryKey: ["setup", "state"], queryFn: getSetupState });
  const singleReady = state.data?.workspaces.length === 1 && state.data.workspaces[0].ready ? state.data.workspaces[0] : null;
  const selectedReady = state.data?.workspaces.find(
    (workspace) => workspace.id === settings.workspaceId && workspace.ready,
  ) ?? null;
  const activeWorkspace = singleReady ?? selectedReady;
  const enabledRssSourceIds = activeWorkspace?.rss_sources
    .filter((source) => source.enabled)
    .map((source) => source.id) ?? [];
  const selectionMatches = activeWorkspace !== null
    && settings.workspaceId === activeWorkspace.id
    && settings.profileDraftId === (activeWorkspace.profile_draft_id ?? "")
    && settings.knowledgeSourceId === activeWorkspace.knowledge_sources[0]?.id
    && settings.platformSourceId === activeWorkspace.platform_sources[0]?.id
    && settings.rssSourceIds?.length === enabledRssSourceIds.length
    && settings.rssSourceIds?.every((sourceId, index) => sourceId === enabledRssSourceIds[index]);

  useEffect(() => {
    if (activeWorkspace && !selectionMatches) selectWorkspace(activeWorkspace);
  }, [activeWorkspace, selectWorkspace, selectionMatches]);

  if (state.isPending) return <SetupFrame><div className="setup-skeleton"><CircleGauge aria-hidden="true" size={25} /><span>正在检查本地雷达配置</span></div></SetupFrame>;
  if (state.isError && hasRadarSettings(settings)) return <><div className="setup-connection-banner" role="alert"><AlertTriangle aria-hidden="true" size={16} />无法刷新配置，正在使用上次保存的工作空间。</div>{children}</>;
  if (state.isError) return <SetupFrame><section className="setup-unavailable" role="alert"><h1>本地服务暂时不可用</h1><p>启动 PIR 后重试，已保存的本地设置不会被清除。</p><button type="button" onClick={() => void state.refetch()}>重新连接</button></section></SetupFrame>;
  if (!state.data.workspaces.length) return <SetupFrame><OnboardingPage /></SetupFrame>;
  if (singleReady) return selectionMatches ? <SetupDiscoveryContext.Provider value={state.data}>{children}</SetupDiscoveryContext.Provider> : <SetupFrame><div className="setup-skeleton"><span>正在进入工作空间</span></div></SetupFrame>;
  if (selectedReady) return selectionMatches ? <SetupDiscoveryContext.Provider value={state.data}>{children}</SetupDiscoveryContext.Provider> : <SetupFrame><div className="setup-skeleton"><span>正在更新工作空间</span></div></SetupFrame>;
  return <SetupFrame><WorkspaceChooser workspaces={state.data.workspaces} onSelect={selectWorkspace} /></SetupFrame>;
}
