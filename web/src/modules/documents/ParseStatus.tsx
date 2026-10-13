import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { Message } from "@/components/Message";
import { StatusIndicator } from "@/components/StatusIndicator";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime } from "@/core/format";
import type { ProcessingRun } from "./api";
import { useStartParse } from "./hooks";
import styles from "./ParseStatus.module.css";
import { parseState, RUN_STATUS_TONES } from "./parseState";

/**
 * Where the latest parse of a version stands, and the one action that fits that state. The status is
 * a live region, so a change (queued, running, parsed, failed) is announced without moving focus.
 * A failure says why in the app's own words, chosen by the run's error code; no detail is shown
 * because the run holds none.
 */
export function ParseStatus({
  documentId,
  versionId,
  runs,
}: {
  documentId: string;
  versionId: string;
  runs: readonly ProcessingRun[];
}) {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const start = useStartParse(documentId, versionId);
  const { latest } = parseState(runs);
  const status = latest?.status ?? "none";

  const action =
    status === "none"
      ? { label: t("processing.start"), variant: "primary" as const }
      : status === "succeeded"
        ? { label: t("processing.again"), variant: "secondary" as const }
        : status === "failed"
          ? { label: t("processing.retry"), variant: "primary" as const }
          : undefined; // queued or running: nothing to do but wait

  return (
    <section aria-labelledby="parse-heading" className={styles.panel}>
      <h2 id="parse-heading">{t("processing.heading")}</h2>
      <p className={styles.intro}>{t("processing.intro")}</p>

      <div role="status" className={styles.status}>
        <div className={styles.line}>
          <StatusIndicator tone={latest ? RUN_STATUS_TONES[latest.status] : "neutral"}>
            {t(`processing.status.${status}`)}
          </StatusIndicator>
          {latest && latest.attempt > 1 ? (
            <span className={styles.attempt}>
              {t("processing.attempt", { number: latest.attempt })}
            </span>
          ) : null}
        </div>
        {latest ? (
          <dl className={styles.details}>
            <div>
              <dt>{t("processing.parser")}</dt>
              <dd>
                <code>
                  {latest.component_name} {latest.component_version}
                </code>
              </dd>
            </div>
            {latest.finished_at ? (
              <div>
                <dt>{t("processing.finished")}</dt>
                <dd>
                  <time dateTime={latest.finished_at}>{formatDateTime(latest.finished_at)}</time>
                </dd>
              </div>
            ) : null}
          </dl>
        ) : null}
        {latest?.status === "queued" ? (
          <p className={styles.hint}>{t("processing.queuedHint")}</p>
        ) : null}
        {latest?.status === "failed" && latest.error_code ? (
          <Message tone="error" announce={false}>
            {t(`processing.error.${latest.error_code}`)}
          </Message>
        ) : null}
      </div>

      {start.isError ? <Message tone="error">{errorMessage(start.error)}</Message> : null}
      {start.isSuccess && start.data.status === "succeeded" ? (
        <Message tone="info">{t("processing.alreadyParsed")}</Message>
      ) : null}

      {action ? (
        <div>
          <Button
            variant={action.variant}
            disabled={start.isPending}
            onClick={() => start.mutate()}
          >
            {start.isPending ? t("processing.starting") : action.label}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
