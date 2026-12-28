import type { CandidateStance } from "./schemas";

/**
 * The part of a stored position that decides if a quote supports it.
 * `verbatim_quote_fr` can be a string, `null` or absent.
 */
export type QuoteBackedPosition = Pick<
  CandidateStance,
  "stance" | "verbatim_quote_fr"
>;

/**
 * Returns `true` when the position has a published quote.
 * An empty or blank string, `null` and an absent field all mean "no quote".
 */
export function hasPublishedQuote(
  position: Pick<CandidateStance, "verbatim_quote_fr"> | null | undefined,
): boolean {
  const quote = position?.verbatim_quote_fr;
  return typeof quote === "string" && quote.trim().length > 0;
}

/**
 * Returns `true` when the site must show the "evidence under review" label.
 * That is a coded position (`stance` is not `null`) with no published quote.
 * A position with `stance === null` states nothing, so it gets no label.
 * The result depends on the data only. A new quote removes the label.
 */
export function isEvidenceUnderReview(
  position: QuoteBackedPosition | null | undefined,
): boolean {
  if (!position || position.stance === null) return false;
  return !hasPublishedQuote(position);
}

/**
 * Returns `true` when a stored text is a sentence of the press about the candidate.
 * Such a text holds an inner quotation, or it names the candidate.
 * It is not the candidate's own words, so it gets no quotation marks (decision D53).
 */
export function isReportedText(text: string, lastName: string): boolean {
  return text.includes("«") || text.includes(lastName);
}
