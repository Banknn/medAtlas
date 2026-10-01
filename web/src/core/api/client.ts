import createClient from "openapi-fetch";
import type { paths } from "./schema";

/**
 * The typed API client. `paths` is generated from openapi/openapi.json (run `pnpm gen:api`), so a
 * call to an endpoint that does not exist, or with the wrong shape, fails type checking.
 *
 * By default requests are same-origin (`/api/v1/...`): in development the Vite dev server proxies
 * them to the backend. Set VITE_API_BASE_URL only if the API lives on another origin.
 */
export const api = createClient<paths>({ baseUrl: import.meta.env.VITE_API_BASE_URL ?? "" });
