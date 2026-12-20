/** @jsxRuntime automatic */
/** @jsxImportSource react */
import type { AppLocale } from "@/i18n/routing";
import type { CandidateVeracitySummary, SupportTier } from "@/lib/schemas";
import {
  SUPPORT_TIER_ORDER,
  formatBandSpan,
  formatHeadlineScore,
  formatIntervalLabel,
  getVeracityUncertaintyCopy,
  intervalAppliesToScore,
  type CandidateVeracityUncertainty,
} from "@/lib/veracity-uncertainty";

/**
 * Colors of the five support bands. They use theme variables only,
 * so the bar reads in the light and the dark theme.
 */
const BAND_COLORS: Record<SupportTier, string> = {
  contradicted: "var(--spectrum-far-left)",
  mostly_contradicted: "var(--spectrum-left)",
  mixed_nuanced: "var(--ochre)",
  mostly_supported: "var(--cons-mod)",
  supported: "var(--accent)",
};

interface IntervalBarProps {
  score: number;
  low: number;
  high: number;
  ariaLabel: string;
  title: string;
  thin?: boolean;
}

/**
 * Simple bar on a 0 to 100 scale. It shows the five band zones, the 95 % interval
 * and the point score. The text above the bar is its text equivalent.
 */
export function VeracityIntervalBar({
  score,
  low,
  high,
  ariaLabel,
  title,
  thin = false,
}: IntervalBarProps) {
  const clamp = (v: number) => Math.max(0, Math.min(100, v));
  const height = thin ? 8 : 12;
  return (
    <div
      role="img"
      aria-label={ariaLabel}
      title={title}
      className="relative mt-1.5 w-full max-w-[220px]"
      style={{ height }}
      data-testid="veracity-interval-bar"
    >
      <div className="absolute inset-0 flex gap-px" aria-hidden="true">
        {SUPPORT_TIER_ORDER.map((tier) => (
          <span
            key={tier}
            className="h-full flex-1"
            style={{ backgroundColor: BAND_COLORS[tier], opacity: 0.3 }}
          />
        ))}
      </div>
      <span
        aria-hidden="true"
        className="absolute bg-[var(--ink)]"
        style={{
          left: `${clamp(low)}%`,
          width: `${Math.max(1, clamp(high) - clamp(low))}%`,
          top: Math.round(height / 2) - 1,
          height: 3,
        }}
      />
      <span
        aria-hidden="true"
        className="absolute top-0 h-full w-[2px] -translate-x-1/2 bg-[var(--ink)]"
        style={{ left: `${clamp(score)}%` }}
      />
    </div>
  );
}

interface VeracityUncertaintyProps {
  /** Interval data of the candidate, from veracity_summary.json. */
  uncertainty: CandidateVeracityUncertainty | null;
  /** The veracity summary that the view shows now (it can be filtered by a lens). */
  veracity: CandidateVeracitySummary;
  locale: AppLocale;
  /** "full" shows the bar and all notes. "compact" shows the interval and one note. */
  variant?: "full" | "compact";
  /** Set to false when the host view already says that the interval is not reliable. */
  showFewClaimsNote?: boolean;
}

/**
 * Block with the 95 % interval, the band span and the few-claims note.
 * It has no name, portrait or party. It is safe in Mode Masqué.
 * It adds no second few-claims badge: the host view keeps the single badge.
 */
export function VeracityUncertainty({
  uncertainty,
  veracity,
  locale,
  variant = "full",
  showFewClaimsNote = true,
}: VeracityUncertaintyProps) {
  if (!uncertainty || veracity.weighted_score == null) return null;
  const copy = getVeracityUncertaintyCopy(locale);
  const applies = intervalAppliesToScore(
    uncertainty,
    veracity.weighted_score,
    veracity.scored_claim_count,
  );

  if (!applies) {
    return (
      <p
        className="mb-0 mt-1 text-[0.68rem] italic leading-[1.35] text-[var(--ink-faint)]"
        data-testid="veracity-all-claims-only"
      >
        {copy.allClaimsOnly}
      </p>
    );
  }

  const low = uncertainty.ciLow as number;
  const high = uncertainty.ciHigh as number;
  const intervalLabel = formatIntervalLabel(low, high, locale);
  const bandSpan = formatBandSpan(uncertainty.ciTiers, locale);
  const full = variant === "full";

  return (
    <div className="mt-1" data-testid="veracity-uncertainty">
      <div
        className={`tabular ${full ? "text-[0.8rem]" : "text-[0.72rem]"} text-[var(--ink-muted)]`}
        data-testid="veracity-interval-label"
      >
        {intervalLabel}
      </div>
      <VeracityIntervalBar
        score={veracity.weighted_score}
        low={low}
        high={high}
        thin={!full}
        ariaLabel={copy.barAria(
          formatHeadlineScore(veracity.weighted_score, locale),
          intervalLabel,
        )}
        title={copy.bandsLegend}
      />
      {bandSpan && (
        <p
          className={`mb-0 mt-1 ${full ? "text-[0.74rem]" : "text-[0.67rem]"} leading-[1.4] text-[var(--ink-faint)]`}
          data-testid="veracity-band-span"
        >
          {bandSpan}
        </p>
      )}
      {showFewClaimsNote && uncertainty.fewClaims && (
        <p
          className={`mb-0 mt-1 ${full ? "text-[0.74rem]" : "text-[0.67rem]"} italic leading-[1.4] text-[var(--ink-faint)]`}
          data-testid="veracity-few-claims-note"
        >
          {copy.fewClaimsNote}
        </p>
      )}
      {full && uncertainty.nearBandEdge && (
        <p
          className="mb-0 mt-1 text-[0.74rem] leading-[1.4] text-[var(--ink-faint)]"
          data-testid="veracity-near-edge-note"
        >
          {copy.nearEdgeNote}
        </p>
      )}
    </div>
  );
}

interface BalancedScoreProps {
  uncertainty: CandidateVeracityUncertainty | null;
  locale: AppLocale;
}

/** Balanced score (equal weight for each domain and claim type cell) with a one-line rule. */
export function BalancedScoreLine({ uncertainty, locale }: BalancedScoreProps) {
  if (!uncertainty || uncertainty.balancedScore === null) return null;
  const copy = getVeracityUncertaintyCopy(locale);
  return (
    <div
      className="mt-2 border-t border-[var(--rule)] pt-2"
      data-testid="veracity-balanced"
    >
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-[0.72rem] uppercase tracking-[0.08em] text-[var(--ink-faint)]">
          {copy.balancedLabel}
        </span>
        <span className="tabular font-serif text-[1.15rem] leading-none text-[var(--ink)]">
          {formatHeadlineScore(uncertainty.balancedScore, locale)}
        </span>
      </div>
      <p className="mb-0 mt-1 text-[0.74rem] leading-[1.4] text-[var(--ink-faint)]">
        {copy.balancedLine(uncertainty.balancedCellCount)}
      </p>
    </div>
  );
}
