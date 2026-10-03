import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { buttonClassName } from "@/components/Button";
import { PageHeader } from "@/components/PageHeader";

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("notFound.title")} intro={t("notFound.description")} />
      <Link to="/" className={buttonClassName("primary")}>
        {t("notFound.home")}
      </Link>
    </>
  );
}
