import { describe, expect, it } from "vitest";
import type { TimelineItem } from "./api";
import { chartModel, MAX_ROWS } from "./chartModel";

type Kind = "event" | "procedure" | "medication_statement" | "observation" | "condition";

/** A dated fact with only what the chart reads. */
function item(
  id: string,
  type: Kind,
  start: string | null,
  end: string | null,
  precision: "year" | "month" | "day" = "day",
  placement: "dated" | "undated" = "dated",
): TimelineItem {
  const date = (value: string | null) => (value ? { value, precision } : null);
  return {
    placement: {
      kind: placement,
      undated_reason: placement === "dated" ? null : "not_stated",
    },
    document: { document_id: "d", version_id: "v", file_name: "f.txt", document_type: "note" },
    fact: {
      id,
      fact_type: type,
      ...(type === "condition"
        ? {}
        : { temporal: { start: date(start), end: date(end), precision } }),
    },
  } as unknown as TimelineItem;
}

const NONE = { from: "", to: "" };

describe("what the chart draws", () => {
  it("is nothing when no fact is dated", () => {
    expect(chartModel([], 800, NONE)).toBeNull();
    expect(
      chartModel([item("a", "condition", null, null, "day", "undated")], 800, NONE),
    ).toBeNull();
  });

  it("has a lane for each kind that has a dated fact, in a fixed order", () => {
    const model = chartModel(
      [
        item("o", "observation", "2024-03-04", "2024-03-04"),
        item("e", "event", "2024-03-04", "2024-03-04"),
        item("m", "medication_statement", "2019", null, "year"),
      ],
      800,
      NONE,
    );
    expect(model?.lanes.map((lane) => lane.type)).toEqual([
      "event",
      "medication_statement",
      "observation",
    ]);
  });

  it("never draws an undated fact", () => {
    const model = chartModel(
      [
        item("a", "event", "2024-03-04", "2024-03-04"),
        item("b", "procedure", null, null, "day", "undated"),
      ],
      800,
      NONE,
    );
    expect(model?.lanes.map((lane) => lane.type)).toEqual(["event"]);
  });

  it("draws a year as a bar and a day as a dot, on the same axis", () => {
    const model = chartModel(
      [
        item("year", "procedure", "1989", "1989", "year"),
        item("day", "procedure", "2024-03-04", "2024-03-04"),
      ],
      1000,
      NONE,
    );
    const shapes = Object.fromEntries(
      model?.lanes[0]?.marks.map((m) => [m.item.fact.id, m.mark.shape]) ?? [],
    );
    expect(shapes).toEqual({ year: "bar", day: "dot" });
  });

  it("keeps a missing end open, not extended", () => {
    const model = chartModel([item("m", "medication_statement", "2019", null, "year")], 1000, NONE);
    expect(model?.lanes[0]?.marks[0]?.mark.openAfter).toBe(true);
  });

  it("stacks marks that fall together and says nothing is crowded while they fit", () => {
    const together = Array.from({ length: 3 }, (_, n) =>
      item(`c${n}`, "observation", "2024-03-04", "2024-03-04"),
    );
    const model = chartModel(together, 1000, NONE);
    const rows = model?.lanes[0]?.marks.map((m) => m.row).sort();
    expect(rows).toEqual([0, 1, 2]);
    expect(model?.crowded).toBe(false);
  });

  it("says so when a lane runs out of rows and marks overlap", () => {
    const many = Array.from({ length: MAX_ROWS + 3 }, (_, n) =>
      item(`c${n}`, "observation", "2024-03-04", "2024-03-04"),
    );
    const model = chartModel(many, 1000, NONE);
    expect(model?.lanes[0]?.rows).toBe(MAX_ROWS);
    expect(model?.crowded).toBe(true);
    // And none is dropped.
    expect(model?.lanes[0]?.marks).toHaveLength(MAX_ROWS + 3);
  });

  it("uses a chosen range as the axis exactly, and leaves out what lies outside it", () => {
    const model = chartModel(
      [
        item("in", "event", "2024-03-04", "2024-03-04"),
        item("out", "event", "1989", "1989", "year"),
      ],
      1000,
      { from: "2024-03-01", to: "2024-03-31" },
    );
    expect(model?.lanes[0]?.marks.map((m) => m.item.fact.id)).toEqual(["in"]);
    expect(model?.lanes[0]?.count).toBe(2); // counted, though not on this axis
  });
});
