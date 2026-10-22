import { describe, expect, it } from "vitest";
import {
  type ApiDate,
  domainOf,
  fromDay,
  MINIMUM_BAR,
  MINIMUM_MARK,
  markOf,
  packRows,
  periodEnd,
  periodStart,
  positionOf,
  spanOf,
  ticksFor,
} from "./geometry";

const date = (value: string, precision: ApiDate["precision"]): ApiDate => ({ value, precision });
const day = (iso: string) => periodStart(date(iso, "day"));

describe("a stated date is a whole period, never a made-up day", () => {
  it("covers the whole year, month, or day it names", () => {
    expect(fromDay(periodStart(date("1989", "year")))).toEqual({ year: 1989, month: 1, date: 1 });
    expect(fromDay(periodEnd(date("1989", "year")))).toEqual({ year: 1989, month: 12, date: 31 });
    expect(fromDay(periodStart(date("2021-03", "month")))).toEqual({
      year: 2021,
      month: 3,
      date: 1,
    });
    expect(fromDay(periodEnd(date("2021-03", "month")))).toEqual({
      year: 2021,
      month: 3,
      date: 31,
    });
    expect(periodStart(date("2024-03-04", "day"))).toBe(periodEnd(date("2024-03-04", "day")));
  });

  it("knows the length of February in a leap year and in a common year", () => {
    expect(fromDay(periodEnd(date("2024-02", "month"))).date).toBe(29);
    expect(fromDay(periodEnd(date("2023-02", "month"))).date).toBe(28);
    expect(fromDay(periodEnd(date("2024-12", "month")))).toEqual({
      year: 2024,
      month: 12,
      date: 31,
    });
  });

  it("counts days from 1970-01-01", () => {
    expect(day("1970-01-01")).toBe(0);
    expect(day("1970-01-02")).toBe(1);
    expect(day("1969-12-31")).toBe(-1);
  });
});

describe("the span of a time", () => {
  it("runs from the start of the first period to the end of the last", () => {
    const span = spanOf({ start: date("2024-03-04", "day"), end: date("2024-03-10", "day") });
    expect(span).toEqual({
      from: day("2024-03-04"),
      to: day("2024-03-10"),
      openAfter: false,
      openBefore: false,
    });
  });

  it("is one period when start and end are the same", () => {
    const span = spanOf({ start: date("1989", "year"), end: date("1989", "year") });
    expect(fromDay(span?.from ?? 0)).toMatchObject({ year: 1989, month: 1 });
    expect(fromDay(span?.to ?? 0)).toMatchObject({ year: 1989, month: 12, date: 31 });
  });

  it("keeps a missing end open instead of inventing one", () => {
    const span = spanOf({ start: date("2019", "year"), end: null });
    expect(span?.openAfter).toBe(true);
    expect(span?.openBefore).toBe(false);
    // Only the period the document states is covered: all of 2019, and not a day after it.
    expect(fromDay(span?.to ?? 0)).toMatchObject({ year: 2019, month: 12, date: 31 });
  });

  it("keeps a missing start open too", () => {
    const span = spanOf({ start: null, end: date("2019-06", "month") });
    expect(span?.openBefore).toBe(true);
    expect(fromDay(span?.from ?? 0)).toMatchObject({ year: 2019, month: 6, date: 1 });
  });

  it("is nothing when the time places no date", () => {
    expect(spanOf({ start: null, end: null })).toBeNull();
    expect(spanOf({})).toBeNull();
  });
});

