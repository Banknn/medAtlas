import { useTranslation } from "react-i18next";
import { CheckIcon, DashedCircleIcon, InfoIcon, SparkIcon } from "../icons";
import styles from "./ProvenanceBadges.module.css";

/**
 * The three things that must always be visible beside any fact (AGENTS.md section 7): where it came
 * from, whether anyone has checked it, and how sure the document itself is. They are separate on
 * purpose: "AI-extracted" says nothing about whether it is right, "unverified" says nothing about
 * how certain the wording is, and a hedged fact can still be verified. Each shows an icon and a
 * word, so meaning never depends on colour alone.
 */
export type Origin = "ai_extracted";
export type VerificationState = "unverified";
export type Certainty = "stated" | "hedged" | "unknown";

export function OriginBadge({ origin }: { origin: Origin }) {
  const { t } = useTranslation();
  return (
    <span className={`${styles.badge} ${styles.origin}`}>
      <span className="visually-hidden">{t("provenance.origin.label")}: </span>
      <SparkIcon width={14} height={14} className={styles.icon} />
      {t(`provenance.origin.${origin}`)}
    </span>
  );
}

export function VerificationBadge({ state }: { state: VerificationState }) {
  const { t } = useTranslation();
  return (
    <span className={`${styles.badge} ${styles.unverified}`}>
      <span className="visually-hidden">{t("provenance.verification.label")}: </span>
      <DashedCircleIcon width={14} height={14} className={styles.icon} />
      {t(`provenance.verification.${state}`)}
    </span>
  );
}

const CERTAINTY_ICONS = { stated: CheckIcon, hedged: InfoIcon, unknown: DashedCircleIcon } as const;

export function CertaintyIndicator({ certainty }: { certainty: Certainty }) {
  const { t } = useTranslation();
  const CertaintyIcon = CERTAINTY_ICONS[certainty];
  return (
    <span className={`${styles.badge} ${styles[certainty]}`}>
      <span className="visually-hidden">{t("provenance.certainty.label")}: </span>
      <CertaintyIcon width={14} height={14} className={styles.icon} />
      {t(`provenance.certainty.${certainty}`)}
    </span>
  );
}

/** Origin, verification, and certainty together, as a labelled group. */
export function ProvenanceBadges({
  origin,
  verification,
  certainty,
}: {
  origin: Origin;
  verification: VerificationState;
  certainty: Certainty;
}) {
  return (
    <span className={styles.group}>
      <OriginBadge origin={origin} />
      <VerificationBadge state={verification} />
      <CertaintyIndicator certainty={certainty} />
    </span>
  );
}
