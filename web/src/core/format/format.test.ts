import {
  formatBytes,
  formatDateTime,
  formatDateTimeShort,
  formatNumber,
  formatPartialDate,
} from "./index";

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

describe("formatDateTimeShort", () => {
  const instant = "2026-10-01T04:29:06Z";

  it("drops the seconds and the time zone name, and follows the locale", () => {
    expect(formatDateTimeShort(instant, { locale: "en-US", timeZone: "UTC" })).toBe(
      "Oct 1, 2026, 4:29 AM",
    );
    expect(formatDateTimeShort(instant, { locale: "de-DE", timeZone: "UTC" })).toBe(
      "01.10.2026, 04:29",
    );
  });

  it("stays short in Thai, where the full format spells out hours, minutes, and seconds", () => {
    const short = formatDateTimeShort(instant, { locale: "th-TH", timeZone: "UTC" });
    const full = formatDateTime(instant, { locale: "th-TH", timeZone: "UTC" });
    expect(short).toContain("04:29");
    expect(short.length).toBeLessThan(full.length);
  });

  it("uses the requested time zone", () => {
    expect(formatDateTimeShort(instant, { locale: "en-US", timeZone: "Asia/Bangkok" })).toBe(
      "Oct 1, 2026, 11:29 AM",
    );
  });

  it("shows an invalid value as given instead of throwing", () => {
    expect(formatDateTimeShort("not a date")).toBe("not a date");
  });
});

describe("formatNumber", () => {
  it("uses locale conventions for separators", () => {
    expect(formatNumber(1234567.5, { locale: "en-US" })).toBe("1,234,567.5");
    expect(formatNumber(1234567.5, { locale: "de-DE" })).toBe("1.234.567,5");
  });
});

describe("formatBytes", () => {
  it("scales to a readable unit with locale number conventions", () => {
    expect(formatBytes(0, { locale: "en-US" })).toBe("0 byte");
    expect(formatBytes(512, { locale: "en-US" })).toBe("512 byte");
    expect(formatBytes(12_400, { locale: "en-US" })).toBe("12.4 kB");
    expect(formatBytes(3_500_000, { locale: "en-US" })).toBe("3.5 MB");
    expect(formatBytes(12_400, { locale: "de-DE" })).toBe("12,4 kB");
  });
});

describe("formatPartialDate", () => {
  it("shows a date only to the precision it was recorded with", () => {
    expect(formatPartialDate({ value: "1984", precision: "year" }, { locale: "en-US" })).toBe(
      "1984",
    );
    expect(formatPartialDate({ value: "1984-03", precision: "month" }, { locale: "en-US" })).toBe(
      "March 1984",
    );
    expect(formatPartialDate({ value: "1984-03-15", precision: "day" }, { locale: "en-US" })).toBe(
      "Mar 15, 1984",
    );
  });

  it("follows the locale", () => {
    const text = formatPartialDate({ value: "1984-03-15", precision: "day" }, { locale: "de-DE" });
    expect(text).toContain("15");
    expect(text).not.toBe("Mar 15, 1984");
  });

  it("never shifts a date by a day, whatever the machine's time zone", () => {
    const original = process.env.TZ;
    try {
      process.env.TZ = "Pacific/Kiritimati"; // UTC+14, where local midnight is the day before in UTC
      expect(
        formatPartialDate({ value: "1984-01-01", precision: "day" }, { locale: "en-US" }),
      ).toBe("Jan 1, 1984");
    } finally {
      process.env.TZ = original;
    }
  });

  it("shows a value that does not parse as given instead of throwing", () => {
    expect(formatPartialDate({ value: "soon", precision: "day" })).toBe("soon");
  });
});
