import { Navigate, Route, Routes } from "react-router-dom";

import { MaterialsPage } from "../features/materials/MaterialsPage";
import { KnowledgePage } from "../features/knowledge/KnowledgePage";
import { OperationsPage } from "../features/operations/OperationsPage";
import { ProvidersPage } from "../features/providers/ProvidersPage";
import { RadarPage } from "../features/radar/RadarPage";
import { IntelligenceDetailPage } from "../features/radar/IntelligenceDetailPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { Shell } from "./Shell";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<RadarPage />} />
        <Route path="intelligence/:entityKind/:entityId" element={<IntelligenceDetailPage />} />
        <Route path="materials" element={<MaterialsPage />} />
        <Route path="knowledge" element={<KnowledgePage />} />
        <Route path="operations" element={<OperationsPage />} />
        <Route path="providers" element={<ProvidersPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
