"use client";

import { useSearchParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import type { AppLocale } from "@/i18n/routing";
import { CORE_DOMAINS, ClaimTypeSchema } from "@/lib/schemas";
import type { StatementView } from "@/lib/statements";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { StatementRow } from "@/components/statement";
import { LIST_COPY, MONTHS } from "./copy";
import { FilterSentence, type CandidateOption } from "./FilterSentence";
import {
  NO_FILTERS,
  applyFilters,
  checkedOnly,
  filtersToQuery,
  isFiltered,
  monthKey,
  parseFilters,
  parseShown,
  presentAnswers,
  type Filters,
} from "./filters";
import styles from "./verifications.module.css";

/** Rows shown at first, and added by each "show more". */
export const PAGE_SIZE = 30;

interface VerificationsViewProps {
  locale: AppLocale;
  statements: readonly StatementView[];
  /** Active candidates with a statement, in alphabetical order of the last name. */
  candidates: readonly CandidateOption[];
}

interface MonthGroup {
  key: string;
  rows: { statement: StatementView; index: number }[];
}

/** Cut the visible rows into months. The list is already sorted by date. */
function byMonth(rows: readonly StatementView[]): MonthGroup[] {
  const groups: MonthGroup[] = [];
  rows.forEach((statement, index) => {
    const key = monthKey(statement.date);
    const last = groups.at(-1);
    if (last && last.key === key) last.rows.push({ statement, index });
    else groups.push({ key, rows: [{ statement, index }] });
  });
  return groups;
}

function monthLabel(key: string, locale: AppLocale): string {
  const [year, month] = key.split("-");
  return `${MONTHS[locale][Number(month) - 1] ?? month} ${year}`;
}

export function VerificationsView({ locale, statements, candidates }: VerificationsViewProps) {
  const copy = LIST_COPY[locale];
  const { masked } = useModeMasque();
  // The address is the only store of the filters and of the number of rows. So the back
  // button, the menu link and the language link all show what the address says.
  const params = useSearchParams();
  const filters = useMemo(
    () => parseFilters(Object.fromEntries(params), new Set(candidates.map((c) => c.id))),
    [params, candidates],
  );
  const shown = parseShown(params.get("lignes"), PAGE_SIZE);
  // Index of the first row added by "show more": it gets the focus and a short fade.
  const [freshFrom, setFreshFrom] = useState<number | null>(null);
  const listRef = useRef<HTMLDivElement>(null);

  const results = useMemo(() => applyFilters(statements, filters, masked), [statements, filters, masked]);
  const answers = useMemo(() => presentAnswers(statements), [statements]);
  const domains = useMemo(() => {
    const found = new Set(statements.map((s) => s.domain));
    return CORE_DOMAINS.filter((d) => found.has(d));
  }, [statements]);
  const types = useMemo(() => {
    const found = new Set(statements.map((s) => s.claimType));
    return ClaimTypeSchema.options.filter((t) => found.has(t));
  }, [statements]);

  const checkedCount = useMemo(() => checkedOnly(statements).length, [statements]);
  const valueCount = useMemo(() => statements.filter((s) => s.kind === "value").length, [statements]);
  const onlyValues = results.length > 0 && results.every((s) => s.kind === "value");
  const filtered = isFiltered(filters, masked);
  const visible = results.slice(0, shown);
  const groups = byMonth(visible);
  const rest = results.length - visible.length;

  const write = (next: Filters, rows: number) => {
    const query = filtersToQuery(next, masked, rows > PAGE_SIZE ? rows : null);
    window.history.replaceState(null, "", `${window.location.pathname}${query}`);
  };

  // In masked mode the address must hold no candidate id.
  useEffect(() => {
    if (!masked || !params.has("candidat")) return;
    window.history.replaceState(null, "", `${window.location.pathname}${filtersToQuery(filters, true)}`);
  }, [filters, masked, params]);

  // After "show more", move the focus to the first new row. The address changes first, so
  // the new rows come one step later: wait until they are in the list.
  const rowCount = visible.length;
  useEffect(() => {
    if (freshFrom === null || rowCount <= freshFrom) return;
    listRef.current?.querySelector<HTMLElement>(`[data-index="${freshFrom}"]`)?.focus();
  }, [freshFrom, rowCount]);

  const change = (next: Filters) => {
    write(next, PAGE_SIZE);
    setFreshFrom(null);
  };

  return (
    <div className={styles.view}>
      <FilterSentence
        locale={locale}
        filters={filters}
        masked={masked}
        answers={answers}
        domains={domains}
        types={types}
        candidates={candidates}
        onChange={change}
      />

      <div className={styles.countLine}>
        <span className={styles.count} aria-live="polite">
          {onlyValues ? copy.countValues(results.length) : copy.count(results.length, checkedCount)}
        </span>
        {!filtered && valueCount > 0 && (
          <span>
            {copy.valuesLeftOut(valueCount)}{" "}
            <button
              type="button"
              className={styles.textButton}
              onClick={() => change({ ...NO_FILTERS, reponse: "valeur" })}
            >
              {copy.valuesShow}
            </button>
          </span>
        )}
        {filtered && results.length > 0 && (
          <button type="button" className={styles.textButton} onClick={() => change(NO_FILTERS)}>
            {copy.clear}
          </button>
        )}
      </div>

      {results.length === 0 ? (
        <p className={styles.empty}>
          {copy.empty}{" "}
          <button type="button" className={styles.textButton} onClick={() => change(NO_FILTERS)}>
            {copy.emptyAction}
          </button>
        </p>
      ) : (
        <div ref={listRef} aria-label={copy.listLabel} role="region">
          {groups.map((group) => (
            <section key={group.key} aria-labelledby={`mois-${group.key}`}>
              <h2 id={`mois-${group.key}`} className={styles.month}>
                {monthLabel(group.key, locale)}
              </h2>
              <ol className={styles.list}>
                {group.rows.map(({ statement, index }) => (
                  <li
                    key={statement.slug}
                    data-index={index}
                    tabIndex={-1}
                    className={`${styles.item} ${freshFrom !== null && index >= freshFrom ? styles.fresh : ""}`}
                  >
                    <StatementRow statement={statement} href={`/verifications/${statement.slug}`} showSpeaker />
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      )}

      {rest > 0 && (
        <div className={styles.moreLine}>
          <button
            type="button"
            className={styles.moreButton}
            onClick={() => {
              setFreshFrom(shown);
              write(filters, shown + PAGE_SIZE);
            }}
          >
            {copy.more(Math.min(PAGE_SIZE, rest))}
          </button>
          <span>{copy.shownOf(visible.length, results.length)}</span>
        </div>
      )}
    </div>
  );
}
