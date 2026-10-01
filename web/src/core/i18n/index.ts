import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";

/** UI languages the app has translations for. Add a locale file and list it here to add one. */
export const supportedLanguages = ["en"] as const;
export type SupportedLanguage = (typeof supportedLanguages)[number];

export const resources = { en: { translation: en } } as const;

// Makes t("some.key") a compile-time-checked call: unknown keys fail type checking.
declare module "i18next" {
  interface CustomTypeOptions {
    defaultNS: "translation";
    resources: (typeof resources)["en"];
  }
}

/** Initialise i18next synchronously (all resources are bundled). Safe to call more than once. */
export function initI18n(language: SupportedLanguage = "en"): typeof i18n {
  if (!i18n.isInitialized) {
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
