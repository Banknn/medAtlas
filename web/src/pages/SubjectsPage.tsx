import { useTranslation } from "react-i18next";
import { Link, useSearchParams } from "react-router";
import { Button } from "@/components/Button";
import { PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { useDisclosure } from "@/components/useDisclosure";
import { CreateSubjectForm } from "@/modules/subjects/CreateSubjectForm";
import { SubjectList } from "@/modules/subjects/SubjectList";
import { useBatch } from "@/modules/synthetic/hooks";
import styles from "./pages.module.css";

export function SubjectsPage() {
  const { t } = useTranslation();
  const create = useDisclosure();
  const [params] = useSearchParams();
  const batchId = params.get("batch") ?? undefined;
  const batch = useBatch(batchId);
  return (
    <>
      <PageHeader
        title={t("subjects.title")}
        intro={t("subjects.intro")}
        actions={
          <Button variant="primary" icon={<PlusIcon />} {...create.buttonProps}>
            {t("subjects.create.action")}
          </Button>
        }
      />
      <div className={styles.stack}>
        <div {...create.panelProps} className={styles.panel}>
          <CreateSubjectForm />
        </div>
        {batchId ? (
          <p role="status">
            {batch.data ? t("subjects.batch.showing", { label: batch.data.label }) : null}{" "}
            <Link to="/subjects">{t("subjects.batch.showAll")}</Link>
          </p>
        ) : null}
        <SubjectList batchId={batchId} />
      </div>
    </>
  );
}
