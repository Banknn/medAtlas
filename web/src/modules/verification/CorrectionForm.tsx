import { type FormEvent, useEffect, useId, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import type { Fact } from "@/components/fact/types";
import { Field } from "@/components/forms/Field";
import { Message } from "@/components/Message";
import type { Correction } from "./api";
import styles from "./CorrectionForm.module.css";

const POLARITIES = ["affirmed", "negated"] as const;
const EXPERIENCERS = ["subject", "family_member", "other"] as const;
const MODALITIES = ["actual", "planned", "hypothetical", "historical"] as const;
const CERTAINTIES = ["stated", "hedged", "unknown"] as const;
const STATUSES = ["taking", "stopped", "planned"] as const;

/** The limits the database holds the stored texts to (migrations 0012 and 0014). */
const LIMITS = {
  condition_text: 500,
  procedure_text: 500,
  event_text: 500,
  name: 200,
  value_text: 100,
  unit: 50,
  reference_range: 100,
  flag: 50,
  substance: 200,
  dose: 100,
  route: 50,
  frequency: 100,
  status_text: 100,
  reason: 1000,
} as const;

type FieldName = keyof typeof LIMITS;
type Values = Record<Exclude<FieldName, "reason">, string> & {
  polarity: Fact["polarity"];
  experiencer: Fact["experiencer"];
  modality: Fact["modality"];
  certainty: Fact["certainty"];
  status: "" | (typeof STATUSES)[number];
};

/** The form's starting values: what the fact says now, as written. */
function startingValues(fact: Fact): Values {
  const values: Values = {
    condition_text: "",
    procedure_text: "",
    event_text: "",
    name: "",
    value_text: "",
    unit: "",
    reference_range: "",
    flag: "",
    substance: "",
    dose: "",
    route: "",
    frequency: "",
    status_text: "",
    polarity: fact.polarity,
    experiencer: fact.experiencer,
    modality: fact.modality,
    certainty: fact.certainty,
    status: "",
  };
  if (fact.fact_type === "condition") values.condition_text = fact.condition_text;
  if (fact.fact_type === "procedure") values.procedure_text = fact.procedure_text;
  if (fact.fact_type === "event") values.event_text = fact.event_text;
  if (fact.fact_type === "observation") {
    values.name = fact.name;
    values.value_text = fact.value_text;
    values.unit = fact.unit ?? "";
    values.reference_range = fact.reference_range ?? "";
    values.flag = fact.flag ?? "";
  }
  if (fact.fact_type === "medication_statement") {
    values.substance = fact.substance;
    values.dose = fact.dose ?? "";
    values.route = fact.route ?? "";
    values.frequency = fact.frequency ?? "";
    values.status = fact.status ?? "";
    values.status_text = fact.status_text ?? "";
  }
  return values;
}

const blankToNull = (value: string): string | null => (value.trim() === "" ? null : value.trim());

/** The content the new revision would have, as the API takes it. */
function toCorrection(fact: Fact, v: Values): Correction {
  const shared = {
    polarity: v.polarity,
    experiencer: v.experiencer,
    modality: v.modality,
    certainty: v.certainty,
  };
  if (fact.fact_type === "condition") {
    return { fact_type: "condition", condition_text: v.condition_text.trim(), ...shared };
  }
  if (fact.fact_type === "procedure") {
    return { fact_type: "procedure", procedure_text: v.procedure_text.trim(), ...shared };
  }
  if (fact.fact_type === "event") {
    return { fact_type: "event", event_text: v.event_text.trim(), ...shared };
  }
  if (fact.fact_type === "observation") {
    return {
      fact_type: "observation",
      name: v.name.trim(),
      value_text: v.value_text.trim(),
      unit: blankToNull(v.unit),
      reference_range: blankToNull(v.reference_range),
      flag: blankToNull(v.flag),
      ...shared,
    };
  }
  return {
    fact_type: "medication_statement",
    substance: v.substance.trim(),
    dose: blankToNull(v.dose),
    route: blankToNull(v.route),
    frequency: blankToNull(v.frequency),
    status: v.status === "" ? null : v.status,
    status_text: v.status === "" ? null : blankToNull(v.status_text),
    ...shared,
  };
}

/** Whether the correction says what the fact already says (the server refuses that too). */
function sameAsNow(fact: Fact, correction: Correction): boolean {
  const now = toCorrection(fact, startingValues(fact));
  return JSON.stringify(now) === JSON.stringify(correction);
}

/**
 * Correct a fact: the wording and the four things the document says about it, in a form that starts
 * from what the fact says now. The reviewer's words are saved as a new revision beside the model's
 * original, with a reason; the quoted words and the time are not editable here. The checks mirror
 * the server's (whole texts, the database's limits, a status with its words), so a mistake is
 * explained next to the field rather than after a round trip.
 */
export function CorrectionForm({
  fact,
  busy,
  serverError,
  onSubmit,
  onCancel,
}: {
  fact: Fact;
  busy: boolean;
  serverError: string | undefined;
  onSubmit: (correction: Correction, reason: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const headingId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const [values, setValues] = useState<Values>(() => startingValues(fact));
  const [reason, setReason] = useState("");
  const [errors, setErrors] = useState<Partial<Record<FieldName | "form", string>>>({});

  // Opening the form moves focus to it, so a keyboard or screen-reader user starts at its top.
  useEffect(() => heading.current?.focus(), []);

  const set = <K extends keyof Values>(key: K, value: Values[K]) =>
    setValues((current) => ({ ...current, [key]: value }));

  const required: FieldName[] = {
    condition: ["condition_text"],
    procedure: ["procedure_text"],
    event: ["event_text"],
    observation: ["name", "value_text"],
    medication_statement: ["substance"],
  }[fact.fact_type] as FieldName[];

  function submit(event: FormEvent) {
    event.preventDefault();
    const found: Partial<Record<FieldName | "form", string>> = {};
    const lengthOf = (field: Exclude<FieldName, "reason">) => values[field].trim().length;
    for (const field of Object.keys(LIMITS) as FieldName[]) {
      if (field === "reason") continue;
      if (required.includes(field) && lengthOf(field) === 0)
        found[field] = t("review.correction.required");
      else if (lengthOf(field) > LIMITS[field]) found[field] = t("review.correction.tooLong");
    }
    if (
      fact.fact_type === "medication_statement" &&
      values.status !== "" &&
      lengthOf("status_text") === 0
    ) {
      found.status_text = t("review.correction.statusWordsRequired");
    }
    if (reason.trim() === "") found.reason = t("review.decision.reasonRequired");
    else if (reason.trim().length > LIMITS.reason) found.reason = t("review.correction.tooLong");
    if (Object.keys(found).length === 0 && sameAsNow(fact, toCorrection(fact, values))) {
      found.form = t("review.correction.unchanged");
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    onSubmit(toCorrection(fact, values), reason.trim());
  }

  const text = (field: Exclude<FieldName, "reason">, label: string, hint?: string) => (
    <Field label={label} hint={hint} error={errors[field]}>
      {(control) => (
        <input
          {...control}
          value={values[field]}
          autoComplete="off"
          dir="auto"
          onChange={(event) => set(field, event.target.value)}
        />
      )}
    </Field>
  );

  const choice = <K extends "polarity" | "experiencer" | "modality" | "certainty">(
    key: K,
    label: string,
    options: readonly Values[K][],
    optionLabel: (option: Values[K]) => string,
  ) => (
    <Field label={label}>
      {(control) => (
        <select
          {...control}
          value={values[key]}
          onChange={(event) => set(key, event.target.value as Values[K])}
        >
          {options.map((option) => (
            <option key={option} value={option}>
              {optionLabel(option)}
            </option>
          ))}
        </select>
      )}
    </Field>
  );

  return (
    <form
      className={styles.form}
      onSubmit={submit}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !busy) onCancel();
      }}
      noValidate
      aria-labelledby={headingId}
    >
      <h3 id={headingId} ref={heading} tabIndex={-1} className={styles.heading}>
        {t("review.correction.heading")}
      </h3>
      <p className={styles.intro}>{t("review.correction.intro")}</p>
      {fact.fact_type !== "condition" ? (
        <p className={styles.note}>{t("review.correction.timeNote")}</p>
      ) : null}

      <div className={styles.fields}>
        {fact.fact_type === "condition"
          ? text("condition_text", t("review.correction.condition"))
          : null}
        {fact.fact_type === "procedure"
          ? text("procedure_text", t("review.correction.procedure"))
          : null}
        {fact.fact_type === "event" ? text("event_text", t("review.correction.event")) : null}
        {fact.fact_type === "observation" ? (
          <>
            {text("name", t("review.correction.name"))}
            {text("value_text", t("review.correction.value"))}
            {text("unit", t("review.correction.unit"))}
            {text("reference_range", t("review.correction.range"))}
            {text("flag", t("review.correction.flag"))}
          </>
        ) : null}
        {fact.fact_type === "medication_statement" ? (
          <>
            {text("substance", t("review.correction.substance"))}
            {text("dose", t("review.correction.dose"))}
            {text("route", t("review.correction.route"))}
            {text("frequency", t("review.correction.frequency"))}
            <Field label={t("review.correction.status")}>
              {(control) => (
                <select
                  {...control}
                  value={values.status}
                  onChange={(event) => set("status", event.target.value as Values["status"])}
                >
                  <option value="">{t("review.correction.statusNone")}</option>
                  {STATUSES.map((status) => (
                    <option key={status} value={status}>
                      {t(`facts.status.${status}`)}
                    </option>
                  ))}
                </select>
              )}
            </Field>
            {values.status !== ""
              ? text(
                  "status_text",
                  t("review.correction.statusWords"),
                  t("review.correction.statusWordsHint"),
                )
              : null}
          </>
        ) : null}
      </div>

      <fieldset className={styles.attributes}>
        <legend className={styles.legend}>{t("review.correction.attributes")}</legend>
        {choice("polarity", t("review.correction.polarity"), POLARITIES, (o) =>
          t(`facts.assertion.${o}`),
        )}
        {choice("experiencer", t("review.correction.experiencer"), EXPERIENCERS, (o) =>
          t(`facts.assertion.${o}`),
        )}
        {choice("modality", t("review.correction.modality"), MODALITIES, (o) =>
          t(`facts.assertion.${o}`),
        )}
        {choice("certainty", t("review.correction.certainty"), CERTAINTIES, (o) =>
          t(`provenance.certainty.${o}`),
        )}
      </fieldset>

      <Field
        label={t("review.decision.reason")}
        hint={t("review.decision.reasonHint")}
        error={errors.reason}
      >
        {(control) => (
          <textarea
            {...control}
            rows={3}
            value={reason}
            dir="auto"
            onChange={(event) => setReason(event.target.value)}
          />
        )}
      </Field>

      {errors.form ? <Message tone="error">{errors.form}</Message> : null}
      {serverError ? <Message tone="error">{serverError}</Message> : null}

      <div className={styles.actions}>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? t("review.decision.saving") : t("review.correction.save")}
        </Button>
        <Button variant="quiet" disabled={busy} onClick={onCancel}>
          {t("review.decision.cancel")}
        </Button>
      </div>
    </form>
  );
}
