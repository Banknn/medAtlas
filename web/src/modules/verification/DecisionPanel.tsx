import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import type { Fact } from "@/components/fact/types";
import { CheckIcon, CrossIcon, PencilIcon } from "@/components/icons";
import { Message } from "@/components/Message";
import type { Correction } from "./api";
import { CorrectionForm } from "./CorrectionForm";
import styles from "./DecisionPanel.module.css";
import { RejectForm } from "./RejectForm";

export type DecisionMode = "idle" | "reject" | "correct";

/**
 * What a reviewer can do with the fact in front of them. An unverified fact can be verified,
 * corrected, or rejected; a decided one can be reopened, which returns it to unverified and keeps
 * the decision it undoes. Nothing is decided without a click: there is no automatic verification.
 */
export function DecisionPanel({
  fact,
  mode,
  busy,
  error,
  onVerify,
  onOpenReject,
  onOpenCorrect,
  onReopen,
  onCancel,
  onReject,
  onCorrect,
}: {
  fact: Fact;
  mode: DecisionMode;
  busy: boolean;
  error: string | undefined;
  onVerify: () => void;
  onOpenReject: () => void;
  onOpenCorrect: () => void;
  onReopen: () => void;
  onCancel: () => void;
  onReject: (reason: string) => void;
  onCorrect: (correction: Correction, reason: string) => void;
}) {
  const { t } = useTranslation();
  const decided = fact.verification_state !== "unverified";
  return (
    <section aria-labelledby="decision-heading" className={styles.panel}>
      <h3 id="decision-heading" className={styles.heading}>
        {t("review.decision.heading")}
      </h3>
      <p className={styles.hint}>
        {decided ? t("review.decision.hintDecided") : t("review.decision.hintUnverified")}
      </p>

      {mode === "reject" ? (
        <RejectForm busy={busy} serverError={error} onSubmit={onReject} onCancel={onCancel} />
      ) : mode === "correct" ? (
        <CorrectionForm
          fact={fact}
          busy={busy}
          serverError={error}
          onSubmit={onCorrect}
          onCancel={onCancel}
        />
      ) : (
        <>
          <div className={styles.actions}>
            {decided ? (
              <Button variant="primary" disabled={busy} onClick={onReopen} aria-keyshortcuts="O">
                {busy ? t("review.decision.saving") : t("review.decision.reopen")}
              </Button>
            ) : (
              <>
                <Button
                  variant="primary"
                  icon={<CheckIcon width={16} height={16} />}
                  disabled={busy}
                  onClick={onVerify}
                  aria-keyshortcuts="V"
                >
                  {busy ? t("review.decision.saving") : t("review.decision.verify")}
                </Button>
                <Button
                  icon={<PencilIcon width={16} height={16} />}
                  disabled={busy}
                  onClick={onOpenCorrect}
                  aria-keyshortcuts="C"
                >
                  {t("review.decision.correct")}
                </Button>
                <Button
                  icon={<CrossIcon width={16} height={16} />}
                  disabled={busy}
                  onClick={onOpenReject}
                  aria-keyshortcuts="R"
                >
                  {t("review.decision.reject")}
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
