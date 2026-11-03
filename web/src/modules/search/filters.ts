import type { VerificationState } from "@/components/fact/types";
import {
  DOCUMENT_TYPES,
  type DocumentType,
  SEARCH_MODES,
  type SearchMode,
  type SearchQuery,
} from "./api";

/**
 * What a search is narrowed to, kept in the address (so a search can be shared and the back button
 * works) and turned into the API's query. The default is every document type and every state of fact
 * but rejected, the same default view as the rest of the application.
 */
export type StateChoice = "notRejected" | "confirmed" | "unverified" | "rejected" | "all";

export const STATE_CHOICES: readonly StateChoice[] = [
  "notRejected",
  "confirmed",
  "unverified",
  "rejected",
  "all",
];

export interface SearchFilters {
  /** The words searched for, as the person wrote them (white space is folded by the server). */
  q: string;
  /** How passages are found. It is not a filter: it changes how, not what, is looked at. */
  mode: SearchMode;
  /** Empty means every document type. */
  types: readonly DocumentType[];
  state: StateChoice;
  /** `YYYY-MM-DD` or empty. */
  from: string;
  to: string;
}

export const NO_FILTERS: SearchFilters = {
  q: "",
  mode: "keyword",
  types: [],
  state: "notRejected",
  from: "",
  to: "",
};

const STATES_OF: Record<StateChoice, readonly VerificationState[]> = {
  notRejected: [],
  confirmed: ["verified", "corrected"],
  unverified: ["unverified"],
  rejected: ["rejected"],
  all: ["unverified", "verified", "corrected", "rejected"],
};

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** A day that exists: `Date.parse` alone accepts 2024-02-31, so the day must read back the same. */
function isRealDay(value: string): boolean {
  if (!DAY.test(value)) return false;
  const parsed = new Date(`${value}T00:00:00Z`);
  return !Number.isNaN(parsed.getTime()) && parsed.toISOString().startsWith(value);
}

/** What the address says. A value that is not one we know is ignored, never trusted. */
export function filtersFromParams(params: URLSearchParams): SearchFilters {
  const types = DOCUMENT_TYPES.filter((type) => params.getAll("type").includes(type));
  const state = STATE_CHOICES.find((choice) => choice === params.get("state")) ?? "notRejected";
  const day = (name: string) => {
    const value = params.get(name) ?? "";
    return isRealDay(value) ? value : "";
  };
  const asked = params.get("mode");
  const mode: SearchMode = SEARCH_MODES.find((choice) => choice === asked) ?? "keyword";
  return { q: params.get("q") ?? "", mode, types, state, from: day("from"), to: day("to") };
}

/** The address for some filters; nothing set is the empty address. */
export function paramsFromFilters(filters: SearchFilters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.q.trim() !== "") params.set("q", filters.q);
  if (filters.mode !== "keyword") params.set("mode", filters.mode);
  for (const type of filters.types) params.append("type", type);
  if (filters.state !== "notRejected") params.set("state", filters.state);
  if (filters.from) params.set("from", filters.from);
  if (filters.to) params.set("to", filters.to);
  return params;
}

export function queryFromFilters(filters: SearchFilters): SearchQuery {
  return {
    q: filters.q.trim(),
    mode: filters.mode,
    documentTypes: filters.types,
    states: STATES_OF[filters.state],
    from: filters.from || undefined,
    to: filters.to || undefined,
  };
}

/** Whether any filter other than the words narrows the search (so "nothing" can say why). */
export function isNarrowed(filters: SearchFilters): boolean {
  return (
    filters.types.length > 0 ||
    filters.state !== "notRejected" ||
    filters.from !== "" ||
    filters.to !== ""
  );
}

/** Whether the range ends before it starts, which the page then does not apply. */
export function rangeIsInverted(filters: SearchFilters): boolean {
  return filters.from !== "" && filters.to !== "" && filters.from > filters.to;
}
