"use client";

import { useMemo, useState, type CSSProperties } from "react";
import { scaleLinear } from "d3";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedQuizItem } from "@/lib/data";
import type { CandidateStance, LikertValue, TopicBriefSeed } from "@/lib/schemas";
import { formatLocalizedUnit, formatPercent, pickLocaleText } from "@/lib/typography";
import { isEvidenceUnderReview } from "@/lib/evidence";
import { EvidenceUnderReviewLabel } from "@/components/layout/EvidenceUnderReviewLabel";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import {
  formatEmpiricalValue,
  getConsensusColor,
  getEmpiricalDecimals,
  resolveDarkRingColor,
  stanceToKey,
  useThemesCopy,
} from "./copy";
import type { BriefCandidateSummary } from "./types";

interface EmpiricalConsensusPlotProps {
  brief: TopicBriefSeed;
  linkedQuizItems: readonly HydratedQuizItem[];
  candidatesById: Readonly<Record<string, BriefCandidateSummary>>;
}

interface PlottedCandidateNode {
  candidate: BriefCandidateSummary;
  stance: LikertValue;
  position: CandidateStance;
  cx: number;
  cy: number;
  bucketX: number;
}

const SVG_W = 1040;
const PLOT_L = 72;
const PLOT_R = SVG_W - 72;
const EMPIRICAL_AXIS_Y = 128;
const EMPIRICAL_BAND_TOP = 88;
const EMPIRICAL_BAND_H = EMPIRICAL_AXIS_Y - EMPIRICAL_BAND_TOP;
const EMPIRICAL_SVG_H = EMPIRICAL_AXIS_Y + 34;

const LIKERT_STOPS: readonly LikertValue[] = [-1, -0.5, 0, 0.5, 1];
const PORTRAIT_R = 18;
const ROW_STEP = 42;
const COL_HALF_SPREAD = 22;

/**
 * Flagship interactive D3/SVG Empirical Consensus Spectrum Plot (`/[locale]/themes/[slug]`).
 *
 * Renders two visually aligned analytical registers on open broadsheet paper:
 * 1. Upper register: `d3.scaleLinear()` empirical consensus range (`low`–`central`–`high`)
 *    with shaded plausibility band, optional zero reference hairline, and tabular ticks.
 * 2. Lower register: Linked active contenders plotted deterministically across their
 *    sourced positions on the benchmark policy proposition(s) for this brief, strictly
 *    obeying `ModeMasqueContext` (veiling faces into `/portraits/seals/seal_<letter>.svg`
 *    and names into `Candidat A..L` / `Candidate A..L` with zero DOM/ARIA/URL leaks).
 */
