import { createContext, useContext } from "react";

import type { SetupState } from "./api";

export const SetupDiscoveryContext = createContext<SetupState | null>(null);

export function useSetupDiscovery() {
  return useContext(SetupDiscoveryContext);
}
