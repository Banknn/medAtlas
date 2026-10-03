import type { SubjectState } from "./api";

/** The state filter from a URL's query string: an unknown or missing value means "all". */
export function parseStateFilter(value: string | null): SubjectState | undefined {
  return value === "unassigned" || value === "assigned" ? value : undefined;
}
