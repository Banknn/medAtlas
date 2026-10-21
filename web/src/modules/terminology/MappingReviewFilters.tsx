import { useTranslation } from "react-i18next";
import { MAPPING_FIELDS, MAPPING_STATES, type MappingField, type MappingState } from "./api";
import styles from "./MappingReviewFilters.module.css";

/**
 * Which mappings to list: the ones still to review, or the ones already verified or rejected (so a
 * decision can be reopened), and optionally one kind of wording. Buttons that say which is chosen
 * (`aria-pressed`): choosing changes what this page lists, not where you are.
 */
export function MappingReviewFilters({
  state,
  field,
  onState,
  onField,
}: {
  state: MappingState;
  field: MappingField | undefined;
  onState: (next: MappingState) => void;
  onField: (next: MappingField | undefined) => void;
}) {
  const { t } = useTranslation();
  const fields: { value: MappingField | undefined; label: string }[] = [
    { value: undefined, label: t("mappingReview.filter.all") },
    ...MAPPING_FIELDS.map((value) => ({ value, label: t(`mappings.field.${value}`) })),
  ];
  return (
    <div className={styles.filters}>
      <fieldset className={styles.group}>
        <legend className={styles.legend}>{t("review.state.label")}</legend>
        {MAPPING_STATES.map((value) => (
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
        <legend className={styles.legend}>{t("mappingReview.filter.label")}</legend>
        {fields.map((option) => (
          <button
            key={option.value ?? "all"}
            type="button"
            className={styles.option}
            aria-pressed={option.value === field}
            onClick={() => onField(option.value)}
          >
            {option.label}
          </button>
        ))}
      </fieldset>
    </div>
  );
}
