import i18n from "i18next";
import { vi } from "vitest";
import {
  DEFAULT_LANGUAGE,
  isSupportedLanguage,
  resolveInitialLanguage,
  setLanguage,
  supportedLanguages,
} from "./index";
import en from "./locales/en.json";
import th from "./locales/th.json";

/** `{ a: { b: "x" } }` becomes `{ "a.b": "x" }`. */
function flatten(tree: object, prefix = ""): Record<string, string> {
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(tree)) {
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === "string") out[path] = value;
    else Object.assign(out, flatten(value as object, path));
  }
  return out;
}

const english = flatten(en);
const thai = flatten(th);
const placeholders = (text: string) =>
  [...text.matchAll(/\{\{\s*(\w+)\s*\}\}/g)].map((m) => m[1]).sort();

/** Strings that are legitimately the same in both languages (names, not words). */
const SAME_IN_BOTH = new Set(["app.name"]);

describe("translation files", () => {
  it("have exactly the same keys, so no screen can be missing its Thai text", () => {
    const onlyEnglish = Object.keys(english).filter((key) => !(key in thai));
    const onlyThai = Object.keys(thai).filter((key) => !(key in english));
    expect({ onlyEnglish, onlyThai }).toEqual({ onlyEnglish: [], onlyThai: [] });
  });

  it("use the same {{placeholders}} in every language", () => {
    const mismatched = Object.keys(english)
      .filter((key) => key in thai)
      .filter(
        (key) => placeholders(english[key] ?? "").join() !== placeholders(thai[key] ?? "").join(),
      );
    expect(mismatched).toEqual([]);
  });

  it("contain no empty strings", () => {
    const empty = [...Object.entries(english), ...Object.entries(thai)]
      .filter(([, text]) => text.trim() === "")
      .map(([key]) => key);
    expect(empty).toEqual([]);
  });

  it("have no English left in the Thai file, apart from names", () => {
    const untranslated = Object.keys(thai).filter(
      (key) => !SAME_IN_BOTH.has(key) && thai[key] === english[key],
    );
    expect(untranslated).toEqual([]);
  });

  it("write Thai in Thai script", () => {
    const notThai = Object.entries(thai)
      .filter(([key]) => !SAME_IN_BOTH.has(key))
      .filter(([, text]) => !/[฀-๿]/.test(text))
      .map(([key]) => key);
    expect(notThai).toEqual([]);
  });
});

describe("choosing the language", () => {
  it("defaults to Thai", () => {
    expect(DEFAULT_LANGUAGE).toBe("th");
    expect(supportedLanguages).toEqual(["th", "en"]);
  });

  it("starts in Thai when nothing has been chosen", () => {
    expect(resolveInitialLanguage({ getItem: () => null })).toBe("th");
  });

  it("starts in the language the person chose last time", () => {
    expect(resolveInitialLanguage({ getItem: () => "en" })).toBe("en");
    expect(resolveInitialLanguage({ getItem: () => "th" })).toBe("th");
  });

  it("ignores a remembered value that is not a supported language", () => {
    for (const stored of ["fr", "", "EN", "th-TH", "undefined"]) {
      expect(resolveInitialLanguage({ getItem: () => stored })).toBe("th");
    }
    expect(isSupportedLanguage("th")).toBe(true);
    expect(isSupportedLanguage("fr")).toBe(false);
  });

  it("falls back to Thai when browser storage is unavailable", () => {
    const blocked = {
      getItem: () => {
        throw new Error("storage is blocked");
      },
    };
    expect(resolveInitialLanguage(blocked)).toBe("th");
    expect(resolveInitialLanguage(undefined)).toBe("th");
  });

  it("switches the text, the page's declared language, and remembers the choice", async () => {
    await setLanguage("th");
    expect(i18n.t("nav.documents")).toBe("เอกสาร");
    expect(document.documentElement.lang).toBe("th");
    expect(resolveInitialLanguage(window.localStorage)).toBe("th");

    await setLanguage("en");
    expect(i18n.t("nav.documents")).toBe("Documents");
    expect(document.documentElement.lang).toBe("en");
    expect(resolveInitialLanguage(window.localStorage)).toBe("en");
  });

  it("still switches when the choice cannot be remembered", async () => {
    const blocked = vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("storage is blocked");
    });
    try {
      await expect(setLanguage("th")).resolves.toBeUndefined();
      expect(i18n.t("nav.documents")).toBe("เอกสาร");
    } finally {
      blocked.mockRestore();
    }
  });

  it("counts versions in Thai, which has no plural forms", () => {
    expect(i18n.t("documents.versionCount", { count: 1, lng: "th" })).toBe("1 เวอร์ชัน");
    expect(i18n.t("documents.versionCount", { count: 2, lng: "th" })).toBe("2 เวอร์ชัน");
    expect(i18n.t("documents.versionCount", { count: 1, lng: "en" })).toBe("1 version");
    expect(i18n.t("documents.versionCount", { count: 2, lng: "en" })).toBe("2 versions");
  });
});
