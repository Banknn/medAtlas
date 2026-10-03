import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { HealthPanel } from "@/modules/status/HealthPanel";

export function StatusPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("status.title")} intro={t("status.intro")} />
      <HealthPanel />
    </>
  );
}
