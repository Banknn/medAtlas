import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { Message } from "@/components/Message";
import { StatusIndicator } from "@/components/StatusIndicator";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime, formatNumber } from "@/core/format";
import type { ExtractionRun } from "./api";
import styles from "./ExtractionPanel.module.css";
import { EXTRACTION_STATUS_TONES, extractionState } from "./extractionState";
import { useStartExtraction } from "./hooks";

/**
 * Where the latest extraction of a version stands, and the one action that fits that state. The
 * status is a live region, so a change (queued, running, extracted, failed) is announced without
 * moving focus. A failure says why in the app's own words, chosen by the run's error code; no
 * detail is shown because the run holds none. Extraction cannot start until the version is parsed
 * and its document has a subject, and the panel says which of the two is missing.
 */
export function ExtractionPanel({
  documentId,
  versionId,
  runs,
  parsed,
  subjectAssigned,
}: {
  documentId: string;
  versionId: string;
  runs: readonly ExtractionRun[];
  /** Whether the version has a successful parse to read. */
  parsed: boolean;
  /** Whether the document has a subject; undefined while that is not known. */
  subjectAssigned: boolean | undefined;
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const start = useStartExtraction(documentId, versionId);
  const { latest } = extractionState(runs);
  const status = latest?.status ?? "none";

  const blocked = !parsed || subjectAssigned === false;
  const action =
    status === "none"
      ? { label: t("extraction.start"), variant: "primary" as const }
      : status === "succeeded"
        ? { label: t("extraction.again"), variant: "secondary" as const }
        : status === "failed"
          ? { label: t("extraction.retry"), variant: "primary" as const }
          : undefined; // queued or running: nothing to do but wait

  return (
    <section aria-labelledby="extraction-heading" className={styles.panel}>
      <h2 id="extraction-heading">{t("extraction.heading")}</h2>
      <p className={styles.intro}>{t("extraction.intro")}</p>

      <div role="status" className={styles.status}>
        <div className={styles.line}>
          <StatusIndicator tone={latest ? EXTRACTION_STATUS_TONES[latest.status] : "neutral"}>
            {t(`extraction.status.${status}`)}
          </StatusIndicator>
          {latest && latest.attempt > 1 ? (
            <span className={styles.attempt}>
              {t("extraction.attempt", { number: latest.attempt })}
            </span>
          ) : null}
        </div>
        {latest ? <RunDetails run={latest} /> : null}
        {latest?.status === "queued" ? (
          <p className={styles.hint}>{t("extraction.queuedHint")}</p>
        ) : null}
        {latest?.status === "failed" && latest.error_code ? (
          <Message tone="error" announce={false}>
            {t(`extraction.error.${latest.error_code}`)}
          </Message>
        ) : null}
      </div>

      {!parsed ? (
        <Message tone="info" announce={false}>
          {t("extraction.needsParse")}
        </Message>
      ) : null}
      {subjectAssigned === false ? (
        <Message tone="info" announce={false}>
          {t("extraction.needsSubject")}{" "}
          <Link to={`/documents/${documentId}`}>{t("extraction.assignLink")}</Link>
        </Message>
      ) : null}
      {start.isError ? <Message tone="error">{errorMessage(start.error)}</Message> : null}
      {start.isSuccess && start.data.status === "succeeded" ? (
        <Message tone="info">{t("extraction.alreadyExtracted")}</Message>
      ) : null}

      {action ? (
        <div>
          <Button
            variant={action.variant}
            disabled={start.isPending || blocked}
            onClick={() => start.mutate()}
          >
            {start.isPending ? t("extraction.starting") : action.label}
          </Button>
        </div>
      ) : null}
    </section>
  );
}

/** What ran, with what, when, and how its proposals fared. All counts, never any text. */
function RunDetails({ run }: { run: ExtractionRun }) {
  const { t } = useTranslation();
  return (
    <>
      <dl className={styles.details}>
        {run.provider && run.model ? (
          <div>
            <dt>{t("extraction.model")}</dt>
            <dd>
              <code>
                {run.provider} · {run.model}
              </code>
            </dd>
          </div>
        ) : null}
        {run.finished_at ? (
          <div>
            <dt>{t("extraction.finished")}</dt>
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
              <dt>{t("extraction.accepted")}</dt>
              <dd>{formatNumber(run.proposals_accepted)}</dd>
            </div>
            <div>
              <dt>{t("extraction.alreadyKnown")}</dt>
              <dd>{formatNumber(run.proposals_corroborated)}</dd>
            </div>
            <div>
              <dt>{t("extraction.rejected")}</dt>
              <dd>{formatNumber(run.proposals_rejected)}</dd>
            </div>
          </>
        ) : null}
      </dl>
      {run.status === "succeeded" && (run.proposals_rejected ?? 0) > 0 ? (
        <p className={styles.hint}>{t("extraction.rejectedHint")}</p>
      ) : null}
      {run.provider === "replay" ? (
        <p className={styles.hint}>{t("extraction.recordedNote")}</p>
      ) : null}
    </>
  );
}
