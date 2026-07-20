import { useEffect, useMemo, useRef, useState } from "react";

import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { StatusBadge } from "../../components/StatusBadge";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings } from "../settings/settings";
import { useRadar } from "./api";
import type { RadarItem } from "./api";
import { EntityDrawer } from "./EntityDrawer";
import { RadarCard } from "./RadarCard";
import { RadarFilters } from "./RadarFilters";
import { RadarPulse } from "./RadarPulse";
import { RadarSkeleton } from "./RadarSkeleton";
import { filterRadarItems, latestPulse, sortRadarItems } from "./presentation";
import type { PurposeFilter, RadarViewModel } from "./presentation";
import "./radar.css";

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
      {!radar.isLoading && !radar.isError && (radar.data?.length ?? 0) > 0 ? <div className="radar-command-center" data-density={settings.radarDensity}>
        <main>
          {sorted.length > 0 ? <section className="radar-primary" aria-label="今日重点情报">
            <div className="radar-featured-section">
            <h2 id="radar-featured-title">今日重点情报</h2>
            <RadarCard item={sorted[0]} featured onOpen={(trigger) => openItem(sorted[0], trigger)} />
            </div>
          {sorted.length > 1 ? <div className="radar-support-grid" aria-label="更多重点情报">
            {sorted.slice(1).map((item) => <RadarCard key={`${item.entity_kind}:${item.entity_id}`} item={item} featured={false} onOpen={(trigger) => openItem(item, trigger)} />)}
          </div> : null}
          </section>
          : <EmptyState title="当前筛选无结果"><p>调整筛选条件或等待下一次本地运行。</p></EmptyState>}
        </main>
        <RadarPulse items={pulse} onOpen={openItem} />
        </div>
      : null}
      {selected ? <EntityDrawer item={selected} onClose={() => setSelected(null)} /> : null}
    </>
  );
}
