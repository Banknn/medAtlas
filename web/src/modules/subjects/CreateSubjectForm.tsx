import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { Message } from "@/components/Message";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import type { NewSubject } from "./api";
import styles from "./CreateSubjectForm.module.css";
import { useCreateSubject } from "./hooks";

type Precision = "" | "year" | "month" | "day";
const SEXES = ["female", "male", "other", "unknown"] as const;

/** A subject is always synthetic; the form offers no way to say otherwise. */
export function CreateSubjectForm() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const createSubject = useCreateSubject();

  const [label, setLabel] = useState("");
  const [sex, setSex] = useState("");
  const [precision, setPrecision] = useState<Precision>("");
  const [birthDate, setBirthDate] = useState("");
  const [labelError, setLabelError] = useState<string>();
  const [birthDateError, setBirthDateError] = useState<string>();
  const [createdLabel, setCreatedLabel] = useState<string>();

  const birthDateInputType =
    precision === "year" ? "number" : precision === "month" ? "month" : "date";

  function submit(event: FormEvent) {
    event.preventDefault();
    setCreatedLabel(undefined);
    const trimmed = label.trim();
    const missingLabel = trimmed === "";
    const missingDate = precision !== "" && birthDate.trim() === "";
    setLabelError(missingLabel ? t("subjects.create.labelRequired") : undefined);
    setBirthDateError(missingDate ? t("subjects.create.birthDateRequired") : undefined);
    if (missingLabel || missingDate) return;

    const subject: NewSubject = { display_label: trimmed };
    if (SEXES.some((value) => value === sex)) subject.recorded_sex = sex as (typeof SEXES)[number];
    if (precision !== "") subject.birth_date = { value: birthDate.trim(), precision };

    createSubject.mutate(subject, {
      onSuccess: (created) => {
        setCreatedLabel(created.display_label);
        setLabel("");
        setSex("");
        setPrecision("");
        setBirthDate("");
      },
    });
  }

  return (
    <form onSubmit={submit} noValidate className={styles.form} aria-labelledby="create-subject">
      <h2 id="create-subject" className="visually-hidden">
        {t("subjects.create.heading")}
      </h2>

      <Field
        label={t("subjects.create.label")}
        hint={t("subjects.create.labelHint")}
        error={labelError}
      >
        {(control) => (
          <input
            {...control}
            value={label}
            maxLength={120}
            autoComplete="off"
            onChange={(event) => setLabel(event.target.value)}
          />
        )}
      </Field>

      <Field label={t("subjects.create.sex")}>
        {(control) => (
          <select {...control} value={sex} onChange={(event) => setSex(event.target.value)}>
            <option value="">{t("subjects.create.sexNone")}</option>
            {SEXES.map((value) => (
              <option key={value} value={value}>
                {t(`subjects.sex.${value}`)}
              </option>
            ))}
          </select>
        )}
      </Field>

      <fieldset className={styles.fieldset}>
        <legend>{t("subjects.create.birthDate")}</legend>
        <Field label={t("subjects.create.precision")}>
          {(control) => (
            <select
              {...control}
              value={precision}
              onChange={(event) => {
                setPrecision(event.target.value as Precision);
                setBirthDate("");
                setBirthDateError(undefined);
              }}
            >
              <option value="">{t("subjects.create.precisionNone")}</option>
              <option value="year">{t("subjects.create.precisionYear")}</option>
              <option value="month">{t("subjects.create.precisionMonth")}</option>
              <option value="day">{t("subjects.create.precisionDay")}</option>
            </select>
          )}
        </Field>
        {precision !== "" ? (
          <Field label={t("subjects.create.birthDateValue")} error={birthDateError}>
            {(control) => (
              <input
                {...control}
                type={birthDateInputType}
                inputMode={precision === "year" ? "numeric" : undefined}
                value={birthDate}
                onChange={(event) => setBirthDate(event.target.value)}
              />
            )}
          </Field>
        ) : null}
      </fieldset>

      {createSubject.isError ? (
        <Message tone="error">{errorMessage(createSubject.error)}</Message>
      ) : null}
      {createdLabel ? (
        <Message tone="success">{t("subjects.create.created", { label: createdLabel })}</Message>
      ) : null}

      <Button type="submit" variant="primary" disabled={createSubject.isPending}>
        {createSubject.isPending ? t("subjects.create.submitting") : t("subjects.create.submit")}
      </Button>
    </form>
  );
}
