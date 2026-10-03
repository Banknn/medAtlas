import { useTranslation } from "react-i18next";
import { StatusIndicator } from "@/components/StatusIndicator";
import type { SubjectState } from "./api";

/** Whether a document has a subject, in words and an icon. Unassigned is a state, not an error. */
export function SubjectStateIndicator({ state }: { state: SubjectState }) {
  const { t } = useTranslation();
  return (
    <StatusIndicator tone={state === "assigned" ? "positive" : "neutral"}>
      {t(`documents.state.${state}`)}
    </StatusIndicator>
  );
}
