import { Field } from "@/components/forms/Field";
import type { DatePrecision } from "@/core/format";
import styles from "./PartialDateField.module.css";

/** What a person has entered: a precision, and a value shaped by it (empty precision = no date). */
export interface PartialDateInput {
  precision: "" | DatePrecision;
  value: string;
}

export const NO_DATE: PartialDateInput = { precision: "", value: "" };

export interface PartialDateLabels {
  legend: string;
  hint?: string;
  precision: string;
  none: string;
  year: string;
  month: string;
  day: string;
  value: string;
}

/** The date a person entered as the API takes it, or nothing if they entered none. */
export function toPartialDate(input: PartialDateInput) {
  const value = input.value.trim();
  return input.precision !== "" && value !== "" ? { value, precision: input.precision } : undefined;
}

/** True when a precision was chosen but no date was typed: a date and its precision go together. */
export function isIncomplete(input: PartialDateInput): boolean {
  return input.precision !== "" && input.value.trim() === "";
}

/**
 * An optional date with a stated precision: a year is a year, never a made-up day. Choose how much
 * is known (or "not recorded"), then enter a value that fits. The same pattern as a birth date, kept
 * here so the form that records one does not have to import another feature's code.
 */
export function PartialDateField({
  labels,
  input,
  onChange,
  error,
  disabled,
}: {
  labels: PartialDateLabels;
  input: PartialDateInput;
  onChange: (next: PartialDateInput) => void;
  error?: string | undefined;
  disabled?: boolean;
}) {
  const inputType =
    input.precision === "year" ? "number" : input.precision === "month" ? "month" : "date";
  return (
    <fieldset className={styles.fieldset} disabled={disabled}>
      <legend>{labels.legend}</legend>
      {labels.hint ? <p className={styles.hint}>{labels.hint}</p> : null}
      <Field label={labels.precision}>
        {(control) => (
          <select
            {...control}
            value={input.precision}
            onChange={(event) =>
              onChange({
                precision: event.target.value as PartialDateInput["precision"],
                value: "",
              })
            }
          >
            <option value="">{labels.none}</option>
            <option value="year">{labels.year}</option>
            <option value="month">{labels.month}</option>
            <option value="day">{labels.day}</option>
          </select>
        )}
      </Field>
      {input.precision !== "" ? (
        <Field label={labels.value} error={error}>
          {(control) => (
            <input
              {...control}
              type={inputType}
              inputMode={input.precision === "year" ? "numeric" : undefined}
              value={input.value}
              onChange={(event) => onChange({ ...input, value: event.target.value })}
            />
          )}
        </Field>
      ) : null}
    </fieldset>
  );
}
