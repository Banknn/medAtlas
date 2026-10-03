import { formatNumber } from "@/core/format";
import styles from "./ProgressBar.module.css";

/** Progress as a fraction from 0 to 1, shown as a bar and as text in the person's number format. */
export function ProgressBar({ label, fraction }: { label: string; fraction: number }) {
  const clamped = Math.min(1, Math.max(0, fraction));
  return (
    <div className={styles.progress}>
      <progress
        className={styles.bar}
        max={100}
        value={Math.round(clamped * 100)}
        aria-label={label}
      />
      <span className={styles.percent}>{formatNumber(clamped, { style: "percent" })}</span>
    </div>
  );
}
