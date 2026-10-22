import { useTranslation } from "react-i18next";
import { useParams } from "react-router";
import { PageHeader } from "@/components/PageHeader";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { ProblemError } from "@/core/api/problem";
import { useFactProvenance } from "@/modules/provenance/hooks";
import { ProvenanceView } from "@/modules/provenance/ProvenanceView";
import styles from "./pages.module.css";

/** Where one fact came from. The page finds the way back; the provenance module shows the record. */
export function FactProvenancePage() {
  const { t } = useTranslation();
  const { factId = "" } = useParams();
  const provenance = useFactProvenance(factId);
  const document = provenance.data?.document;
  return (
    <>
      <PageHeader
        title={t("explorer.title")}
        intro={t("explorer.intro")}
        back={
          document
            ? {
                to: `/documents/${document.document_id}/versions/${document.version_id}`,
                label: t("explorer.backToDocument", { name: document.file_name }),
              }
            : { to: "/documents", label: t("explorer.backToDocuments") }
        }
      />
      <div className={styles.stack}>
        {provenance.isPending ? (
          <LoadingState label={t("explorer.loading")} />
        ) : provenance.isError ? (
          provenance.error instanceof ProblemError && provenance.error.status === 404 ? (
            <EmptyState
              title={t("explorer.notFound.title")}
              description={t("explorer.notFound.description")}
            />
          ) : (
            <ErrorState message={t("explorer.error")} onRetry={() => void provenance.refetch()} />
          )
        ) : (
          <ProvenanceView provenance={provenance.data} />
        )}
      </div>
    </>
  );
}
