import { useTranslation } from "react-i18next";
import { type SupportedLanguage, setLanguage, supportedLanguages } from "@/core/i18n";
import styles from "./LanguageSwitcher.module.css";

/**
 * Each language is named in itself, so someone who cannot read the current language can still find
 * their own. The visible text is the short code; the full name is added for assistive technology, so
 * the accessible name contains what is on screen.
 */
const LANGUAGES: Record<SupportedLanguage, { code: string; name: string }> = {
  th: { code: "TH", name: "ภาษาไทย" },
  en: { code: "EN", name: "English" },
};

/** Switch the UI between the supported languages. The choice is remembered. */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const current = supportedLanguages.find((language) => language === i18n.resolvedLanguage);
  return (
    <fieldset className={styles.fieldset}>
      <legend className="visually-hidden">{t("shell.language")}</legend>
      <div className={styles.group}>
        {supportedLanguages.map((language) => (
          <button
            key={language}
            type="button"
            className={styles.option}
            aria-pressed={language === current}
            onClick={() => void setLanguage(language)}
          >
            {LANGUAGES[language].code}
            {/* A separate text node: a space inside the span would be trimmed from the name. */}{" "}
            <span lang={language} className="visually-hidden">
              {LANGUAGES[language].name}
            </span>
          </button>
        ))}
      </div>
    </fieldset>
  );
}
