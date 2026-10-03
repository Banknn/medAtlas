import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { useDisclosure } from "@/components/useDisclosure";
import { CreateSubjectForm } from "@/modules/subjects/CreateSubjectForm";
import { SubjectList } from "@/modules/subjects/SubjectList";
import styles from "./pages.module.css";

export function SubjectsPage() {
  const { t } = useTranslation();
  const create = useDisclosure();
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
        <SubjectList />
      </div>
    </>
  );
}
