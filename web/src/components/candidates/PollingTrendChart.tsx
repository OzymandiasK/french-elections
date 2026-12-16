"use client";

import { useMemo, useState } from "react";
import * as d3 from "d3";
import type { AppLocale } from "@/i18n/routing";
import {
  formatEditorialDate,
  formatNumber,
  formatPercent,
} from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import {
  formatHostLabel,
  getCandidateCopy,
  type CandidatePollWave,
  type PollingWindowMeta,
} from "./copy";

interface PollingTrendChartProps {
  waves: readonly CandidatePollWave[];
  weightedPct: number;
  ringColor: string;
  /** Calibrated Édition Nuit stroke color (>= 4.5:1 visibility on #12161B). */
  ringColorDark?: string;
  windowMeta: PollingWindowMeta;
  locale: AppLocale;
}

const CHART_WIDTH = 820;
const CHART_HEIGHT = 286;
const MARGIN = { top: 24, right: 134, bottom: 38, left: 46 };

const MS_PER_DAY = 86_400_000;
const MIN_BANDWIDTH_DAYS = 14;
const MAX_BANDWIDTH_DAYS = 18;
const DEFAULT_MAX_GRID_POINTS = 96;
const DEFAULT_MIN_WAVES_FOR_BAND = 4;

/**
 * Minimal structural poll observation required by the pure kernel smoother.
 * Every `CandidatePollWave` satisfies this interface automatically.
 */
export interface PollingObservation {
  fieldworkEnd: string;
  votingIntentionPct: number;
  isPrimaryHypothesis?: boolean;
}

/**
 * Single point along the deterministic time-domain kernel-smoothed curve,
 * carrying both the central estimate and the weighted pollster-dispersion band.
 */
export interface SmoothedTrendPoint {
  /** UTC noon timestamp at this grid evaluation point. */
  date: Date;
  /** ISO calendar date (`YYYY-MM-DD`) in UTC for deterministic serialization. */
  isoDate: string;
  /** Kernel-smoothed voting intention percentage, strictly bounded in `[0, 100]`. */
  pct: number;
  /** Lower weighted dispersion bound (`pct - spread`), strictly bounded in `[0, 100]`. */
  lower: number;
  /** Upper weighted dispersion bound (`pct + spread`), strictly bounded in `[0, 100]`. */
  upper: number;
  /** Weighted local standard deviation (pollster spread in percentage points, `>= 0`). */
  spread: number;
  /** Kish effective wave count (`1 / sum(w_i^2)`) contributing at this grid point. */
  effectiveWaves: number;
}

/**
 * Optional configuration overrides for {@link computeSmoothedPollingTrend}.
 */
export interface SmoothedTrendOptions {
  /** Override base Gaussian bandwidth σ in days (defaults to span-adaptive 14–18 days). */
  bandwidthDays?: number;
  /** Maximum number of grid points spanning `[firstDate, lastDate]` (default `96`). */
  maxGridPoints?: number;
  /** Minimum valid wave count required to enable the dispersion whisper band (default `4`). */
  minWavesForBand?: number;
}

/**
 * Output of {@link computeSmoothedPollingTrend}.
 */
export interface SmoothedPollingTrendResult {
  /** Dense smoothed grid spanning `[firstDate, lastDate]` (0 points if empty, 1 if single date). */
  points: SmoothedTrendPoint[];
  /** Base Gaussian bandwidth σ in days used for smoothing. */
  bandwidthDays: number;
  /** True when enough waves across a positive span exist to draw a subtle dispersion band. */
  hasDispersionBand: boolean;
  /** Latest smoothed percentage (`points[points.length - 1].pct`), or `null` if empty. */
  latestPct: number | null;
  /** Number of valid finite observations consumed by the smoother. */
  inputWaveCount: number;
}

/**
 * Canonical 2027 French presidential polling roster used as the default
 * redaction dictionary when Mode Masqué veils `hypothesisLabel` strings.
 */
export const DEFAULT_MASKED_CANDIDATE_NAMES: readonly string[] = [
  "Marine Le Pen",
  "Jean-Luc Mélenchon",
  "David Lisnard",
  "Raphaël Glucksmann",
  "Édouard Philippe",
  "Bruno Retailleau",
  "Gabriel Attal",
  "Éric Zemmour",
  "Teddy Riner",
  "Dominique de Villepin",
  "Nicolas Dupont-Aignan",
  "Fabien Roussel",
  "François Hollande",
  "Olivier Faure",
  "François Ruffin",
  "Marine Tondelier",
  "François Asselineau",
  "Natacha Polony",
  "Nathalie Arthaud",
  "Jordan Bardella",
  "Karim Bouamrane",
  "Gérald Darmanin",
  "Sarah Knafo",
  "Sébastien Lecornu",
  "Philippe Poutou",
  "Laurent Wauquiez",
];

function parseIsoDay(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso);
}

function clampPct(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, value));
}

/**
 * Returns `true` when at least one wave belongs to a primary polling hypothesis.
 */
export function hasPrimaryHypothesisWaves(
  waves: readonly Pick<CandidatePollWave, "isPrimaryHypothesis">[],
): boolean {
  return waves.some((w) => w.isPrimaryHypothesis);
}

/**
 * Resolves the initial `primaryOnly` filter state for the candidate polling chart.
 *
 * Defaults to `true` (`Hypothèses principales`) whenever at least one primary
 * wave exists, and automatically falls back to `false` when a candidate has
 * zero primary waves so alt-only candidates never render an empty chart.
 */
export function resolveInitialPrimaryOnly(
  waves: readonly Pick<CandidatePollWave, "isPrimaryHypothesis">[],
): boolean {
  return hasPrimaryHypothesisWaves(waves);
}

/**
 * Selects the wave subset that drives the smoothed trend curve.
 *
 * - When `primaryOnly` is `true`, uses primary waves (falling back to all waves
 *   if no primary waves exist).
 * - When `primaryOnly` is `false` (`Toutes les hypothèses`), still anchors the
 *   smoothed curve on primary waves whenever `>= 2` primary waves exist so
 *   overlaid alternative hypotheses do not distort the editorial trend line;
 *   falls back to all waves when `< 2` primary waves exist.
 */
export function selectSmoothingInputWaves<
  T extends Pick<CandidatePollWave, "isPrimaryHypothesis">,
