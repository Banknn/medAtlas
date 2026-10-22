import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { DataHealth } from "@/modules/provenance/DataHealth";
import styles from "./pages.module.css";

/** Whether the evidence and provenance records are intact. The page only frames the report. */
export function DataHealthPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("health.title")} intro={t("health.intro")} />
      <div className={styles.stack}>
        <DataHealth />
      </div>
    </>
  );
}
