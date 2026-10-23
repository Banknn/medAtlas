import { type FormEvent, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { Message } from "@/components/Message";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import {
  MAX_DOCUMENTS_PER_SUBJECT,
  MAX_SEED,
  MAX_SUBJECTS,
  type NewSyntheticBatch,
  type SyntheticBatch,
} from "./api";
import styles from "./GenerateBatchForm.module.css";
import { useCreateBatch } from "./hooks";

type Purpose = NewSyntheticBatch["purpose"];
const NOISE_LEVELS = [0, 1, 2, 3] as const;

/** A whole number in a range, or undefined when the text is not one. */
function wholeNumber(text: string, min: number, max: number): number | undefined {
  const trimmed = text.trim();
  if (!/^\d+$/.test(trimmed)) return undefined;
  const value = Number(trimmed);
  return value >= min && value <= max ? value : undefined;
}

/** Asks the generator for a batch. It makes invented data only, and the same request makes the same data. */
export function GenerateBatchForm() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const createBatch = useCreateBatch();

  const [seed, setSeed] = useState("1");
  const [subjects, setSubjects] = useState("3");
  const [documents, setDocuments] = useState("4");
  const [noise, setNoise] = useState<string>("1");
  const [purpose, setPurpose] = useState<Purpose>("evaluation");
  const [errors, setErrors] = useState<Partial<Record<"seed" | "subjects" | "documents", string>>>(
    {},
  );
  const [outcome, setOutcome] = useState<{ batch: SyntheticBatch; created: boolean }>();

  function submit(event: FormEvent) {
    event.preventDefault();
    setOutcome(undefined);
    const parsed = {
      seed: wholeNumber(seed, 0, MAX_SEED),
      subjects: wholeNumber(subjects, 1, MAX_SUBJECTS),
      documents: wholeNumber(documents, 1, MAX_DOCUMENTS_PER_SUBJECT),
    };
    setErrors({
      ...(parsed.seed === undefined ? { seed: t("synthetic.create.seedInvalid") } : {}),
      ...(parsed.subjects === undefined
        ? { subjects: t("synthetic.create.rangeError", { min: 1, max: MAX_SUBJECTS }) }
        : {}),
      ...(parsed.documents === undefined
        ? {
            documents: t("synthetic.create.rangeError", {
              min: 1,
              max: MAX_DOCUMENTS_PER_SUBJECT,
            }),
          }
        : {}),
    });
    if (
      parsed.seed === undefined ||
      parsed.subjects === undefined ||
      parsed.documents === undefined
    ) {
      return;
    }
    createBatch.mutate(
      {
        seed: parsed.seed,
        subjects: parsed.subjects,
        documents_per_subject: parsed.documents,
        noise_level: Number(noise),
        purpose,
      },
      { onSuccess: setOutcome },
    );
  }

  return (
    <form onSubmit={submit} noValidate className={styles.form} aria-labelledby="generate-batch">
      <h2 id="generate-batch" className="visually-hidden">
        {t("synthetic.create.heading")}
      </h2>

      <Field
        label={t("synthetic.create.seed")}
        hint={t("synthetic.create.seedHint")}
        error={errors.seed}
      >
        {(control) => (
          <input
            {...control}
            value={seed}
            inputMode="numeric"
            autoComplete="off"
            onChange={(event) => setSeed(event.target.value)}
          />
        )}
      </Field>

      <div className={styles.pair}>
        <Field
          label={t("synthetic.create.subjects")}
          hint={t("synthetic.create.rangeHint", { min: 1, max: MAX_SUBJECTS })}
          error={errors.subjects}
        >
          {(control) => (
            <input
              {...control}
              value={subjects}
              inputMode="numeric"
              autoComplete="off"
              onChange={(event) => setSubjects(event.target.value)}
            />
          )}
        </Field>
        <Field
          label={t("synthetic.create.documents")}
          hint={t("synthetic.create.rangeHint", { min: 1, max: MAX_DOCUMENTS_PER_SUBJECT })}
          error={errors.documents}
        >
          {(control) => (
            <input
              {...control}
              value={documents}
              inputMode="numeric"
              autoComplete="off"
              onChange={(event) => setDocuments(event.target.value)}
            />
          )}
        </Field>
      </div>

      <Field label={t("synthetic.create.noise")} hint={t("synthetic.create.noiseHint")}>
        {(control) => (
          <select {...control} value={noise} onChange={(event) => setNoise(event.target.value)}>
            {NOISE_LEVELS.map((level) => (
              <option key={level} value={level}>
                {t(`synthetic.create.noiseOption.${level}`)}
              </option>
            ))}
          </select>
        )}
      </Field>

      <fieldset className={styles.fieldset}>
        <legend>{t("synthetic.create.purpose")}</legend>
        {(["evaluation", "research"] as const).map((value) => (
          <label key={value} className={styles.choice}>
            <input
              type="radio"
              name="purpose"
              value={value}
              checked={purpose === value}
              onChange={() => setPurpose(value)}
            />
            <span>{t(`synthetic.create.purposeOption.${value}`)}</span>
          </label>
        ))}
      </fieldset>

      {createBatch.isError ? (
        <Message tone="error">{errorMessage(createBatch.error)}</Message>
      ) : null}
      {outcome ? (
        <Message tone="success">
          {outcome.created
            ? t("synthetic.create.created", {
                label: outcome.batch.label,
                subjects: outcome.batch.subjects,
                documents: outcome.batch.documents,
              })
            : t("synthetic.create.existing", { label: outcome.batch.label })}
        </Message>
      ) : null}

      <Button type="submit" variant="primary" disabled={createBatch.isPending}>
        {createBatch.isPending ? t("synthetic.create.submitting") : t("synthetic.create.submit")}
      </Button>
    </form>
  );
}
