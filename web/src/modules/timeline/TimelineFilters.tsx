import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { FACT_TYPES, type FactType } from "@/components/fact/types";
import { Field } from "@/components/forms/Field";
import {
  isNarrowed,
  NO_FILTERS,
  STATE_CHOICES,
  type StateChoice,
  type TimelineFilters,
} from "./filters";
import styles from "./TimelineFilters.module.css";

/** Whether the range ends before it starts, which the page then does not apply. */
export function rangeIsInverted(filters: TimelineFilters): boolean {
  return filters.from !== "" && filters.to !== "" && filters.from > filters.to;
}

/**
 * The one row of filters above the timeline. A kind is shown when its box is checked, and no filter
 * on kinds means every box is checked; at least one stays checked. Verification chooses which states
 * are listed (rejected facts only on request, as everywhere). The dates keep the facts that have a date
 * whose period overlaps them, and do not touch the facts that have none, which the hint says.
 */
export function TimelineFiltersRow({
  filters,
  onChange,
}: {
  filters: TimelineFilters;
  /** Asks for a change to the filters as they are now, so two quick changes both count. */
  onChange: (update: (current: TimelineFilters) => TimelineFilters) => void;
}) {
  const { t } = useTranslation();
  const shown: readonly FactType[] = filters.kinds.length > 0 ? filters.kinds : FACT_TYPES;

  function toggle(type: FactType) {
    const next = shown.includes(type)
      ? shown.filter((kind) => kind !== type)
      : FACT_TYPES.filter((kind) => kind === type || shown.includes(kind));
    if (next.length === 0) return; // at least one kind stays
    onChange((current) => ({ ...current, kinds: next.length === FACT_TYPES.length ? [] : next }));
  }

  return (
    <form
      className={styles.filters}
      aria-label={t("timeline.filters.label")}
      onSubmit={(event) => event.preventDefault()}
    >
      <fieldset className={styles.kinds}>
        <legend className={styles.legend}>{t("timeline.filters.kinds")}</legend>
        {FACT_TYPES.map((type) => (
          <label key={type} className={styles.kind}>
            <input
              type="checkbox"
              checked={shown.includes(type)}
              disabled={shown.length === 1 && shown.includes(type)}
              onChange={() => toggle(type)}
            />
            {t(`facts.filter.${type}`)}
          </label>
        ))}
      </fieldset>

      <div className={styles.fields}>
        <Field label={t("timeline.filters.state")}>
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
                  {t(`timeline.filters.choice.${choice}`)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field
          label={t("timeline.filters.from")}
          error={rangeIsInverted(filters) ? t("timeline.filters.rangeError") : undefined}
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
        <Field label={t("timeline.filters.to")}>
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
        <Button
          variant="quiet"
          disabled={!isNarrowed(filters)}
          onClick={() => onChange(() => NO_FILTERS)}
        >
          {t("timeline.clear")}
        </Button>
      </div>
      <p className={styles.hint}>{t("timeline.filters.dateHint")}</p>
    </form>
  );
}