>(waves: readonly T[], primaryOnly: boolean): T[] {
  const primary = waves.filter((w) => w.isPrimaryHypothesis);
  if (primaryOnly) {
    return primary.length > 0 ? primary : [...waves];
  }
  return primary.length >= 2 ? primary : [...waves];
}

/**
 * Computes the span-adaptive base Gaussian kernel bandwidth σ (in days),
 * scaling smoothly from `14` days on short windows (`<= 28` days) up to `18`
 * days on multi-month / full-cycle spans (`>= 365` days).
 *
 * Note: A Gaussian with σ ≈ 17.8 days has a half-weight radius of exactly 21
 * days (`σ * sqrt(2 ln 2)`), keeping the curve endpoint naturally coherent with
 * the statutory 21-day half-life recency-weighted average (`weightedPct`).
 */
export function computeAdaptiveBandwidthDays(spanDays: number): number {
  if (!Number.isFinite(spanDays) || spanDays <= 28) {
    return MIN_BANDWIDTH_DAYS;
  }
  const t = Math.max(0, Math.min(1, (spanDays - 28) / (365 - 28)));
  return MIN_BANDWIDTH_DAYS + t * (MAX_BANDWIDTH_DAYS - MIN_BANDWIDTH_DAYS);
}

/**
 * Deterministic time-domain Gaussian kernel smoother (Nadaraya–Watson estimator)
 * with adaptive gap-bridging local bandwidth and weighted pollster dispersion.
 *
 * Guarantees:
 * - Strictly deterministic and pure (no randomness, no input mutation).
 * - Strictly finite and bounded in `[0, 100]` (convex combination of observed
 *   percentages — zero overshoot below 0% or above 100%).
 * - Bridges sparse multi-month gaps (e.g., Apr 2025 → Jul 2026) smoothly via
 *   `σ_eff(t) = max(σ_base, 0.65 * d_nearest(t))` and log-sum-exp stabilization,
 *   while preserving tight `14–18` day resolution across dense clusters.
 * - Handles edge cases cleanly: 0 waves, 1 wave, same-day multi-wave clusters,
 *   and 2-wave series.
 */
export function computeSmoothedPollingTrend(
  waves: readonly PollingObservation[],
  options: SmoothedTrendOptions = {},
): SmoothedPollingTrendResult {
  const valid: Array<{ tDays: number; pct: number }> = [];
  for (const wave of waves) {
    if (!wave || typeof wave.fieldworkEnd !== "string") continue;
    const parsed = parseIsoDay(wave.fieldworkEnd);
    const ms = parsed.getTime();
    if (!Number.isFinite(ms) || !Number.isFinite(wave.votingIntentionPct)) {
      continue;
    }
    valid.push({
      tDays: ms / MS_PER_DAY,
      pct: clampPct(wave.votingIntentionPct),
    });
  }

  valid.sort((a, b) => a.tDays - b.tDays);

  const minWavesForBand = Math.max(
    2,
    Math.floor(options.minWavesForBand ?? DEFAULT_MIN_WAVES_FOR_BAND),
  );
  const maxGridPoints = Math.max(
    2,
    Math.floor(options.maxGridPoints ?? DEFAULT_MAX_GRID_POINTS),
  );

  const firstObs = valid[0];
  const lastObs = valid[valid.length - 1];
  if (!firstObs || !lastObs) {
    return {
      points: [],
      bandwidthDays:
        typeof options.bandwidthDays === "number" &&
        Number.isFinite(options.bandwidthDays) &&
        options.bandwidthDays > 0
          ? options.bandwidthDays
          : MIN_BANDWIDTH_DAYS,
      hasDispersionBand: false,
      latestPct: null,
      inputWaveCount: 0,
    };
  }

  const firstDay = firstObs.tDays;
  const lastDay = lastObs.tDays;
  const spanDays = Math.max(0, lastDay - firstDay);

  const bandwidthDays =
    typeof options.bandwidthDays === "number" &&
    Number.isFinite(options.bandwidthDays) &&
    options.bandwidthDays > 0
      ? options.bandwidthDays
      : computeAdaptiveBandwidthDays(spanDays);

  // Single wave or multiple waves sharing the exact same fieldwork_end date
  if (spanDays === 0) {
    const meanPct = clampPct(
      valid.reduce((acc, item) => acc + item.pct, 0) / valid.length,
    );
    const variance =
      valid.reduce((acc, item) => acc + (item.pct - meanPct) ** 2, 0) /
      valid.length;
    const spread = Math.sqrt(Math.max(0, variance));
    const date = new Date(Math.round(firstDay * MS_PER_DAY));
    return {
      points: [
        {
          date,
          isoDate: date.toISOString().slice(0, 10),
          pct: meanPct,
          lower: clampPct(meanPct - spread),
          upper: clampPct(meanPct + spread),
          spread,
          effectiveWaves: valid.length,
        },
      ],
      bandwidthDays,
      hasDispersionBand: false,
      latestPct: meanPct,
      inputWaveCount: valid.length,
    };
  }

  // Dense deterministic grid starting strictly at firstDay and ending at lastDay
  const gridCount = Math.min(
    maxGridPoints,
    Math.max(24, Math.ceil(spanDays / 4) + 1),
  );

  const points: SmoothedTrendPoint[] = [];
  const logWeights = new Float64Array(valid.length);

  for (let g = 0; g < gridCount; g += 1) {
    const frac = g / (gridCount - 1);
    const t = g === gridCount - 1 ? lastDay : firstDay + frac * spanDays;

    // Distance to nearest observation prevents underflow & artificial mid-gap steps
    let nearestDist = Number.POSITIVE_INFINITY;
    for (const obs of valid) {
      const dist = Math.abs(t - obs.tDays);
      if (dist < nearestDist) nearestDist = dist;
    }
    const sigmaEff = Math.max(bandwidthDays, 0.65 * nearestDist);
    const invTwoSigmaSq = 0.5 / (sigmaEff * sigmaEff);

    // Log-sum-exp stabilization for exact numerical stability across any gap size
    let maxLogW = Number.NEGATIVE_INFINITY;
    for (let i = 0; i < valid.length; i += 1) {
      const obs = valid[i];
      if (!obs) continue;
      const d = t - obs.tDays;
      const lw = -d * d * invTwoSigmaSq;
      logWeights[i] = lw;
      if (lw > maxLogW) maxLogW = lw;
    }

    let weightSum = 0;
    let weightedSum = 0;
    for (let i = 0; i < valid.length; i += 1) {
      const obs = valid[i];
      const lw = logWeights[i];
      if (!obs || lw === undefined) continue;
      const w = Math.exp(lw - maxLogW);
      weightSum += w;
      weightedSum += w * obs.pct;
    }

    const pct = clampPct(weightedSum / weightSum);

    let variance = 0;
    let sumNormSq = 0;
    for (let i = 0; i < valid.length; i += 1) {
      const obs = valid[i];
      const lw = logWeights[i];
      if (!obs || lw === undefined) continue;
      const wn = Math.exp(lw - maxLogW) / weightSum;
      sumNormSq += wn * wn;
      const diff = obs.pct - pct;
      variance += wn * diff * diff;
    }

    const spread = Math.sqrt(Math.max(0, variance));
    const effectiveWaves = sumNormSq > 0 ? 1 / sumNormSq : 1;
    const date = new Date(Math.round(t * MS_PER_DAY));

    points.push({
      date,
      isoDate: date.toISOString().slice(0, 10),
      pct,
      lower: clampPct(pct - spread),
      upper: clampPct(pct + spread),
      spread,
      effectiveWaves,
    });
  }

  return {
    points,
    bandwidthDays,
    hasDispersionBand: valid.length >= minWavesForBand && spanDays > 0,
    latestPct: points[points.length - 1]?.pct ?? null,
    inputWaveCount: valid.length,
  };
}

