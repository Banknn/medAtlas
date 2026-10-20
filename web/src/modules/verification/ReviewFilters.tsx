import { useTranslation } from "react-i18next";
import { FACT_TYPES, type FactType, type VerificationState } from "@/components/fact/types";
import { REVIEW_STATES } from "./api";
import styles from "./ReviewFilters.module.css";

/**
 * Which facts to list: the ones still to review, or the ones already verified, corrected, or
 * rejected (so a decision can be reopened), and optionally one kind. Buttons that say which is
 * chosen (`aria-pressed`): choosing changes what this page lists, not where you are.
 */
export function ReviewFilters({
  state,
  factType,
  onState,
  onFactType,
}: {
  state: VerificationState;
  factType: FactType | undefined;
  onState: (next: VerificationState) => void;
  onFactType: (next: FactType | undefined) => void;
}) {
  const { t } = useTranslation();
  const kinds: { type: FactType | undefined; label: string }[] = [
    { type: undefined, label: t("facts.filter.all") },
    ...FACT_TYPES.map((type) => ({ type, label: t(`facts.filter.${type}`) })),
  ];
  return (
    <div className={styles.filters}>
      <fieldset className={styles.group}>
        <legend className={styles.legend}>{t("review.state.label")}</legend>
        {REVIEW_STATES.map((value) => (
          <button
            key={value}
            type="button"
            className={styles.option}
            aria-pressed={value === state}
            onClick={() => onState(value)}
          >
            {t(`review.state.${value}`)}
          </button>
        ))}
      </fieldset>
      <fieldset className={styles.group}>
        <legend className={styles.legend}>{t("review.kind.label")}</legend>
        {kinds.map((option) => (
          <button
            key={option.type ?? "all"}
            type="button"
            className={styles.option}
            aria-pressed={option.type === factType}
            onClick={() => onFactType(option.type)}
          >
            {option.label}
          </button>
        ))}
      </fieldset>
    </div>
  );
}
