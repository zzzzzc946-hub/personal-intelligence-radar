import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import type { RadarItem } from "./api";
import { summarizeRadarResponse } from "./presentation";

function localDateKey(value: Date) {
  const year = value.getFullYear();
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${year}-${month}-${day}`;
}

function formatLocalDate(value: Date) {
  return new Intl.DateTimeFormat("zh-CN", {
    year: "numeric",
    month: "long",
    day: "numeric",
  }).format(value);
}

export function RadarHeader({ items, status, now = new Date() }: {
  items: readonly RadarItem[];
  status: "running" | "failure" | "success" | "unavailable";
  now?: Date;
}) {
  const summary = summarizeRadarResponse(items, now);

  return <PageHeader title="今日情报" actions={<div className="radar-header-context">
    <time dateTime={localDateKey(now)}>{formatLocalDate(now)}</time>
    <dl className="radar-response-stats" role="group" aria-label="当前响应统计">
      <div><dt>今日新增</dt><dd>{summary.todayAdded}</dd></div>
      <div><dt>高相关</dt><dd>{summary.highRelevance}</dd></div>
      <div><dt>待跟踪</dt><dd>{summary.pendingTracking}</dd></div>
    </dl>
    <span className="radar-local-status"><span>本地服务</span><StatusBadge status={status} /></span>
  </div>} />;
}
