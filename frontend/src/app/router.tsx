import { Navigate, Route, Routes } from "react-router-dom";

import { MaterialsPage } from "../features/materials/MaterialsPage";
import { RadarPage } from "../features/radar/RadarPage";
import { SettingsPage } from "../features/settings/SettingsPage";
import { PlaceholderPage } from "../components/PlaceholderPage";
import { Shell } from "./Shell";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<Shell />}>
        <Route index element={<RadarPage />} />
        <Route path="materials" element={<MaterialsPage />} />
        <Route path="knowledge" element={<PlaceholderPage title="知识" />} />
        <Route path="operations" element={<PlaceholderPage title="运行" />} />
        <Route path="providers" element={<PlaceholderPage title="Provider 与费用" />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
