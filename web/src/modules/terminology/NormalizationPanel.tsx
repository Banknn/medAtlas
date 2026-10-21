import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Message } from "@/components/Message";
import { StatusIndicator } from "@/components/StatusIndicator";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime, formatNumber } from "@/core/format";
import type { NormalizationRun } from "./api";
import { useStartNormalization } from "./hooks";
import styles from "./NormalizationPanel.module.css";
import { normalizationState, RUN_STATUS_TONES } from "./runState";

/**
 * Where the latest matching of a version's wordings to concepts stands, and the one action that
 * fits that state. The status is a live region, so a change is announced without moving focus. A
 * failure says why in the app's own words, chosen by the run's error code; no detail is shown
 * because the run holds none. It cannot start until the version has facts: the panel is only shown
 * once there are some, and the API refuses with a reason if the terminology is not loaded.
 */
export function NormalizationPanel({
  documentId,
  versionId,
  runs,
}: {
  documentId: string;
  versionId: string;
  runs: readonly NormalizationRun[];
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const start = useStartNormalization(documentId, versionId);
  const { latest } = normalizationState(runs);
  const status = latest?.status ?? "none";

  const action =
    status === "none"
      ? { label: t("normalization.start"), variant: "primary" as const }
      : status === "succeeded"
        ? { label: t("normalization.again"), variant: "secondary" as const }
        : status === "failed"
          ? { label: t("normalization.retry"), variant: "primary" as const }
          : undefined; // queued or running: nothing to do but wait

  return (
    <section aria-labelledby="normalization-heading" className={styles.panel}>
      <h2 id="normalization-heading">{t("normalization.heading")}</h2>
      <p className={styles.intro}>{t("normalization.intro")}</p>

      <div role="status" className={styles.status}>
        <div className={styles.line}>
          <StatusIndicator tone={latest ? RUN_STATUS_TONES[latest.status] : "neutral"}>
            {t(`normalization.status.${status}`)}
          </StatusIndicator>
          {latest && latest.attempt > 1 ? (
            <span className={styles.attempt}>
              {t("normalization.attempt", { number: latest.attempt })}
            </span>
          ) : null}
        </div>
        {latest ? <RunDetails run={latest} /> : null}
        {latest?.status === "queued" ? (
          <p className={styles.hint}>{t("normalization.queuedHint")}</p>
        ) : null}
        {latest?.status === "failed" && latest.error_code ? (
          <Message tone="error" announce={false}>
            {t(`normalization.error.${latest.error_code}`)}
          </Message>
        ) : null}
      </div>

      {start.isError ? <Message tone="error">{errorMessage(start.error)}</Message> : null}
      {start.isSuccess && start.data.status === "succeeded" ? (
        <Message tone="info">{t("normalization.alreadyDone")}</Message>
      ) : null}

      {action ? (
        <div>
          <Button
            variant={action.variant}
            disabled={start.isPending}
            onClick={() => start.mutate()}
          >
            {start.isPending ? t("normalization.starting") : action.label}
          </Button>
        </div>
      ) : null}
    </section>
  );
}

/** What ran, with what, when, and how its suggestions fared. All counts, never any text. */
function RunDetails({ run }: { run: NormalizationRun }) {
  const { t } = useTranslation();
  return (
    <>
      <dl className={styles.details}>
        {run.provider && run.model ? (
          <div>
            <dt>{t("normalization.model")}</dt>
            <dd>
              <code>
                {run.provider} · {run.model}
              </code>
            </dd>
          </div>
        ) : null}
        {run.finished_at ? (
          <div>
            <dt>{t("normalization.finished")}</dt>
            <dd>
              <time dateTime={run.finished_at}>{formatDateTime(run.finished_at)}</time>
            </dd>
          </div>
        ) : null}
        {run.status === "succeeded" &&
        run.proposals_accepted !== null &&
        run.proposals_corroborated !== null &&
        run.proposals_rejected !== null ? (
          <>
            <div>
              <dt>{t("normalization.matched")}</dt>
              <dd>{formatNumber(run.proposals_accepted)}</dd>
            </div>
            <div>
              <dt>{t("normalization.alreadyMapped")}</dt>
              <dd>{formatNumber(run.proposals_corroborated)}</dd>
            </div>
            <div>
              <dt>{t("normalization.discarded")}</dt>
              <dd>{formatNumber(run.proposals_rejected)}</dd>
            </div>
          </>
        ) : null}
      </dl>
      {run.status === "succeeded" && (run.proposals_rejected ?? 0) > 0 ? (
        <p className={styles.hint}>{t("normalization.discardedHint")}</p>
      ) : null}
      {run.provider === "replay" ? (
        <p className={styles.hint}>{t("normalization.recordedNote")}</p>
      ) : null}
    </>
  );
}
