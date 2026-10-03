import type { ReactNode } from "react";
import { CheckIcon, CloseIcon, InfoIcon } from "./icons";
import styles from "./StatusIndicator.module.css";

export type StatusTone = "positive" | "critical" | "neutral";

const ICONS = { positive: CheckIcon, critical: CloseIcon, neutral: InfoIcon } as const;

/** A state shown with both an icon and text, so meaning never depends on colour alone. */
export function StatusIndicator({ tone, children }: { tone: StatusTone; children: ReactNode }) {
  const ToneIcon = ICONS[tone];
  return (
    <span className={`${styles.indicator} ${styles[tone]}`}>
      <ToneIcon width={14} height={14} className={styles.icon} />
      {children}
    </span>
  );
}
