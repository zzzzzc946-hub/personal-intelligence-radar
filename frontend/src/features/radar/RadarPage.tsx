import { X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings } from "../settings/settings";
import { useEntityDetail, useFeedback, useRadar } from "./api";
import type { RadarItem } from "./api";
import { RadarCard } from "./RadarCard";
import { RadarFilters } from "./RadarFilters";
import { RadarPulse } from "./RadarPulse";
import { RadarSkeleton } from "./RadarSkeleton";
import { filterRadarItems, latestPulse, sortRadarItems } from "./presentation";
import type { PurposeFilter, RadarViewModel } from "./presentation";
import "./radar.css";

const PRIVATE_SCORE_DETAIL = /raw|payload|hash|private|secret|credential|token/i;

function scoreDetail(value: unknown) {
  if (typeof value === "string" || typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value) && value.every((item) => typeof item === "string" || typeof item === "number" || typeof item === "boolean")) {
    return value.map(String).join("、");
  }
  return null;
}

function ScoreComponents({ components }: { components: Record<string, unknown> }) {
  return <dl className="key-values">{Object.entries(components).map(([componentName, component]) => {
    const componentRecord = component && typeof component === "object" && !Array.isArray(component) ? component as Record<string, unknown> : null;
    const score = scoreDetail(componentRecord?.score ?? component) ?? "-";
    const details = componentRecord ? Object.entries(componentRecord)
      .filter(([key]) => key !== "score" && !PRIVATE_SCORE_DETAIL.test(key))
      .map(([key, value]) => [key, scoreDetail(value)] as const)
      .filter((entry): entry is readonly [string, string] => entry[1] !== null) : [];
    return <div key={componentName}><dt>{componentName}</dt><dd className="score-component"><strong>{score}</strong>{details.length ? <span className="score-component-details">{details.map(([key, value]) => <span key={key}>{key}: {value}</span>)}</span> : null}</dd></div>;
  })}</dl>;
}

export function RadarPage() {
  const { settings } = useSettings();
  const radar = useRadar(settings);
  const [purpose, setPurpose] = useState<PurposeFilter>("all");
  const [selected, setSelected] = useState<RadarItem | null>(null);
  const returnFocus = useRef<HTMLButtonElement | null>(null);
  useEffect(() => {
    if (!selected) returnFocus.current?.focus();
  }, [selected]);
  const sorted = useMemo(
    () => sortRadarItems(filterRadarItems(radar.data ?? [], { purpose, minScore: settings.radarMinScore }), settings.radarSort),
    [radar.data, purpose, settings.radarMinScore, settings.radarSort],
  );
  const pulse = useMemo(() => latestPulse(radar.data ?? [], 8), [radar.data]);
  const openItem = (item: RadarViewModel, trigger: HTMLButtonElement) => {
    returnFocus.current = trigger;
    setSelected(item);
  };

  if (!hasRadarSettings(settings)) {
    return <><PageHeader title="今日情报" /><EmptyState title="尚未配置 Workspace"><p>请在设置中保存有效的 Workspace ID 与 Profile Draft ID。</p></EmptyState></>;
  }
  return (
    <>
      <PageHeader title="今日情报" actions={<StatusBadge status={radar.isLoading ? "running" : radar.isError ? "failure" : "success"} />} />
      <RadarFilters purpose={purpose} onPurposeChange={setPurpose} />
      {radar.isError ? <p role="alert" className="error-banner">无法加载今日雷达。请检查本地服务与设置。</p> : null}
      {radar.isLoading ? <RadarSkeleton /> : null}
      {!radar.isLoading && !radar.isError && (radar.data?.length ?? 0) === 0 ? <EmptyState title="暂无今日情报"><p>等待下一次本地运行带来新的情报。</p></EmptyState> : null}
      {!radar.isLoading && !radar.isError && (radar.data?.length ?? 0) > 0 && sorted.length === 0 ? <EmptyState title="当前筛选无结果"><p>调整筛选条件或等待下一次本地运行。</p></EmptyState> : null}
      {!radar.isLoading && !radar.isError && sorted.length > 0 ? <div className="radar-command-center" data-density={settings.radarDensity}>
        <main>
          <section className="radar-primary" aria-label="今日重点情报">
            <div className="radar-featured-section">
            <h2 id="radar-featured-title">今日重点情报</h2>
            <RadarCard item={sorted[0]} featured onOpen={(trigger) => openItem(sorted[0], trigger)} />
            </div>
          {sorted.length > 1 ? <div className="radar-support-grid" aria-label="更多重点情报">
            {sorted.slice(1).map((item) => <RadarCard key={`${item.entity_kind}:${item.entity_id}`} item={item} featured={false} onOpen={(trigger) => openItem(item, trigger)} />)}
          </div> : null}
          </section>
        </main>
        <RadarPulse items={pulse} onOpen={openItem} />
        </div>
      : null}
      {selected ? <EntityPanel item={selected} onClose={() => setSelected(null)} /> : null}
    </>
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
        {detail.data.detail ? <section><h3>评分构成</h3><ScoreComponents components={detail.data.detail.score_components} /></section> : null}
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
