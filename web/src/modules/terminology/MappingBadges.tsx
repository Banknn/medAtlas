import { useTranslation } from "react-i18next";
import { InfoIcon, SparkIcon } from "@/components/icons";
import { VerificationBadge } from "@/components/provenance/ProvenanceBadges";
import type { Concept, MappingMethod, MappingState } from "./api";
import styles from "./MappingBadges.module.css";

/**
 * How a mapping was found. A match by the same words or by a listed synonym needed no model; a
 * suggestion did, and says so with the accent ink that marks everything a model made. None of the
 * three says the mapping is right: only a person's decision does.
 */
export function MethodBadge({ method }: { method: MappingMethod }) {
  const { t } = useTranslation();
  const Icon = method === "ai_suggested" ? SparkIcon : InfoIcon;
  return (
    <span className={`${styles.badge} ${method === "ai_suggested" ? styles.ai : ""}`}>
      <span className="visually-hidden">{t("mappings.method.label")}: </span>
      <Icon width={14} height={14} className={styles.icon} />
      {t(`mappings.method.${method}`)}
    </span>
  );
}

/** What a person has done with a mapping: the same states and words as for a fact, minus "corrected". */
export function MappingStateBadge({ state }: { state: MappingState }) {
  return <VerificationBadge state={state} />;
}

/**
 * Whether a coding system stands for a real standard. A local sample is a set of codes invented for
 * MedAtlas: mapping to it says what the sample file says, never that a standard code applies.
 */
export function SystemKind({ kind }: { kind: Concept["system"]["kind"] }) {
  const { t } = useTranslation();
  return <span className={styles.kind}>{t(`terminology.kind.${kind}`)}</span>;
}
