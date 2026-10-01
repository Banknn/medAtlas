import { QueryClient } from "@tanstack/react-query";

/** Server-state cache. Failures surface immediately instead of retrying silently. */
export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } },
  });
}
