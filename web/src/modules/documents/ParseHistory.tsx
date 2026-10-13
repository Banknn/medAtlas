import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { StatusIndicator } from "@/components/StatusIndicator";
import { formatDateTimeShort } from "@/core/format";
import type { ProcessingRun } from "./api";
import styles from "./ParseHistory.module.css";
import { RUN_STATUS_TONES } from "./parseState";

/**
 * Every attempt to parse a version, newest first. A retry after a failure is its own entry, so what
 * the worker did is visible. A parse that succeeded can be chosen to read its text; the one being
 * read is marked. Nothing here changes any data.
 */
export function ParseHistory({
  runs,
  shownRunId,
  onShow,
}: {
  runs: readonly ProcessingRun[];
  /** The run whose text is on screen, if one is. */
  shownRunId: string | undefined;
  onShow: (runId: string) => void;
}) {
  const { t } = useTranslation();
  if (runs.length === 0) return <p className={styles.empty}>{t("processing.history.empty")}</p>;

  return (
    <ol className={styles.list} aria-label={t("processing.history.caption")}>
      {runs.map((run) => {
        const when = formatDateTimeShort(run.finished_at ?? run.queued_at);
        const parser = `${run.component_name} ${run.component_version}`;
        return (
          <li key={run.id} className={styles.item}>
            <div className={styles.line}>
              <StatusIndicator tone={RUN_STATUS_TONES[run.status]}>
                {t(`processing.status.${run.status}`)}
              </StatusIndicator>
              {run.attempt > 1 ? (
                <span className={styles.attempt}>
                  {t("processing.attempt", { number: run.attempt })}
                </span>
              ) : null}
            </div>
            <p className={styles.meta}>
              <code>{parser}</code>
              <time dateTime={run.finished_at ?? run.queued_at}>{when}</time>
            </p>
            {run.status === "failed" && run.error_code ? (
              <p className={styles.error}>{t(`processing.error.${run.error_code}`)}</p>
            ) : null}
            {run.status === "succeeded" ? (
              run.id === shownRunId ? (
                <span className={styles.showing}>{t("processing.history.showing")}</span>
              ) : (
                <Button
                  variant="quiet"
                  onClick={() => onShow(run.id)}
                  aria-label={t("processing.history.showLabel", { parser, when })}
                >
                  {t("processing.history.show")}
                </Button>
              )
            ) : null}
          </li>
        );
      })}
    </ol>
  );
}
