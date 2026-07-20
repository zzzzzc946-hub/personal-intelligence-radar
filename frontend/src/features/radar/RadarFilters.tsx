import { useSettings } from "../settings/SettingsContext";
import type { PurposeFilter } from "./presentation";

const purposeFilters: ReadonlyArray<{ value: PurposeFilter; label: string }> = [
  { value: "all", label: "全部" },
  { value: "must", label: "今日必看" },
  { value: "idea", label: "灵感机会" },
  { value: "account", label: "账号动态" },
  { value: "event", label: "事件脉冲" },
  { value: "risk", label: "风险预警" },
];

export function RadarFilters({ purpose, onPurposeChange }: {
  purpose: PurposeFilter;
  onPurposeChange: (purpose: PurposeFilter) => void;
}) {
  const { settings, save } = useSettings();
  const update = (next: Partial<typeof settings>) => save({ ...settings, ...next });

  return (
    <section className="radar-filters" aria-label="情报筛选">
      <div className="radar-purpose-filters" aria-label="情报分类">
        {purposeFilters.map((filter) => <button
          key={filter.value}
          type="button"
          aria-pressed={purpose === filter.value}
          onClick={() => onPurposeChange(filter.value)}
        >
          {filter.label}
        </button>)}
      </div>
      <div className="radar-preference-controls">
        <label>推荐强度<input type="range" min="0" max="100" step="5" value={settings.radarMinScore} onChange={(event) => update({ radarMinScore: Number(event.target.value) })} /></label>
        <output aria-label="最低推荐强度">{settings.radarMinScore}</output>
        <label>排序<select value={settings.radarSort} onChange={(event) => update({ radarSort: event.target.value as typeof settings.radarSort })}><option value="recommended">推荐优先</option><option value="latest">最新优先</option></select></label>
        <label>密度<select value={settings.radarDensity} onChange={(event) => update({ radarDensity: event.target.value as typeof settings.radarDensity })}><option value="comfortable">舒适</option><option value="compact">紧凑</option></select></label>
        <button type="button" className="radar-clear-filters" onClick={() => { onPurposeChange("all"); update({ radarMinScore: 0 }); }}>清除筛选</button>
      </div>
    </section>
  );
}
