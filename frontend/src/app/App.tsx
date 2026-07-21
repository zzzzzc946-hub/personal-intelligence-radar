import { BrowserRouter } from "react-router-dom";

import { SetupGate } from "../features/setup/SetupGate";
import { SettingsProvider } from "../features/settings/SettingsContext";
import { AppRoutes } from "./router";

export function App() {
  return (
    <SettingsProvider>
      <BrowserRouter>
        <SetupGate>
          <AppRoutes />
        </SetupGate>
      </BrowserRouter>
    </SettingsProvider>
  );
}
