import { useTranslation } from "react-i18next";
import { Link, useParams } from "react-router";
import { Button, buttonClassName } from "@/components/Button";
import { PulseIcon, UploadIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { useDisclosure } from "@/components/useDisclosure";
import { DocumentList } from "@/modules/documents/DocumentList";
import { UploadDocumentForm } from "@/modules/documents/UploadDocumentForm";
import { useSubject } from "@/modules/subjects/hooks";
import { SubjectSummary } from "@/modules/subjects/SubjectSummary";
import styles from "./pages.module.css";

export function SubjectDetailPage() {
  const { t } = useTranslation();
  const { subjectId = "" } = useParams();
  const subject = useSubject(subjectId);
  const upload = useDisclosure();
  return (
    <>
      <PageHeader
        title={subject.data?.display_label ?? t("subjects.title")}
        back={{ to: "/subjects", label: t("subjects.detail.all") }}
        actions={
          subject.isSuccess ? (
            <>
              <Link className={buttonClassName("secondary")} to={`/subjects/${subjectId}/timeline`}>
                <PulseIcon />
                {t("subjects.detail.timeline")}
              </Link>
              <Button variant="primary" icon={<UploadIcon />} {...upload.buttonProps}>
                {t("upload.action")}
              </Button>
            </>
          ) : undefined
        }
      />
      <div className={styles.stack}>
        <SubjectSummary subjectId={subjectId} />
        {subject.isSuccess ? (
          <>
            <div {...upload.panelProps} className={styles.panel}>
              <UploadDocumentForm subjectId={subjectId} />
            </div>
            <section aria-labelledby="subject-documents" className={styles.section}>
              <h2 id="subject-documents">{t("subjects.detail.documents")}</h2>
              <DocumentList filters={{ subjectId }} showSubject={false} />
            </section>
          </>
        ) : null}
      </div>
    </>
  );
}