describe("the axis", () => {
  const span = (from: string, to = from) => ({
    from: day(from),
    to: day(to),
    openAfter: false,
    openBefore: false,
  });

  it("is the data with a little air, and nothing when there is nothing to draw", () => {
    expect(domainOf([])).toBeNull();
    const domain = domainOf([span("2024-01-01", "2024-12-31")]);
    expect(domain).not.toBeNull();
    expect(domain?.start).toBeLessThan(day("2024-01-01"));
    expect(domain?.end).toBeGreaterThan(day("2024-12-31") + 1);
  });

  it("uses a chosen range exactly, both sides included", () => {
    const domain = domainOf([span("1989-01-01")], {
      from: day("2024-03-01"),
      to: day("2024-03-31"),
    });
    expect(domain).toEqual({ start: day("2024-03-01"), end: day("2024-03-31") + 1 });
  });

  it("uses a chosen side exactly and the data on the other", () => {
    const domain = domainOf([span("2024-03-04"), span("2024-03-09")], { from: day("2024-03-01") });
    expect(domain?.start).toBe(day("2024-03-01"));
    expect(domain?.end).toBeGreaterThan(day("2024-03-09"));
  });

  it("never draws less than two weeks, so a single day does not fill the width", () => {
    const domain = domainOf([span("2024-03-04")]);
    expect((domain?.end ?? 0) - (domain?.start ?? 0)).toBeGreaterThanOrEqual(14);
    expect(domain?.start).toBeLessThanOrEqual(day("2024-03-04"));
    expect(domain?.end).toBeGreaterThan(day("2024-03-04"));
  });

  it("draws a range with nothing in it", () => {
    const domain = domainOf([], { from: day("2024-03-01"), to: day("2024-03-31") });
    expect(domain).toEqual({ start: day("2024-03-01"), end: day("2024-03-31") + 1 });
  });

  it("places a day proportionally to its position", () => {
    const domain = { start: 0, end: 100 };
    expect(positionOf(0, domain, 500)).toBe(0);
    expect(positionOf(50, domain, 500)).toBe(250);
    expect(positionOf(100, domain, 500)).toBe(500);
  });
});

describe("ticks", () => {
  const between = (from: string, to: string) => ({ start: day(from), end: day(to) + 1 });

  it("are years over decades, months over a year, and days over a fortnight", () => {
    expect(ticksFor(between("1989-01-01", "2024-12-31"), 8).unit).toBe("year");
    expect(ticksFor(between("2024-01-01", "2024-12-31"), 8).unit).toBe("month");
    expect(ticksFor(between("2024-03-01", "2024-03-14"), 8).unit).toBe("day");
  });

  it("never exceed the room there is", () => {
    for (const [from, to] of [
      ["1900-01-01", "2024-12-31"],
      ["2020-01-01", "2024-12-31"],
      ["2024-01-01", "2024-06-30"],
      ["2024-03-01", "2024-03-20"],
    ] as const) {
      expect(ticksFor(between(from, to), 6).days.length).toBeLessThanOrEqual(6);
    }
  });

  it("fall on the first day of a year, and years that divide by the step", () => {
    const { unit, days } = ticksFor(between("1989-05-01", "2024-12-31"), 6);
    expect(unit).toBe("year");
    for (const tick of days) {
      const { year, month, date: d } = fromDay(tick);
      expect([month, d]).toEqual([1, 1]);
      expect(year % 10).toBe(0);
    }
  });

  it("start inside the axis and stay inside it", () => {
    const domain = between("2023-11-20", "2024-02-10");
    const { days } = ticksFor(domain, 8);
    expect(days.length).toBeGreaterThan(1);
    for (const tick of days) {
      expect(tick).toBeGreaterThanOrEqual(domain.start);
      expect(tick).toBeLessThan(domain.end);
    }
  });

  it("put weekly ticks on Mondays", () => {
    const { unit, days } = ticksFor(between("2024-03-01", "2024-04-25"), 8);
    expect(unit).toBe("day");
    const mondays = days.filter((tick) => (((tick + 3) % 7) + 7) % 7 === 0);
    expect(mondays).toHaveLength(days.length);
  });
});

