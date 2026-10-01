import { api } from "@/core/api/client";
import { ApiError } from "@/core/api/errors";
import type { components } from "@/core/api/schema";

export type Health = components["schemas"]["HealthResponse"];

/**
 * Fetch the health report. The API answers 503 with the same report shape when a check fails, so a
 * 503 is a normal result here. Anything else (network failure, a proxy error page) is an error.
 */
export async function fetchHealth(signal?: AbortSignal): Promise<Health> {
  const { data, error, response } = await api.GET("/api/v1/health", { signal });
  const report = data ?? error;
  if (!report || typeof report !== "object") throw new ApiError(response.status);
  return report;
}
