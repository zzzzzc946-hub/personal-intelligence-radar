import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useRadar } from "../radar/api";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings } from "../settings/settings";

export function MaterialsPage() {
  const { settings } = useSettings();
  const radar = useRadar(settings);
  if (!hasRadarSettings(settings)) return <><PageHeader title="素材池" /><EmptyState title="尚未配置 Workspace"><p>素材池从当前 Workspace 的 Radar 反馈派生。</p></EmptyState></>;
  const materials = (radar.data ?? []).filter((item) => (item.entity_kind === "content" || item.entity_kind === "account") && item.feedback_state.some((state) => state === "saved" || state === "relevant"));
  return (
    <><PageHeader title="素材池" actions={<StatusBadge status={radar.isLoading ? "running" : radar.isError ? "failure" : "success"} />} />
      {radar.isError ? <p role="alert">无法加载素材池。</p> : null}
      {!radar.isLoading && !radar.isError && materials.length === 0 ? <EmptyState title="暂无素材"><p>在今日雷达中保存内容或账号后会显示在这里。</p></EmptyState> : null}
      <div className="data-list">{materials.map((item) => <article className="data-row material-row" key={item.entity_id}><span className="score-value">{item.score}</span><span className="row-main"><strong>{item.title}</strong><small>{item.summary ?? "暂无摘要"}</small></span><span className="row-meta">{item.entity_kind} · {item.feedback_state.join(" / ")}</span></article>)}</div>
    </>
  );
}
