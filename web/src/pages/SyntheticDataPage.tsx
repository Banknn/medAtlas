import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { PlusIcon } from "@/components/icons";
import { PageHeader } from "@/components/PageHeader";
import { useDisclosure } from "@/components/useDisclosure";
import { BatchList } from "@/modules/synthetic/BatchList";
import { GenerateBatchForm } from "@/modules/synthetic/GenerateBatchForm";
import styles from "./pages.module.css";

export function SyntheticDataPage() {
  const { t } = useTranslation();
  const generate = useDisclosure();
  return (
    <>
      <PageHeader
        title={t("synthetic.title")}
        intro={t("synthetic.intro")}
        actions={
          <Button variant="primary" icon={<PlusIcon />} {...generate.buttonProps}>
            {t("synthetic.create.action")}
          </Button>
        }
      />
      <div className={styles.stack}>
        <div {...generate.panelProps} className={styles.panel}>
          <GenerateBatchForm />
        </div>
        <BatchList />
      </div>
    </>
  );
}
