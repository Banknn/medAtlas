import { useTranslation } from "react-i18next";
import { Button } from "../Button";
import styles from "./states.module.css";

interface ErrorStateProps {
  title?: string;
  message: string;
  /** When given, a retry button is shown. */
  onRetry?: () => void;
}

/** Says what happened and what to do next. Never includes raw technical detail. */
export function ErrorState({ title, message, onRetry }: ErrorStateProps) {
  const { t } = useTranslation();
  return (
    <div role="alert" className={`${styles.state} ${styles.error}`}>
      <h2>{title ?? t("states.errorTitle")}</h2>
      <p>{message}</p>
      {onRetry ? <Button onClick={onRetry}>{t("states.retry")}</Button> : null}
    </div>
  );
}
