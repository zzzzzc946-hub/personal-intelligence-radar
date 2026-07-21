import { RefreshCw } from "lucide-react";

import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import type { FreeFeedFetchResult, RadarItem } from "./api";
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

export function RadarHeader({ items, status, now = new Date(), onFetch, fetching = false, freeFeedAvailable = true, fetchResult, fetchError = false }: {
  items: readonly RadarItem[];
  status: "running" | "failure" | "success" | "unavailable";
  now?: Date;
  onFetch?: () => void;
  fetching?: boolean;
  freeFeedAvailable?: boolean;
  fetchResult?: FreeFeedFetchResult;
  fetchError?: boolean;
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
    {onFetch ? <button className="radar-free-feed-button" type="button" onClick={onFetch} disabled={fetching || !freeFeedAvailable}>
      <RefreshCw aria-hidden="true" size={16} />{fetching ? "正在抓取" : "抓取免费来源"}
    </button> : null}
    {!freeFeedAvailable ? <span className="radar-free-feed-error" role="status">当前工作空间没有启用的 RSS 来源</span> : null}
    {fetchResult ? <section className="radar-free-feed-results" aria-live="polite" aria-label="免费来源抓取结果">
      <strong>{fetchResult.status === "partially_succeeded" ? "部分完成" : fetchResult.status === "succeeded" ? "抓取完成" : "抓取失败"}</strong>
      <ul>{fetchResult.sources?.map((source) => <li key={source.source_id}><span>{source.name}</span><StatusBadge status={source.status === "succeeded" ? "success" : "failure"} /></li>)}</ul>
    </section> : null}
    {fetchError ? <span className="radar-free-feed-error" role="alert">免费来源抓取失败</span> : null}
  </div>} />;
}
