import type * as React from "react";
import type { AppLocale } from "@/i18n/routing";
import type {
  CandidatePositions,
  PositionGroup,
  PositionQuoteData,
  PositionRow,
} from "@/lib/positions";
import { formatEditorialDate, pickLocaleText } from "@/lib/typography";
import { formatHostLabel } from "./copy";
import { wrapExactQuote } from "./PositionQuote";
import { getPositionsCopy, levelWords, stanceWords } from "./positions-copy";

/** A quote with more characters than this value starts closed. */
export const POSITION_QUOTE_CHARS = 260;

/**
 * Returns the row that the page may show.
 * In masked mode, the quotes, the sources and the rationale go away.
 * The question, the position words and the reason of a mixed position stay: they name nobody.
 */
export function visibleRow(row: PositionRow, masked: boolean): PositionRow {
  if (!masked) return row;
  return { ...row, quote: null, otherQuotes: [], rationale: null };
}

/** Returns the start of a long text. The cut is between two words. */
export function excerpt(text: string, max = POSITION_QUOTE_CHARS): string {
  const words = text.trim();
  if (words.length <= max) return words;
  const head = words.slice(0, max + 1);
  const cut = head.search(/\s\S*$/);
  const kept = cut > 0 ? head.slice(0, cut) : head.slice(0, max);
  return `${kept.trimEnd()}\u00A0[…]`;
}

/** True for the exact words of the person: level S1, and not a sentence of the press. */
function isSpeech(quote: PositionQuoteData): boolean {
  return quote.level === "S1" && !quote.reported;
}

/**
 * Only the exact words of the person get guillemets.
 * Text from a website (S2, S3) shows as a written extract, never as speech.
 */
export function quoteForm(quote: PositionQuoteData, text: string): string {
  return isSpeech(quote) ? wrapExactQuote(text) : text;
}

function Chevron() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 12 12"
      className="h-3 w-3 shrink-0 text-[var(--ink-faint)] transition-transform duration-200 ease-[var(--ease-ui)] group-open/sub:rotate-180"
    >
      <path
        d="M2 4.5 6 8l4-3.5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
      />
    </svg>
  );
}

const QUOTE_TEXT =
  "m-0 whitespace-pre-line font-serif text-[1.08rem] leading-[1.55] text-[var(--ink)] [overflow-wrap:anywhere]";

/** French dates say "1er" for the first day of a month. */
export function quoteDate(iso: string, locale: AppLocale): string {
  const text = formatEditorialDate(iso, locale);
  return locale === "fr" ? text.replace(/^1 /, "1er ") : text;
}

/** The source line: who wrote it, when, where, and the archive copy. */
function captionParts(quote: PositionQuoteData, locale: AppLocale) {
  const copy = getPositionsCopy(locale);
  const parts: { key: string; node: React.ReactNode }[] = [
    {
      key: "level",
      node: (
        <span className="font-medium text-[var(--ink-muted)]">
          {levelWords(quote.level, locale, quote.reported)}
        </span>
      ),
    },
  ];
  if (quote.date) {
    parts.push({
      key: "date",
      node: (
        <span className="tabular">
          {quoteDate(quote.date, locale)}
          {quote.dateEstimated ? ` (${copy.dateEstimated})` : ""}
        </span>
      ),
    });
  }
  const links: [string, string | null, string][] = [
    ["url", quote.url, quote.url ? formatHostLabel(quote.url) : ""],
    ["archive", quote.archiveUrl, copy.archive],
  ];
  for (const [key, href, label] of links) {
    if (!href) continue;
    parts.push({
      key,
      node: (
        <cite className="not-italic">
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="editorial-link"
          >
            {label}
          </a>
        </cite>
      ),
    });
  }
  return parts;
}

