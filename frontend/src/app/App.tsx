import { BrowserRouter } from "react-router-dom";

import { SettingsProvider } from "../features/settings/SettingsContext";
import { AppRoutes } from "./router";

export function App() {
  return (
    <SettingsProvider>
      <BrowserRouter>
        <AppRoutes />
      </BrowserRouter>
    </SettingsProvider>
  );
}
