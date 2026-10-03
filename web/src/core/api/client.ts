import createClient from "openapi-fetch";
import { ApiError } from "./errors";
import type { paths } from "./schema";

const baseUrl: string = import.meta.env.VITE_API_BASE_URL ?? "";

/**
 * `fetch` rejects with a bare TypeError when the server cannot be reached at all. Report that the
 * same way the upload helper does (an `ApiError` with status 0), so every call fails alike. Other
 * errors, such as a cancelled request, pass through untouched. `fetch` is looked up on each call.
 */
async function fetchOrApiError(request: Request): Promise<Response> {
  try {
    return await fetch(request);
  } catch (error) {
    if (error instanceof TypeError) throw new ApiError(0);
    throw error;
  }
}

/**
 * The typed API client. `paths` is generated from openapi/openapi.json (run `pnpm gen:api`), so a
 * call to an endpoint that does not exist, or with the wrong shape, fails type checking.
 *
 * By default requests are same-origin (`/api/v1/...`): in development the Vite dev server proxies
 * them to the backend. Set VITE_API_BASE_URL only if the API lives on another origin.
 */
export const api = createClient<paths>({ baseUrl, fetch: fetchOrApiError });

/** An absolute-or-same-origin URL for an API path, for the few places that cannot use `api`. */
export function apiUrl(path: string): string {
  return `${baseUrl}${path}`;
}
