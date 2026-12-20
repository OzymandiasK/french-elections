import type { AppLocale } from "@/i18n/routing";
import { formatPilotVeracityLabel } from "./coverage";
import type { SupportTier, VeracitySummaryCandidate } from "./schemas";
import { formatPercent, formatQuote, NNBSP } from "./typography";

/**
 * Display rules for the uncertainty of a candidate veracity score.
 * The numbers come from `data/processed/veracity_summary.json`.
 * This module holds no data. It only formats text and picks display states.
 * The site never sorts or numbers candidates by veracity (decision 3, no ranking).
 */

/** Support tiers in display order, lowest score band first. */
export const SUPPORT_TIER_ORDER: readonly SupportTier[] = [
  "contradicted",
  "mostly_contradicted",
  "mixed_nuanced",
  "mostly_supported",
  "supported",
] as const;

/** Lower edges of the five half-open bands: [0,20) [20,40) [40,60) [60,80) [80,100]. */
export const SUPPORT_BAND_EDGES: readonly number[] = [20, 40, 60, 80] as const;

/**
 * Tier labels. The text matches `supportTiers` in messages/fr.json and en.json.
 * A test checks this match.
 */
export const SUPPORT_TIER_LABELS: Record<AppLocale, Record<SupportTier, string>> = {
  fr: {
    contradicted: "Contredit par les données",
    mostly_contradicted: "Plutôt contredit",
    mixed_nuanced: "Mitigé / Nuancé",
    mostly_supported: "Plutôt étayé",
    supported: "Étayé par la recherche",
  },
  en: {
    contradicted: "Contradicted",
    mostly_contradicted: "Mostly Contradicted",
    mixed_nuanced: "Mixed / Nuanced",
    mostly_supported: "Mostly Supported",
    supported: "Supported",
  },
};

/** Uncertainty data for one candidate. It is a plain object, safe to pass to client components. */
export interface CandidateVeracityUncertainty {
  weightedScore: number | null;
  ciLow: number | null;
  ciHigh: number | null;
  scoredClaimCount: number;
  supportTier: SupportTier | null;
  /** The tiers that the 95 % interval touches, lowest first. */
  ciTiers: SupportTier[];
  /** True when the score is less than 1 point from a band edge. */
  nearBandEdge: boolean;
  /** True when the candidate has fewer scored claims than the threshold (8). */
  fewClaims: boolean;
  balancedScore: number | null;
  balancedCellCount: number;
}

export function toCandidateUncertainty(
  entry: VeracitySummaryCandidate,
): CandidateVeracityUncertainty {
  return {
    weightedScore: entry.weighted_score,
    ciLow: entry.ci_low,
    ciHigh: entry.ci_high,
    scoredClaimCount: entry.scored_claim_count,
    supportTier: entry.support_tier,
    ciTiers: [...entry.ci_tiers],
    nearBandEdge: entry.near_band_edge,
    fewClaims: entry.few_claims,
    balancedScore: entry.balanced_score,
    balancedCellCount: entry.balanced_cell_count,
  };
}

/** Round to 2 decimals. Both sides of a parity check use this rounding. */
export function round2(value: number): number {
  return Math.round(value * 100) / 100;
}

/** Format a number with 0 or 1 decimals, with the decimal comma in French. */
function formatPlain(value: number, locale: AppLocale, decimals: number): string {
  const fixed = value.toFixed(decimals);
  return locale === "fr" ? fixed.replace(".", ",") : fixed;
}

/**
 * Format a claim score (decision 11, claim scores).
 * An integer shows with no decimal. A value such as 39.5 shows with one decimal.
 * The label then matches the half-open band rule.
 */
export function formatClaimScore(score: number, locale: AppLocale): string {
  const isWhole = Math.abs(score - Math.round(score)) < 1e-9;
  return formatPlain(score, locale, isWhole ? 0 : 1);
}

/** Format a claim score as a percent: "40 %", or "39,5 %" for a non-integer score. */
export function formatClaimScorePercent(score: number, locale: AppLocale): string {
  const isWhole = Math.abs(score - Math.round(score)) < 1e-9;
  return formatPercent(score, locale, isWhole ? 0 : 1);
}

/**
 * Format the score of one model family for a claim. A family that abstained has a null
 * score (P1-6, null pairs stay in the statistics); the text says so.
 */
export function formatModelScore(score: number | null, locale: AppLocale): string {
  if (score === null) return locale === "fr" ? "sans score" : "no score";
  return formatClaimScorePercent(score, locale);
}

/** Format the headline score as an integer. */
export function formatHeadlineScore(score: number, locale: AppLocale): string {
  return formatPlain(Math.round(score), locale, 0);
}

/**
 * Format the 95 % interval label.
 * French: "IC 95 % : 49–70" with U+202F before "%" and before ":".
 * English: "95% CI: 49–70".
 */
