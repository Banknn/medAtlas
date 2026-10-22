import { describe, expect, it } from "vitest";
import {
  filtersFromParams,
  isNarrowed,
  NO_FILTERS,
  paramsFromFilters,
  queryFromFilters,
} from "./filters";

const parse = (text: string) => filtersFromParams(new URLSearchParams(text));

describe("the timeline filters in the address", () => {
  it("default to everything but rejected, and an empty address", () => {
    expect(parse("")).toEqual(NO_FILTERS);
    expect(paramsFromFilters(NO_FILTERS).toString()).toBe("");
    expect(isNarrowed(NO_FILTERS)).toBe(false);
  });

  it("round-trip through the address", () => {
    const filters = {
      kinds: ["procedure", "event"] as const,
      state: "confirmed" as const,
      from: "2024-03-01",
      to: "2024-03-31",
    };
    expect(parse(paramsFromFilters(filters).toString())).toEqual(filters);
    expect(isNarrowed(filters)).toBe(true);
  });

  it("ignore what it does not know instead of trusting it", () => {
    const filters = parse("kind=allergy&kind=event&state=approved&from=yesterday&to=2024-13-45");
    expect(filters).toEqual({ ...NO_FILTERS, kinds: ["event"] });
  });

  it("keep the kinds in the order the application lists them", () => {
    expect(parse("kind=event&kind=condition").kinds).toEqual(["condition", "event"]);
  });
});

describe("the API query for some filters", () => {
  it("sends nothing for the default view, so the API's own default applies", () => {
    expect(queryFromFilters(NO_FILTERS)).toEqual({
      factTypes: [],
      states: [],
      from: undefined,
      to: undefined,
    });
  });

  it("names the states a choice means", () => {
    expect(queryFromFilters({ ...NO_FILTERS, state: "confirmed" }).states).toEqual([
      "verified",
      "corrected",
    ]);
    expect(queryFromFilters({ ...NO_FILTERS, state: "rejected" }).states).toEqual(["rejected"]);
    expect(queryFromFilters({ ...NO_FILTERS, state: "all" }).states).toHaveLength(4);
  });
});
