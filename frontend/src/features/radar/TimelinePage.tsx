import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings } from "../settings/settings";
import { useRadar } from "./api";
import { PurposeLabel } from "./RadarCard";
import { groupRadarByTime } from "./presentation";
import type { RadarTimeGroupId, RadarViewModel } from "./presentation";
import "./radar.css";

const groupLabels: Record<RadarTimeGroupId, string> = {
  now: "刚刚",
  afternoon: "下午",
  morning: "上午",
  earlier: "更早",
};

function TimelineHeader() {
  return <PageHeader title="完整时间线" actions={<p className="timeline-scope">当前雷达返回范围 · 最多 100 条</p>} />;
}

function formatRadarTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

function formatFeedbackState(states: string[]) {
  if (states.length === 0) return "未反馈";
  const labels: Record<string, string> = {
    saved: "已保存",
    relevant: "已标相关",
    dismissed: "已忽略",
    not_relevant: "已忽略",
  };
  return states.map((state) => labels[state] ?? state).join("、");
}

function TimelineItem({ item }: { item: RadarViewModel }) {
  return (
    <article className={`timeline-item purpose-${item.purpose}`}>
      <time dateTime={item.last_seen_at}>{formatRadarTime(item.last_seen_at)}</time>
      <div className="timeline-item-copy">
        <div className="timeline-item-meta"><PurposeLabel purpose={item.purpose} /><span>推荐 {item.numericScore.toFixed(0)}</span></div>
        <h3>{item.title}</h3>
        <p>{item.provenance_count} 个来源 · {item.conflict_count} 个冲突 · {formatFeedbackState(item.feedback_state)}</p>
      </div>
    </article>
  );
}

export function TimelinePage() {
  const { settings } = useSettings();
  const radar = useRadar(settings);

  if (!hasRadarSettings(settings)) {
    return <><TimelineHeader /><EmptyState title="尚未配置 Workspace"><p>请在设置中保存有效的 Workspace ID 与 Profile Draft ID。</p></EmptyState></>;
  }

  const groups = groupRadarByTime(radar.data ?? []).filter((group) => group.items.length > 0);
  return (
    <>
      <TimelineHeader />
      {radar.isLoading ? <p className="timeline-loading">正在读取本地情报...</p> : null}
      {radar.isError ? <p role="alert" className="error-banner">无法加载完整时间线。请检查本地服务与设置。</p> : null}
      {!radar.isLoading && !radar.isError && groups.length === 0 ? <EmptyState title="暂无时间线记录"><p>等待下一次本地运行带来新的情报。</p></EmptyState> : null}
      {!radar.isLoading && !radar.isError ? <div className="timeline-list">
        {groups.map((group) => <section className="timeline-band" key={group.id} aria-labelledby={`timeline-${group.id}`}>
          <header><h2 id={`timeline-${group.id}`}>{groupLabels[group.id]}</h2></header>
          <ol>{group.items.map((item) => <li key={`${item.entity_kind}:${item.entity_id}`}><TimelineItem item={item} /></li>)}</ol>
        </section>)}
      </div> : null}
    </>
  );
}
