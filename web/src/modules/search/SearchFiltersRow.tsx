import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { DOCUMENT_TYPES, type DocumentType } from "./api";
import {
  isNarrowed,
  rangeIsInverted,
  type SearchFilters,
  STATE_CHOICES,
  type StateChoice,
} from "./filters";
import styles from "./SearchFiltersRow.module.css";

/**
 * The row of filters under the words. A document type is searched when its box is checked, and no
 * filter on types means every box is checked; at least one stays checked. The state chooses which
 * facts are listed (rejected ones only on request, as everywhere). The dates keep what has a date
 * overlapping them and never remove what has none, which the hint says.
 */
export function SearchFiltersRow({
  filters,
  onChange,
  onClear,
}: {
  filters: SearchFilters;
  /** Asks for a change to the filters as they are now, so two quick changes both count. */
  onChange: (update: (current: SearchFilters) => SearchFilters) => void;
  onClear: () => void;
}) {
  const { t } = useTranslation();
  const shown: readonly DocumentType[] = filters.types.length > 0 ? filters.types : DOCUMENT_TYPES;

  function toggle(type: DocumentType) {
    const next = shown.includes(type)
      ? shown.filter((kind) => kind !== type)
      : DOCUMENT_TYPES.filter((kind) => kind === type || shown.includes(kind));
    if (next.length === 0) return; // at least one type stays
    onChange((current) => ({
      ...current,
      types: next.length === DOCUMENT_TYPES.length ? [] : next,
    }));
  }

  return (
    <form
      className={styles.filters}
      aria-label={t("search.filters.label")}
      onSubmit={(event) => event.preventDefault()}
    >
      <fieldset className={styles.types}>
        <legend className={styles.legend}>{t("search.filters.documentTypes")}</legend>
        {DOCUMENT_TYPES.map((type) => (
          <label key={type} className={styles.type}>
            <input
              type="checkbox"
              checked={shown.includes(type)}
              disabled={shown.length === 1 && shown.includes(type)}
              onChange={() => toggle(type)}
            />
            {t(`documents.type.${type}`)}
          </label>
        ))}
      </fieldset>

      <div className={styles.fields}>
        <Field label={t("search.filters.state")}>
          {(control) => (
            <select
              {...control}
              value={filters.state}
              onChange={(event) => {
                const state = event.target.value as StateChoice;
                onChange((current) => ({ ...current, state }));
              }}
            >
              {STATE_CHOICES.map((choice) => (
                <option key={choice} value={choice}>
                  {t(`search.filters.choice.${choice}`)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label={t("search.filters.from")}
          error={rangeIsInverted(filters) ? t("search.filters.rangeError") : undefined}
        >
          {(control) => (
            <input
              {...control}
              type="date"
              value={filters.from}
              max={filters.to || undefined}
              onChange={(event) => {
                const from = event.target.value;
                onChange((current) => ({ ...current, from }));
              }}
            />
          )}
        </Field>
        <Field label={t("search.filters.to")}>
          {(control) => (
            <input
              {...control}
              type="date"
              value={filters.to}
              min={filters.from || undefined}
              onChange={(event) => {
                const to = event.target.value;
                onChange((current) => ({ ...current, to }));
              }}
            />
          )}
        </Field>
        <Button variant="quiet" disabled={!isNarrowed(filters)} onClick={onClear}>
          {t("search.filters.clear")}
        </Button>
      </div>
      <p className={styles.hint}>{t("search.filters.dateHint")}</p>
    </form>
  );
}