export function EmpiricalConsensusPlot({
  brief,
  linkedQuizItems,
  candidatesById,
}: EmpiricalConsensusPlotProps) {
  const locale = useLocale() as AppLocale;
  const copy = useThemesCopy();
  const tMask = useTranslations("mask");
  const { masked, toggleMasked, unmaskVersion } = useModeMasque();
  const { isDark } = useTheme();

  const coreItemsWithStances = useMemo(
    () =>
      linkedQuizItems.filter(
        (item) => item.candidate_positions.length > 0,
      ),
    [linkedQuizItems],
  );
  const deepenOnlyItems = useMemo(
    () =>
      linkedQuizItems.filter(
        (item) => item.candidate_positions.length === 0,
      ),
    [linkedQuizItems],
  );

  const [activeItemIdx, setActiveItemIdx] = useState(0);
  const [hoveredCandidateId, setHoveredCandidateId] = useState<string | null>(
    null,
  );
  const [lockedCandidateId, setLockedCandidateId] = useState<string | null>(
    null,
  );

  const safeItemIdx =
    activeItemIdx < coreItemsWithStances.length ? activeItemIdx : 0;
  const activeQuizItem = coreItemsWithStances[safeItemIdx] ?? null;

  const range = brief.empirical_range;
  const consensusColor = getConsensusColor(range.consensus_strength);
  const decimals = getEmpiricalDecimals(
    range.low,
    range.central_estimate,
    range.high,
  );
  const unitText = formatLocalizedUnit(range.unit, locale);

  // Upper D3 linear scale for empirical consensus range
  const empiricalScaleData = useMemo(() => {
    const low = Math.min(range.low, range.high);
    const high = Math.max(range.low, range.high);
    const span = Math.max(high - low, 0.001);
    const pad = span * 0.3;

    let dMin = low - pad;
    let dMax = high + pad;
    if (low > 0 && low <= span * 0.45) {
      dMin = 0;
    } else if (high < 0 && Math.abs(high) <= span * 0.45) {
      dMax = 0;
    }

    const scale = scaleLinear()
      .domain([dMin, dMax])
      .range([PLOT_L, PLOT_R])
      .nice(4);

    const [niceMin, niceMax] = scale.domain() as [number, number];
    const ticks = scale.ticks(5);
    const tickDecimals = ticks.some(
      (v) => Math.abs(Math.round(v * 100) % 10) !== 0,
    )
      ? 2
      : ticks.some((v) => Math.abs(Math.round(v * 10) % 10) !== 0)
        ? 1
        : 0;
    const xLow = scale(low);
    const xHigh = scale(high);
    const xCentral = scale(range.central_estimate);
    const showZero = niceMin < 0 && niceMax > 0;
    const xZero = showZero ? scale(0) : null;

    // Collision-safe horizontal anchors for bound captions above band
    const lowCloseToCentral = xCentral - xLow < 115;
    const highCloseToCentral = xHigh - xCentral < 115;
    const showZeroTopLabel =
      xZero !== null &&
      Math.abs(xZero - xLow) > 98 &&
      Math.abs(xZero - xHigh) > 98 &&
      Math.abs(xZero - xCentral) > 98;

    return {
      scale,
      ticks,
      tickDecimals,
      xLow,
      xHigh,
      xCentral,
      xZero,
      showZeroTopLabel,
      lowCloseToCentral,
      highCloseToCentral,
    };
  }, [range.low, range.high, range.central_estimate]);

  // Lower D3 linear scale & collision-free stacked candidate medallions (own SVG beneath explicit claim)
  const candidateLayout = useMemo(() => {
    if (!activeQuizItem) {
      return {
        hasCandidates: false,
        nodes: [] as PlottedCandidateNode[],
        unstated: [] as BriefCandidateSummary[],
        scale: scaleLinear().domain([-1, 1]).range([PLOT_L + 56, PLOT_R - 56]),
        trackY: 64,
        svgHeight: 110,
      };
    }

    const stanceScale = scaleLinear()
      .domain([-1, 1])
      .range([PLOT_L + 58, PLOT_R - 58]);

    const buckets = new Map<
      LikertValue,
      Array<{ candidate: BriefCandidateSummary; position: CandidateStance }>
    >();
    const unstated: BriefCandidateSummary[] = [];

    for (const pos of activeQuizItem.candidate_positions) {
      const candidate = candidatesById[pos.candidate_id];
      if (!candidate) continue;
      if (pos.stance === null) {
        unstated.push(candidate);
        continue;
      }
      const list = buckets.get(pos.stance) ?? [];
      list.push({ candidate, position: pos });
      buckets.set(pos.stance, list);
    }

    // Sort deterministically: by maskedLetter when masked (zero polling-rank leak),
    // otherwise by polling weight descending.
    const sortEntries = (
      a: { candidate: BriefCandidateSummary },
      b: { candidate: BriefCandidateSummary },
    ) =>
      masked
        ? a.candidate.maskedLetter.localeCompare(b.candidate.maskedLetter)
        : b.candidate.pollingPct - a.candidate.pollingPct;

    let maxRows = 1;
    for (const [, list] of buckets) {
      list.sort(sortEntries);
      const useTwoCols = list.length >= 4;
      const rows = useTwoCols ? Math.ceil(list.length / 2) : list.length;
      if (rows > maxRows) maxRows = rows;
    }

    const topPadding = 16;
    const stackHeight = maxRows * ROW_STEP + 20;
    const trackY = topPadding + stackHeight;
    const svgHeight = trackY + 42;

    const nodes: PlottedCandidateNode[] = [];
    for (const stop of LIKERT_STOPS) {
      const list = buckets.get(stop);
      if (!list || list.length === 0) continue;
      const bucketX = stanceScale(stop);
      const useTwoCols = list.length >= 4;

      list.forEach((entry, idx) => {
        if (useTwoCols) {
          const row = Math.floor(idx / 2);
          const col = idx % 2;
          // Center single remainder portrait on the top row
          const isLastAlone =
            idx === list.length - 1 && list.length % 2 === 1;
          const dx = isLastAlone
            ? 0
            : col === 0
              ? -COL_HALF_SPREAD
              : COL_HALF_SPREAD;
          nodes.push({
            candidate: entry.candidate,
            stance: stop,
            position: entry.position,
            cx: bucketX + dx,
            cy: trackY - 30 - row * ROW_STEP,
            bucketX,
          });
        } else {
          nodes.push({
            candidate: entry.candidate,
            stance: stop,
            position: entry.position,
            cx: bucketX,
            cy: trackY - 30 - idx * ROW_STEP,
            bucketX,
          });
        }
      });
    }

    unstated.sort((a, b) =>
      masked
        ? a.maskedLetter.localeCompare(b.maskedLetter)
        : b.pollingPct - a.pollingPct,
    );

    return {
      hasCandidates: nodes.length > 0,
      nodes,
      unstated,
      scale: stanceScale,
      trackY,
      svgHeight,
    };
  }, [activeQuizItem, candidatesById, masked]);

  // Active inspected candidate: hover takes immediate 0ms precedence over lock
  const inspectedId = hoveredCandidateId ?? lockedCandidateId;
  const inspectedNode = useMemo(
    () =>
      candidateLayout.nodes.find((n) => n.candidate.id === inspectedId) ?? null,
    [candidateLayout.nodes, inspectedId],
  );

  const lowFormatted = formatEmpiricalValue(range.low, locale, range, decimals);
  const centralFormatted = formatEmpiricalValue(
    range.central_estimate,
    locale,
    range,
    decimals,
  );
  const highFormatted = formatEmpiricalValue(
    range.high,
    locale,
    range,
    decimals,
  );

  return (
    <section
      id="spectrum"
      className="scroll-mt-20 border-b border-[var(--rule)] py-7"
    >
      {/* Editorial Chart Header (FT 4-Tier Anatomy: Active Title -> Scope Subtitle -> Direct Plot -> Foot Note) */}
      <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
            {copy.spectrumKicker}
          </div>
          <h2 className="enquete-h2">{copy.spectrumHeading}</h2>
          <p className="mb-0 mt-1.5 max-w-[74ch] text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
            {copy.spectrumSubheading}
          </p>
        </div>

        {/* Quiet inline Mode Masqué trigger right on the visual stage */}
        <button
          type="button"
          onClick={toggleMasked}
          aria-pressed={masked}
          className="inline-flex shrink-0 items-center gap-2 border-b-[1.5px] border-[var(--ochre)] pb-[2px] font-serif text-[0.94rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.97]"
        >
          <span>{masked ? copy.unmaskInline : copy.maskInviteInline}</span>
        </button>
      </div>

      {/* Metric Caption Bar (direct, open paper) */}
      <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2 text-[0.82rem]">
        <span className="font-serif text-[0.94rem] text-[var(--ink)]">
          {pickLocaleText(range.metric_label, locale)}
        </span>
        <span className="tabular text-[var(--ink-faint)]">
          {lowFormatted} – {highFormatted} {unitText}
        </span>
      </div>

      {/* Register 1: D3 / SVG Empirical Consensus Range (0px outer frame, 0 vertical gridlines) */}
      <div className="w-full overflow-x-clip">
        <svg
          viewBox={`0 0 ${SVG_W} ${EMPIRICAL_SVG_H}`}
          className="block h-auto w-full select-none overflow-visible"
          role="img"
          aria-label={copy.spectrumAriaLabel(pickLocaleText(brief.title, locale))}
        >
          {/* ================= REGISTER 1: EMPIRICAL CONSENSUS RANGE ================= */}
          <g>
            {/* Shaded plausibility band */}
            <rect
              x={empiricalScaleData.xLow}
              y={EMPIRICAL_BAND_TOP}
              width={Math.max(
                4,
                empiricalScaleData.xHigh - empiricalScaleData.xLow,
              )}
              height={EMPIRICAL_BAND_H}
              fill={consensusColor}
              fillOpacity={isDark ? 0.22 : 0.14}
            />
            {/* Crisp top band edge */}
            <line
              x1={empiricalScaleData.xLow}
              x2={empiricalScaleData.xHigh}
              y1={EMPIRICAL_BAND_TOP}
              y2={EMPIRICAL_BAND_TOP}
              stroke={consensusColor}
              strokeWidth={2}
              strokeOpacity={0.85}
            />
            {/* Low & high vertical brackets */}
            <line
              x1={empiricalScaleData.xLow}
              x2={empiricalScaleData.xLow}
              y1={EMPIRICAL_BAND_TOP - 5}
              y2={EMPIRICAL_AXIS_Y + 4}
              stroke={consensusColor}
              strokeWidth={1.6}
            />
            <line
              x1={empiricalScaleData.xHigh}
              x2={empiricalScaleData.xHigh}
              y1={EMPIRICAL_BAND_TOP - 5}
              y2={EMPIRICAL_AXIS_Y + 4}
              stroke={consensusColor}
              strokeWidth={1.6}
            />

            {/* Zero reference vertical hairline when domain straddles zero */}
            {empiricalScaleData.xZero !== null && (
              <g>
                <line
                  x1={empiricalScaleData.xZero}
                  x2={empiricalScaleData.xZero}
                  y1={EMPIRICAL_BAND_TOP - 8}
                  y2={EMPIRICAL_AXIS_Y + 8}
                  stroke="var(--rule-strong)"
                  strokeWidth={1}
                  strokeDasharray="3 3"
                />
                {empiricalScaleData.showZeroTopLabel && (
                  <text
                    x={empiricalScaleData.xZero}
                    y={EMPIRICAL_BAND_TOP - 14}
                    textAnchor="middle"
                    fill="var(--chart-tick-ink)"
                    fontSize={10.5}
                    fontStyle="italic"
                    fontFamily="var(--font-serif)"
                  >
                    {copy.zeroBaselineLabel}
                  </text>
                )}
              </g>
            )}

            {/* Main horizontal baseline (0px vertical gridlines, FT/Economist discipline) */}
            <line
              x1={PLOT_L}
              x2={PLOT_R}
              y1={EMPIRICAL_AXIS_Y}
              y2={EMPIRICAL_AXIS_Y}
              stroke="var(--rule-axis)"
              strokeWidth={1}
            />

            {/* Clean tabular axis ticks from D3 scale */}
            {empiricalScaleData.ticks.map((tickVal) => {
              const tx = empiricalScaleData.scale(tickVal);
              return (
                <g key={`tick-${tickVal}`}>
                  <line
                    x1={tx}
                    x2={tx}
                    y1={EMPIRICAL_AXIS_Y}
                    y2={EMPIRICAL_AXIS_Y + 6}
                    stroke="var(--rule-axis)"
                    strokeWidth={0.8}
                  />
                  <text
                    x={tx}
                    y={EMPIRICAL_AXIS_Y + 21}
                    textAnchor="middle"
                    fill="var(--chart-tick-ink)"
                    fontSize={11}
                    className="tabular"
                  >
                    {formatEmpiricalValue(
                      tickVal,
                      locale,
                      range,
                      empiricalScaleData.tickDecimals,
                    )}
                  </text>
                </g>
              );
            })}

            {/* Direct low & high bound callouts (collision-safe around central estimate) */}
            <text
              x={
                empiricalScaleData.lowCloseToCentral
                  ? empiricalScaleData.xLow - 8
                  : empiricalScaleData.xLow
              }
              y={EMPIRICAL_BAND_TOP - 11}
              textAnchor={
                empiricalScaleData.lowCloseToCentral ? "end" : "middle"
              }
              fill="var(--ink-muted)"
              fontSize={11.5}
              className="tabular"
            >
              {copy.lowBoundLabel}{" "}
              <tspan fontWeight={600} fill="var(--ink)">
                {lowFormatted}
              </tspan>
            </text>

            <text
              x={
                empiricalScaleData.highCloseToCentral
                  ? empiricalScaleData.xHigh + 8
                  : empiricalScaleData.xHigh
              }
              y={EMPIRICAL_BAND_TOP - 11}
              textAnchor={
                empiricalScaleData.highCloseToCentral ? "start" : "middle"
              }
              fill="var(--ink-muted)"
              fontSize={11.5}
              className="tabular"
            >
              {copy.highBoundLabel}{" "}
              <tspan fontWeight={600} fill="var(--ink)">
                {highFormatted}
              </tspan>
            </text>

            {/* Central estimate stem, diamond marker & Spectral headline callout */}
            <line
              x1={empiricalScaleData.xCentral}
              x2={empiricalScaleData.xCentral}
              y1={56}
              y2={EMPIRICAL_AXIS_Y}
              stroke="var(--ochre)"
              strokeWidth={2.2}
            />
            <polygon
              points={`${empiricalScaleData.xCentral},81 ${empiricalScaleData.xCentral + 6.5},88 ${empiricalScaleData.xCentral},95 ${empiricalScaleData.xCentral - 6.5},88`}
              fill="var(--ink)"
              stroke="var(--surface-canvas)"
              strokeWidth={1.5}
            />
            <text
              x={Math.max(
                PLOT_L + 72,
                Math.min(PLOT_R - 72, empiricalScaleData.xCentral),
              )}
              y={30}
              textAnchor="middle"
              fill="var(--ink-faint)"
              fontSize={10.5}
              fontFamily="var(--font-kicker)"
              letterSpacing="0.12em"
            >
              {copy.centralLabel.toUpperCase()}
            </text>
            <text
              x={Math.max(
                PLOT_L + 72,
                Math.min(PLOT_R - 72, empiricalScaleData.xCentral),
              )}
              y={49}
              textAnchor="middle"
              fill="var(--ink)"
              fontSize={16}
              fontFamily="var(--font-serif)"
              fontWeight={600}
              className="tabular"
            >
              {centralFormatted} {unitText}
            </text>
          </g>
        </svg>
      </div>

      {/* ================= REGISTER 2: EXPLICIT BENCHMARK CLAIM + CANDIDATE POSITIONS ================= */}
      {candidateLayout.hasCandidates && activeQuizItem && (
        <div className="mt-6 border-t border-[var(--rule)] pt-5">
          <div className="mb-3 flex flex-wrap items-baseline justify-between gap-3">
            <span className="editorial-kicker text-[var(--ink-muted)]">
              {copy.candidatesClaimKicker}
            </span>

            {coreItemsWithStances.length > 1 && (
              <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-[0.84rem]">
                <span className="font-serif italic text-[var(--ink-faint)]">
                  {copy.propositionSwitchPrefix}
                </span>
                {coreItemsWithStances.map((item, idx) => {
                  const isActive = idx === safeItemIdx;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        setActiveItemIdx(idx);
                        setLockedCandidateId(null);
                        setHoveredCandidateId(null);
                      }}
                      aria-pressed={isActive}
                      className={`pb-[1px] transition-colors duration-150 ${
                        isActive
                          ? "border-b-[1.5px] border-[var(--ochre)] font-medium text-[var(--ink)]"
                          : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                      }`}
                    >
                      {copy.propositionLabel(idx + 1)}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Prominent explicit claim directly above the candidate stance scale */}
          <blockquote className="m-0 border-l-2 border-[var(--ochre)] pl-4">
            <p className="m-0 max-w-[74ch] font-serif text-[1.12rem] leading-[1.44] text-[var(--ink)] sm:text-[1.18rem]">
              {locale === "fr"
                ? `«\u202F${pickLocaleText(activeQuizItem.statement, locale)}\u202F»`
                : `“${pickLocaleText(activeQuizItem.statement, locale)}”`}
            </p>
            <p className="mb-0 mt-1.5 max-w-[74ch] text-[0.82rem] leading-[1.45] text-[var(--ink-muted)]">
              {copy.candidatesClaimScaleHint}
            </p>
          </blockquote>

          <div className="mt-4 w-full overflow-x-clip">
            <svg
              viewBox={`0 0 ${SVG_W} ${candidateLayout.svgHeight}`}
              className="block h-auto w-full select-none overflow-visible"
              role="img"
              aria-label={copy.candidatesAriaLabel(
                pickLocaleText(activeQuizItem.statement, locale),
              )}
            >
              <defs>
                {candidateLayout.nodes.map(({ candidate, cx, cy }) => {
                  // Strictly veil clipPath IDs when Mode Masqué is active so 0 candidate slugs appear in DOM
                  const clipId = masked
                    ? `clip-spectrum-masked-${candidate.maskedLetter}`
                    : `clip-spectrum-${candidate.id}`;
                  return (
                    <clipPath key={clipId} id={clipId}>
                      <circle cx={cx} cy={cy} r={PORTRAIT_R - 1} />
                    </clipPath>
                  );
                })}
              </defs>

              <g>

              {/* Likert baseline track */}
              <line
                x1={PLOT_L + 30}
                x2={PLOT_R - 30}
                y1={candidateLayout.trackY}
                y2={candidateLayout.trackY}
                stroke="var(--rule-axis)"
                strokeWidth={1}
              />

              {/* 5 Likert anchor ticks & pole labels */}
              {LIKERT_STOPS.map((stop) => {
                const sx = candidateLayout.scale(stop);
                const isCenter = stop === 0;
                const poleLabel =
                  stop === -1
                    ? copy.stanceAxisLeft
                    : stop === 0
                      ? copy.stanceAxisCenter
                      : stop === 1
                        ? copy.stanceAxisRight
                        : copy.stanceShortLabels[String(stop)];

                return (
                  <g key={`likert-${stop}`}>
                    <line
                      x1={sx}
                      x2={sx}
                      y1={candidateLayout.trackY - (isCenter ? 6 : 4)}
                      y2={candidateLayout.trackY + (isCenter ? 7 : 5)}
                      stroke={
                        isCenter ? "var(--rule-strong)" : "var(--rule-axis)"
                      }
                      strokeWidth={isCenter ? 1.2 : 0.9}
                    />
                    <text
                      x={sx}
                      y={candidateLayout.trackY + 24}
                      textAnchor="middle"
                      fill={
                        stop === -1 || stop === 0 || stop === 1
                          ? "var(--ink)"
                          : "var(--chart-tick-ink)"
                      }
                      fontSize={
                        stop === -1 || stop === 0 || stop === 1 ? 12 : 10.5
                      }
                      fontFamily={
                        stop === -1 || stop === 0 || stop === 1
                          ? "var(--font-serif)"
                          : "var(--font-sans)"
                      }
                      fontStyle={
                        stop === -1 || stop === 0 || stop === 1
                          ? "italic"
                          : "normal"
                      }
                    >
                      {poleLabel}
                    </text>
                  </g>
                );
              })}

              {/* Candidate engraved medallions (strict Mode Masqué seal/label veil) */}
              {candidateLayout.nodes.map((node) => {
                const { candidate, cx, cy, stance } = node;
                const isInspected = inspectedId === candidate.id;
                const isDimmed =
                  inspectedId !== null && inspectedId !== candidate.id;
                const clipId = masked
                  ? `clip-spectrum-masked-${candidate.maskedLetter}`
                  : `clip-spectrum-${candidate.id}`;
                const displayName = masked
                  ? tMask("candidateCode", { letter: candidate.maskedLetter })
                  : candidate.name;
                const imgHref = masked
                  ? candidate.blindSealUrl
                  : candidate.portraitPlateUrl;
                const ringDark = resolveDarkRingColor(
                  candidate.ringColor,
                  candidate.ringColorDark,
                );
                const ringStroke = masked
                  ? "var(--masked-ring)"
                  : isDark
                    ? ringDark
                    : candidate.ringColor;
                const ringStyle = masked
                  ? undefined
                  : ({
                      "--ring-light": candidate.ringColor,
                      "--ring-dark": ringDark,
                    } as CSSProperties);
                const stanceLabel =
                  copy.stanceFullLabels[stanceToKey(stance)] ?? "";

                return (
                  <g
                    key={candidate.id}
                    role="button"
                    tabIndex={0}
                    aria-label={`${displayName} · ${stanceLabel}`}
                    aria-pressed={lockedCandidateId === candidate.id}
                    className="candidate-pos"
                    style={{ opacity: isDimmed ? 0.42 : 1 }}
                    onMouseEnter={() => setHoveredCandidateId(candidate.id)}
                    onMouseLeave={() =>
                      setHoveredCandidateId((prev) =>
                        prev === candidate.id ? null : prev,
                      )
                    }
                    onFocus={() => setHoveredCandidateId(candidate.id)}
                    onBlur={() =>
                      setHoveredCandidateId((prev) =>
                        prev === candidate.id ? null : prev,
                      )
                    }
                    onClick={() =>
                      setLockedCandidateId((prev) =>
                        prev === candidate.id ? null : candidate.id,
                      )
                    }
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        setLockedCandidateId((prev) =>
                          prev === candidate.id ? null : candidate.id,
                        );
                      }
                    }}
                  >
                    <g
                      key={`${candidate.id}-${unmaskVersion}`}
                      className={`candidate-visual ${
                        unmaskVersion > 0 && !masked ? "is-unmasking" : ""
                      }`}
                    >
                      {/* Subtle halo ring on inspection */}
                      {isInspected && (
                        <circle
                          cx={cx}
                          cy={cy}
                          r={PORTRAIT_R + 4}
                          fill="none"
                          stroke="var(--ochre)"
                          strokeWidth={1.6}
                        />
                      )}
                      <circle
                        cx={cx}
                        cy={cy}
                        r={PORTRAIT_R}
                        fill="var(--surface-canvas)"
                      />
                      <image
                        href={imgHref}
                        x={cx - PORTRAIT_R + 1}
                        y={cy - PORTRAIT_R + 1}
                        width={(PORTRAIT_R - 1) * 2}
                        height={(PORTRAIT_R - 1) * 2}
                        clipPath={`url(#${clipId})`}
                        preserveAspectRatio="xMidYMid slice"
                        className={masked ? "portrait-seal" : "portrait-plate"}
                      />
                      <circle
                        cx={cx}
                        cy={cy}
                        r={PORTRAIT_R}
                        fill="none"
                        stroke={ringStroke}
                        strokeWidth={isInspected ? 2.6 : 2}
                        className={masked ? undefined : "svg-ring-stroke"}
                        style={ringStyle}
                      />
                    </g>
                  </g>
                );
              })}
              </g>
            </svg>
          </div>
        </div>
      )}

      {/* Interactive Specimen Reading Strip (rationale & primary sources for hovered/selected portrait) */}
      {activeQuizItem ? (
        <div className="mt-3 border-t border-[var(--rule)] pt-4">

          {/* Unoccluded open-paper Specimen Reading Strip */}
          {inspectedNode ? (
            <div
              className="border-l-[2px] border-[var(--ochre)] pl-4 transition-opacity duration-150"
              aria-live="polite"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex items-center gap-3">
                  <CandidatePortrait
                    candidateName={inspectedNode.candidate.name}
                    maskedLetter={inspectedNode.candidate.maskedLetter}
                    portraitPlateUrl={inspectedNode.candidate.portraitPlateUrl}
                    blindSealUrl={inspectedNode.candidate.blindSealUrl}
                    ringColor={inspectedNode.candidate.ringColor}
                    ringColorDark={resolveDarkRingColor(
                      inspectedNode.candidate.ringColor,
                      inspectedNode.candidate.ringColorDark,
                    )}
                    size={42}
                    dashedRing={inspectedNode.candidate.status !== "active"}
                  />
                  <div>
                    <div className="flex flex-wrap items-baseline gap-x-2.5">
                      <span className="font-serif text-[1.12rem] font-medium text-[var(--ink)]">
                        {masked
                          ? tMask("candidateCode", {
                              letter: inspectedNode.candidate.maskedLetter,
                            })
                          : inspectedNode.candidate.name}
                      </span>
                      {!masked && (
                        <span className="text-[0.8rem] text-[var(--ink-faint)]">
                          {inspectedNode.candidate.partyShort} ·{" "}
                          <span className="tabular">
                            {formatPercent(
                              inspectedNode.candidate.pollingPct,
                              locale,
                            )}
                          </span>
                        </span>
                      )}
                    </div>
                    <div className="text-[0.82rem] font-medium text-[var(--accent)]">
                      {copy.stanceFullLabels[stanceToKey(inspectedNode.stance)]}
                    </div>
                    {isEvidenceUnderReview(inspectedNode.position) && (
                      <div className="mt-1">
                        <EvidenceUnderReviewLabel />
                      </div>
                    )}
                  </div>
                </div>

                {!masked && (
                  <Link
                    href={`/candidats/${inspectedNode.candidate.id}`}
                    className="editorial-link text-[0.82rem]"
                  >
                    {copy.openCandidateDossier} →
                  </Link>
                )}
              </div>

              {masked ? (
                <p className="mb-0 mt-2.5 max-w-[70ch] font-serif text-[0.88rem] italic leading-[1.5] text-[var(--ink-muted)]">
                  {copy.maskedSpecimenNote}
                </p>
              ) : (
                <div className="mt-2.5">
                  {inspectedNode.position.rationale && (
                    <p className="m-0 max-w-[74ch] text-[0.86rem] leading-[1.55] text-[var(--ink)]">
                      {pickLocaleText(inspectedNode.position.rationale, locale)}
                    </p>
                  )}
                  {inspectedNode.position.source_urls.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[0.78rem]">
                      {inspectedNode.position.source_urls.map((url, idx) => (
                        <a
                          key={url}
                          href={url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {copy.primarySourceLink}
                          {inspectedNode.position.source_urls.length > 1
                            ? ` ${idx + 1}`
                            : ""}{" "}
                          ↗
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="flex flex-wrap items-baseline justify-between gap-3 text-[0.82rem] text-[var(--ink-faint)]">
              <span className="font-serif italic">{copy.clickPortraitHint}</span>
              {candidateLayout.unstated.length > 0 && (
                <span>
                  {copy.unstatedCandidatesNote(candidateLayout.unstated.length)}
                </span>
              )}
            </div>
          )}

          {/* Accessible quick-select horizontal text index for mobile/keyboard users */}
          <div className="mt-3 flex flex-wrap items-baseline gap-x-3.5 gap-y-1 border-t border-[var(--rule)] pt-2.5 text-[0.78rem]">
            {candidateLayout.nodes.map((node) => {
              const label = masked
                ? tMask("candidateCode", {
                    letter: node.candidate.maskedLetter,
                  })
                : node.candidate.shortName;
              const isSelected = inspectedId === node.candidate.id;
              return (
                <button
                  key={node.candidate.id}
                  type="button"
                  onMouseEnter={() => setHoveredCandidateId(node.candidate.id)}
                  onMouseLeave={() =>
                    setHoveredCandidateId((prev) =>
                      prev === node.candidate.id ? null : prev,
                    )
                  }
                  onClick={() =>
                    setLockedCandidateId((prev) =>
                      prev === node.candidate.id ? null : node.candidate.id,
                    )
                  }
                  className={`pb-[1px] transition-colors duration-150 ${
                    isSelected
                      ? "border-b-[1.5px] border-[var(--ochre)] font-medium text-[var(--ink)]"
                      : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  }`}
                >
                  {label}
                </button>
              );
            })}
          </div>
        </div>
      ) : (
        /* Graceful editorial handling for briefs linked only to deepen-pool items (e.g. Housing) */
        <div className="mt-3 border-t border-[var(--rule)] pt-4">
          <div className="font-serif text-[0.98rem] font-medium text-[var(--ink)]">
            {copy.noCoreStancesYetTitle}
          </div>
          <p className="mb-0 mt-1 max-w-[70ch] text-[0.84rem] leading-[1.5] text-[var(--ink-muted)]">
            {copy.noCoreStancesYetBody}
          </p>
          {deepenOnlyItems.length > 0 && (
            <div className="mt-3">
              <div className="editorial-kicker mb-1.5">
                {copy.linkedDeepenQuestionsLabel}
              </div>
              <ul className="m-0 list-none space-y-1.5 pl-0">
                {deepenOnlyItems.map((item) => (
                  <li
                    key={item.id}
                    className="border-l-[1.5px] border-[var(--rule-axis)] pl-3 font-serif text-[0.9rem] italic text-[var(--ink-muted)]"
                  >
                    {locale === "fr"
                      ? `«\u202F${pickLocaleText(item.statement, locale)}\u202F»`
                      : `“${pickLocaleText(item.statement, locale)}”`}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Calm FT-style bottom source & reading note */}
      <p className="mb-0 mt-3 text-[0.77rem] leading-[1.48] text-[var(--ink-faint)]">
        {copy.spectrumReadingNote}
      </p>
    </section>
  );
}
