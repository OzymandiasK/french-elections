"use client";

import { useState } from "react";
import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { StatementView } from "@/lib/statements";
import { StatementFigure } from "@/components/statement";
import { HOME_COPY } from "./home-copy";
import styles from "./home.module.css";

/**
 * The statement of the first screen, and the way to the next one.
 * The first statement shows its answer at once. The next ones ask the reader first.
 * The state lives in memory only: nothing is stored, nothing is counted.
 */
export function HomeStatement({ series }: { series: StatementView[] }) {
  const locale = useLocale() as AppLocale;
  const copy = HOME_COPY[locale];
  const [index, setIndex] = useState(0);
  const [opened, setOpened] = useState<ReadonlySet<number>>(() => new Set());
  const [moved, setMoved] = useState(false);

  const current = series[index];
  if (!current) return null;
  const total = series.length;
  const last = index === total - 1;

  // The control sits above the figure, so it stays under the pointer when the height changes.
  // The focus stays on the button: the next Tab goes into the new statement.
  const next = () => {
    setIndex((value) => (value + 1) % total);
    setMoved(true);
  };

  return (
    <section className={styles.series} aria-label={copy.seriesLabel}>
      <div className={styles.seriesBar}>
        <span className={`editorial-kicker ${styles.seriesLabel}`}>{copy.seriesLabel}</span>
        {total > 1 && (
          <div className={styles.seriesNav}>
            <span className={styles.position} aria-hidden="true">
              {copy.position(index + 1, total)}
            </span>
            <button type="button" className={styles.nextButton} onClick={next}>
              <span className={styles.nextLabel}>{last ? copy.restart : copy.next}</span>
              {!last && (
                <span aria-hidden="true" className={styles.nextArrow}>
                  {"\u2192"}
                </span>
              )}
            </button>
          </div>
        )}
      </div>
      <p className="sr-only" aria-live="polite">
        {moved ? copy.announce(index + 1, total) : ""}
      </p>
      <div className={styles.figureSlot} data-moved={moved ? "true" : "false"} key={current.id}>
        <StatementFigure
          statement={current}
          size="medium"
          headingLevel={2}
          href={`/verifications/${current.slug}`}
          revealed={index === 0 ? undefined : opened.has(index)}
          onReveal={() => setOpened((set) => new Set(set).add(index))}
        />
      </div>
    </section>
  );
}