describe("a mark on the axis", () => {
  const domain = { start: day("2024-01-01"), end: day("2024-12-31") + 1 };
  const span = (from: string, to = from, extra = {}) => ({
    from: day(from),
    to: day(to),
    openAfter: false,
    openBefore: false,
    ...extra,
  });

  it("is a bar as long as the period when it is long enough to see", () => {
    const mark = markOf(span("2024-03-01", "2024-03-31"), domain, 1000);
    expect(mark?.shape).toBe("bar");
    expect((mark?.x1 ?? 0) - (mark?.x0 ?? 0)).toBeGreaterThan(MINIMUM_MARK);
  });

  it("is a dot for one day even when the axis is zoomed so far that the day is wide", () => {
    const zoomed = { start: day("2024-03-01"), end: day("2024-03-15") };
    const mark = markOf(span("2024-03-04"), zoomed, 1000);
    expect(mark?.shape).toBe("dot");
    expect((mark?.x1 ?? 0) - (mark?.x0 ?? 0)).toBe(MINIMUM_MARK);
  });

  it("stays a bar for a month so short on a long axis that it is hardly visible", () => {
    const long = { start: day("1950-01-01"), end: day("2024-12-31") };
    const mark = markOf(span("2021-03-01", "2021-03-31"), long, 1000);
    expect(mark?.shape).toBe("bar");
    expect((mark?.x1 ?? 0) - (mark?.x0 ?? 0)).toBe(MINIMUM_BAR);
    expect(MINIMUM_BAR).toBeGreaterThan(MINIMUM_MARK); // so it is not mistaken for a day
  });

  it("is a dot for a day, centred where the day is", () => {
    const mark = markOf(span("2024-07-01"), domain, 1000);
    expect(mark?.shape).toBe("dot");
    const centre = ((mark?.x0 ?? 0) + (mark?.x1 ?? 0)) / 2;
    expect(centre).toBeCloseTo(positionOf(day("2024-07-01") + 0.5, domain, 1000), 0);
  });

  it("stays inside the axis, and says it was cut", () => {
    const early = markOf(span("2023-06-01", "2024-02-01"), domain, 1000);
    expect(early).toMatchObject({ x0: 0, clippedBefore: true, clippedAfter: false });
    const late = markOf(span("2024-11-01", "2025-06-01"), domain, 1000);
    expect(late).toMatchObject({ x1: 1000, clippedBefore: false, clippedAfter: true });
  });

  it("is nothing when it lies wholly outside the axis", () => {
    expect(markOf(span("2022-01-01", "2022-12-31"), domain, 1000)).toBeNull();
    expect(markOf(span("2025-01-01", "2025-12-31"), domain, 1000)).toBeNull();
  });

  it("keeps an open end open only where the end is on the axis", () => {
    const open = markOf(span("2024-03-01", "2024-03-31", { openAfter: true }), domain, 1000);
    expect(open?.openAfter).toBe(true);
    const cut = markOf(span("2024-03-01", "2025-03-31", { openAfter: true }), domain, 1000);
    expect(cut?.openAfter).toBe(false); // the axis ended before the document's period did
    expect(cut?.clippedAfter).toBe(true);
  });

  it("never leaves the axis even for a dot at its edge", () => {
    const first = markOf(span("2024-01-01"), domain, 1000);
    const last = markOf(span("2024-12-31"), domain, 1000);
    expect(first?.x0).toBeGreaterThanOrEqual(0);
    expect(last?.x1).toBeLessThanOrEqual(1000);
  });
});

describe("rows in a lane", () => {
  it("stack marks that would touch and reuse a row once there is room", () => {
    const rows = packRows(
      [
        { x0: 0, x1: 10 },
        { x0: 5, x1: 15 },
        { x0: 30, x1: 40 },
        { x0: 32, x1: 42 },
      ],
      4,
      5,
    );
    expect(rows).toEqual([0, 1, 0, 1]);
  });

  it("keeps a gap between neighbours in one row", () => {
    expect(
      packRows(
        [
          { x0: 0, x1: 10 },
          { x0: 12, x1: 22 },
        ],
        4,
        5,
      ),
    ).toEqual([0, 1]);
  });

  it("never drops a mark: past the last row they share the row they overlap least", () => {
    const marks = Array.from({ length: 20 }, () => ({ x0: 0, x1: 10 }));
    const rows = packRows(marks, 2, 3);
    expect(rows).toHaveLength(20);
    expect(Math.max(...rows)).toBe(2);
    expect(Math.min(...rows)).toBe(0);
  });

  it("is empty for an empty lane", () => {
    expect(packRows([], 4, 5)).toEqual([]);
  });
});
