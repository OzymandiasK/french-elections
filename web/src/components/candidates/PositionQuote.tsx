import type { AppLocale } from "@/i18n/routing";
import { hasPublishedQuote } from "@/lib/evidence";
import type { CandidateStance } from "@/lib/schemas";
import {
  GUILLEMET_CLOSE,
  GUILLEMET_OPEN,
  NBSP,
  NNBSP,
  pickLocaleText,
} from "@/lib/typography";
import { formatHostLabel, getCandidateCopy } from "./copy";

/** A quote with more characters than this value starts closed. */
export const LONG_QUOTE_CHARS = 280;

/**
 * Returns `true` when the position has a value and a published quote.
 * Only these positions show the quote block.
 */
export function hasQuotedStance(
  position: CandidateStance | null | undefined,
): position is CandidateStance & { verbatim_quote_fr: string } {
  return (
    Boolean(position) &&
    position?.stance !== null &&
    hasPublishedQuote(position)
  );
}

/**
 * Puts French guillemets around the exact words. It does not change the words.
 * `formatQuote` removes quote marks at the two ends, so it is not used here.
 * A text that starts with a guillemet keeps its own marks.
 */
export function wrapExactQuote(text: string): string {
  const words = text.trim();
  if (words.startsWith(GUILLEMET_OPEN)) return words;
  return `${GUILLEMET_OPEN}${NNBSP}${words}${NNBSP}${GUILLEMET_CLOSE}`;
}

/** Returns the start of a long quote. The cut is between two words. */
export function quoteExcerpt(text: string): string {
  const words = text.trim();
  if (words.length <= LONG_QUOTE_CHARS) return words;
  const head = words.slice(0, LONG_QUOTE_CHARS + 1);
  const cut = head.search(/\s\S*$/);
  const kept = cut > 0 ? head.slice(0, cut) : head.slice(0, LONG_QUOTE_CHARS);
  return `${kept.trimEnd()}${NBSP}[…]`;
}

interface PositionQuoteProps {
  position: CandidateStance;
  locale: AppLocale;
  masked: boolean;
}

const QUOTE_CLASS =
  "m-0 whitespace-pre-line border-l-2 border-[var(--rule-axis)] pl-2.5 font-serif text-[0.88rem] italic leading-[1.5] text-[var(--ink)] [overflow-wrap:anywhere]";

/**
 * Shows the exact text of the source, its address and the rationale of one position.
 * It adds no quotation marks: most texts come from a website or a programme, and
 * this view has no field that says who speaks (decision D53). The left line marks an extract.
 * The caller must test `hasQuotedStance(position)` first.
 * In Mode Masqué, it shows one neutral line and no quote, link or rationale.
 */
export function PositionQuote({ position, locale, masked }: PositionQuoteProps) {
  const copy = getCandidateCopy(locale);

  if (masked) {
    return (
      <p className="mb-0 mt-1.5 text-[0.75rem] italic text-[var(--ink-faint)]">
        {copy.compMaskedQuote}
      </p>
    );
  }

  const quote = (position.verbatim_quote_fr ?? "").trim();
  const isLong = quote.length > LONG_QUOTE_CHARS;
  const [sourceUrl, secondUrl] = position.source_urls;

  const blockquote = (
    <blockquote lang="fr" cite={sourceUrl} className={QUOTE_CLASS}>
      {quote}
    </blockquote>
  );

  return (
    <figure className="m-0 mt-2">
      {isLong ? (
        <details className="group">
          <summary className="cursor-pointer list-none [&::-webkit-details-marker]:hidden">
            {/* The excerpt goes away when the full quote is open. */}
            <span lang="fr" className={`${QUOTE_CLASS} block group-open:hidden`}>
              {quoteExcerpt(quote)}
            </span>
            <span className="mt-1 inline-block border-b border-[var(--rule-axis)] text-[0.75rem] text-[var(--accent)] group-open:mb-1.5 group-open:mt-0">
              <span className="group-open:hidden">{copy.compQuoteExpand} ▾</span>
              <span className="hidden group-open:inline">
                {copy.compQuoteCollapse} ▴
              </span>
            </span>
          </summary>
          {blockquote}
        </details>
      ) : (
        blockquote
      )}
      <figcaption className="mt-1.5 text-[0.75rem] leading-[1.46] text-[var(--ink-muted)]">
        {sourceUrl && (
          <span className="flex flex-wrap gap-x-2.5 gap-y-0.5 text-[0.72rem]">
            {[sourceUrl, secondUrl]
              .filter((url): url is string => Boolean(url))
              .map((url) => (
                <cite key={url} className="not-italic">
                  <a
                    href={url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="editorial-link"
                  >
                    {formatHostLabel(url)} ↗
                  </a>
                </cite>
              ))}
          </span>
        )}
        {position.rationale && (
          <span className="mt-1 block">
            {pickLocaleText(position.rationale, locale)}
          </span>
        )}
      </figcaption>
    </figure>
  );
}
