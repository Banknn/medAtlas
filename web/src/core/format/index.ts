/**
 * Formatting for dates and numbers. Nothing in the app formats these itself, so locale, time zone,
 * and number conventions are decided in one place and never assumed.
 *
 * The locale used for formatting is the person's browser locale (which includes region, e.g. en-GB),
 * independent of which UI language is available.
 */

export interface FormatOptions {
  /** BCP 47 locale tag. Defaults to the browser's preferred locale. */
  locale?: string;
  /** IANA time zone name. Defaults to the browser's time zone. */
  timeZone?: string;
}

export function browserLocale(): string {
  return navigator.languages?.[0] ?? navigator.language ?? "en";
}

/** Format an instant (a Date or an ISO 8601 string) with date, time, and time zone name. */
export function formatDateTime(value: Date | string, options: FormatOptions = {}): string {
  const date = typeof value === "string" ? new Date(value) : value;
  // An invalid date is shown as given, never thrown: a bad value must not blank the whole screen.
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(options.locale ?? browserLocale(), {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    second: "2-digit",
    timeZoneName: "short",
    ...(options.timeZone ? { timeZone: options.timeZone } : {}),
  }).format(date);
}

/**
 * A compact date and time for lists ("Oct 1, 2026, 4:29 AM"): no seconds and no time zone name. Detail
 * views use `formatDateTime`, where the exact moment matters. An invalid value is shown as given.
 */
export function formatDateTimeShort(value: Date | string, options: FormatOptions = {}): string {
  const date = typeof value === "string" ? new Date(value) : value;
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat(options.locale ?? browserLocale(), {
    dateStyle: "medium",
    timeStyle: "short",
    ...(options.timeZone ? { timeZone: options.timeZone } : {}),
  }).format(date);
}

export function formatNumber(
  value: number,
  options: FormatOptions & Intl.NumberFormatOptions = {},
): string {
  const { locale, timeZone: _ignored, ...numberOptions } = options;
  return new Intl.NumberFormat(locale ?? browserLocale(), numberOptions).format(value);
}

/** A file size such as "12.4 kB", with the locale's number conventions. Decimal (1000-based) units. */
export function formatBytes(bytes: number, options: Pick<FormatOptions, "locale"> = {}): string {
  const units = ["byte", "kilobyte", "megabyte", "gigabyte"] as const;
  let value = bytes;
  let index = 0;
  while (value >= 1000 && index < units.length - 1) {
    value /= 1000;
    index += 1;
  }
  return new Intl.NumberFormat(options.locale ?? browserLocale(), {
    style: "unit",
    unit: units[index],
    unitDisplay: "short",
    maximumFractionDigits: index === 0 ? 0 : 1,
  }).format(value);
}

export type DatePrecision = "year" | "month" | "day";

/** A date known only to some precision, as the API sends it (`{ value: "1984-03", precision }`). */
export interface PartialDate {
  value: string;
  precision: DatePrecision;
}

/**
 * Format a date to its stated precision: a year-only date is shown as a year, never as a fake day.
 * Dates have no time zone, so they are formatted in UTC and cannot shift by a day. A value that does
 * not parse is shown as given.
 */
export function formatPartialDate(
  date: PartialDate,
  options: Pick<FormatOptions, "locale"> = {},
): string {
  const [year, month = 1, day = 1] = date.value.split("-").map(Number);
  if (year === undefined || [year, month, day].some(Number.isNaN)) return date.value;
  const instant = new Date(0);
  instant.setUTCFullYear(year, month - 1, day);
  if (Number.isNaN(instant.getTime())) return date.value;
  const style: Intl.DateTimeFormatOptions =
    date.precision === "year"
      ? { year: "numeric" }
      : date.precision === "month"
        ? { year: "numeric", month: "long" }
        : { dateStyle: "medium" };
  return new Intl.DateTimeFormat(options.locale ?? browserLocale(), {
    ...style,
    timeZone: "UTC",
  }).format(instant);
}
