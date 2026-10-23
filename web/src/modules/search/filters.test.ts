import {
  filtersFromParams,
  isNarrowed,
  NO_FILTERS,
  paramsFromFilters,
  queryFromFilters,
  rangeIsInverted,
} from "./filters";

describe("search filters", () => {
  it("is the default view when the address says nothing", () => {
    expect(filtersFromParams(new URLSearchParams())).toEqual(NO_FILTERS);
    expect(isNarrowed(NO_FILTERS)).toBe(false);
  });

  it("round-trips through the address", () => {
    const filters = {
      q: "chest pain",
      types: ["lab_report", "note"] as const,
      state: "confirmed" as const,
      from: "2024-01-01",
      to: "2024-12-31",
    };
    const params = paramsFromFilters(filters);
    expect(params.toString()).toBe(
      "q=chest+pain&type=lab_report&type=note&state=confirmed&from=2024-01-01&to=2024-12-31",
    );
    expect(filtersFromParams(params)).toEqual(filters);
  });

  it("leaves the default out of the address", () => {
    expect(paramsFromFilters({ ...NO_FILTERS, q: "  " }).toString()).toBe("");
  });

  it("ignores what it does not know, rather than trusting the address", () => {
    const params = new URLSearchParams(
      "type=x-ray&type=note&state=everything&from=yesterday&to=2024-02-31",
    );
    expect(filtersFromParams(params)).toEqual({ ...NO_FILTERS, types: ["note"] });
  });

  it("turns the state choice into the states the API asks for", () => {
    const states = (state: Parameters<typeof queryFromFilters>[0]["state"]) =>
      queryFromFilters({ ...NO_FILTERS, q: "a", state }).states;
    expect(states("notRejected")).toEqual([]); // the API's own default view
    expect(states("confirmed")).toEqual(["verified", "corrected"]);
    expect(states("unverified")).toEqual(["unverified"]);
    expect(states("rejected")).toEqual(["rejected"]);
    expect(states("all")).toEqual(["unverified", "verified", "corrected", "rejected"]);
  });

  it("trims the words and sends no empty date", () => {
    const query = queryFromFilters({ ...NO_FILTERS, q: "  diabetes ", from: "" });
    expect(query).toMatchObject({ q: "diabetes", from: undefined, to: undefined });
  });

  it("knows when the range ends before it starts", () => {
    expect(rangeIsInverted({ ...NO_FILTERS, from: "2024-05-01", to: "2024-04-01" })).toBe(true);
    expect(rangeIsInverted({ ...NO_FILTERS, from: "2024-05-01", to: "2024-05-01" })).toBe(false);
    expect(rangeIsInverted({ ...NO_FILTERS, from: "2024-05-01" })).toBe(false);
  });
});
