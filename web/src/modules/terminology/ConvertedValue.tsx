import { useTranslation } from "react-i18next";
import type { Mapping } from "./api";

/**
 * A stated number in the standard unit of its kind, beside what it was computed from. The
 * document's own number and unit stay as written elsewhere; this line adds a converted number,
 * worked out when it is read and never stored, and says it is only as reliable as the unit match.
 * The API sends none for a unit mapping a reviewer rejected, and none across kinds of unit.
 */
export function ConvertedValue({
  quantity,
  className,
}: {
  quantity: NonNullable<Mapping["quantity"]>;
  className?: string;
}) {
  const { t } = useTranslation();
  return (
    <p className={className}>
      {t("mappings.quantity", {
        sourceValue: quantity.source_value,
        sourceUnit: quantity.source_unit,
        value: quantity.value,
        unit: quantity.unit,
      })}
    </p>
  );
}
