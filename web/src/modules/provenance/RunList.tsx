import { useTranslation } from "react-i18next";
import { StatusIndicator, type StatusTone } from "@/components/StatusIndicator";
import { formatDateTime, formatNumber } from "@/core/format";
import type { ProvenanceCall, ProvenanceRun } from "./api";
import styles from "./RunList.module.css";

const RUN_TONES: Record<ProvenanceRun["status"], StatusTone> = {
  queued: "neutral",
  running: "neutral",
  succeeded: "positive",
  failed: "critical",
};

/** A reply that was read but had proposals rejected is not a failure; the rest that is not `ok` is. */
const CALL_TONES: Record<ProvenanceCall["outcome"], StatusTone> = {
  ok: "positive",
  domain_invalid: "neutral",
  unparseable: "critical",
  schema_invalid: "critical",
  refused: "critical",
  output_too_large: "critical",
  provider_error: "critical",
};

function Call({ call }: { call: ProvenanceCall }) {
  const { t } = useTranslation();
  return (
    <li className={styles.call}>
      <p className={styles.callHead}>
        <strong>{t("explorer.calls.attempt", { number: call.attempt })}</strong>
        <StatusIndicator tone={CALL_TONES[call.outcome]}>
          {t(`explorer.calls.outcome.${call.outcome}`)}
        </StatusIndicator>
      </p>
      {call.retry_of_invocation_id ? (
        <p className={styles.quiet}>{t("explorer.calls.retry")}</p>
      ) : null}
      <dl className={styles.rows}>
        {call.reason_codes.length > 0 ? (
          <div>
            <dt>{t("explorer.calls.codes")}</dt>
            <dd>
              <code>{call.reason_codes.join(", ")}</code>
            </dd>
          </div>
        ) : null}
        {call.input_tokens !== null && call.output_tokens !== null ? (
          <div>
            <dt>{t("explorer.calls.tokens")}</dt>
            <dd>
              {t("explorer.calls.tokensValue", {
                input: formatNumber(call.input_tokens),
                output: formatNumber(call.output_tokens),
              })}
            </dd>
          </div>
        ) : null}
        <div>
          <dt>{t("explorer.calls.time")}</dt>
          <dd>{t("explorer.calls.ms", { value: formatNumber(call.latency_ms) })}</dd>
        </div>
        <div>
          <dt>{t("explorer.calls.when")}</dt>
          <dd>
            <time dateTime={call.created_at}>{formatDateTime(call.created_at)}</time>
          </dd>
        </div>
        <div>
          <dt>{t("explorer.calls.payload")}</dt>
          <dd>{t(`explorer.calls.payloadState.${call.payload_state}`)}</dd>
        </div>
      </dl>
    </li>
  );
}

function Calls({ run }: { run: ProvenanceRun }) {
  const { t } = useTranslation();
  return (
    <div className={styles.calls}>
      <h4 className={styles.callsHeading}>{t("explorer.calls.heading")}</h4>
      <p className={styles.quiet}>{t("explorer.calls.note")}</p>
      {run.calls_total === 0 ? (
        <p>{t("explorer.calls.noneAtAll")}</p>
      ) : (
        <>
          <p className={styles.quiet}>
            {t("explorer.calls.count", { count: run.calls_total, shown: run.calls.length })}
          </p>
          {run.calls.length === 0 ? (
            <p>{t("explorer.calls.none")}</p>
          ) : (
            <ol className={styles.callList}>
              {run.calls.map((call) => (
                <Call key={call.id} call={call} />
              ))}
            </ol>
          )}
        </>
      )}
    </div>
  );
}

/**
 * Each extraction that found the fact: the method, prompt, and model it used, how it ended, the parse
 * it read, how many of its proposals passed, and the recorded calls that were given the cited
 * passage. The first run created the fact; each later one found the same words again.
 */
export function RunList({ runs }: { runs: readonly ProvenanceRun[] }) {
  const { t } = useTranslation();
  return (
    <ol className={styles.list}>
      {runs.map((run, index) => (
        <li key={run.run_id} id={`run-${run.run_id}`} className={styles.run}>
          <h3 className={styles.runHeading}>
            {t(run.is_producer ? "explorer.runs.created" : "explorer.runs.again", {
              number: index + 1,
            })}
          </h3>
          <dl className={styles.rows}>
            <div>
              <dt>{t("explorer.runs.method")}</dt>
              <dd>
                <code>
                  {run.component_name} {run.component_version}
                </code>
              </dd>
            </div>
            {run.prompt ? (
              <div>
                <dt>{t("explorer.runs.prompt")}</dt>
                <dd>
                  <code>
                    {t("facts.promptValue", { name: run.prompt.name, version: run.prompt.version })}
                  </code>
                </dd>
              </div>
            ) : null}
            {run.provider && run.model ? (
              <div>
                <dt>{t("explorer.runs.model")}</dt>
                <dd>
                  <code>
                    {run.provider} · {run.model}
                  </code>
                </dd>
              </div>
            ) : null}
            <div>
              <dt>{t("explorer.runs.status")}</dt>
              <dd>
                <StatusIndicator tone={RUN_TONES[run.status]}>
                  {t(`explorer.runs.statusValue.${run.status}`)}
                </StatusIndicator>
                {run.error_code ? (
                  <span className={styles.quiet}>
                    {" "}
                    {t("explorer.runs.errorCode")}: <code>{run.error_code}</code>
                  </span>
                ) : null}
              </dd>
            </div>
            {run.started_at ? (
              <div>
                <dt>{t("explorer.runs.started")}</dt>
                <dd>
                  <time dateTime={run.started_at}>{formatDateTime(run.started_at)}</time>
                </dd>
              </div>
            ) : null}
            {run.finished_at ? (
              <div>
                <dt>{t("explorer.runs.finished")}</dt>
                <dd>
                  <time dateTime={run.finished_at}>{formatDateTime(run.finished_at)}</time>
                </dd>
              </div>
            ) : null}
            {run.proposals_accepted !== null &&
            run.proposals_corroborated !== null &&
            run.proposals_rejected !== null ? (
              <div>
                <dt>{t("explorer.runs.result")}</dt>
                <dd>
                  {t("explorer.runs.resultValue", {
                    passed: formatNumber(run.proposals_accepted),
                    matched: formatNumber(run.proposals_corroborated),
                    rejected: formatNumber(run.proposals_rejected),
                  })}
                </dd>
              </div>
            ) : null}
            {run.parse ? (
              <div>
                <dt>{t("explorer.runs.document")}</dt>
                <dd>
                  {run.parse.finished_at
                    ? t("explorer.runs.parse", {
                        name: run.parse.component_name,
                        version: run.parse.component_version,
                        when: formatDateTime(run.parse.finished_at),
                      })
                    : t("explorer.runs.parseUnfinished", {
                        name: run.parse.component_name,
                        version: run.parse.component_version,
                      })}
                </dd>
              </div>
            ) : null}
          </dl>
          <Calls run={run} />
        </li>
      ))}
    </ol>
  );
}