/** A short taste of the subject for a closed group: the shortest quote, spoken words first. */
export function groupTeaser(group: PositionGroup): PositionQuoteData | null {
  // Text with inner guillemets is often reported speech: it makes a poor taste.
  const quotes = group.rows.flatMap((r) =>
    r.quote && !r.quote.text.includes("«") ? [r.quote] : [],
  );
  const spoken = quotes.filter(isSpeech);
  const pool = spoken.length > 0 ? spoken : quotes;
  const short = [...pool].sort((a, b) => a.text.length - b.text.length)[0];
  return short ?? null;
}

function QuoteBlock({
  quote,
  locale,
}: {
  quote: PositionQuoteData;
  locale: AppLocale;
}) {
  const copy = getPositionsCopy(locale);
  const isLong = quote.text.length > POSITION_QUOTE_CHARS;
  // A website extract gets a thin rule on its left, like a cutting.
  const frame = isSpeech(quote) ? "" : "border-l border-[var(--rule-axis)] pl-3.5";
  const full = (
    <blockquote
      lang="fr"
      cite={quote.url ?? undefined}
      className={`${QUOTE_TEXT} ${frame}`}
    >
      {quoteForm(quote, quote.text)}
    </blockquote>
  );

  return (
    <figure className="m-0 mt-2">
      {isLong ? (
        <details className="group/quote">
          <summary className="cursor-pointer list-none rounded-[1px] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)] [&::-webkit-details-marker]:hidden">
            <span
              lang="fr"
              className={`${QUOTE_TEXT} ${frame} block group-open/quote:hidden`}
            >
              {quoteForm(quote, excerpt(quote.text))}
            </span>
            <span className="mt-1.5 inline-block border-b border-[var(--ochre)] text-[0.78rem] text-[var(--accent)] group-open/quote:mb-2 group-open/quote:mt-0">
              <span className="group-open/quote:hidden">{copy.readMore}</span>
              <span className="hidden group-open/quote:inline">
                {copy.readLess}
              </span>
            </span>
          </summary>
          {full}
        </details>
      ) : (
        full
      )}
      <figcaption className="mt-2 flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[0.76rem] leading-[1.45] text-[var(--ink-faint)]">
        {captionParts(quote, locale).map((part, index) => (
          <span key={part.key} className="inline-flex items-baseline gap-x-2">
            {index > 0 && <span aria-hidden="true">·</span>}
            {part.node}
          </span>
        ))}
      </figcaption>
    </figure>
  );
}

function Row({ row, locale }: { row: PositionRow; locale: AppLocale }) {
  const copy = getPositionsCopy(locale);
  return (
    <li className="grid grid-cols-1 gap-x-10 gap-y-2 border-t border-[var(--rule)] py-5 first:border-t-0 first:pt-2 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)]">
      <p className="m-0 max-w-[52ch] text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
        {pickLocaleText(row.question, locale)}
      </p>
      <div className="min-w-0 max-w-[68ch]">
        <p className="m-0 flex items-center gap-2 text-[0.84rem] font-semibold text-[var(--ink)]">
          <span
            aria-hidden="true"
            className="inline-block h-[2px] w-3.5 bg-[var(--ochre)]"
          />
          {stanceWords(row.stance, locale)}
        </p>
        {row.mixedReason && (
          <p className="m-0 mt-1 text-[0.84rem] leading-[1.5] text-[var(--ink-muted)]">
            {copy.mixedReason[row.mixedReason]}
          </p>
        )}
        {row.quote && <QuoteBlock quote={row.quote} locale={locale} />}
        {row.otherQuotes.map((quote) => (
          <div key={quote.text} className="mt-5">
            <QuoteBlock quote={quote} locale={locale} />
          </div>
        ))}
        {row.underReview && (
          <p className="evidence-review mb-0 mt-1.5">{copy.underReview}</p>
        )}
      </div>
    </li>
  );
}

