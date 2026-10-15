import { useTranslation } from "react-i18next";
import { FACT_TYPES, type FactType } from "./api";
import styles from "./FactTypeFilter.module.css";

/**
 * Show every fact, or only the conditions, the observations, or the medication statements. Buttons
 * that say which one is chosen (`aria-pressed`), not links: choosing changes what this page shows, not
 * where you are.
 */
export function FactTypeFilter({
  value,
  onChange,
}: {
  value: FactType | undefined;
  onChange: (next: FactType | undefined) => void;
}) {
  const { t } = useTranslation();
  const options: { type: FactType | undefined; label: string }[] = [
    { type: undefined, label: t("facts.filter.all") },
    ...FACT_TYPES.map((type) => ({ type, label: t(`facts.filter.${type}`) })),
  ];
  return (
    <fieldset className={styles.filter}>
      <legend className="visually-hidden">{t("facts.filter.label")}</legend>
      {options.map((option) => (
        <button
          key={option.type ?? "all"}
          type="button"
          className={styles.option}
          aria-pressed={option.type === value}
          onClick={() => onChange(option.type)}
        >
          {option.label}
        </button>
      ))}
    </fieldset>
  );
}
