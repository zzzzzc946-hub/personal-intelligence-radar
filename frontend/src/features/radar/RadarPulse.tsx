import { ArrowUpRight } from "lucide-react";

import { PurposeLabel } from "./RadarCard";
import type { RadarViewModel } from "./presentation";

function formatRadarTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

export function RadarPulse({ items, onOpen }: {
  items: readonly RadarViewModel[];
  onOpen: (item: RadarViewModel, trigger: HTMLButtonElement) => void;
}) {
  return (
    <aside className="radar-pulse" aria-label="实时脉冲">
      <div className="radar-pulse-heading"><p className="eyebrow">LATEST EIGHT</p><h2>实时脉冲</h2></div>
      <ol>
        {items.map((item) => <li key={`${item.entity_kind}:${item.entity_id}`}><button type="button" onClick={(event) => onOpen(item, event.currentTarget)}>
          <span><PurposeLabel purpose={item.purpose} /><time dateTime={item.last_seen_at}>{formatRadarTime(item.last_seen_at)}</time></span>
          <strong>{item.title}</strong>
          <ArrowUpRight aria-hidden="true" size={16} />
        </button></li>)}
      </ol>
    </aside>
  );
}
