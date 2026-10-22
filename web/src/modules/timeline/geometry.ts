/**
 * Where facts sit on a time axis, as plain arithmetic on whole days (UTC), with no DOM.
 *
 * A fact's time arrives as `{value, precision}` dates: `"2021-03"` at month precision is the whole of
 * March 2021, `"1989"` at year precision is the whole of 1989. Nothing here makes a date more precise
 * than it was stated: a period is drawn as a bar as long as the period, and only a day is a dot. A
 * start with no end stated is drawn as its own period followed by an open end, never as lasting to
 * today. Everything is checked by `geometry.test.ts`.
 */

export type DatePrecision = "year" | "month" | "day";

/** A date as the API sends it. */
export interface ApiDate {
  value: string;
  precision: DatePrecision;
}

const DAY_MS = 86_400_000;

/** The calendar parts of a stated date. A missing month or day is the first, as in the API. */
function parts(value: string): [number, number, number] {
  const [year = 1970, month = 1, day = 1] = value.split("-").map(Number);
  return [year, month, day];
}

/** Whole days since 1970-01-01 (UTC) of a calendar day. Years below 100 are not read as 19xx. */
function toDay(year: number, month: number, day: number): number {
  const date = new Date(0);
  date.setUTCFullYear(year, month - 1, day);
  return Math.round(date.getTime() / DAY_MS);
}

/** The calendar day that a count of days since 1970-01-01 names. */
export function fromDay(day: number): { year: number; month: number; date: number } {
  const date = new Date(day * DAY_MS);
  return { year: date.getUTCFullYear(), month: date.getUTCMonth() + 1, date: date.getUTCDate() };
}

/** The first day of the period a stated date names (the whole year, month, or day). */
export function periodStart(date: ApiDate): number {
  const [year, month, day] = parts(date.value);
  if (date.precision === "year") return toDay(year, 1, 1);
  if (date.precision === "month") return toDay(year, month, 1);
  return toDay(year, month, day);
}

/** The last day, inclusive, of the period a stated date names. */
export function periodEnd(date: ApiDate): number {
  const [year, month, day] = parts(date.value);
  if (date.precision === "year") return toDay(year + 1, 1, 1) - 1;
  if (date.precision === "month") return toDay(year, month + 1, 1) - 1;
  return toDay(year, month, day);
}

/** The days a fact's time covers, and which ends the document leaves open. */
export interface Span {
  /** First day covered (inclusive). */
  from: number;
  /** Last day covered (inclusive). */
  to: number;
  /** A start is stated but no end: the line after `to` is unknown, not empty. */
  openAfter: boolean;
  /** An end is stated but no start. */
  openBefore: boolean;
}

/**
 * The span of a time that places a date, or null when it places none. With both bounds, the span runs
 * from the start of the first period to the end of the last. With one bound, it is that bound's own
 * period, and the other side is open.
 */
export function spanOf(time: { start?: ApiDate | null; end?: ApiDate | null }): Span | null {
  const { start, end } = time;
  if (start && end) {
    return { from: periodStart(start), to: periodEnd(end), openAfter: false, openBefore: false };
  }
  if (start) {
    return { from: periodStart(start), to: periodEnd(start), openAfter: true, openBefore: false };
  }
  if (end) {
    return { from: periodStart(end), to: periodEnd(end), openAfter: false, openBefore: true };
  }
  return null;
}

/** The part of the axis that is drawn: days `start` up to and not including `end`. */
export interface Domain {
  start: number;
  end: number;
}

/** The shortest axis drawn, in days, so that one day does not fill the whole width. */
const MINIMUM_DOMAIN_DAYS = 14;

/**
 * The axis for some spans and an optional chosen range (days, inclusive). A chosen side is used
 * exactly, however short the result; a side that is not chosen is the data's, with a little air, and
 * is lengthened if the axis would be shorter than two weeks. Null when there is nothing to draw (no
 * span and no range).
 */
export function domainOf(
  spans: readonly Span[],
  range: { from?: number; to?: number } = {},
): Domain | null {
  const chosenStart = range.from;
  const chosenEnd = range.to === undefined ? undefined : range.to + 1;
  let start = chosenStart;
  let end = chosenEnd;
  if (spans.length > 0) {
    const first = Math.min(...spans.map((span) => span.from));
    const last = Math.max(...spans.map((span) => span.to)) + 1;
    const air = Math.max(1, Math.ceil((last - first) * 0.04));
    start ??= first - air;
    end ??= last + air;
  }
  if (start === undefined && end === undefined) return null;
  if (start !== undefined && end !== undefined) {
    if (end <= start) return { start, end: start + 1 };
    if (end - start >= MINIMUM_DOMAIN_DAYS) return { start, end };
    // Too short to be drawn well: lengthen the side that was not chosen, or both evenly.
    if (chosenStart !== undefined && chosenEnd === undefined) {
      return { start, end: start + MINIMUM_DOMAIN_DAYS };
    }
    if (chosenEnd !== undefined && chosenStart === undefined) {
      return { start: end - MINIMUM_DOMAIN_DAYS, end };
    }
    if (chosenStart === undefined && chosenEnd === undefined) {
      const first = Math.floor((start + end - MINIMUM_DOMAIN_DAYS) / 2);
      return { start: first, end: first + MINIMUM_DOMAIN_DAYS };
    }
    return { start, end }; // both chosen: used exactly
  }
  // Only one side is known (a range with one side chosen and nothing to draw).
  if (start !== undefined) return { start, end: start + MINIMUM_DOMAIN_DAYS };
  return { start: (end as number) - MINIMUM_DOMAIN_DAYS, end: end as number };
}

