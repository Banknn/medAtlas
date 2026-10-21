import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { MappingReview } from "@/modules/terminology/MappingReview";
import { TerminologyNav } from "@/modules/terminology/TerminologyNav";

/** Mapping review: check what the matching of wordings to concepts found against the documents. */
export function MappingReviewPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("mappingReview.heading")} intro={t("mappingReview.intro")} />
      <TerminologyNav />
      <MappingReview />
    </>
  );
}
