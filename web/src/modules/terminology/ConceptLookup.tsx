import { useDeferredValue, useId, useState } from "react";
import { useTranslation } from "react-i18next";
import { Button } from "@/components/Button";
import { EmptyState } from "@/components/states/EmptyState";
import { ErrorState } from "@/components/states/ErrorState";
import { LoadingState } from "@/components/states/LoadingState";
import { formatNumber } from "@/core/format";
import { CONCEPT_DOMAINS, type ConceptDomain } from "./api";
import { ConceptLabel } from "./ConceptLabel";
import styles from "./ConceptLookup.module.css";
import { useConcepts, useSystems } from "./hooks";
import { SystemKind } from "./MappingBadges";

const parseDomain = (value: string): ConceptDomain | undefined =>
  CONCEPT_DOMAINS.find((domain) => domain === value);

/**
 * What terminology is loaded, and a way to look a concept up by its name, a synonym, or its code.
 * It only lists: it chooses nothing and maps nothing. Each system says whether it stands for a real
 * standard or is a local sample, and under what licence it may be used, so no one reads a sample
 * code as a standard one.
 */
export function ConceptLookup() {
  const { t } = useTranslation();
  const searchId = useId();
  const [text, setText] = useState("");
  const [domain, setDomain] = useState<ConceptDomain | undefined>(undefined);
  const [system, setSystem] = useState<string | undefined>(undefined);
  const deferred = useDeferredValue(text.trim());
  const systems = useSystems();
  const concepts = useConcepts({ text: deferred, domain, system });
  const items = concepts.data?.pages.flatMap((page) => page.items) ?? [];
  const systemCodes = [...new Set((systems.data ?? []).map((s) => s.code))];

  return (
    <div className={styles.page}>
      <section aria-labelledby="systems-heading" className={styles.systems}>
        <h2 id="systems-heading">{t("terminology.systems.heading")}</h2>
        {systems.isPending ? (
          <LoadingState label={t("terminology.systems.loading")} />
        ) : systems.isError ? (
          <ErrorState
            message={t("terminology.systems.error")}
            onRetry={() => void systems.refetch()}
          />
        ) : systems.data.length === 0 ? (
          <EmptyState
            title={t("terminology.systems.empty.title")}
            description={t("terminology.systems.empty.description")}
          />
        ) : (
          <ul className={styles.systemList}>
            {systems.data.map((entry) => (
              <li key={entry.id} className={styles.system}>
                <p className={styles.systemName} dir="auto">
                  {entry.name}
                </p>
                <p className={styles.systemMeta}>
                  <code>
                    {t("terminology.system", { name: entry.code, version: entry.version })}
                  </code>
                  <SystemKind kind={entry.kind} />
                  <span>{t("terminology.systems.concepts", { count: entry.concept_count })}</span>
                </p>
                <p className={styles.license} dir="auto">
                  {t("terminology.systems.licence")}: {entry.license_note}
                </p>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="concepts-heading" className={styles.concepts}>
        <h2 id="concepts-heading">{t("terminology.concepts.heading")}</h2>
        <p className={styles.intro}>{t("terminology.concepts.intro")}</p>
        <search aria-label={t("terminology.concepts.heading")}>
          <form className={styles.filters} onSubmit={(event) => event.preventDefault()}>
            <div className={styles.control}>
              <label htmlFor={searchId}>{t("terminology.concepts.search")}</label>
              <input
                id={searchId}
                type="search"
                value={text}
                maxLength={100}
                dir="auto"
                autoComplete="off"
                onChange={(event) => setText(event.target.value)}
              />
            </div>
            <div className={styles.control}>
              <label htmlFor={`${searchId}-domain`}>{t("terminology.concepts.domain")}</label>
              <select
                id={`${searchId}-domain`}
                value={domain ?? ""}
                onChange={(event) => setDomain(parseDomain(event.target.value))}
              >
                <option value="">{t("terminology.concepts.anyDomain")}</option>
                {CONCEPT_DOMAINS.map((value) => (
                  <option key={value} value={value}>
                    {t(`terminology.domain.${value}`)}
                  </option>
                ))}
              </select>
            </div>
            <div className={styles.control}>
              <label htmlFor={`${searchId}-system`}>{t("terminology.concepts.system")}</label>
              <select
                id={`${searchId}-system`}
                value={system ?? ""}
                onChange={(event) => setSystem(event.target.value || undefined)}
              >
                <option value="">{t("terminology.concepts.anySystem")}</option>
                {systemCodes.map((code) => (
                  <option key={code} value={code}>
                    {code}
                  </option>
                ))}
              </select>
            </div>
          </form>
        </search>

        {concepts.isPending ? (
          <LoadingState label={t("terminology.concepts.loading")} />
        ) : concepts.isError ? (
          <ErrorState
            message={t("terminology.concepts.error")}
            onRetry={() => void concepts.refetch()}
          />
        ) : items.length === 0 ? (
          deferred || domain || system ? (
            <EmptyState
              title={t("terminology.concepts.noMatch.title")}
              description={t("terminology.concepts.noMatch.description")}
            />
          ) : (
            <EmptyState
              title={t("terminology.concepts.empty.title")}
              description={t("terminology.concepts.empty.description")}
            />
          )
        ) : (
          <>
            <p role="status" className={styles.count}>
              {t("terminology.concepts.shown", { number: formatNumber(items.length) })}
            </p>
            <ul className={styles.list} aria-label={t("terminology.concepts.caption")}>
              {items.map((entry) => (
                <li key={entry.concept.id} className={styles.item}>
                  <ConceptLabel concept={entry.concept} />
                  <p className={styles.domain}>{t(`terminology.domain.${entry.concept.domain}`)}</p>
                  {entry.synonyms.length > 0 ? (
                    <p className={styles.synonyms} dir="auto">
                      {t("terminology.concepts.synonyms")}: {entry.synonyms.join(" · ")}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
            {concepts.hasNextPage ? (
              <div>
                <Button
                  variant="quiet"
                  disabled={concepts.isFetchingNextPage}
                  onClick={() => void concepts.fetchNextPage()}
                >
                  {concepts.isFetchingNextPage ? t("common.loadingMore") : t("common.loadMore")}
                </Button>
              </div>
            ) : null}
          </>
        )}
      </section>
    </div>
  );
}
