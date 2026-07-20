import { ChevronRight, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings } from "../settings/settings";
import { useEntityDetail, useFeedback, useRadar } from "./api";
import type { EntityKind, RadarItem } from "./api";

export function RadarPage() {
  const { settings } = useSettings();
  const radar = useRadar(settings);
  const [kind, setKind] = useState<"all" | EntityKind>("all");
  const [feedbackState, setFeedbackState] = useState("all");
  const [minScore, setMinScore] = useState("0");
  const [selected, setSelected] = useState<RadarItem | null>(null);
  const returnFocus = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (!selected) returnFocus.current?.focus();
  }, [selected]);
  const filtered = useMemo(
    () => [...(radar.data ?? [])]
      .filter((item) => kind === "all" || item.entity_kind === kind)
      .filter((item) => feedbackState === "all" || item.feedback_state.includes(feedbackState))
      .filter((item) => Number(item.score) >= Number(minScore))
      .sort((a, b) => Number(b.score) - Number(a.score) || a.entity_id.localeCompare(b.entity_id)),
    [radar.data, kind, feedbackState, minScore],
  );

  if (!hasRadarSettings(settings)) {
    return <><PageHeader title="今日雷达" /><EmptyState title="尚未配置 Workspace"><p>请在设置中保存有效的 Workspace ID 与 Profile Draft ID。</p></EmptyState></>;
  }
  return (
    <>
      <PageHeader title="今日雷达" actions={<StatusBadge status={radar.isLoading ? "running" : radar.isError ? "failure" : "success"} />} />
      <div className="filter-bar">
        <label>实体类型<select value={kind} onChange={(e) => setKind(e.target.value as "all" | EntityKind)}><option value="all">全部</option><option value="event">事件</option><option value="content">内容</option><option value="account">账号</option></select></label>
        <label>反馈状态<select value={feedbackState} onChange={(e) => setFeedbackState(e.target.value)}><option value="all">全部</option><option value="saved">已保存</option><option value="relevant">相关</option><option value="dismissed">已忽略</option></select></label>
        <label>最低分<select value={minScore} onChange={(e) => setMinScore(e.target.value)}><option value="0">不限</option><option value="0.5">0.50</option><option value="0.75">0.75</option><option value="0.9">0.90</option></select></label>
      </div>
      {radar.isError ? <p role="alert" className="error-banner">无法加载今日雷达。请检查本地服务与设置。</p> : null}
      {radar.isLoading ? <p className="muted">正在读取本地情报...</p> : null}
      {!radar.isLoading && !radar.isError && filtered.length === 0 ? <EmptyState title="当前筛选无结果"><p>调整筛选条件或等待下一次本地运行。</p></EmptyState> : null}
      <div className="radar-layout">
        <div className="data-list">
          {filtered.map((item) => <RadarRow key={`${item.entity_kind}:${item.entity_id}`} item={item} onOpen={(button) => { returnFocus.current = button; setSelected(item); }} />)}
        </div>
        {selected ? <EntityPanel item={selected} onClose={() => setSelected(null)} /> : null}
      </div>
    </>
  );
}

function RadarRow({ item, onOpen }: { item: RadarItem; onOpen: (button: HTMLButtonElement) => void }) {
  return (
    <button className="data-row radar-row" onClick={(event) => onOpen(event.currentTarget)}>
      <span className="score-value">{item.score}</span>
      <span className="row-main"><strong>{item.title}</strong><small>{item.summary ?? "暂无摘要"}</small></span>
      <span className="row-meta">{item.entity_kind} · {item.provenance_count} 来源{item.conflict_count ? ` · ${item.conflict_count} 冲突` : ""}</span>
      <ChevronRight aria-hidden="true" size={18} />
    </button>
  );
}

function EntityPanel({ item, onClose }: { item: RadarItem; onClose: () => void }) {
  const { settings } = useSettings();
  const detail = useEntityDetail(settings, item);
  const feedback = useFeedback(settings, item);
  const panel = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    closeButton.current?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
      if (event.key === "Tab" && panel.current) {
        const controls = [...panel.current.querySelectorAll<HTMLElement>('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])')];
        if (!controls.length) return;
        const first = controls[0];
        const last = controls.at(-1)!;
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [onClose]);
  return (
    <aside ref={panel} className="detail-panel" role="dialog" aria-modal="true" aria-labelledby="detail-title">
      <div className="detail-header"><div><span className="eyebrow">{item.entity_kind}</span><h2 id="detail-title">{item.title}</h2></div><button ref={closeButton} className="icon-button" title="关闭详情" aria-label="关闭详情" onClick={onClose}><X size={18} /></button></div>
      {detail.isLoading ? <p>正在加载详情...</p> : null}
      {detail.isError ? <p role="alert">无法加载情报详情。</p> : null}
      {detail.data?.partial ? <div className="operation-result"><StatusBadge status="partial" /><span>部分详情暂不可用，已保留成功返回的数据。</span></div> : null}
      {detail.data ? <>
        {detail.data.detail ? <section><h3>评分构成</h3><dl className="key-values">{Object.entries(detail.data.detail.score_components).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{String(value)}</dd></div>)}</dl></section> : null}
        <section><h3>证据</h3>{detail.data.evidence.map((evidence) => <div className="evidence-line" key={evidence.id}><strong>{evidence.provider}</strong><span>{evidence.candidate_kind} · {evidence.source_external_id}</span><time>{new Date(evidence.observed_at).toLocaleString("zh-CN")}</time></div>)}</section>
        <section><h3>冲突</h3>{detail.data.conflicts.length ? detail.data.conflicts.map((conflict) => <div className="conflict-line" key={conflict.id}><strong>{conflict.field_name}</strong><span>{conflict.values.length} 个来源值</span></div>) : <p className="muted">无已知冲突</p>}</section>
      </> : null}
      <div className="button-row feedback-actions"><button disabled={feedback.isPending} onClick={() => feedback.mutate("relevant")}>标记相关</button><button disabled={feedback.isPending} onClick={() => feedback.mutate("saved")}>保存素材</button><button disabled={feedback.isPending} onClick={() => feedback.mutate("dismissed")}>忽略</button></div>
      {feedback.isPending ? <StatusBadge status="pending" /> : null}
      {feedback.isSuccess ? <div className="operation-result"><StatusBadge status="success" /><span>Operation {feedback.data.operation_id}</span><code>{feedback.data.output_location}</code></div> : null}
      {feedback.isError ? <p role="alert">反馈提交失败，未更改当前状态。</p> : null}
    </aside>
  );
}
