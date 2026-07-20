import { Link, useParams } from "react-router-dom";

import { EmptyState } from "../../components/EmptyState";
import { PageHeader } from "../../components/PageHeader";
import { useSettings } from "../settings/SettingsContext";
import { hasRadarSettings, UUID_PATTERN } from "../settings/settings";
import { useEntityDetail } from "./api";
import type { EntityIdentity, EntityKind } from "./api";
import { EntityDetailMeta, EntityDetailSections } from "./EntityDrawer";
import { FeedbackActions } from "./FeedbackActions";

const entityKinds: readonly EntityKind[] = ["account", "content", "event"];

function routeIdentity(entityKind: string | undefined, entityId: string | undefined): EntityIdentity | null {
  if (!entityKind || !entityId || !entityKinds.includes(entityKind as EntityKind) || !UUID_PATTERN.test(entityId)) return null;
  return { entity_kind: entityKind as EntityKind, entity_id: entityId };
}

export function IntelligenceDetailPage() {
  const { entityKind, entityId } = useParams();
  const identity = routeIdentity(entityKind, entityId);
  const { settings } = useSettings();
  const detail = useEntityDetail(settings, identity);

  if (!identity) return <><PageHeader title="未找到情报" /><EmptyState title="未找到情报"><p>该情报地址无效或已不存在。</p></EmptyState></>;
  if (!hasRadarSettings(settings)) return <><PageHeader title="完整分析" /><EmptyState title="尚未配置 Workspace"><p>请在设置中保存有效的 Workspace ID 与 Profile Draft ID。</p></EmptyState></>;

  return <div className="intelligence-detail-page">
    <PageHeader title={detail.data?.detail?.title ?? "完整分析"} actions={detail.data?.detail ? <EntityDetailMeta item={detail.data.detail} /> : null} />
    <Link className="back-to-radar" to="/">返回今日情报</Link>
    {detail.isLoading ? <p>正在加载详情...</p> : null}
    {detail.isError ? <p role="alert">无法加载情报详情。</p> : null}
    {detail.data ? <EntityDetailSections data={detail.data} /> : null}
    <FeedbackActions settings={settings} identity={identity} />
  </div>;
}
