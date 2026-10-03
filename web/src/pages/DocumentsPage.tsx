import { useTranslation } from "react-i18next";
import { useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { UploadIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { useDisclosure } from "@/components/useDisclosure";
import { DocumentFilter } from "@/modules/documents/DocumentFilter";
import { DocumentList } from "@/modules/documents/DocumentList";
import { parseStateFilter } from "@/modules/documents/filters";
import { UploadDocumentForm } from "@/modules/documents/UploadDocumentForm";
import styles from "./pages.module.css";

export function DocumentsPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const state = parseStateFilter(params.get("state"));
  const upload = useDisclosure();
  return (
    <>
      <PageHeader
        title={t("documents.title")}
        intro={t("documents.intro")}
        actions={
          <Button variant="primary" icon={<UploadIcon />} {...upload.buttonProps}>
            {t("upload.action")}
          </Button>
        }
      />
      <div className={styles.stack}>
        <div {...upload.panelProps} className={styles.panel}>
          <UploadDocumentForm />
        </div>
        <section aria-label={t("documents.title")} className={styles.section}>
          <DocumentFilter value={state} />
          <DocumentList filters={{ state }} />
        </section>
      </div>
    </>
  );
}
