import type { FactType, VerificationState } from "@/components/fact/types";
import { FACT_TYPES } from "@/components/fact/types";
import type { TimelineQuery } from "./api";

/**
 * Which facts the timeline shows, kept in the address (so a view can be shared and the back button
 * works) and turned into the API's query. The default shows every kind and every state but rejected,
 * the same default view as the rest of the application.
 */
export type StateChoice = "notRejected" | "confirmed" | "unverified" | "rejected" | "all";

export const STATE_CHOICES: readonly StateChoice[] = [
  "notRejected",
  "confirmed",
  "unverified",
  "rejected",
  "all",
];

export interface TimelineFilters {
  /** Empty means every kind. */
  kinds: readonly FactType[];
  state: StateChoice;
  /** `YYYY-MM-DD` or empty. */
  from: string;
  to: string;
}

export const NO_FILTERS: TimelineFilters = { kinds: [], state: "notRejected", from: "", to: "" };

const STATES_OF: Record<StateChoice, readonly VerificationState[]> = {
  notRejected: [],
  confirmed: ["verified", "corrected"],
  unverified: ["unverified"],
  rejected: ["rejected"],
  all: ["unverified", "verified", "corrected", "rejected"],
};

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** What the address says. A value that is not one we know is ignored, never trusted. */
export function filtersFromParams(params: URLSearchParams): TimelineFilters {
  const kinds = FACT_TYPES.filter((type) => params.getAll("kind").includes(type));
  const state = STATE_CHOICES.find((choice) => choice === params.get("state")) ?? "notRejected";
  const day = (name: string) => {
    const value = params.get(name) ?? "";
    return DAY.test(value) && !Number.isNaN(Date.parse(`${value}T00:00:00Z`)) ? value : "";
  };
  return { kinds, state, from: day("from"), to: day("to") };
}

/** The address for some filters; the default is the empty address. */
export function paramsFromFilters(filters: TimelineFilters): URLSearchParams {
  const params = new URLSearchParams();
  for (const kind of filters.kinds) params.append("kind", kind);
  if (filters.state !== "notRejected") params.set("state", filters.state);
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  return params;
}

export function queryFromFilters(filters: TimelineFilters): TimelineQuery {
  return {
    factTypes: filters.kinds,
    states: STATES_OF[filters.state],
    from: filters.from || undefined,
    to: filters.to || undefined,
  };
}

/** Whether any filter narrows the timeline (so an empty answer means "none match", not "none yet"). */
export function isNarrowed(filters: TimelineFilters): boolean {
  return (
    filters.kinds.length > 0 ||
    filters.state !== "notRejected" ||
    filters.from !== "" ||
    filters.to !== ""
  );
}
