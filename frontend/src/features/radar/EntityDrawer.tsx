import { X } from "lucide-react";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";

import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { safeCanonicalSourceUrl, useEntityDetail } from "./api";
import type { EntityDetailData, RadarItem } from "./api";
import { FeedbackActions } from "./FeedbackActions";
import { PurposeLabel } from "./RadarCard";
import { ScoreComponents } from "./ScoreComponents";
import { classifyPurpose } from "./presentation";

function observedAt(left: { observed_at: string }, right: { observed_at: string }) {
  return Date.parse(left.observed_at) - Date.parse(right.observed_at);
}

type EntityDisplayItem = RadarItem | NonNullable<EntityDetailData["detail"]>;

export function EntityDetailMeta({ item }: { item: EntityDisplayItem }) {
  return <div className="entity-detail-meta">
    <PurposeLabel purpose={classifyPurpose(item)} />
    <time dateTime={item.last_seen_at}>观测于 {new Date(item.last_seen_at).toLocaleString("zh-CN")}</time>
    <strong>推荐分 {Number(item.score).toFixed(0)}</strong>
  </div>;
}

export function EntityDetailSections({ data, includeSummary = true }: { data: EntityDetailData; includeSummary?: boolean }) {
  const detail = data.detail;
  const chronology = [...data.evidence].sort(observedAt);
  const primarySource = detail ? safeCanonicalSourceUrl(detail.fields) : null;

  return <>
    {includeSummary && detail?.summary ? <section><h3>摘要</h3><p>{detail.summary}</p></section> : null}
    {data.partial ? <div className="operation-result"><StatusBadge status="partial" /><span>部分详情暂不可用，已保留成功返回的数据。</span></div> : null}
    {detail ? <section><h3>评分构成</h3><ScoreComponents components={detail.score_components} /></section> : null}
    <section><h3>主来源</h3>{primarySource ? <a href={primarySource} target="_blank" rel="noreferrer noopener" aria-label="打开主来源">打开主来源 <span className="source-hostname">{new URL(primarySource).hostname}</span></a> : <p className="muted">暂无可验证主来源</p>}</section>
    <section><h3>证据来源</h3>{data.evidence.length ? <div className="evidence-stack">{data.evidence.map((evidence) => <div className="evidence-line" key={evidence.id}><strong>{evidence.provider}</strong><span>{evidence.candidate_kind} · {evidence.source_external_id}</span></div>)}</div> : <p className="muted">暂无可用证据来源</p>}</section>
    <section><h3>时间线</h3>{chronology.length ? <ol className="entity-chronology">{chronology.map((evidence) => <li key={evidence.id}><time dateTime={evidence.observed_at}>{new Date(evidence.observed_at).toLocaleString("zh-CN")}</time><span>{evidence.provider} · {evidence.candidate_kind}</span></li>)}</ol> : <p className="muted">暂无时间线记录</p>}</section>
    <section><h3>冲突</h3>{data.conflicts.length ? data.conflicts.map((conflict) => <div className="conflict-line" key={conflict.id}><strong>{conflict.field_name}</strong><span>{conflict.values.length} 个来源值</span></div>) : <p className="muted">无已知冲突</p>}</section>
  </>;
}

export function EntityDrawer({ item, onClose }: { item: RadarItem; onClose: () => void }) {
  const { settings } = useSettings();
  const detail = useEntityDetail(settings, item);
  const drawer = useRef<HTMLElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  const [portalTarget, setPortalTarget] = useState<HTMLElement | null>(null);

  useLayoutEffect(() => {
    setPortalTarget(document.querySelector<HTMLElement>(".app-shell") ?? document.body);
  }, []);

  useEffect(() => {
    if (!portalTarget) return;
    const background = [...document.querySelectorAll<HTMLElement>(".app-header, .workspace")];
    const inertState = background.map((element) => ({
      element,
      hadAttribute: element.hasAttribute("inert"),
      value: element.getAttribute("inert"),
    }));
    background.forEach((element) => element.setAttribute("inert", ""));
    const previousBodyOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    closeButton.current?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }
      if (event.key === "Tab" && drawer.current) {
        const controls = [...drawer.current.querySelectorAll<HTMLElement>('button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])')];
        if (!controls.length) return;
        const first = controls[0];
        const last = controls.at(-1)!;
        if (!drawer.current.contains(document.activeElement)) {
          event.preventDefault();
          (event.shiftKey ? last : first).focus();
          return;
        }
        if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
        if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
      }
    }
    function onFocusIn(event: FocusEvent) {
      const target = event.target;
      if (drawer.current && target instanceof Node && !drawer.current.contains(target)) closeButton.current?.focus();
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("focusin", onFocusIn);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("focusin", onFocusIn);
      document.body.style.overflow = previousBodyOverflow;
      inertState.forEach(({ element, hadAttribute, value }) => {
        if (hadAttribute) element.setAttribute("inert", value ?? "");
        else element.removeAttribute("inert");
      });
    };
  }, [onClose, portalTarget]);

  if (!portalTarget) return null;
  return createPortal(<div className="entity-modal-backdrop" data-testid="entity-modal-backdrop" onClick={(event) => {
    if (event.target === event.currentTarget) onClose();
  }}><aside ref={drawer} className="entity-drawer" role="dialog" aria-modal="true" aria-labelledby="entity-drawer-title">
    <div className="entity-detail-header"><div><EntityDetailMeta item={detail.data?.detail ?? item} /><h2 id="entity-drawer-title">{item.title}</h2></div><button ref={closeButton} className="icon-button" title="关闭详情" aria-label="关闭详情" onClick={onClose}><X size={18} /></button></div>
    {detail.data?.detail?.summary ?? item.summary ? <p className="entity-drawer-summary">{detail.data?.detail?.summary ?? item.summary}</p> : null}
    {detail.isLoading ? <p>正在加载详情...</p> : null}
    {detail.isError ? <p role="alert">无法加载情报详情。</p> : null}
    {detail.data ? <EntityDetailSections data={detail.data} includeSummary={false} /> : null}
    <FeedbackActions settings={settings} identity={item} />
    <Link className="entity-full-analysis-link" to={`/intelligence/${item.entity_kind}/${item.entity_id}`}>完整分析</Link>
  </aside></div>, portalTarget);
}
