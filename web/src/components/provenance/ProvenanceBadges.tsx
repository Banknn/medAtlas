import { useTranslation } from "react-i18next";
import { CheckIcon, CrossIcon, DashedCircleIcon, InfoIcon, PencilIcon, SparkIcon } from "../icons";
import styles from "./ProvenanceBadges.module.css";

/**
 * The three things that must always be visible beside any fact (AGENTS.md section 7): where it came
 * from, whether anyone has checked it, and how sure the document itself is. They are separate on
 * purpose: "AI-extracted" says nothing about whether it is right, "unverified" says nothing about
 * how certain the wording is, and a hedged fact can still be verified. Each shows an icon and a
 * word, so meaning never depends on colour alone.
 */
export type Origin = "ai_extracted";
export type VerificationState = "unverified" | "verified" | "corrected" | "rejected";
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

const VERIFICATION_ICONS = {
  unverified: DashedCircleIcon,
  verified: CheckIcon,
  corrected: PencilIcon,
  rejected: CrossIcon,
} as const;

/**
 * What a person has done with the fact. A fact is `unverified` until someone decides; "verified"
 * means a reviewer confirmed it against the document, never that the statement is true. Each state
 * has its own icon and word, so none depends on colour.
 */
export function VerificationBadge({ state }: { state: VerificationState }) {
  const { t } = useTranslation();
  const StateIcon = VERIFICATION_ICONS[state];
  return (
    <span className={`${styles.badge} ${styles[state]}`}>
      <span className="visually-hidden">{t("provenance.verification.label")}: </span>
      <StateIcon width={14} height={14} className={styles.icon} />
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
