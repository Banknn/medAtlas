import type { ReactNode } from "react";
import { AlertIcon, CheckIcon, InfoIcon } from "./icons";
import styles from "./Message.module.css";

type MessageTone = "error" | "success" | "info";

const ICONS = { error: AlertIcon, success: CheckIcon, info: InfoIcon } as const;

/**
 * A short message about the result of an action. Errors are announced immediately (`alert`), the
 * rest politely (`status`). Each tone has its own icon, so meaning never depends on colour alone.
 */
export function Message({
  tone,
  announce = true,
  children,
}: {
  tone: MessageTone;
  /** Set false for a static note that is not the result of an action, so it is not announced. */
  announce?: boolean;
  children: ReactNode;
}) {
  const ToneIcon = ICONS[tone];
  return (
    <p
      role={announce ? (tone === "error" ? "alert" : "status") : undefined}
      className={`${styles.message} ${styles[tone]}`}
    >
      <ToneIcon width={18} height={18} className={styles.icon} />
      <span>{children}</span>
    </p>
  );
}
