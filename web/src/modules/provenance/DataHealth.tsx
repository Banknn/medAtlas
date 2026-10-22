import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { AlertIcon, CheckIcon, InfoIcon } from "@/components/icons";
import { Message } from "@/components/Message";
import { StatusIndicator, type StatusTone } from "@/components/StatusIndicator";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { useErrorMessage } from "@/core/api/useErrorMessage";
import { formatDateTime, formatNumber } from "@/core/format";
import type { CheckGroup, IntegrityCheck, IntegrityReport } from "./api";
import { isCheckCode } from "./checks";
import styles from "./DataHealth.module.css";
import { useIntegrityReport } from "./hooks";

const SUMMARY_ICONS = { passed: CheckIcon, failed: AlertIcon, not_run: InfoIcon } as const;
const CHECK_TONES: Record<IntegrityCheck["status"], StatusTone> = {
  passed: "positive",
  failed: "critical",
  not_run: "neutral",
};

/** The families of check in the order a report lists them (the order of its checks). */
function groupsOf(report: IntegrityReport): { group: CheckGroup; checks: IntegrityCheck[] }[] {
  const groups: { group: CheckGroup; checks: IntegrityCheck[] }[] = [];
  for (const check of report.checks) {
    const found = groups.find((entry) => entry.group === check.group);
    if (found) found.checks.push(check);
    else groups.push({ group: check.group, checks: [check] });
  }
  return groups;
}

function ViolationList({ check }: { check: IntegrityCheck }) {
  const { t } = useTranslation();
  return (
    <div className={styles.violations}>
      {check.violations > check.listed.length ? (
        <p className={styles.quiet}>
          {t("health.listed", {
            shown: formatNumber(check.listed.length),
            total: formatNumber(check.violations),
          })}
        </p>
      ) : null}
      <ul>
        {check.listed.map((violation) => (
          <li key={`${violation.record_kind}-${violation.record_id}`}>
            <span>{t(`health.record.${violation.record_kind}`)}</span>{" "}
            <code>{violation.record_id}</code>
            {violation.fact_id ? (
              <>
                {" "}
                <Link to={`/facts/${violation.fact_id}/provenance`}>{t("health.openFact")}</Link>
              </>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

function CheckRow({ check }: { check: IntegrityCheck }) {
  const { t } = useTranslation();
  return (
    <li className={styles.check}>
      <div className={styles.head}>
        <h3 className={styles.checkTitle}>
          {isCheckCode(check.code) ? t(`health.check.${check.code}.title`) : check.code}
        </h3>
        <StatusIndicator tone={CHECK_TONES[check.status]}>
          {check.status === "failed"
            ? t("health.result.failed", { count: check.violations })
            : t(`health.result.${check.status}`)}
        </StatusIndicator>
      </div>
      {isCheckCode(check.code) ? (
        <p className={styles.quiet}>{t(`health.check.${check.code}.what`)}</p>
      ) : null}
      <p className={styles.counts}>
        {check.status === "not_run" && check.not_run_reason
          ? t(`health.notRun.${check.not_run_reason}`)
          : t(`health.examined.${check.unit}`, { count: check.examined })}
      </p>
      {check.listed.length > 0 ? <ViolationList check={check} /> : null}
    </li>
  );
}

function Report({ report }: { report: IntegrityReport }) {
  const { t } = useTranslation();
  const SummaryIcon = SUMMARY_ICONS[report.status];
  const violations = report.checks.reduce((sum, check) => sum + check.violations, 0);
  const nothingExamined =
    report.status === "passed" && report.checks.every((check) => check.examined === 0);

  return (
    <>
      <section
        aria-labelledby="health-summary"
        className={`${styles.summary} ${styles[report.status]}`}
      >
        <h2 id="health-summary" className={styles.summaryTitle}>
          <SummaryIcon width={20} height={20} className={styles.summaryIcon} />
          {t(`health.summary.${report.status}.title`)}
        </h2>
        <p>
          {report.status === "failed"
            ? t("health.summary.failed.description", { count: violations })
            : t(`health.summary.${report.status}.description`)}
        </p>
        <p className={styles.quiet}>
          {t("health.checkedAt", { when: formatDateTime(report.checked_at) })}
        </p>
      </section>

      {nothingExamined ? <Message tone="info">{t("health.nothingExamined")}</Message> : null}

      {groupsOf(report).map(({ group, checks }) => (
        <section key={group} aria-labelledby={`health-${group}`} className={styles.group}>
          <h2 id={`health-${group}`}>{t(`health.group.${group}`)}</h2>
          <ul className={styles.checks}>
            {checks.map((check) => (
              <CheckRow key={check.code} check={check} />
            ))}
          </ul>
        </section>
      ))}

      <section aria-labelledby="health-not-covered" className={styles.group}>
        <h2 id="health-not-covered">{t("health.notCovered.heading")}</h2>
        <ul className={styles.notCovered}>
          {report.not_covered.map((item) => (
            <li key={item}>{t(`health.notCovered.${item}`)}</li>
          ))}
          <li>{t("health.notCovered.correctness")}</li>
        </ul>
      </section>
    </>
  );
}

/**
 * The data-health report: whether the evidence and provenance records are intact, check by check,
 * with the number of records each looked at. It runs when the page opens and again only when a
 * person asks. A check that did not run is shown as not run and never as passed, a report that looked
 * at nothing says so, and the page lists what the checks do not cover. It reads and never repairs.
 */
export function DataHealth() {
  const { t } = useTranslation();
  const errorMessage = useErrorMessage();
  const report = useIntegrityReport();
  const outOfDate =
    report.error instanceof ProblemError && report.error.code === "schema_out_of_date";

  return (
    <div className={styles.wrap} aria-busy={report.isFetching}>
      <div className={styles.toolbar}>
        <Button onClick={() => void report.refetch()} disabled={report.isFetching}>
          {report.isFetching ? t("health.running") : t("health.runAgain")}
        </Button>
      </div>
      {report.isPending ? (
        <LoadingState label={t("health.loading")} />
      ) : report.isError && !report.data ? (
        outOfDate ? (
          <EmptyState
            title={t("health.outOfDate.title")}
            description={t("health.outOfDate.description")}
          />
        ) : (
          <ErrorState
            message={t("health.error")}
            onRetry={() => void report.refetch()}
            title={errorMessage(report.error)}
          />
        )
      ) : report.data ? (
        <Report report={report.data} />
      ) : null}
    </div>
  );
}
