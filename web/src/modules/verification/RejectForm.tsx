import { type FormEvent, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { Message } from "@/components/Message";
import styles from "./RejectForm.module.css";

const MAX_REASON = 1000;

/**
 * Rejecting a fact needs a reason. The fact is kept for the record, left out of the usual lists,
 * and can be reopened. Escape cancels.
 */
export function RejectForm({
  busy,
  serverError,
  onSubmit,
  onCancel,
}: {
  busy: boolean;
  serverError: string | undefined;
  onSubmit: (reason: string) => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const field = useRef<HTMLTextAreaElement>(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string>();

  // Opening the form puts the cursor where the reason goes.
  useEffect(() => field.current?.focus(), []);

  function submit(event: FormEvent) {
    event.preventDefault();
    const trimmed = reason.trim();
    if (trimmed === "") return setError(t("review.decision.reasonRequired"));
    if (trimmed.length > MAX_REASON) return setError(t("review.correction.tooLong"));
    setError(undefined);
    onSubmit(trimmed);
  }

  return (
    <form
      className={styles.form}
      onSubmit={submit}
      onKeyDown={(event) => {
        if (event.key === "Escape" && !busy) onCancel();
      }}
      noValidate
    >
      <Field
        label={t("review.decision.reason")}
        hint={t("review.decision.reasonHint")}
        error={error}
      >
        {(control) => (
          <textarea
            {...control}
            ref={field}
            rows={3}
            value={reason}
            dir="auto"
            onChange={(event) => setReason(event.target.value)}
          />
        )}
      </Field>
      <p className={styles.note}>{t("review.decision.rejectNote")}</p>
      {serverError ? <Message tone="error">{serverError}</Message> : null}
      <div className={styles.actions}>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? t("review.decision.saving") : t("review.decision.confirmReject")}
        </Button>
        <Button variant="quiet" disabled={busy} onClick={onCancel}>
          {t("review.decision.cancel")}
        </Button>
      </div>
    </form>
  );
}