const ACCENT_FOLD_CLASSES: Record<string, string> = {
  a: "[aàâäáãå]",
  c: "[cç]",
  e: "[eéèêë]",
  i: "[iîïíì]",
  n: "[nñ]",
  o: "[oôöóòõ]",
  u: "[uûüúù]",
  y: "[yÿý]",
};

function escapeRegexLiteral(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Converts a name token into a French diacritic-insensitive regex fragment
 * (e.g. `Édouard` matches both `Édouard` and `Edouard`, and flexible spaces
 * match regular or non-breaking spaces).
 */
function toAccentInsensitiveTokenPattern(token: string): string {
  const folded = token.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
  let out = "";
  for (const ch of folded) {
    const lower = ch.toLowerCase();
    if (ACCENT_FOLD_CLASSES[lower]) {
      out += ACCENT_FOLD_CLASSES[lower];
    } else if (/\s/.test(ch)) {
      out += "\\s+";
    } else {
      out += escapeRegexLiteral(ch);
    }
  }
  return out;
}

/**
 * Expands a list of candidate names (full names, surnames, or slugs) into
 * longest-first regex alternatives covering full names, initial-prefixed forms
 * (`M. Le Pen`, `É. Philippe`, `D. de Villepin`, `J.-L. Mélenchon`), particle
 * surnames (`de Villepin`, `Le Pen`), and bare surnames (`Lisnard`, `Riner`).
 */
function buildCandidateRedactionPatterns(
  candidateNames: readonly string[],
): string[] {
  const fullForms = new Set<string>();
  const surnameForms = new Set<string>();

  for (const raw of candidateNames) {
    const cleaned = raw.trim().replace(/\s+/g, " ");
    if (!cleaned) continue;
    fullForms.add(cleaned);

    const words = cleaned.split(" ");
    if (words.length >= 2) {
      // Everything after the given name (e.g. "Le Pen", "de Villepin", "Dupont-Aignan")
      const afterFirst = words.slice(1).join(" ");
      if (afterFirst.length >= 3) {
        surnameForms.add(afterFirst);
      }
      // Bare final surname (e.g. "Villepin", "Philippe", "Lisnard")
      const lastWord = words[words.length - 1];
      if (lastWord && lastWord.length >= 3) {
        surnameForms.add(lastWord);
      }
    } else if (cleaned.length >= 3) {
      surnameForms.add(cleaned);
    }
  }

  // Optional French initial prefix before a surname: "É. ", "M. ", "J.-L. ", "J-L. "
  const optionalInitialPrefix =
    "(?:[\\p{Lu}](?:\\.?-[\\p{Lu}])?\\.\\s*)?";

  const fullPatterns = [...fullForms]
    .sort((a, b) => b.length - a.length)
    .map((name) => toAccentInsensitiveTokenPattern(name));

  const surnamePatterns = [...surnameForms]
    .sort((a, b) => b.length - a.length)
    .map(
      (surname) =>
        `${optionalInitialPrefix}${toAccentInsensitiveTokenPattern(surname)}`,
    );

  return [...fullPatterns, ...surnamePatterns];
}

/**
 * Strips/veils candidate identities inside a polling `hypothesisLabel` when
 * Mode Masqué (`masked === true`) is active so zero candidate names leak into
 * tooltips or the Loi du 19 juillet 1977 wave ledger.
 *
 * When `masked` is `false`, returns `label` verbatim.
 * Defaults `candidateNames` to {@link DEFAULT_MASKED_CANDIDATE_NAMES} so
 * callers without a full roster prop remain 100% leak-free.
 */
export function redactHypothesisLabel(
  label: string,
  candidateNames: readonly string[] = DEFAULT_MASKED_CANDIDATE_NAMES,
  masked = false,
  replacement = "candidat masqué",
): string {
  if (!masked || !label.trim()) {
    return label;
  }

  const patterns = buildCandidateRedactionPatterns(candidateNames);
  if (patterns.length === 0) {
    return label;
  }

  const regex = new RegExp(
    `(?<![\\p{L}\\p{N}_])(?:${patterns.join("|")})(?![\\p{L}\\p{N}_])`,
    "gui",
  );

  return label.replace(regex, replacement).replace(/ {2,}/g, " ").trim();
}

function capitalizeFirstLetter(label: string): string {
  if (!label) return label;
  return label.charAt(0).toUpperCase() + label.slice(1);
}

/**
 * Formats an X-axis tick in concise press style (`Avr. 25`, `Oct. 26`, `Déc. 26`
 * in French; `Apr 25`, `Oct 26`, `Dec 26` in English). Uses `day + month` on
 * tight spans (`< 45` days) so consecutive ticks never duplicate the same month.
 */
function formatAxisTickDate(
  date: Date,
  locale: AppLocale,
  spanDays: number,
): string {
  if (spanDays < 45) {
    return new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-GB", {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    }).format(date);
  }
  const raw = new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-GB", {
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  }).format(date);
  return locale === "fr" ? capitalizeFirstLetter(raw) : raw;
}

