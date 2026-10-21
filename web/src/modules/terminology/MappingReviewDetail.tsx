import type { UseQueryResult } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { FactSource } from "@/components/fact/FactSource";
import { FactStatement } from "@/components/fact/FactStatement";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import type { ReviewDetail } from "./api";
import { ConceptLabel } from "./ConceptLabel";
import { ConvertedValue } from "./ConvertedValue";
import { MappingStateBadge, MethodBadge } from "./MappingBadges";
import { MappingDecisionPanel } from "./MappingDecisionPanel";
import { MappingHistory } from "./MappingHistory";
import styles from "./MappingReviewDetail.module.css";
import { RevisionNote } from "./RevisionNote";
import type { MappingDecisionFlow } from "./useMappingDecisionFlow";

/**
 * The mapping being reviewed, laid out so it can be checked against the document: the fact and the
 * wording that was matched on one side, the concept it was matched to, and the paragraph the fact
 * points to with the cited words marked; then how the match was found, the decision, and everything
 * that has been decided. Opening a mapping moves focus to its heading, so a keyboard or
 * screen-reader user lands on the content they chose. "Verified" means a reviewer confirmed that the
 * concept fits the wording in the document, never that the statement is true.
 */
export function MappingReviewDetail({
  query,
  flow,
  onPrevious,
  onNext,
}: {
  query: UseQueryResult<ReviewDetail>;
  flow: MappingDecisionFlow;
  onPrevious: (() => void) | undefined;
  onNext: (() => void) | undefined;
}) {
  const { t } = useTranslation();
  const heading = useRef<HTMLHeadingElement>(null);
  const shownId = query.data?.mapping.id;
  const previousId = useRef<string | undefined>(undefined);

  // Move focus to the heading when a different mapping is opened, but not when the page first
  // loads (that would skip the page's own heading and the skip link).
  useEffect(() => {
    if (shownId && previousId.current !== undefined && previousId.current !== shownId) {
      heading.current?.focus();
    }
    if (shownId) previousId.current = shownId;
  }, [shownId]);

  if (query.isPending) return <LoadingState label={t("mappingReview.detail.loading")} />;
  if (query.isError) {
    return (
      <ErrorState message={t("mappingReview.detail.error")} onRetry={() => void query.refetch()} />
    );
  }

  const { mapping, fact, document, prompt } = query.data;
  return (
    <article className={styles.detail} aria-labelledby="mapping-heading">
      <header className={styles.top}>
        <div className={styles.titles}>
          <h2 id="mapping-heading" ref={heading} tabIndex={-1} className={styles.title} dir="auto">
            {mapping.source_text}
          </h2>
          <p className={styles.from} dir="auto">
            {t("mappingReview.detail.from", {
              file: document.file_name,
              subject: document.subject_label,
            })}
            {" · "}
            <Link to={`/documents/${document.document_id}/versions/${document.version_id}`}>
              {t("mappingReview.detail.openDocument")}
            </Link>
          </p>
        </div>
        <div className={styles.step}>
          <Button variant="quiet" disabled={!onPrevious} onClick={onPrevious}>
            {t("mappingReview.detail.previous")}
          </Button>
          <Button variant="quiet" disabled={!onNext} onClick={onNext}>
            {t("mappingReview.detail.next")}
          </Button>
        </div>
      </header>

      <div className={styles.badges}>
        <MethodBadge method={mapping.method} />
        <MappingStateBadge state={mapping.verification_state} />
      </div>
      <RevisionNote made={mapping.revision_number} current={mapping.current_revision_number} />

      <div className={styles.panes}>
        <section aria-labelledby="pane-wording" className={styles.pane}>
          <h3 id="pane-wording" className={styles.paneHeading}>
            {t("mappingReview.detail.fact")}
          </h3>
          <p className={styles.paneNote}>
            {t("mappingReview.detail.matchedWording", {
              field: t(`mappings.field.${mapping.field}`),
            })}
          </p>
          <FactStatement fact={fact} />
          <ProvenanceBadges
            origin={fact.origin}
            verification={fact.verification_state}
            certainty={fact.certainty}
          />
        </section>
        <section aria-labelledby="pane-concept" className={styles.pane}>
          <h3 id="pane-concept" className={styles.paneHeading}>
            {t("mappingReview.detail.concept")}
          </h3>
          <ConceptLabel concept={mapping.concept} />
          <p className={styles.paneNote}>{t(`mappingReview.detail.how.${mapping.method}`)}</p>
          {mapping.quantity ? (
            <ConvertedValue quantity={mapping.quantity} className={styles.paneNote} />
          ) : null}
        </section>
        <section aria-labelledby="pane-source" className={styles.pane}>
          <h3 id="pane-source" className={styles.paneHeading}>
            {t("mappingReview.detail.source")}
          </h3>
          <FactSource fact={fact} />
        </section>
      </div>

      <details className={styles.more}>
        <summary className={styles.summary}>{t("mappingReview.detail.more")}</summary>
        <dl className={styles.moreBody}>
          <div>
            <dt>{t("mappingReview.detail.method")}</dt>
            <dd>
              <code>
                {mapping.run.component_name} {mapping.run.component_version}
              </code>
            </dd>
          </div>
          {mapping.run.provider && mapping.run.model ? (
            <div>
              <dt>{t("mappingReview.detail.model")}</dt>
              <dd>
                <code>
                  {mapping.run.provider} · {mapping.run.model}
                </code>
              </dd>
            </div>
          ) : null}
          {prompt ? (
            <div>
              <dt>{t("mappingReview.detail.prompt")}</dt>
              <dd>
                <code>
                  {prompt.name} {prompt.version}
                </code>
              </dd>
            </div>
          ) : null}
        </dl>
      </details>

      <MappingDecisionPanel
        key={mapping.id}
        state={mapping.verification_state}
        mode={flow.mode}
        busy={flow.busy}
        error={flow.error}
        onVerify={() => flow.verify(query.data)}
        onOpenReject={flow.openReject}
        onReopen={() => flow.reopen(query.data)}
        onCancel={flow.cancel}
        onReject={(reason) => flow.reject(query.data, reason)}
      />

      <MappingHistory mappingId={mapping.id} />
    </article>
  );
}
