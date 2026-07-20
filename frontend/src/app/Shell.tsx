import { CircleGauge } from "lucide-react";
import { Outlet } from "react-router-dom";

import { AppNav } from "../components/AppNav";

export function Shell() {
  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <div className="brand-mark" aria-label="Personal Intelligence Radar">
          <CircleGauge aria-hidden="true" size={22} />
          <span>PIR 工作台</span>
        </div>
        <AppNav />
      </aside>
      <main className="workspace">
        <Outlet />
      </main>
    </div>
  );
}
