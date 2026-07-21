import { BadgeAlert, BookmarkCheck, CalendarDays, Lightbulb, Users } from "lucide-react";

import type { PurposeCategory, RadarViewModel } from "./presentation";

const purposeLabels: Record<PurposeCategory, string> = {
  must: "今日必看",
  idea: "灵感素材",
  account: "账号机会",
  event: "事件跟踪",
  risk: "风险预警",
};

const purposeIcons: Record<PurposeCategory, typeof BookmarkCheck> = {
  must: BookmarkCheck,
  idea: Lightbulb,
  account: Users,
  event: CalendarDays,
  risk: BadgeAlert,
};

export function PurposeLabel({ purpose }: { purpose: PurposeCategory }) {
  return <span>{purposeLabels[purpose]}</span>;
}

export function PurposeIcon({ purpose }: { purpose: PurposeCategory }) {
  const Icon = purposeIcons[purpose];
  return <Icon size={22} strokeWidth={1.8} />;
}

function formatRadarTime(value: string) {
  return new Intl.DateTimeFormat("zh-CN", { hour: "2-digit", minute: "2-digit" }).format(new Date(value));
}

export function RadarCard({ item, featured, onOpen }: {
  item: RadarViewModel;
  featured: boolean;
  onOpen: (trigger: HTMLButtonElement) => void;
}) {
  return (
    <article className={`radar-card purpose-${item.purpose}${featured ? " radar-card-featured" : ""}`}>
      <button
        type="button"
        className="radar-card-open"
        data-radar-focus-key={`card:${item.entity_kind}:${item.entity_id}`}
        onClick={(event) => onOpen(event.currentTarget)}
      >
        <span className="radar-card-visual" aria-hidden="true"><PurposeIcon purpose={item.purpose} /></span>
        <span className="radar-card-copy">
          <span className="radar-card-meta"><PurposeLabel purpose={item.purpose} /><time dateTime={item.last_seen_at}>{formatRadarTime(item.last_seen_at)}</time></span>
          <strong>{item.title}</strong>
          {featured && item.summary ? <span className="radar-card-summary">{item.summary}</span> : null}
          <span className="radar-card-stats">{item.provenance_count} 个来源 · 推荐 {item.numericScore.toFixed(0)}</span>
        </span>
      </button>
    </article>
  );
}
