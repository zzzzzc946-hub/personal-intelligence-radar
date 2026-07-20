import { Activity, CircleGauge } from "lucide-react";

export function App() {
  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <div className="brand-mark" aria-label="Personal Intelligence Radar">
          <CircleGauge aria-hidden="true" size={22} />
          <span>PIR 工作台</span>
        </div>
      </aside>
      <main className="workspace">
        <header className="workspace-header">
          <div>
            <p className="eyebrow">LOCAL WORKBENCH</p>
            <h1>今日雷达</h1>
          </div>
          <span className="connection-state">
            <Activity aria-hidden="true" size={16} />
            待配置
          </span>
        </header>
        <section className="empty-workspace" aria-labelledby="empty-title">
          <h2 id="empty-title">尚未配置 Workspace</h2>
          <p>在设置中保存本地 Workspace 与已确认的 Profile Draft。</p>
        </section>
      </main>
    </div>
  );
}
