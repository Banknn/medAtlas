import { useTranslation } from "react-i18next";
import { InfoIcon } from "@/components/icons";
import type { ReviewReason } from "./api";
import styles from "./ReasonList.module.css";

/**
 * Why a fact may deserve a closer look, in words. These are facts about the stored record (the
 * document itself is unsure of it, or of its time), never a score from the model, and they are what
 * the order of the queue is explained by.
 */
export function ReasonList({ reasons }: { reasons: readonly ReviewReason[] }) {
  const { t } = useTranslation();
  if (reasons.length === 0) return null;
  return (
    <ul className={styles.reasons} aria-label={t("review.queue.reasonsLabel")}>
      {reasons.map((reason) => (
        <li key={reason} className={styles.reason}>
          <InfoIcon width={14} height={14} className={styles.icon} />
          {t(`review.reasons.${reason}`)}
        </li>
      ))}
    </ul>
  );
}
