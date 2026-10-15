import { useTranslation } from "react-i18next";
import {
  PartialDateField,
  type PartialDateInput,
  type PartialDateLabels,
} from "@/components/forms/PartialDateField";

/**
 * The optional date a person records for a version when they upload it. It is "as recorded": nothing
 * checks it, and it is the only date later work uses to resolve words such as "two weeks ago".
 */
export function DocumentDateField({
  input,
  onChange,
  error,
  disabled,
}: {
  input: PartialDateInput;
  onChange: (next: PartialDateInput) => void;
  error?: string | undefined;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const labels: PartialDateLabels = {
    legend: t("upload.documentDate.legend"),
    hint: t("upload.documentDate.hint"),
    precision: t("upload.documentDate.precision"),
    none: t("upload.documentDate.none"),
    year: t("upload.documentDate.year"),
    month: t("upload.documentDate.month"),
    day: t("upload.documentDate.day"),
    value: t("upload.documentDate.value"),
  };
  return (
    <PartialDateField
      labels={labels}
      input={input}
      onChange={onChange}
      error={error}
      disabled={disabled}
    />
  );
}
