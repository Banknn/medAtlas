import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { Button } from "@/components/Button";
import { PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { SyntheticMarker } from "@/components/SyntheticMarker";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { useDisclosure } from "@/components/useDisclosure";
import { ProblemError } from "@/core/api/problem";
import { formatDateTime } from "@/core/format";
import { AddVersionForm } from "./AddVersionForm";
import { AssignmentHistory } from "./AssignmentHistory";
import { AssignmentPanel } from "./AssignmentPanel";
import styles from "./DocumentDetail.module.css";
import { useDocument, useSubjectPurpose } from "./hooks";
import { SubjectStateIndicator } from "./SubjectStateIndicator";
import { VersionList } from "./VersionList";

/**
 * One document. The main column holds the source itself (its versions) and what happened to it
 * (its history). The side column holds what is known about it: where it came from, who it belongs
 * to, and the one control that changes that, like notes in the margin of a page.
 */
export function DocumentDetail({ documentId }: { documentId: string }) {
  const { t } = useTranslation();
  const document = useDocument(documentId);
  const purpose = useSubjectPurpose(document.data?.subject_id);
  const addVersion = useDisclosure();
  const back = { to: "/documents", label: t("documents.detail.all") };

  if (document.isPending) {
    return (
      <>
        <PageHeader title={t("documents.title")} back={back} />
        <LoadingState label={t("documents.detail.loading")} />
      </>
    );
  }
  if (document.isError) {
    const missing = document.error instanceof ProblemError && document.error.status === 404;
    return (
      <>
        <PageHeader
          title={missing ? t("documents.detail.notFound.title") : t("documents.title")}
          back={back}
          intro={missing ? t("documents.detail.notFound.description") : undefined}
        />
        {missing ? null : (
          <ErrorState
            title={t("documents.detail.loadError.title")}
            message={t("documents.detail.loadError.message")}
            onRetry={() => void document.refetch()}
          />
        )}
      </>
    );
  }

  const data = document.data;
  // A document of an evaluation subject is frozen: its batch's answer key describes these bytes and
  // this subject, so it gets no new version and no other subject (ADR-0023, D2). The controls are
  // shown until the subject is known to be an evaluation subject, and not unmounted while it loads
  // (an assignment just made would lose its confirmation); the server refuses either way.
  const frozen = purpose.data === "evaluation";
  const canChange = !frozen;
  return (
    <>
      <PageHeader title={data.latest_version.original_filename} back={back} />

      <div className={styles.layout}>
        <div className={styles.main}>
          <section aria-labelledby="versions-heading" className={styles.section}>
            <div className={styles.sectionHead}>
              <h2 id="versions-heading">{t("documents.detail.versionsHeading")}</h2>
              {canChange ? (
                <Button icon={<PlusIcon />} {...addVersion.buttonProps}>
                  {t("upload.addVersion.action")}
                </Button>
              ) : null}
            </div>
            <p className={styles.note}>{t("documents.detail.versionsNote")}</p>
            {frozen ? (
              <p className={styles.note}>{t("documents.detail.evaluationFrozen")}</p>
            ) : null}
            {canChange ? (
              <div {...addVersion.panelProps} className={styles.panel}>
                <AddVersionForm documentId={documentId} />
              </div>
            ) : null}
            <VersionList documentId={documentId} />
          </section>

          <section aria-labelledby="history-heading" className={styles.section}>
            <h2 id="history-heading">{t("documents.history.heading")}</h2>
            <AssignmentHistory documentId={documentId} />
          </section>
        </div>

        <aside className={styles.rail} aria-label={t("documents.detail.overview")}>
          <section aria-labelledby="overview-heading" className={styles.railSection}>
            <h2 id="overview-heading">{t("documents.detail.overview")}</h2>
            <dl className={styles.facts}>
              <div>
                <dt>{t("documents.detail.type")}</dt>
                <dd>{t(`documents.type.${data.document_type}`)}</dd>
              </div>
              <div>
                <dt>{t("documents.detail.description")}</dt>
                <dd>{data.source_description ?? t("common.notRecorded")}</dd>
              </div>
              <div>
                <dt>{t("documents.detail.state")}</dt>
                <dd>
                  <SubjectStateIndicator state={data.subject_state} />
                </dd>
              </div>
              <div>
                <dt>{t("documents.detail.subject")}</dt>
                <dd>
                  {data.subject_id ? (
                    <Link to={`/subjects/${data.subject_id}`}>
                      {data.subject_display_label ?? data.subject_id}
                    </Link>
                  ) : (
                    t("documents.noSubject")
                  )}
                </dd>
              </div>
              <div>
                <dt>{t("subjects.columns.created")}</dt>
                <dd>
                  <time dateTime={data.created_at}>{formatDateTime(data.created_at)}</time>
                </dd>
              </div>
              <div>
                <dt>{t("documents.detail.synthetic")}</dt>
                <dd>
                  <SyntheticMarker>{t("shell.syntheticBadge")}</SyntheticMarker>
                </dd>
              </div>
            </dl>
          </section>

          {canChange ? <AssignmentPanel document={data} /> : null}
        </aside>
      </div>
    </>
  );
}