function formatShortDay(iso: string, locale: AppLocale): string {
  const d = parseIsoDay(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(d);
}

/**
 * Editorial D3/SVG candidate polling trajectory chart (*L’Enquête* craft).
 *
 * Visual & UX architecture:
 * - Defaults to `Hypothèses principales` whenever primary waves exist, with an
 *   automatic fallback to alternative hypotheses for alt-only candidates.
 * - Replaces jagged point-to-point polylines with a deterministic time-domain
 *   Gaussian kernel-smoothed curve (`2.25px`) and a subtle `±` weighted
 *   pollster-spread whisper band (`opacity: 0.09`, when `>= 4` waves exist).
 * - Renders underlying primary waves as quiet translucent dots (`~0.42`) that
 *   highlight to `1.0` on hover/pin with full Loi du 19 juillet 1977 metadata.
 * - Enforces 100% leak-free *Mode Masqué* (neutral `--masked-ring` stroke,
 *   hidden source URLs, and redacted `hypothesisLabel` in tooltips and ledger).
 */
export function PollingTrendChart({
  waves,
  weightedPct,
  ringColor,
  ringColorDark,
  windowMeta,
  locale,
}: PollingTrendChartProps) {
  const { masked } = useModeMasque();
  const { isDark } = useTheme();
  const copy = getCandidateCopy(locale);

  const hasAltWaves = useMemo(
    () => waves.some((w) => !w.isPrimaryHypothesis),
    [waves],
  );
  const hasPrimaryWaves = useMemo(
    () => hasPrimaryHypothesisWaves(waves),
    [waves],
  );

  // Default to primary hypotheses whenever available; auto-fallback for alt-only contenders.
  const [primaryOnly, setPrimaryOnly] = useState(() =>
    resolveInitialPrimaryOnly(waves),
  );
  const [recentOnly, setRecentOnly] = useState(false);
  const [hoveredWaveId, setHoveredWaveId] = useState<string | null>(null);
  const [pinnedWaveId, setPinnedWaveId] = useState<string | null>(null);
  const [showAllLedger, setShowAllLedger] = useState(false);

  // Guard against empty state if a candidate without primary waves is rendered.
  const effectivePrimaryOnly = hasPrimaryWaves && primaryOnly;
  const maskedReplacement =
    locale === "en" ? "masked candidate" : "candidat masqué";

  const cutoffIso = useMemo(() => {
    const asOf = parseIsoDay(windowMeta.asOfDate);
    if (Number.isNaN(asOf.getTime())) return "";
    const cutoff = new Date(
      asOf.getTime() - windowMeta.windowDays * 24 * 60 * 60 * 1000,
    );
    return cutoff.toISOString().slice(0, 10);
  }, [windowMeta.asOfDate, windowMeta.windowDays]);

  const filteredWaves = useMemo(() => {
    return waves
      .filter((w) => {
        if (effectivePrimaryOnly && !w.isPrimaryHypothesis) return false;
        if (recentOnly && cutoffIso && w.fieldworkEnd < cutoffIso) return false;
        return true;
      })
      .sort((a, b) => a.fieldworkEnd.localeCompare(b.fieldworkEnd));
  }, [waves, effectivePrimaryOnly, recentOnly, cutoffIso]);

  const chartModel = useMemo(() => {
    if (filteredWaves.length === 0) return null;

    const innerW = CHART_WIDTH - MARGIN.left - MARGIN.right;
    const innerH = CHART_HEIGHT - MARGIN.top - MARGIN.bottom;
    const plotRight = MARGIN.left + innerW;
    const plotBottom = MARGIN.top + innerH;

    const dates = filteredWaves.map((w) => parseIsoDay(w.fieldworkEnd));
    const [minDateRaw, maxDateRaw] = d3.extent(dates) as [Date, Date];

    // Pad tight or single-wave ranges cleanly so D3 scaleTime never collapses
    const spanMs = maxDateRaw.getTime() - minDateRaw.getTime();
    const spanDays = spanMs / MS_PER_DAY;
    const padMs =
      spanMs < 14 * MS_PER_DAY ? 15 * MS_PER_DAY : Math.round(spanMs * 0.045);
    const xDomain: [Date, Date] = [
      new Date(minDateRaw.getTime() - padMs),
      new Date(maxDateRaw.getTime() + padMs),
    ];

    // Anchor smoothed trend curve on primary waves (when >= 2 exist) so
    // optional alternative-hypothesis overlays never distort the editorial line.
    const smoothingWaves = selectSmoothingInputWaves(
      filteredWaves,
      effectivePrimaryOnly,
    );
    const smoothed = computeSmoothedPollingTrend(smoothingWaves);

    const bandUpperMax = smoothed.hasDispersionBand
      ? Math.max(...smoothed.points.map((p) => p.upper), 0)
      : 0;
    const maxPct = Math.max(
      weightedPct,
      bandUpperMax,
      ...filteredWaves.map((w) => w.votingIntentionPct),
      5,
    );
    const yCeiling =
      maxPct <= 10
        ? Math.ceil((maxPct + 1.5) / 2) * 2
        : Math.ceil((maxPct + 3) / 5) * 5;

    const xScale = d3
      .scaleTime()
      .domain(xDomain)
      .range([MARGIN.left, plotRight]);

    const yScale = d3
      .scaleLinear()
      .domain([0, yCeiling])
      .range([plotBottom, MARGIN.top]);

    const yTicks = yScale.ticks(5);

    // Deduplicate & space X-axis ticks so labels never collide or clip right margin
    const rawXTicks = xScale.ticks(5);
    const xTicks: Array<{ date: Date; x: number; label: string }> = [];
    for (const date of rawXTicks) {
      const x = xScale(date);
      if (x < MARGIN.left + 12 || x > plotRight - 14) continue;
      const label = formatAxisTickDate(date, locale, spanDays);
      const prev = xTicks[xTicks.length - 1];
      if (prev && (prev.label === label || x - prev.x < 56)) continue;
      xTicks.push({ date, x, label });
    }

    // Deterministic slight x-jitter for waves sharing the exact same fieldwork_end date
    const sameDayCounts = new Map<string, number>();
    for (const w of filteredWaves) {
      sameDayCounts.set(
        w.fieldworkEnd,
        (sameDayCounts.get(w.fieldworkEnd) ?? 0) + 1,
      );
    }
    const sameDayIndex = new Map<string, number>();

    const points = filteredWaves.map((wave) => {
      const totalSame = sameDayCounts.get(wave.fieldworkEnd) ?? 1;
      const idxSame = sameDayIndex.get(wave.fieldworkEnd) ?? 0;
      sameDayIndex.set(wave.fieldworkEnd, idxSame + 1);
      const offsetPx =
        totalSame > 1 ? (idxSame - (totalSame - 1) / 2) * 3.2 : 0;

      const cx = Math.max(
        MARGIN.left + 4,
        Math.min(
          plotRight - 4,
          xScale(parseIsoDay(wave.fieldworkEnd)) + offsetPx,
        ),
      );
      const cy = yScale(wave.votingIntentionPct);

      return { wave, cx, cy };
    });

    // Smooth monotonic editorial trend curve (zero spline overshoot)
    const lineGen = d3
      .line<SmoothedTrendPoint>()
      .x((d) => xScale(d.date))
      .y((d) => yScale(d.pct))
      .curve(d3.curveMonotoneX);

    const smoothedPath =
      smoothed.points.length >= 2 ? (lineGen(smoothed.points) ?? "") : "";

    // Subtle weighted dispersion whisper band behind the trend curve
    const areaGen = d3
      .area<SmoothedTrendPoint>()
      .x((d) => xScale(d.date))
      .y0((d) => yScale(d.lower))
      .y1((d) => yScale(d.upper))
      .curve(d3.curveMonotoneX);

    const dispersionBandPath =
      smoothed.hasDispersionBand && smoothed.points.length >= 2
        ? (areaGen(smoothed.points) ?? "")
        : "";

    const weightedY = yScale(weightedPct);
    // Clamp right-margin callout vertically so it never collides with top edge or X-axis
    const weightedLabelY = Math.max(
      MARGIN.top + 8,
      Math.min(plotBottom - 16, weightedY),
    );

    return {
      xScale,
      yScale,
      yTicks,
      xTicks,
      points,
      smoothed,
      smoothedPath,
      dispersionBandPath,
      weightedY,
      weightedLabelY,
      plotRight,
      plotBottom,
    };
  }, [filteredWaves, effectivePrimaryOnly, weightedPct, locale]);

  const activeWaveId = hoveredWaveId ?? pinnedWaveId;
  const activePoint = useMemo(() => {
    if (!chartModel || !activeWaveId) return null;
    return chartModel.points.find((p) => p.wave.pollId === activeWaveId) ?? null;
  }, [chartModel, activeWaveId]);

  const activeHypothesisText = useMemo(() => {
    if (!activePoint?.wave.hypothesisLabel) return "";
    return redactHypothesisLabel(
      activePoint.wave.hypothesisLabel,
      DEFAULT_MASKED_CANDIDATE_NAMES,
      masked,
      maskedReplacement,
    );
  }, [activePoint, masked, maskedReplacement]);

  const isPinnedInteractive =
    pinnedWaveId !== null &&
    activePoint?.wave.pollId === pinnedWaveId &&
    hoveredWaveId === null;

  const primaryStrokeColor = masked
    ? "var(--masked-ring)"
    : isDark
      ? (ringColorDark ?? ringColor)
      : ringColor;

  const ledgerWaves = useMemo(() => {
    const desc = [...filteredWaves].reverse();
    return showAllLedger ? desc : desc.slice(0, 6);
  }, [filteredWaves, showAllLedger]);

  return (
    <section
      id="sondages"
      className="scroll-mt-16 border-b border-[var(--rule)] py-8"
    >
      <div className="mb-1 editorial-kicker">{copy.pollsKicker}</div>
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 className="enquete-h2">{copy.pollsHeading}</h2>
        <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
          {filteredWaves.length}{" "}
          {locale === "fr"
            ? filteredWaves.length > 1
              ? "vagues affichées"
              : "vague affichée"
            : filteredWaves.length === 1
              ? "wave shown"
              : "waves shown"}
        </span>
      </div>
      <p className="mb-4 mt-1.5 max-w-[70ch] text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
        {copy.pollsSubtitle}
      </p>

      {/* Bret Victor inline prose lens controls */}
      <div className="lens-line flex-wrap">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="text-[0.82rem] text-[var(--ink-faint)]">
            {copy.pollsFilterPrefix}
          </span>
          {hasPrimaryWaves && hasAltWaves ? (
            <>
              <span
                role="group"
                aria-label={copy.pollsFilterPrefix}
                className="inline-flex items-baseline gap-1.5"
              >
                <button
                  type="button"
                  onClick={() => setPrimaryOnly(true)}
                  aria-pressed={effectivePrimaryOnly}
                  data-filtered={effectivePrimaryOnly ? "true" : "false"}
                  className={
                    effectivePrimaryOnly
                      ? "lens-phrase"
                      : "cursor-pointer text-[0.84rem] text-[var(--ink-faint)] transition-colors duration-150 hover:text-[var(--ink)]"
                  }
                >
                  {copy.pollsFilterPrimaryOnly}
                </button>
                <span
                  aria-hidden="true"
                  className="text-[0.78rem] text-[var(--rule-strong)]"
                >
                  /
                </span>
                <button
                  type="button"
                  onClick={() => setPrimaryOnly(false)}
                  aria-pressed={!effectivePrimaryOnly}
                  data-filtered={!effectivePrimaryOnly ? "true" : "false"}
                  className={
                    !effectivePrimaryOnly
                      ? "lens-phrase"
                      : "cursor-pointer text-[0.84rem] text-[var(--ink-faint)] transition-colors duration-150 hover:text-[var(--ink)]"
                  }
                >
                  {copy.pollsFilterAllHypotheses}
                </button>
              </span>
              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>
            </>
          ) : !hasPrimaryWaves && hasAltWaves ? (
            <>
              <span className="text-[0.82rem] italic text-[var(--ink-muted)]">
                {copy.pollsAltOnlyNote}
              </span>
              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>
            </>
          ) : null}
          <button
            type="button"
            onClick={() => setRecentOnly((prev) => !prev)}
            data-filtered={recentOnly ? "true" : "false"}
            className="lens-phrase"
          >
            {recentOnly ? copy.pollsWindow90d : copy.pollsWindowAll}
          </button>
        </div>

        {/* Direct inline legend (zero detached box) */}
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.76rem] text-[var(--ink-faint)]">
          {chartModel?.smoothedPath && (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-[2.25px] w-4 rounded-full"
                style={{ backgroundColor: primaryStrokeColor }}
              />
              {copy.pollsSmoothedLegend}
            </span>
          )}
          {chartModel?.dispersionBandPath && (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-2.5 w-3.5 rounded-[1px]"
                style={{
                  backgroundColor: primaryStrokeColor,
                  opacity: isDark ? 0.24 : 0.16,
                }}
              />
              {copy.pollsDispersionLegend}
            </span>
          )}
          {hasPrimaryWaves && (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-2 w-2 rounded-full"
                style={{
                  backgroundColor: primaryStrokeColor,
                  opacity: isDark ? 0.56 : 0.45,
                }}
              />
              {copy.pollsPrimaryLegend}
            </span>
          )}
          {hasAltWaves && !effectivePrimaryOnly && (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-2 w-2 rounded-full border-[1.25px] border-[var(--ink-faint)] bg-[var(--surface-canvas)] opacity-60"
              />
              {copy.pollsAltLegend}
            </span>
          )}
        </div>
      </div>

      {/* D3/SVG Plot (zero vertical gridlines) */}
      {chartModel ? (
        <div
          className="relative mt-5"
          onMouseLeave={() => setHoveredWaveId(null)}
        >
          <svg
            viewBox={`0 0 ${CHART_WIDTH} ${CHART_HEIGHT}`}
            role="img"
            aria-label={copy.pollsChartAria}
            className="block h-auto w-full overflow-visible select-none"
          >
            {/* Horizontal hairline gridlines ONLY (zero vertical gridlines per Economist/FT law) */}
            {chartModel.yTicks.map((tick) => {
              const y = chartModel.yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={MARGIN.left}
                    x2={chartModel.plotRight}
                    y1={y}
                    y2={y}
                    stroke={
                      tick === 0 ? "var(--rule-axis)" : "var(--rule-grid)"
                    }
                    strokeWidth={tick === 0 ? 1 : 0.85}
                  />
                  <text
                    x={MARGIN.left - 10}
                    y={y + 3.5}
                    textAnchor="end"
                    className="tabular fill-[var(--chart-tick-ink)] text-[11px]"
                  >
                    {formatPercent(tick, locale, 0)}
                  </text>
                </g>
              );
            })}

            {/* X-axis tick labels directly along bottom baseline */}
            {chartModel.xTicks.map(({ date, x, label }) => (
              <g key={date.toISOString()}>
                <line
                  x1={x}
                  x2={x}
                  y1={chartModel.plotBottom}
                  y2={chartModel.plotBottom + 5}
                  stroke="var(--rule-axis)"
                  strokeWidth={0.8}
                />
                <text
                  x={x}
                  y={chartModel.plotBottom + 20}
                  textAnchor="middle"
                  className="tabular fill-[var(--chart-tick-ink)] text-[11px]"
                >
                  {label}
                </text>
              </g>
            ))}

            {/* Subtle weighted pollster-spread whisper band (behind trend curve, zero visual noise) */}
            {chartModel.dispersionBandPath && (
              <path
                d={chartModel.dispersionBandPath}
                fill={primaryStrokeColor}
                fillOpacity={isDark ? 0.16 : 0.09}
                stroke="none"
                pointerEvents="none"
              />
            )}

            {/* Recency-weighted 90-day reference line with collision-safe right-margin callout */}
            {weightedPct > 0 && (
              <g>
                <line
                  x1={MARGIN.left}
                  x2={chartModel.plotRight}
                  y1={chartModel.weightedY}
                  y2={chartModel.weightedY}
                  stroke="var(--ochre)"
                  strokeWidth={1}
                  strokeDasharray="3 4"
                  opacity={0.72}
                />
                {Math.abs(chartModel.weightedLabelY - chartModel.weightedY) >
                  1 && (
                  <line
                    x1={chartModel.plotRight}
                    x2={chartModel.plotRight + 6}
                    y1={chartModel.weightedY}
                    y2={chartModel.weightedLabelY}
                    stroke="var(--ochre)"
                    strokeWidth={0.9}
                    opacity={0.72}
                  />
                )}
                <text
                  x={chartModel.plotRight + 10}
                  y={chartModel.weightedLabelY - 2}
                  className="tabular fill-[var(--ink)] text-[12px] font-medium"
                >
                  {formatPercent(weightedPct, locale)}
                </text>
                <text
                  x={chartModel.plotRight + 10}
                  y={chartModel.weightedLabelY + 11}
                  className="fill-[var(--ink-faint)] text-[10px]"
                >
                  {copy.pollsWeightedRef}
                </text>
              </g>
            )}

            {/* Alternative hypothesis hollow rings (soft, low opacity so main curve stays dominant) */}
            {chartModel.points
              .filter((pt) => !pt.wave.isPrimaryHypothesis)
              .map(({ wave, cx, cy }) => {
                const isActive = activeWaveId === wave.pollId;
                return (
                  <g key={wave.pollId}>
                    {isActive && (
                      <circle
                        cx={cx}
                        cy={cy}
                        r={8.5}
                        fill="none"
                        stroke="var(--ochre)"
                        strokeWidth={1.3}
                      />
                    )}
                    <circle
                      cx={cx}
                      cy={cy}
                      r={isActive ? 5.6 : 3.4}
                      fill="var(--surface-canvas)"
                      stroke={isActive ? "var(--accent)" : "var(--ink-faint)"}
                      strokeWidth={isActive ? 1.85 : 1.15}
                      opacity={isActive ? 1 : 0.38}
                      className="cursor-pointer transition-opacity duration-150"
                      tabIndex={0}
                      role="button"
                      aria-label={`${wave.pollster}, ${formatShortDay(wave.fieldworkEnd, locale)}, ${formatPercent(wave.votingIntentionPct, locale)}`}
                      onMouseEnter={() => setHoveredWaveId(wave.pollId)}
                      onFocus={() => setHoveredWaveId(wave.pollId)}
                      onClick={() =>
                        setPinnedWaveId((prev) =>
                          prev === wave.pollId ? null : wave.pollId,
                        )
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setPinnedWaveId((prev) =>
                            prev === wave.pollId ? null : wave.pollId,
                          );
                        }
                      }}
                    />
                  </g>
                );
              })}

            {/* Kernel-smoothed editorial trend curve (2.25px crisp press stroke) */}
            {chartModel.smoothedPath && (
              <path
                d={chartModel.smoothedPath}
                fill="none"
                stroke={primaryStrokeColor}
                strokeWidth={2.25}
                strokeLinecap="round"
                strokeLinejoin="round"
                opacity={0.95}
                pointerEvents="none"
              />
            )}

            {/* Subtle horizontal guide line for hovered/pinned wave */}
            {activePoint && (
              <line
                x1={MARGIN.left}
                x2={activePoint.cx}
                y1={activePoint.cy}
                y2={activePoint.cy}
                stroke="var(--rule-strong)"
                strokeWidth={0.8}
                strokeDasharray="2 3"
                pointerEvents="none"
              />
            )}

            {/* Primary hypothesis quiet translucent dots (~0.42 default, 1.0 on hover/pin) */}
            {chartModel.points
              .filter((pt) => pt.wave.isPrimaryHypothesis)
              .map(({ wave, cx, cy }) => {
                const isActive = activeWaveId === wave.pollId;
                return (
                  <g key={wave.pollId}>
                    {isActive && (
                      <circle
                        cx={cx}
                        cy={cy}
                        r={9}
                        fill="none"
                        stroke="var(--ochre)"
                        strokeWidth={1.35}
                      />
                    )}
                    <circle
                      cx={cx}
                      cy={cy}
                      r={isActive ? 5.6 : 3.8}
                      fill={primaryStrokeColor}
                      fillOpacity={isActive ? 1 : isDark ? 0.54 : 0.42}
                      stroke="var(--surface-canvas)"
                      strokeOpacity={isActive ? 1 : 0.72}
                      strokeWidth={isActive ? 1.4 : 1}
                      className="cursor-pointer transition-opacity duration-150"
                      tabIndex={0}
                      role="button"
                      aria-label={`${wave.pollster}, ${formatShortDay(wave.fieldworkEnd, locale)}, ${formatPercent(wave.votingIntentionPct, locale)}`}
                      onMouseEnter={() => setHoveredWaveId(wave.pollId)}
                      onFocus={() => setHoveredWaveId(wave.pollId)}
                      onClick={() =>
                        setPinnedWaveId((prev) =>
                          prev === wave.pollId ? null : wave.pollId,
                        )
                      }
                      onKeyDown={(e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          setPinnedWaveId((prev) =>
                            prev === wave.pollId ? null : wave.pollId,
                          );
                        }
                      }}
                    />
                  </g>
                );
              })}
          </svg>

          {/* Desktop floating edge-clamped tooltip (0ms glide on hover, clickable link when pinned) */}
          {activePoint && (
            <div
              className={`${
                isPinnedInteractive ? "pointer-events-auto" : "pointer-events-none"
              } hidden sm:block absolute z-20 w-[290px] border border-[var(--rule-axis)] bg-[var(--paper-elevated)] px-3.5 py-3 shadow-[var(--shadow-popover)]`}
              style={{
                left: `${Math.min(
                  Math.max((activePoint.cx / CHART_WIDTH) * 100, 10),
                  86,
                )}%`,
                top: `${Math.max((activePoint.cy / CHART_HEIGHT) * 100 - 4, 2)}%`,
                transform:
                  activePoint.cx > CHART_WIDTH * 0.56
                    ? "translate(-104%, -15%)"
                    : "translate(14px, -15%)",
              }}
            >
              <div className="flex items-baseline justify-between gap-2 border-b border-[var(--rule)] pb-1.5">
                <span className="font-serif text-[0.98rem] font-medium text-[var(--ink)]">
                  {activePoint.wave.pollster}
                </span>
                <span className="tabular font-serif text-[1.12rem] font-medium text-[var(--accent)]">
                  {formatPercent(activePoint.wave.votingIntentionPct, locale)}
                </span>
              </div>
              <div className="mt-1.5 space-y-0.5 text-[0.75rem] leading-[1.42] text-[var(--ink-muted)]">
                <div>
                  <span className="text-[var(--ink-faint)]">
                    {copy.pollsTooltipFieldwork}
                    {locale === "fr" ? "\u202F: " : ": "}
                  </span>
                  {activePoint.wave.fieldworkStart ===
                  activePoint.wave.fieldworkEnd
                    ? formatShortDay(activePoint.wave.fieldworkEnd, locale)
                    : `${formatShortDay(activePoint.wave.fieldworkStart, locale)} – ${formatShortDay(activePoint.wave.fieldworkEnd, locale)}`}
                </div>
                <div>
                  <span className="text-[var(--ink-faint)]">
                    {copy.pollsTooltipCommissioner}
                    {locale === "fr" ? "\u202F: " : ": "}
                  </span>
                  {activePoint.wave.commissioner}
                </div>
                <div className="tabular">
                  <span className="text-[var(--ink-faint)]">
                    {copy.pollsTooltipSample}
                    {locale === "fr" ? "\u202F: " : ": "}
                  </span>
                  n = {formatNumber(activePoint.wave.sampleSize, locale, 0)} ·{" "}
                  ±
                  {formatNumber(
                    activePoint.wave.candidateMarginOfError ??
                      activePoint.wave.marginOfError,
                    locale,
                    1,
                  )}{" "}
                  pts
                </div>
                <div className="pt-0.5 italic text-[var(--ink-faint)]">
                  {activePoint.wave.isPrimaryHypothesis
                    ? copy.pollsTooltipPrimary
                    : copy.pollsTooltipAlt}
                  {activeHypothesisText ? ` · ${activeHypothesisText}` : ""}
                </div>
                {!masked && activePoint.wave.sourceUrl && (
                  <div className="pt-1">
                    <a
                      href={activePoint.wave.sourceUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="editorial-link text-[0.74rem]"
                    >
                      {copy.pollsTooltipSource} ({formatHostLabel(activePoint.wave.sourceUrl)}) ↗
                    </a>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Always-accessible Loi 1977 wave inspection strip (touch & keyboard friendly) */}
          <div
            aria-live="polite"
            className="mt-3 border-t border-[var(--rule)] pt-2.5 text-[0.8rem] leading-[1.48] text-[var(--ink-muted)]"
          >
            {activePoint ? (
              <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
                <div>
                  <strong className="font-medium text-[var(--ink)]">
                    {activePoint.wave.pollster}
                  </strong>{" "}
                  <span className="tabular font-serif text-[0.95rem] text-[var(--accent)]">
                    {formatPercent(activePoint.wave.votingIntentionPct, locale)}
                  </span>{" "}
                  <span>
                    · {copy.pollsTooltipFieldwork}
                    {locale === "fr" ? "\u202F: " : ": "}
                    {activePoint.wave.fieldworkStart ===
                    activePoint.wave.fieldworkEnd
                      ? formatEditorialDate(
                          activePoint.wave.fieldworkEnd,
                          locale,
                        )
                      : `${formatEditorialDate(activePoint.wave.fieldworkStart, locale)} – ${formatEditorialDate(activePoint.wave.fieldworkEnd, locale)}`}
                  </span>{" "}
                  <span>
                    · {copy.pollsTooltipCommissioner}
                    {locale === "fr" ? "\u202F: " : ": "}
                    {activePoint.wave.commissioner}
                  </span>{" "}
                  <span className="tabular">
                    · n = {formatNumber(activePoint.wave.sampleSize, locale, 0)}{" "}
                    ({activePoint.wave.samplingMethod}, {copy.pollsTooltipMoe}
                    {locale === "fr" ? "\u202F: " : ": "}±
                    {formatNumber(
                      activePoint.wave.candidateMarginOfError ??
                        activePoint.wave.marginOfError,
                      locale,
                      1,
                    )}{" "}
                    pts)
                  </span>
                  {activeHypothesisText && (
                    <span className="italic text-[var(--ink-faint)]">
                      {" "}
                      · {activeHypothesisText}
                    </span>
                  )}
                </div>
                {!masked && (
                  <a
                    href={activePoint.wave.sourceUrl}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="editorial-link shrink-0 text-[0.78rem]"
                  >
                    {formatHostLabel(activePoint.wave.sourceUrl)} ↗
                  </a>
                )}
              </div>
            ) : (
              <span className="italic text-[var(--ink-faint)]">
                {copy.pollsHoverPrompt}
              </span>
            )}
          </div>

          {/* Compact statutory wave ledger (synchronized with active hypothesis filter) */}
          <div className="mt-5">
            <div className="mb-1.5 flex items-baseline justify-between gap-4 text-[0.74rem] text-[var(--ink-faint)]">
              <span>
                {effectivePrimaryOnly
                  ? copy.pollsLedgerScopePrimary
                  : copy.pollsLedgerScopeAll}
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse text-left text-[0.82rem]">
                <thead>
                  <tr className="border-y border-[var(--rule-axis)] text-[0.72rem] uppercase tracking-[0.08em] text-[var(--ink-faint)]">
                    <th className="py-2 pr-4 font-medium">
                      {copy.pollsLedgerCols.institute}
                    </th>
                    <th className="py-2 pr-4 font-medium">
                      {copy.pollsLedgerCols.fieldwork}
                    </th>
                    <th className="py-2 pr-4 font-medium">
                      {copy.pollsLedgerCols.sample}
                    </th>
                    <th className="py-2 pr-4 font-medium">
                      {copy.pollsLedgerCols.moe}
                    </th>
                    <th className="py-2 pr-4 font-medium">
                      {copy.pollsLedgerCols.type}
                    </th>
                    <th className="py-2 text-right font-medium">
                      {copy.pollsLedgerCols.score}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)] tabular">
                  {ledgerWaves.map((wave) => {
                    const safeLedgerHypothesis = wave.hypothesisLabel
                      ? redactHypothesisLabel(
                          wave.hypothesisLabel,
                          DEFAULT_MASKED_CANDIDATE_NAMES,
                          masked,
                          maskedReplacement,
                        )
                      : "";
                    return (
                      <tr
                        key={wave.pollId}
                        onMouseEnter={() => setHoveredWaveId(wave.pollId)}
                        onMouseLeave={() => setHoveredWaveId(null)}
                        className={
                          activeWaveId === wave.pollId
                            ? "bg-[var(--hover-surface)]"
                            : undefined
                        }
                      >
                        <td className="py-2 pr-4 font-medium text-[var(--ink)]">
                          {!masked ? (
                            <a
                              href={wave.sourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link"
                            >
                              {wave.pollster}
                            </a>
                          ) : (
                            wave.pollster
                          )}
                        </td>
                        <td className="py-2 pr-4 text-[var(--ink-muted)]">
                          {formatShortDay(wave.fieldworkEnd, locale)}
                        </td>
                        <td className="py-2 pr-4 text-[var(--ink-muted)]">
                          {formatNumber(wave.sampleSize, locale, 0)}
                        </td>
                        <td className="py-2 pr-4 text-[var(--ink-faint)]">
                          ±
                          {formatNumber(
                            wave.candidateMarginOfError ?? wave.marginOfError,
                            locale,
                            1,
                          )}
                          {locale === "fr" ? "\u202Fpt" : " pt"}
                        </td>
                        <td className="py-2 pr-4 text-[var(--ink-muted)]">
                          <div>
                            {wave.isPrimaryHypothesis
                              ? copy.pollsTooltipPrimary
                              : copy.pollsTooltipAlt}
                          </div>
                          {safeLedgerHypothesis && (
                            <div className="mt-0.5 max-w-[30ch] truncate text-[0.74rem] italic text-[var(--ink-faint)]">
                              {safeLedgerHypothesis}
                            </div>
                          )}
                        </td>
                        <td className="py-2 text-right font-serif text-[0.98rem] text-[var(--ink)]">
                          {formatPercent(wave.votingIntentionPct, locale)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {filteredWaves.length > 6 && (
            <div className="mt-2.5 flex justify-end">
              <button
                type="button"
                onClick={() => setShowAllLedger((prev) => !prev)}
                className="editorial-link text-[0.8rem]"
              >
                {showAllLedger
                  ? copy.pollsLedgerToggleHide
                  : `${copy.pollsLedgerToggleShow} (${filteredWaves.length})`}
              </button>
            </div>
          )}
        </div>
      ) : (
        <p className="mt-4 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
          {copy.pollsEmpty}
        </p>
      )}

      <p className="mb-0 mt-4 max-w-[82ch] text-[0.76rem] leading-[1.5] text-[var(--ink-faint)]">
        {copy.pollsLawFootnote}
      </p>
    </section>
  );
}
