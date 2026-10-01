import { useTranslation } from "react-i18next";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";

/**
 * Development-only preview of the shared state components (route is registered only when
 * import.meta.env.DEV). It is not a product feature and ships in no production build.
 */
export function DevStatesPage() {
  const { t } = useTranslation();
  return (
    <>
      <title>{`${t("devStates.title")} · ${t("app.name")}`}</title>
      <h1>{t("devStates.title")}</h1>
      <p>{t("devStates.intro")}</p>
      <h2 style={{ marginTop: "var(--space-8)" }}>{t("devStates.loading")}</h2>
      <LoadingState />
      <h2>{t("devStates.error")}</h2>
      <ErrorState message={t("status.unreachable.message")} onRetry={() => undefined} />
      <h2>{t("devStates.empty")}</h2>
      <EmptyState title={t("devStates.emptyTitle")} description={t("devStates.emptyDescription")} />
    </>
  );
}
