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

export function formatNumber(
  value: number,
  options: FormatOptions & Intl.NumberFormatOptions = {},
): string {
  const { locale, timeZone: _ignored, ...numberOptions } = options;
  return new Intl.NumberFormat(locale ?? browserLocale(), numberOptions).format(value);
}
