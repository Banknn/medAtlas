import { describe, expect, it } from "vitest";
import type { TimelineItem } from "./api";
import { groupByReason, groupByYear, yearOf } from "./grouping";

const dated = (id: string, start: string | null, end: string | null = start) =>
  ({
    placement: { kind: "dated", undated_reason: null },
    fact: {
      id,
      fact_type: "event",
      temporal: {
        start: start ? { value: start, precision: "day" } : null,
        end: end ? { value: end, precision: "day" } : null,
      },
    },
  }) as unknown as TimelineItem;

const undated = (id: string, reason: "not_stated" | "unresolved" | "not_read") =>
  ({
    placement: { kind: "undated", undated_reason: reason },
    fact: { id, fact_type: "condition" },
  }) as unknown as TimelineItem;

describe("grouping dated facts by year", () => {
  it("lists a fact under the year its period starts", () => {
    expect(yearOf(dated("a", "2023-12-30", "2024-01-02"))).toBe(2023);
  });

  it("falls back to the year it ends when only that is stated", () => {
    expect(yearOf(dated("a", null, "2019-06-01"))).toBe(2019);
  });

  it("keeps the order given and starts a group when the year changes", () => {
    const groups = groupByYear([
      dated("a", "1989-01-01"),
      dated("b", "2024-03-04"),
      dated("c", "2024-03-09"),
    ]);
    expect(groups.map((g) => [g.year, g.items.map((i) => i.fact.id)])).toEqual([
      [1989, ["a"]],
      [2024, ["b", "c"]],
    ]);
  });

  it("has no groups when there is nothing dated", () => {
    expect(groupByYear([])).toEqual([]);
  });
});

describe("grouping undated facts by the reason they have no place", () => {
  it("keeps the three reasons apart, in a fixed order, and leaves out the empty ones", () => {
    const groups = groupByReason([
      undated("a", "not_read"),
      undated("b", "not_stated"),
      undated("c", "not_read"),
    ]);
    expect(groups.map((g) => [g.reason, g.items.map((i) => i.fact.id)])).toEqual([
      ["not_stated", ["b"]],
      ["not_read", ["a", "c"]],
    ]);
  });

  it("puts words that could not be placed first, since they may be placed with a date", () => {
    const groups = groupByReason([undated("a", "not_stated"), undated("b", "unresolved")]);
    expect(groups.map((g) => g.reason)).toEqual(["unresolved", "not_stated"]);
  });
});
