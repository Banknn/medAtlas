import { useTranslation } from "react-i18next";
import { SEARCH_MODES, type SearchMode } from "./api";
import styles from "./SearchModeChoice.module.css";

/**
 * How passages are found: by words (the keyword search of M11) or by meaning (a test-only embedder
 * that compares patterns of characters). It is a choice of the search, kept in the address with the
 * words, and it never changes the facts, which are always found by words. The hint under it says
 * what the chosen mode does and does not do.
 */
export function SearchModeChoice({
  mode,
  onChange,
}: {
  mode: SearchMode;
  onChange: (mode: SearchMode) => void;
}) {
  const { t } = useTranslation();
  return (
    <fieldset className={styles.mode}>
      <legend className={styles.legend}>{t("search.mode.label")}</legend>
      {SEARCH_MODES.map((choice) => (
        <label key={choice} className={styles.choice}>
          <input
            type="radio"
            name="search-mode"
            value={choice}
            checked={mode === choice}
            onChange={() => onChange(choice)}
          />
          {t(`search.mode.${choice}`)}
        </label>
      ))}
    </fieldset>
  );
}