function Group({
  group,
  open,
  locale,
}: {
  group: PositionGroup;
  open: boolean;
  locale: AppLocale;
}) {
  const copy = getPositionsCopy(locale);
  const found = group.rows.filter((r) => r.stance !== null);
  const missing = group.rows.filter((r) => r.stance === null);
  const teaser = groupTeaser(group);
  return (
    <details
      open={open}
      className="group/sub border-t border-[var(--rule-axis)]"
    >
      <summary className="group/sum flex cursor-pointer list-none items-baseline gap-4 py-4 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] [&::-webkit-details-marker]:hidden">
        <h3 className="m-0 font-serif text-[1.3rem] font-normal leading-tight text-[var(--ink)] group-hover/sum:text-[var(--accent)]">
          {copy.domains[group.domain]}
        </h3>
        <span
          lang="fr"
          className="hidden min-w-0 flex-1 truncate font-serif text-[0.98rem] italic text-[var(--ink-faint)] opacity-100 transition-opacity duration-200 ease-[var(--ease-ui)] group-open/sub:opacity-0 md:block"
        >
          {teaser ? quoteForm(teaser, excerpt(teaser.text, 110)) : null}
        </span>
        <span className="ml-auto flex shrink-0 items-center gap-3 text-[0.78rem] text-[var(--ink-faint)]">
          <span className="tabular">
            {found.length === 0
              ? copy.stance.none
              : copy.groupCount(group.rows.length, found.length)}
          </span>
          <Chevron />
        </span>
      </summary>
      {found.length > 0 && (
        <ol className="m-0 list-none p-0">
          {found.map((row) => (
            <Row key={row.itemId} row={row} locale={locale} />
          ))}
        </ol>
      )}
      {missing.length > 0 && (
        <details className="group/miss mb-5 mt-1 text-[0.8rem] text-[var(--ink-faint)]">
          <summary className="cursor-pointer list-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] [&::-webkit-details-marker]:hidden">
            <span className="italic">
              {copy.missingLine(missing.length, group.rows.length)}
            </span>{" "}
            <span className="border-b border-[var(--rule-axis)] text-[var(--accent)]">
              {copy.missingWhich}
            </span>
          </summary>
          <ul className="m-0 mt-2 list-none space-y-1.5 p-0 lg:max-w-[60ch]">
            {missing.map((row) => (
              <li key={row.itemId} className="leading-[1.45]">
                {pickLocaleText(row.question, locale)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </details>
  );
}

interface PositionsSectionProps {
  positions: CandidatePositions;
  /** The name to show. In masked mode, the caller gives the letter ("Candidat C"). */
  displayName: string;
  locale: AppLocale;
  masked: boolean;
}

/**
 * The positions of one candidate on the public questions, grouped by subject.
 * A position is not graded. Only the statements in the section above are checked.
 */
export function PositionsSection({
  positions,
  displayName,
  locale,
  masked,
}: PositionsSectionProps) {
  const copy = getPositionsCopy(locale);
  const groups = positions.groups.map((g) => ({
    ...g,
    rows: g.rows.map((r) => visibleRow(r, masked)),
  }));

  return (
    <section
      id="positions"
      className="scroll-mt-16 border-b border-[var(--rule)] py-10"
    >
      <div className="grid grid-cols-1 gap-x-10 gap-y-3 lg:grid-cols-[minmax(0,5fr)_minmax(0,8fr)]">
        <div>
          <div className="editorial-kicker mb-1.5">{copy.kicker}</div>
          <h2 className="enquete-h2">{copy.heading(displayName)}</h2>
        </div>
        <div className="lg:pt-6">
          <p className="tabular m-0 font-serif text-[1.06rem] leading-[1.45] text-[var(--ink)]">
            {copy.scope(positions.positionCount, positions.questionCount)}
          </p>
          <p className="m-0 mt-2 max-w-[56ch] border-l-2 border-[var(--ochre)] pl-3 text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
            {copy.notGraded}
          </p>
          {masked && (
            <p className="m-0 mt-2 text-[0.8rem] italic text-[var(--ink-faint)]">
              {copy.maskedQuote}
            </p>
          )}
        </div>
      </div>
      <div className="mt-8 border-b border-[var(--rule-axis)]">
        {groups.map((group, index) => (
          <Group
            key={group.domain}
            group={group}
            open={index === 0}
            locale={locale}
          />
        ))}
      </div>
    </section>
  );
}
