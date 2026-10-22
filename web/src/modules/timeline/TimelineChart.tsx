import { useTranslation } from "react-i18next";
import { whenText } from "@/components/fact/when";
import { factTitle } from "@/components/fact/wording";
import { browserLocale, formatNumber, formatPartialDate } from "@/core/format";
import type { TimelineItem } from "./api";
import { type ChartModel, chartModel } from "./chartModel";
import { fromDay, type TickUnit } from "./geometry";
import styles from "./TimelineChart.module.css";
import { useElementWidth } from "./useElementWidth";

const ROW_HEIGHT = 22;

/** A tick's label, to the precision of the tick: a year, a month and year, or a day. */
function tickLabel(day: number, unit: TickUnit): string {
  const { year, month, date } = fromDay(day);
  const pad = (n: number) => String(n).padStart(2, "0");
  if (unit === "year") return formatPartialDate({ value: String(year), precision: "year" });
  if (unit === "month") {
    return new Intl.DateTimeFormat(browserLocale(), {
      month: "short",
      year: "numeric",
      timeZone: "UTC",
    }).format(Date.UTC(year, month - 1, 1));
  }
  return formatPartialDate({ value: `${year}-${pad(month)}-${pad(date)}`, precision: "day" });
}

function markClasses(item: TimelineItem): string {
  const state = item.fact.verification_state;
  return state === "verified" || state === "corrected" ? "confirmed" : state;
}

/**
 * An overview of the dated facts along a time axis: a lane for each kind, a dot for a fact that is
 * a day, a bar as long as the whole month or year a document names, and an open end where a start is
 * stated and no end. A fact's state is how its mark is filled (hollow until a person confirms it),
 * and the list below says the same in words. Marks that fall together are stacked.
 *
 * It is a pointer aid: every fact in it is also in the list, which is where a keyboard or a screen
 * reader goes (hence `aria-hidden`). Pointing at a mark names it in the readout beneath, pressing it
 * moves to its entry in the list, and the same entry lights its mark when the list is pointed at or
 * focused.
 */
