import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import th from "./locales/th.json";

/** UI languages the app has translations for. Add a locale file and list it here to add one. */
export const supportedLanguages = ["th", "en"] as const;
export type SupportedLanguage = (typeof supportedLanguages)[number];

/** The language shown to someone who has not chosen one. */
export const DEFAULT_LANGUAGE: SupportedLanguage = "th";

// Each language must have exactly the keys of the other: a missing or extra key fails type checking.
// (Thai has no plural forms but keeps both `_one` and `_other` keys so the two files stay identical.)
export const resources = {
  th: { translation: th satisfies typeof en },
  en: { translation: en satisfies typeof th },
} as const;

// Makes t("some.key") a compile-time-checked call: unknown keys fail type checking.
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "translation";
    resources: (typeof resources)["en"];
  }
}

const STORAGE_KEY = "medatlas.language";

export function isSupportedLanguage(value: unknown): value is SupportedLanguage {
  return supportedLanguages.some((language) => language === value);
}

/**
 * The language to start in: the one the person chose last time, otherwise the default. Browser
 * storage can be unavailable (private windows, blocked site data), so it is only ever a convenience.
 */
export function resolveInitialLanguage(
  storage: Pick<Storage, "getItem"> | undefined = browserStorage(),
): SupportedLanguage {
  try {
    const stored = storage?.getItem(STORAGE_KEY);
    if (isSupportedLanguage(stored)) return stored;
  } catch {
    // storage is unavailable: fall through to the default
  }
  return DEFAULT_LANGUAGE;
}

function browserStorage(): Storage | undefined {
  try {
    return window.localStorage;
  } catch {
    return undefined;
  }
}

/** Initialise i18next synchronously (all resources are bundled). Safe to call more than once. */
export function initI18n(language: SupportedLanguage = resolveInitialLanguage()): typeof i18n {
  if (!i18n.isInitialized) {
    // Keep the page's declared language in step, for screen readers, hyphenation, and fonts.
    i18n.on("languageChanged", (next) => {
      document.documentElement.lang = next;
    });
    void i18n.use(initReactI18next).init({
      resources,
      lng: language,
      fallbackLng: "en",
      interpolation: { escapeValue: false }, // React already escapes
      initAsync: false,
    });
  }
  document.documentElement.lang = i18n.language;
  return i18n;
}

/** Switch the UI language and remember the choice for next time. */
export async function setLanguage(language: SupportedLanguage): Promise<void> {
  await i18n.changeLanguage(language);
  try {
    window.localStorage.setItem(STORAGE_KEY, language);
  } catch {
    // the choice still applies for this visit
  }
}
