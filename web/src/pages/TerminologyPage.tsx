import { useTranslation } from "react-i18next";
import { PageHeader } from "@/components/PageHeader";
import { ConceptLookup } from "@/modules/terminology/ConceptLookup";
import { TerminologyNav } from "@/modules/terminology/TerminologyNav";

/** Terminology: what coding systems are loaded and what they hold. A page only composes. */
export function TerminologyPage() {
  const { t } = useTranslation();
  return (
    <>
      <PageHeader title={t("terminology.heading")} intro={t("terminology.intro")} />
      <TerminologyNav />
      <ConceptLookup />
    </>
  );
}