export function TimelineChart({
  items,
  range,
  activeId,
  onPoint,
  onChoose,
}: {
  items: readonly TimelineItem[];
  range: { from: string; to: string };
  activeId: string | undefined;
  /** The mark being pointed at, or undefined when the pointer leaves. */
  onPoint: (id: string | undefined) => void;
  /** A mark pressed: go to its entry in the list. */
  onChoose: (id: string) => void;
}) {
  const { t } = useTranslation();
  const [trackRef, width] = useElementWidth<HTMLDivElement>();
  const model: ChartModel | null = chartModel(items, width, range);

  if (!model) {
    return (
      <section aria-labelledby="timeline-chart-heading" className={styles.chart}>
        <h2 id="timeline-chart-heading">{t("timeline.chart.heading")}</h2>
        <p className={styles.note}>{t("timeline.chart.empty")}</p>
        <div ref={trackRef} className={styles.measure} aria-hidden="true" />
      </section>
    );
  }

  const { domain, lanes, ticks } = model;
  const active = items.find((item) => item.fact.id === activeId);
  const toPx = (day: number) => ((day - domain.start) / (domain.end - domain.start)) * width;

  return (
    <section aria-labelledby="timeline-chart-heading" className={styles.chart}>
      <h2 id="timeline-chart-heading">{t("timeline.chart.heading")}</h2>
      <p className={styles.note}>{t("timeline.chart.description")}</p>
      <Key />

      <div className={styles.plot} aria-hidden="true">
        {lanes.map((lane) => (
          <div key={lane.type} className={styles.lane}>
            <p className={styles.laneLabel}>
              {t(`facts.filter.${lane.type}`)}
              <span className={styles.count}>{formatNumber(lane.count)}</span>
            </p>
            <div className={styles.track} style={{ blockSize: lane.rows * ROW_HEIGHT + 12 }}>
              {ticks.days.map((day) => (
                <span key={day} className={styles.grid} style={{ insetInlineStart: toPx(day) }} />
              ))}
              {lane.marks.map(({ item, mark, row }) => {
                const id = item.fact.id;
                return (
                  <button
                    type="button"
                    tabIndex={-1}
                    key={id}
                    className={styles.mark}
                    data-shape={mark.shape}
                    data-state={markClasses(item)}
                    data-active={id === activeId ? "true" : undefined}
                    data-cut-before={mark.clippedBefore ? "true" : undefined}
                    data-cut-after={mark.clippedAfter ? "true" : undefined}
                    data-open-after={mark.openAfter ? "true" : undefined}
                    data-open-before={mark.openBefore ? "true" : undefined}
                    style={{
                      insetInlineStart: mark.x0,
                      inlineSize: mark.x1 - mark.x0,
                      insetBlockStart: 6 + row * ROW_HEIGHT,
                    }}
                    onPointerEnter={() => onPoint(id)}
                    onPointerLeave={() => onPoint(undefined)}
                    onClick={() => onChoose(id)}
                  />
                );
              })}
            </div>
          </div>
        ))}

        <div className={styles.lane}>
          <span />
          {/* The axis has no label of its own: its ends are the data with a little air, which no
              document dated, so naming them to the day would claim a precision nobody gave. Its
              ticks are calendar boundaries and are labelled as such. */}
          <div ref={trackRef} className={styles.axis}>
            {ticks.days.map((day) => {
              const label = tickLabel(day, ticks.unit);
              // A label that would run past the end of the axis hangs back from its tick instead.
              const flip = toPx(day) + label.length * 7 + 8 > width;
              return (
                <span
                  key={day}
                  className={styles.tick}
                  data-flip={flip ? "true" : undefined}
                  style={
                    flip ? { insetInlineEnd: width - toPx(day) } : { insetInlineStart: toPx(day) }
                  }
                >
                  {label}
                </span>
              );
            })}
          </div>
        </div>
      </div>

      <p className={styles.readout} aria-hidden="true">
        {active ? <Readout item={active} /> : null}
      </p>
      {model.crowded ? <p className={styles.note}>{t("timeline.chart.crowded")}</p> : null}
    </section>
  );
}

/** What the pointed-at mark is, in words: the wording, when, and where its fact stands. */
function Readout({ item }: { item: TimelineItem }) {
  const { t } = useTranslation();
  const fact = item.fact;
  const temporal = "temporal" in fact ? fact.temporal : null;
  return (
    <>
      <strong dir="auto">{factTitle(fact)}</strong>
      <span>{t(`facts.type.${fact.fact_type}`)}</span>
      {temporal ? <span>{whenText(temporal, t)}</span> : null}
      <span>{t(`provenance.verification.${fact.verification_state}`)}</span>
    </>
  );
}

/** What the marks mean, in words beside a sample of each, so that fill is never the only signal. */
function Key() {
  const { t } = useTranslation();
  const samples: { shape: "dot" | "bar"; state: string; open?: boolean; label: string }[] = [
    { shape: "dot", state: "confirmed", label: t("timeline.key.day") },
    { shape: "bar", state: "confirmed", label: t("timeline.key.period") },
    { shape: "bar", state: "confirmed", open: true, label: t("timeline.key.open") },
    { shape: "dot", state: "unverified", label: t("timeline.key.unverified") },
    { shape: "dot", state: "confirmed", label: t("timeline.key.confirmed") },
    { shape: "dot", state: "rejected", label: t("timeline.key.rejected") },
  ];
  return (
    <ul className={styles.key} aria-label={t("timeline.key.heading")}>
      {samples.map((sample) => (
        <li key={sample.label}>
          <span
            className={`${styles.sample} ${styles.mark}`}
            data-shape={sample.shape}
            data-state={sample.state}
            data-open-after={sample.open ? "true" : undefined}
            aria-hidden="true"
          />
          {sample.label}
        </li>
      ))}
    </ul>
  );
}