/** Where a day falls, in pixels, on an axis `width` pixels wide. */
export function positionOf(day: number, domain: Domain, width: number): number {
  return ((day - domain.start) / (domain.end - domain.start)) * width;
}

export type TickUnit = "day" | "month" | "year";

export interface Ticks {
  unit: TickUnit;
  /** The first day of each tick. */
  days: number[];
}

const STEPS: readonly (readonly [TickUnit, number])[] = [
  ["day", 1],
  ["day", 2],
  ["day", 7],
  ["day", 14],
  ["month", 1],
  ["month", 2],
  ["month", 3],
  ["month", 6],
  ["year", 1],
  ["year", 2],
  ["year", 5],
  ["year", 10],
  ["year", 20],
  ["year", 50],
  ["year", 100],
  ["year", 200],
];

/** A Monday on or after a day (day 0, 1970-01-01, was a Thursday). */
function nextMonday(day: number): number {
  const weekday = (((day + 3) % 7) + 7) % 7; // 0 = Monday
  return weekday === 0 ? day : day + (7 - weekday);
}

function ticksAt(domain: Domain, unit: TickUnit, step: number): number[] {
  const days: number[] = [];
  if (unit === "day") {
    let day = step === 7 ? nextMonday(domain.start) : domain.start;
    while (day < domain.end) {
      days.push(day);
      day += step;
    }
    return days;
  }
  const first = fromDay(domain.start);
  if (unit === "month") {
    // Months are counted from January, so a step of three gives January, April, July, October.
    const monthDay = (index: number) => toDay(Math.floor(index / 12), (index % 12) + 1, 1);
    let index = first.year * 12 + (first.month - 1);
    while (index % step !== 0 || monthDay(index) < domain.start) index += 1;
    while (monthDay(index) < domain.end) {
      days.push(monthDay(index));
      index += step;
    }
    return days;
  }
  let year = first.year;
  while (year % step !== 0 || toDay(year, 1, 1) < domain.start) year += 1;
  while (toDay(year, 1, 1) < domain.end) {
    days.push(toDay(year, 1, 1));
    year += step;
  }
  return days;
}

/**
 * The finest ticks that fit: the first step, from days up to centuries, that gives no more than
 * `maxTicks`. Falls back to the coarsest step.
 */
export function ticksFor(domain: Domain, maxTicks: number): Ticks {
  const limit = Math.max(2, maxTicks);
  let last: Ticks = { unit: "year", days: [] };
  for (const [unit, step] of STEPS) {
    const days = ticksAt(domain, unit, step);
    last = { unit, days };
    if (days.length <= limit) return last;
  }
  return last;
}

/** The size of a dot (one day), and the least width of a bar (a longer period), in pixels. A bar
 * is wider than a dot so that a month or a year too short to see is not mistaken for a day. */
export const MINIMUM_MARK = 10;
export const MINIMUM_BAR = 16;

export interface Mark {
  /** Left and right edge in pixels, inside `[0, width]`. */
  x0: number;
  x1: number;
  /** One day is a dot, however far the axis is zoomed; a longer period is a bar. */
  shape: "dot" | "bar";
  /** The period starts before the axis, or ends after it. */
  clippedBefore: boolean;
  clippedAfter: boolean;
  /** The document leaves the end (or the start) of the period open. */
  openBefore: boolean;
  openAfter: boolean;
}

/** A span on the axis, or null when it lies wholly outside it. */
export function markOf(span: Span, domain: Domain, width: number): Mark | null {
  const rawStart = positionOf(span.from, domain, width);
  const rawEnd = positionOf(span.to + 1, domain, width);
  if (rawEnd <= 0 || rawStart >= width) return null;
  const clippedBefore = rawStart < 0;
  const clippedAfter = rawEnd > width;
  let x0 = Math.max(0, rawStart);
  let x1 = Math.min(width, rawEnd);
  const shape: Mark["shape"] = span.from === span.to ? "dot" : "bar";
  const least = shape === "dot" ? MINIMUM_MARK : MINIMUM_BAR;
  if (x1 - x0 < least || shape === "dot") {
    // A day is a dot at the middle of the day. A longer period too short to see keeps its middle and
    // is given the least width that can be seen; it stays a bar, so it is not mistaken for a day.
    const middle = (x0 + x1) / 2;
    x0 = Math.max(0, Math.min(width - least, middle - least / 2));
    x1 = x0 + least;
  }
  return {
    x0,
    x1,
    shape,
    clippedBefore,
    clippedAfter,
    openBefore: span.openBefore && !clippedBefore,
    openAfter: span.openAfter && !clippedAfter,
  };
}

/** How far an open end is drawn past its period, in pixels. */
export const OPEN_END = 14;

/**
 * Which row of a lane each mark goes in, so that marks that would touch are stacked instead of
 * overlapping. Marks are taken in the order given (by start) and each goes in the first row it fits;
 * past `maxRows` a mark shares the row where it overlaps least, so none is dropped. Returns the row
 * of each mark, in the order given.
 */
export function packRows(
  marks: readonly { x0: number; x1: number }[],
  gap: number,
  maxRows: number,
): number[] {
  const ends: number[] = [];
  return marks.map((mark) => {
    let row = ends.findIndex((end) => end + gap <= mark.x0);
    if (row === -1) {
      if (ends.length < maxRows) {
        row = ends.length;
        ends.push(Number.NEGATIVE_INFINITY);
      } else {
        row = ends.indexOf(Math.min(...ends));
      }
    }
    ends[row] = Math.max(ends[row] ?? Number.NEGATIVE_INFINITY, mark.x1);
    return row;
  });
}
