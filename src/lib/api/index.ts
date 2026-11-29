import { httpApi } from "./http";
import { mockApi } from "./mock";
import type { ConsortApi } from "./types";

// The real backend is the default; set VITE_USE_MOCK=true to use the in-browser mock.
const useMock = (import.meta.env["VITE_USE_MOCK"] as string | undefined) === "true";

export const api: ConsortApi = useMock ? mockApi : httpApi;
export * from "./types";