export function formatIntervalLabel(
  low: number,
  high: number,
  locale: AppLocale,
): string {
  const lo = formatPlain(Math.round(low), locale, 0);
  const hi = formatPlain(Math.round(high), locale, 0);
  if (locale === "fr") {
    return `IC 95${NNBSP}%${NNBSP}: ${lo}\u2013${hi}`;
  }
  return `95% CI: ${lo}\u2013${hi}`;
}

/**
 * Return the "between A and B" sentence when the interval touches several bands.
 * Return null when the interval stays in one band.
 */
export function formatBandSpan(
  ciTiers: readonly SupportTier[],
  locale: AppLocale,
): string | null {
  if (ciTiers.length < 2) return null;
  const first = ciTiers[0] as SupportTier;
  const last = ciTiers[ciTiers.length - 1] as SupportTier;
  const labels = SUPPORT_TIER_LABELS[locale];
  const a = formatQuote(labels[first], locale);
  const b = formatQuote(labels[last], locale);
  return locale === "fr"
    ? `L’intervalle couvre plusieurs niveaux, entre ${a} et ${b}.`
    : `The interval spans several bands, between ${a} and ${b}.`;
}

/** The "few claims" mark. It reuses the single badge from coverage.ts (threshold 8). */
export function formatFewClaimsMark(count: number, locale: AppLocale): string {
  return formatPilotVeracityLabel(count, locale);
}

export function getVeracityUncertaintyCopy(locale: AppLocale) {
  if (locale === "en") {
    return {
      fewClaimsNote: "The interval is not reliable with so few claims.",
      allClaimsOnly: "Interval for all claims only.",
      nearEdgeNote:
        "The score is less than 1 point from a band edge. The band shown can change with a small change in the data.",
      balancedLabel: "Balanced score",
      balancedLine: (cells: number) =>
        `Each domain and claim type counts the same (${cells} cells), whatever its number of claims.`,
      barAria: (score: string, interval: string) =>
        `Score ${score} out of 100. ${interval}.`,
      scoredClaims: (n: number) => (n === 1 ? "1 scored claim" : `${n} scored claims`),
      bandsLegend: "Five bands: 0–20, 20–40, 40–60, 60–80, 80–100.",
    };
  }
  return {
    fewClaimsNote: "L’intervalle n’est pas fiable avec si peu d’affirmations.",
    allClaimsOnly: "Intervalle pour toutes les affirmations seulement.",
    nearEdgeNote:
      "Le score est à moins de 1 point d’une limite de niveau. Le niveau affiché peut changer avec une petite variation des données.",
    balancedLabel: "Score équilibré",
    balancedLine: (cells: number) =>
      `Chaque domaine et chaque nature d’affirmation compte autant (${cells} cases), quel que soit son nombre d’affirmations.`,
    barAria: (score: string, interval: string) =>
      `Score ${score} sur 100. ${interval}.`,
    scoredClaims: (n: number) =>
      n === 1 ? "1 affirmation notée" : `${n} affirmations notées`,
    bandsLegend: "Cinq niveaux : 0–20, 20–40, 40–60, 60–80, 80–100.",
  };
}

/**
 * Decide if the file interval applies to the score on screen.
 * A lens filter (domain, source type, timeline) changes the score or the count.
 * Then the interval for all claims is not valid and the view must not show it.
 */
export function intervalAppliesToScore(
  uncertainty: CandidateVeracityUncertainty | null | undefined,
  shownScore: number | null | undefined,
  shownCount: number,
): boolean {
  if (
    !uncertainty ||
    uncertainty.weightedScore === null ||
    uncertainty.ciLow === null ||
    uncertainty.ciHigh === null ||
    shownScore === null ||
    shownScore === undefined
  ) {
    return false;
  }
  return (
    uncertainty.scoredClaimCount === shownCount &&
    round2(uncertainty.weightedScore) === round2(shownScore)
  );
}

/** Masked row label. It holds the blind letter only. */
export function maskedCandidateLabel(locale: AppLocale, letter: string): string {
  return locale === "en" ? `Candidate ${letter}` : `Candidat ${letter}`;
}

export interface SensitivityRow {
  id: string;
  /** Display label. In Mode Masqué it is a blind letter label, never a name. */
  label: string;
}

/**
 * Build the rows of the sensitivity table, in alphabetical order.
 * Unmasked: alphabetical by candidate id (the file order), label is the name.
 * Masked: order by blind letter, label is "Candidat A". The rows never follow a score.
 */
export function buildSensitivityRows(
  candidateIds: readonly string[],
  candidates: readonly { id: string; name: string; maskedLetter: string }[],
  masked: boolean,
  locale: AppLocale,
): SensitivityRow[] {
  const byId = new Map(candidates.map((c) => [c.id, c]));
  const built = candidateIds.map((id) => {
    const cand = byId.get(id);
    const letter = cand?.maskedLetter ?? "?";
    return {
      id,
      label: masked ? maskedCandidateLabel(locale, letter) : (cand?.name ?? id),
      sortKey: masked ? letter : id,
    };
  });
  built.sort((a, b) => a.sortKey.localeCompare(b.sortKey, "fr"));
  return built.map(({ id, label }) => ({ id, label }));
}
