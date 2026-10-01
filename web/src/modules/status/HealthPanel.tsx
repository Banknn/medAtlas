import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { StatusIndicator } from "@/components/StatusIndicator";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatDateTime } from "@/core/format";
import styles from "./HealthPanel.module.css";
import { useHealth } from "./useHealth";

/** Shows what the backend reports about itself: loading, unreachable, or the list of checks. */
export function HealthPanel() {
  const { t } = useTranslation();
  const health = useHealth();

  if (health.isPending) return <LoadingState label={t("status.loading")} />;
  if (health.isError) {
    return (
      <ErrorState
        title={t("status.unreachable.title")}
        message={t("status.unreachable.message")}
        onRetry={() => void health.refetch()}
      />
    );
  }

  const report = health.data;
  const available = report.status === "ok";
  const checkLabel = (name: string): string => {
    switch (name) {
      case "database":
        return t("status.checks.database");
      case "migrations":
        return t("status.checks.migrations");
      default:
        return name; // a check this version of the app has no translation for
    }
  };

  return (
    <section aria-labelledby="overall-status" className={styles.panel}>
      <div className={styles.summary} aria-live="polite">
        <h2 id="overall-status">{available ? t("status.available") : t("status.unavailable")}</h2>
        <StatusIndicator tone={available ? "positive" : "critical"}>
          {available ? t("status.ok") : t("status.failed")}
        </StatusIndicator>
      </div>

      <h3 className={styles.checksHeading}>{t("status.checksHeading")}</h3>
      <ul className={styles.checks}>
        {report.checks.map((check) => (
          <li key={check.name} className={styles.check}>
            <span>{checkLabel(check.name)}</span>
            <StatusIndicator tone={check.status === "ok" ? "positive" : "critical"}>
              {check.status === "ok" ? t("status.ok") : t("status.failed")}
            </StatusIndicator>
          </li>
        ))}
      </ul>

      <dl className={styles.meta}>
        <div>
          <dt>{t("status.version")}</dt>
          <dd>{report.version}</dd>
        </div>
        <div>
          <dt>{t("status.checkedAt")}</dt>
          <dd>
            <time dateTime={report.checked_at}>{formatDateTime(report.checked_at)}</time>
          </dd>
        </div>
      </dl>

      <Button
        className={styles.refresh}
        onClick={() => void health.refetch()}
        disabled={health.isFetching}
      >
        {health.isFetching ? t("status.refreshing") : t("status.refresh")}
      </Button>
    </section>
  );
}
