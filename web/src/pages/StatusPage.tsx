import { useTranslation } from "react-i18next";
import { HealthPanel } from "@/modules/status/HealthPanel";

export function StatusPage() {
  const { t } = useTranslation();
  return (
    <>
      <title>{`${t("status.title")} · ${t("app.name")}`}</title>
      <h1>{t("status.title")}</h1>
      <p
        style={{
          margin: "var(--space-3) 0 var(--space-8)",
          maxWidth: "var(--reading-width)",
          color: "var(--color-text-muted)",
        }}
      >
        {t("status.intro")}
      </p>
      <HealthPanel />
    </>
  );
}
