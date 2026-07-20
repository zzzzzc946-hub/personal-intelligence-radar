import createClient from "openapi-fetch";

import type { paths } from "./schema";

export const API_BASE_PATH = "/api/v1" as const;

export const apiClient = createClient<paths>({
  baseUrl: globalThis.location?.origin ?? "http://127.0.0.1",
  fetch: (request) => globalThis.fetch(request),
});
