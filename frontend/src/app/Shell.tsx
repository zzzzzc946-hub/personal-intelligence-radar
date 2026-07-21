import { CircleGauge } from "lucide-react";
import { Outlet } from "react-router-dom";

import { AppNav } from "../components/AppNav";
import { WorkspaceSwitcher } from "../features/setup/WorkspaceSwitcher";
import { useSettings } from "../features/settings/SettingsContext";

export function Shell() {
  const { settings } = useSettings();
  return (
    <div className="app-shell" data-theme={settings.theme} data-density={settings.radarDensity}>
      <header className="app-header">
        <div className="brand-mark" aria-label="Personal Intelligence Radar">
          <CircleGauge aria-hidden="true" size={22} />
          <span>PIR 工作台</span>
        </div>
        <AppNav />
        <WorkspaceSwitcher />
      </header>
      <main className="workspace">
        <Outlet />
      </main>
    </div>
  );
}
