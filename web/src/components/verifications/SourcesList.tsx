"use client";

import type { AppLocale } from "@/i18n/routing";
import { formatEditorialDate, formatQuote } from "@/lib/typography";
import { DOSSIER_COPY } from "./copy";
import type { DossierCitation } from "./dossier";
import styles from "./dossier.module.css";

interface SourcesListProps {
  citations: readonly DossierCitation[];
  locale: AppLocale;
  masked: boolean;
  /** False for a value choice: no source can confirm or contradict it. */
  showStance: boolean;
}

/** External link that opens in a new tab. */
function Out({
  href,
  className,
  children,
}: {
  href: string;
  className: string | undefined;
  children: React.ReactNode;
}) {
  return (
    <a href={href} target="_blank" rel="noopener noreferrer" className={className}>
      {children}
    </a>
  );
}

/**
 * The numbered sources: title, outlet, year, authors, and what each source says about the
 * statement, in words. In masked mode a title or address that names a candidate or a
 * party is hidden, and the extracts are hidden.
 */
export function SourcesList({ citations, locale, masked, showStance }: SourcesListProps) {
  const copy = DOSSIER_COPY[locale];
  if (citations.length === 0) return <p className={styles.quiet}>{copy.sourcesNone}</p>;

  return (
    <ol className={styles.sources}>
      {citations.map((c) => {
        const hide = masked && c.named;
        // The summary often repeats the exact quote: show it once.
        const flat = (text: string | null) => (text ?? "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
        const same = c.quote !== null && (flat(c.quote).includes(flat(c.excerpt)) || flat(c.excerpt).includes(flat(c.quote)));
        const excerpt = c.excerpt && !same ? c.excerpt : null;
        const line = [
          hide ? null : c.venue,
          c.year ? String(c.year) : null,
          hide || c.authors.length === 0 ? null : c.authors.join(", "),
        ].filter(Boolean);
        return (
          <li key={c.n} id={`source-${c.n}`} className={styles.source}>
            <span className={styles.sourceN} aria-hidden="true">
              {c.n}
            </span>
            <div className="min-w-0">
              <p className={styles.sourceTitle}>
                <span className="sr-only">{`${c.n}. `}</span>
                {hide ? (
                  <span className={styles.quiet}>{copy.titleMasked}</span>
                ) : (
                  <Out href={c.url} className={styles.titleLink}>
                    {c.title}
                  </Out>
                )}
              </p>
              {line.length > 0 && <p className={styles.sourceLine}>{line.join(" · ")}</p>}
              <p className={styles.sourceKind}>
                {showStance && (
                  <>
                    <span className={styles.stance}>{copy.stance[c.stance]}</span>
                    {" · "}
                  </>
                )}
                {copy.tier[c.tier]}
                {c.publishedOn && ` · ${copy.publishedOn(formatEditorialDate(c.publishedOn, locale))}`}
                {c.doi && (
                  <>
                    {" · "}
                    <Out href={`https://doi.org/${c.doi}`} className={styles.link}>
                      {copy.doi}
                      {copy.colon}
                      {c.doi}
                    </Out>
                  </>
                )}
                {!hide && c.archiveUrl && (
                  <>
                    {" · "}
                    <Out href={c.archiveUrl} className={styles.link}>
                      {copy.archive}
                    </Out>
                  </>
                )}
                {c.localCopy && ` · ${copy.localCopy}`}
              </p>
              {c.disclosure && (
                <p className={styles.sourceKind}>
                  {copy.disclosure}
                  {copy.colon}
                  {c.disclosure[locale]}
                </p>
              )}
              {(c.quote || excerpt) &&
                (masked ? (
                  <p className={`${styles.sourceKind} italic`}>{copy.quotesMasked}</p>
                ) : (
                  <>
                    {c.quote && (
                      <blockquote className={styles.extract}>
                        <span className={styles.extractLabel}>{copy.quoteLabel}</span>
                        {formatQuote(c.quote, locale)}
                      </blockquote>
                    )}
                    {excerpt && (
                      <p className={`${styles.extract} ${styles.excerpt}`}>
                        <span className={styles.extractLabel}>{copy.excerptLabel}</span>
                        {excerpt}
                      </p>
                    )}
                  </>
                ))}
            </div>
          </li>
        );
      })}
    </ol>
  );
}
