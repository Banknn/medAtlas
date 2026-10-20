import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { FactProvenance } from "@/components/fact/FactProvenance";
import { FactSource } from "@/components/fact/FactSource";
import { FactStatement } from "@/components/fact/FactStatement";
import { TemporalLine } from "@/components/fact/TemporalLine";
import { factTitle } from "@/components/fact/wording";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import type { ReviewItem } from "./api";
import { DecisionPanel } from "./DecisionPanel";
import { FactHistory } from "./FactHistory";
import { ReasonList } from "./ReasonList";
import styles from "./ReviewDetail.module.css";
import type { DecisionFlow } from "./useDecisionFlow";

/**
 * The fact being reviewed, laid out so it can be checked against the document: what the fact says
 * on one side, the paragraph it points to with the cited words marked on the other, then how it was
 * found, the decision, and everything that has happened to it. Opening a fact moves focus to its
 * heading, so a keyboard or screen-reader user lands on the content they chose.
 */
export function ReviewDetail({
  query,
  flow,
  onPrevious,
  onNext,
}: {
  query: UseQueryResult<ReviewItem>;
  flow: DecisionFlow;
  onPrevious: (() => void) | undefined;
  onNext: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const heading = useRef<HTMLHeadingElement>(null);
  const shownId = query.data?.fact.id;
  const previousId = useRef<string | undefined>(undefined);

  // Move focus to the heading when a different fact is opened, but not when the page first loads
  // (that would skip the page's own heading and the skip link).
  useEffect(() => {
    if (shownId && previousId.current !== undefined && previousId.current !== shownId) {
      heading.current?.focus();
    }
    if (shownId) previousId.current = shownId;
  }, [shownId]);

  if (query.isPending) return <LoadingState label={t("review.detail.loading")} />;
  if (query.isError) {
    return <ErrorState message={t("review.detail.error")} onRetry={() => void query.refetch()} />;
  }

  const { fact, document, prompt, reasons } = query.data;
  return (
    <article className={styles.detail} aria-labelledby="review-fact-heading">
      <header className={styles.top}>
        <div className={styles.titles}>
          <h2
            id="review-fact-heading"
            ref={heading}
            tabIndex={-1}
            className={styles.title}
            dir="auto"
          >
            {factTitle(fact)}
          </h2>
          <p className={styles.from} dir="auto">
            {t("review.detail.from", {
              file: document.file_name,
              subject: document.subject_label,
            })}
            {" · "}
            <Link to={`/documents/${document.document_id}/versions/${document.version_id}`}>
              {t("review.detail.openDocument")}
            </Link>
          </p>
        </div>
        <div className={styles.step}>
          <Button variant="quiet" disabled={!onPrevious} onClick={onPrevious} aria-keyshortcuts="K">
            {t("review.detail.previous")}
          </Button>
          <Button variant="quiet" disabled={!onNext} onClick={onNext} aria-keyshortcuts="J">
            {t("review.detail.next")}
          </Button>
        </div>
      </header>

      <ProvenanceBadges
        origin={fact.origin}
        verification={fact.verification_state}
        certainty={fact.certainty}
      />
      <ReasonList reasons={reasons} />

      <div className={styles.panes}>
        <section aria-labelledby="pane-fact" className={styles.pane}>
          <h3 id="pane-fact" className={styles.paneHeading}>
            {t("review.detail.model")}
          </h3>
          <p className={styles.paneNote}>
            {fact.revision_number > 1
              ? t("review.detail.asCorrected", { number: fact.revision_number })
              : t("review.detail.asFound")}
          </p>
          <FactStatement fact={fact} />
          {fact.fact_type !== "condition" ? <TemporalLine temporal={fact.temporal} /> : null}
        </section>
        <section aria-labelledby="pane-source" className={styles.pane}>
          <h3 id="pane-source" className={styles.paneHeading}>
            {t("review.detail.source")}
          </h3>
          <FactSource fact={fact} />
        </section>
      </div>

      <details className={styles.more}>
        <summary className={styles.summary}>{t("review.detail.more")}</summary>
        <div className={styles.moreBody}>
          <FactProvenance fact={fact} prompt={prompt} />
        </div>
      </details>

      <DecisionPanel
        key={fact.id}
        fact={fact}
        mode={flow.mode}
        busy={flow.busy}
        error={flow.error}
        onVerify={() => flow.verify(query.data)}
        onOpenReject={() => flow.open("reject")}
        onOpenCorrect={() => flow.open("correct")}
        onReopen={() => flow.reopen(query.data)}
        onCancel={flow.cancel}
        onReject={(reason) => flow.reject(query.data, reason)}
        onCorrect={(correction, reason) => flow.correct(query.data, correction, reason)}
      />

      <FactHistory factId={fact.id} />
    </article>
  );
}
