import { type FormEvent, useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Field } from "@/components/forms/Field";
import { CheckIcon, CrossIcon } from "@/components/icons";
import { Message } from "@/components/Message";
import type { MappingState } from "./api";
import styles from "./MappingDecisionPanel.module.css";
import type { MappingDecisionMode } from "./useMappingDecisionFlow";

const MAX_REASON = 1000;

/**
 * What a reviewer can do with the mapping in front of them. An unverified mapping can be verified
 * or rejected; a decided one can be reopened, which returns it to unverified and keeps the decision
 * it undoes. There is no "correct": if the concept is wrong, reject the mapping and the wording
 * stays unmapped. Nothing is decided without a click: there is no automatic verification.
 */
export function MappingDecisionPanel({
  state,
  mode,
  busy,
  error,
  onVerify,
  onOpenReject,
  onReopen,
  onCancel,
  onReject,
}: {
  state: MappingState;
  mode: MappingDecisionMode;
  busy: boolean;
  error: string | undefined;
  onVerify: () => void;
  onOpenReject: () => void;
  onReopen: () => void;
  onCancel: () => void;
  onReject: (reason: string) => void;
}) {
  const { t } = useTranslation();
  const decided = state !== "unverified";
  return (
    <section aria-labelledby="mapping-decision-heading" className={styles.panel}>
      <h3 id="mapping-decision-heading" className={styles.heading}>
        {t("mappingReview.decision.heading")}
      </h3>
      <p className={styles.hint}>
        {decided
          ? t("mappingReview.decision.hintDecided")
          : t("mappingReview.decision.hintUnverified")}
      </p>

      {mode === "reject" ? (
        <RejectForm busy={busy} serverError={error} onSubmit={onReject} onCancel={onCancel} />
      ) : (
        <>
          <div className={styles.actions}>
            {decided ? (
              <Button variant="primary" disabled={busy} onClick={onReopen}>
                {busy ? t("mappingReview.decision.saving") : t("mappingReview.decision.reopen")}
              </Button>
            ) : (
              <>
                <Button
                  variant="primary"
                  icon={<CheckIcon width={16} height={16} />}
                  disabled={busy}
                  onClick={onVerify}
                >
                  {busy ? t("mappingReview.decision.saving") : t("mappingReview.decision.verify")}
                </Button>
                <Button
                  icon={<CrossIcon width={16} height={16} />}
                  disabled={busy}
                  onClick={onOpenReject}
                >
                  {t("mappingReview.decision.reject")}
                </Button>
              </>
            )}
          </div>
          {error ? <Message tone="error">{error}</Message> : null}
        </>
      )}
    </section>
  );
}

/** Rejecting a mapping needs a reason. The mapping is kept for the record and can be reopened. */
function RejectForm({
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
    if (trimmed === "") return setError(t("mappingReview.decision.reasonRequired"));
    if (trimmed.length > MAX_REASON) return setError(t("mappingReview.decision.tooLong"));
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
        label={t("mappingReview.decision.reason")}
        hint={t("mappingReview.decision.reasonHint")}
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
      <p className={styles.note}>{t("mappingReview.decision.rejectNote")}</p>
      {serverError ? <Message tone="error">{serverError}</Message> : null}
      <div className={styles.actions}>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? t("mappingReview.decision.saving") : t("mappingReview.decision.confirmReject")}
        </Button>
        <Button variant="quiet" disabled={busy} onClick={onCancel}>
          {t("mappingReview.decision.cancel")}
        </Button>
      </div>
    </form>
  );
}
