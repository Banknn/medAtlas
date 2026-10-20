import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { factTitle } from "@/components/fact/wording";
import { ProvenanceBadges } from "@/components/provenance/ProvenanceBadges";
import type { ReviewItem } from "./api";
import { ReasonList } from "./ReasonList";
import styles from "./ReviewList.module.css";

/**
 * The facts to choose from, one button each: what kind, the stated words, why it may deserve a
 * closer look, and which document it is from. The chosen one is marked (`aria-current`). Choosing
 * only changes which fact is shown beside the list.
 */
export function ReviewList({
  items,
  selectedId,
  onSelect,
  hasMore,
  loadingMore,
  onLoadMore,
}: {
  items: readonly ReviewItem[];
  selectedId: string | undefined;
  onSelect: (factId: string) => void;
  hasMore: boolean;
  loadingMore: boolean;
  onLoadMore: () => void;
}) {
  const { t } = useTranslation();
  return (
    <div className={styles.list}>
      <p className={styles.order}>{t("review.queue.order")}</p>
      <ul className={styles.items} aria-label={t("review.queue.label")}>
        {items.map((item) => {
          const { fact, document } = item;
          const selected = fact.id === selectedId;
          return (
            <li key={fact.id}>
              <button
                type="button"
                className={styles.item}
                aria-current={selected ? "true" : undefined}
                onClick={() => onSelect(fact.id)}
              >
                <span className={styles.kind}>{t(`facts.type.${fact.fact_type}`)}</span>
                <span className={styles.title} dir="auto">
                  {factTitle(fact)}
                </span>
                {fact.verification_state !== "unverified" ? (
                  <ProvenanceBadges
                    origin={fact.origin}
                    verification={fact.verification_state}
                    certainty={fact.certainty}
                  />
                ) : null}
                <ReasonList reasons={item.reasons} />
                <span className={styles.from} dir="auto">
                  {t("review.queue.from", {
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
