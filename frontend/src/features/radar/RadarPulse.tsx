import { ArrowUpRight, ChevronDown, ChevronUp } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";

import { PurposeLabel } from "./RadarCard";
import type { RadarViewModel } from "./presentation";

function formatRadarTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

export function RadarPulse({ items, onOpen }: {
  items: readonly RadarViewModel[];
  onOpen: (item: RadarViewModel, trigger: HTMLButtonElement) => void;
}) {
  const [expanded, setExpanded] = useState(true);
  const listId = "radar-pulse-items";
  return (
    <aside className="radar-pulse" aria-label="实时脉冲">
      <div className="radar-pulse-heading"><div><p className="eyebrow">LATEST EIGHT</p><h2>实时脉冲</h2></div><button type="button" className="radar-pulse-toggle" aria-expanded={expanded} aria-controls={listId} aria-label={expanded ? "收起实时脉冲" : "展开实时脉冲"} onClick={() => setExpanded((value) => !value)}>{expanded ? <ChevronUp aria-hidden="true" size={18} /> : <ChevronDown aria-hidden="true" size={18} />}</button></div>
      <ol id={listId} hidden={!expanded}>
        {items.map((item) => <li key={`${item.entity_kind}:${item.entity_id}`}><button type="button" data-radar-focus-key={`pulse:${item.entity_kind}:${item.entity_id}`} onClick={(event) => onOpen(item, event.currentTarget)}>
          <span className="radar-pulse-meta"><PurposeLabel purpose={item.purpose} /><time dateTime={item.last_seen_at}>{formatRadarTime(item.last_seen_at)}</time></span>
          <strong>{item.title}</strong>
          <span className="radar-pulse-source-count">{item.provenance_count} 个来源</span>
          <ArrowUpRight aria-hidden="true" size={16} />
        </button></li>)}
      </ol>
      <Link className="radar-pulse-timeline-link" to="/timeline">查看完整时间线<ArrowUpRight aria-hidden="true" size={15} /></Link>
    </aside>
  );
}
