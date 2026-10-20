import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { ReviewWorkspace } from "@/modules/verification/ReviewWorkspace";

/** Review: check what the model found against the documents. A page only composes. */
export function ReviewPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("review.heading")} intro={t("review.intro")} />
      <ReviewWorkspace />
    </>
  );
}
