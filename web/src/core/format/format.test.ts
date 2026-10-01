import { formatDateTime, formatNumber } from "./index";

describe("formatDateTime", () => {
  const instant = "2026-10-01T04:29:06Z";

  it("formats an ISO instant in the requested locale and time zone", () => {
    expect(formatDateTime(instant, { locale: "en-US", timeZone: "UTC" })).toBe(
      "Oct 1, 2026, 4:29:06 AM UTC",
    );
  });

  it("does not assume a locale: the same instant differs by locale and zone", () => {
    const us = formatDateTime(instant, { locale: "en-US", timeZone: "America/New_York" });
    const de = formatDateTime(instant, { locale: "de-DE", timeZone: "Europe/Berlin" });
    expect(us).not.toBe(de);
    expect(de).toContain("6:29:06");
  });

  it("accepts a Date", () => {
    expect(formatDateTime(new Date(instant), { locale: "en-GB", timeZone: "UTC" })).toContain(
      "2026",
    );
  });

  it("shows an invalid value as given instead of throwing", () => {
    expect(formatDateTime("not a date")).toBe("not a date");
  });
});

describe("formatNumber", () => {
  it("uses locale conventions for separators", () => {
    expect(formatNumber(1234567.5, { locale: "en-US" })).toBe("1,234,567.5");
    expect(formatNumber(1234567.5, { locale: "de-DE" })).toBe("1.234.567,5");
  });
});
