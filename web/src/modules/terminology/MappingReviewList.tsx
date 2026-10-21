import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import type { ReviewItem } from "./api";
import { MappingStateBadge, MethodBadge } from "./MappingBadges";
import styles from "./MappingReviewList.module.css";
import { EarlierRevisionBadge } from "./RevisionNote";

/**
 * The mappings to choose from, one button each: which wording, the stated words, the concept they
 * were matched to, how it was found, and which document it is from. The chosen one is marked
 * (`aria-current`). Choosing only changes which mapping is shown beside the list.
 */
export function MappingReviewList({
  items,
  selectedId,
  onSelect,
  hasMore,
  loadingMore,
  onLoadMore,
}: {
  items: readonly ReviewItem[];
  selectedId: string | undefined;
  onSelect: (mappingId: string) => void;
  hasMore: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
}) {
  const { t } = useTranslation();
  return (
    <div className={styles.list}>
      <p className={styles.order}>{t("mappingReview.queue.order")}</p>
      <ul className={styles.items} aria-label={t("mappingReview.queue.label")}>
        {items.map((item) => {
          const { mapping, document } = item;
          return (
            <li key={mapping.id}>
              <button
                type="button"
                className={styles.item}
                aria-current={mapping.id === selectedId ? "true" : undefined}
                onClick={() => onSelect(mapping.id)}
              >
                <span className={styles.kind}>{t(`mappings.field.${mapping.field}`)}</span>
                <span className={styles.title} dir="auto">
                  {mapping.source_text}
                </span>
                <span className={styles.concept} dir="auto">
                  {t("mappingReview.queue.matched", { concept: mapping.concept.display })}
                </span>
                <span className={styles.badges}>
                  <MethodBadge method={mapping.method} />
                  {mapping.verification_state !== "unverified" ? (
                    <MappingStateBadge state={mapping.verification_state} />
                  ) : null}
                  {mapping.revision_number < mapping.current_revision_number ? (
                    <EarlierRevisionBadge />
                  ) : null}
                </span>
                <span className={styles.from} dir="auto">
                  {t("mappingReview.queue.from", {
                    file: document.file_name,
                    subject: document.subject_label,
                  })}
                </span>
              </button>
            </li>
          );
        })}
      </ul>
      {hasMore ? (
        <div>
          <Button variant="quiet" disabled={loadingMore} onClick={onLoadMore}>
            {loadingMore ? t("common.loadingMore") : t("common.loadMore")}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
