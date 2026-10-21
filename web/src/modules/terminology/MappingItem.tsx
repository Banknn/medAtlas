import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { ArrowIcon } from "@/components/icons";
import type { Mapping } from "./api";
import { ConceptLabel } from "./ConceptLabel";
import { ConvertedValue } from "./ConvertedValue";
import { MappingStateBadge, MethodBadge } from "./MappingBadges";
import styles from "./MappingItem.module.css";
import { RevisionNote } from "./RevisionNote";

/**
 * One wording of a fact beside the concept it was matched to. The fact's own words come first and
 * are never changed: a mapping adds a meaning beside them. How it was found and whether a person
 * has checked it are always shown with it, because a match by a model or by a synonym is a
 * suggestion until someone decides. A converted number, where there is one, is computed from the
 * stated number and the mapped unit when it is read, and is as reliable as that mapping. A mapping
 * made for words the fact has since been corrected away from says so (ADR-0020 D2).
 */
export function MappingItem({ mapping }: { mapping: Mapping }) {
  const { t } = useTranslation();
  return (
    <li className={styles.item}>
      <div className={styles.pair}>
        <div className={styles.wording}>
          <span className={styles.label}>{t(`mappings.field.${mapping.field}`)}</span>
          <q className={styles.text} dir="auto">
            {mapping.source_text}
          </q>
        </div>
        <ArrowIcon width={18} height={18} className={styles.arrow} />
        <div className={styles.concept}>
          <span className={styles.label}>{t("mappings.concept")}</span>
          <ConceptLabel concept={mapping.concept} />
        </div>
      </div>

      <div className={styles.badges}>
        <MethodBadge method={mapping.method} />
        <MappingStateBadge state={mapping.verification_state} />
      </div>

      <RevisionNote made={mapping.revision_number} current={mapping.current_revision_number} />
      {mapping.quantity ? (
        <ConvertedValue quantity={mapping.quantity} className={styles.note} />
      ) : null}

      <Link
        className={styles.review}
        to={`/terminology/review?mapping=${mapping.id}&state=${mapping.verification_state}`}
      >
        {t("mappings.reviewLink")}
      </Link>
    </li>
  );
}
