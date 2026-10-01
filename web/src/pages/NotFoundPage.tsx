import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { EmptyState } from "@/components/states/EmptyState";

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <>
      <title>{`${t("notFound.title")} · ${t("app.name")}`}</title>
      <EmptyState
        title={t("notFound.title")}
        description={t("notFound.description")}
        action={<Link to="/">{t("notFound.home")}</Link>}
      />
    </>
  );
}
