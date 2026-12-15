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
  windowMeta: PollingWindowMeta;
  locale: AppLocale;
}

const CHART_WIDTH = 820;
const CHART_HEIGHT = 286;
const MARGIN = { top: 24, right: 118, bottom: 38, left: 46 };

function parseIsoDay(iso: string): Date {
  return new Date(iso.length === 10 ? `${iso}T12:00:00Z` : iso);
}

function formatShortAxisMonth(date: Date, locale: AppLocale): string {
  return new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-GB", {
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  }).format(date);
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

export function PollingTrendChart({
  waves,
  weightedPct,
  ringColor,
  windowMeta,
  locale,
}: PollingTrendChartProps) {
  const { masked } = useModeMasque();
  const copy = getCandidateCopy(locale);

  const [primaryOnly, setPrimaryOnly] = useState(false);
  const [recentOnly, setRecentOnly] = useState(false);
  const [hoveredWaveId, setHoveredWaveId] = useState<string | null>(null);
  const [pinnedWaveId, setPinnedWaveId] = useState<string | null>(null);
  const [showAllLedger, setShowAllLedger] = useState(false);

  const hasAltWaves = useMemo(
    () => waves.some((w) => !w.isPrimaryHypothesis),
    [waves],
  );
  const hasPrimaryWaves = useMemo(
    () => waves.some((w) => w.isPrimaryHypothesis),
    [waves],
  );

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
        if (primaryOnly && !w.isPrimaryHypothesis) return false;
        if (recentOnly && cutoffIso && w.fieldworkEnd < cutoffIso) return false;
        return true;
      })
      .sort((a, b) => a.fieldworkEnd.localeCompare(b.fieldworkEnd));
  }, [waves, primaryOnly, recentOnly, cutoffIso]);

  const chartModel = useMemo(() => {
    if (filteredWaves.length === 0) return null;

    const innerW = CHART_WIDTH - MARGIN.left - MARGIN.right;
    const innerH = CHART_HEIGHT - MARGIN.top - MARGIN.bottom;

    const dates = filteredWaves.map((w) => parseIsoDay(w.fieldworkEnd));
    const [minDateRaw, maxDateRaw] = d3.extent(dates) as [Date, Date];

    // Pad tight or single-wave ranges cleanly so D3 scaleTime never collapses
    const spanMs = maxDateRaw.getTime() - minDateRaw.getTime();
    const padMs =
      spanMs < 14 * 86_400_000 ? 15 * 86_400_000 : Math.round(spanMs * 0.045);
    const xDomain: [Date, Date] = [
      new Date(minDateRaw.getTime() - padMs),
      new Date(maxDateRaw.getTime() + padMs),
    ];

    const maxPct = Math.max(
      weightedPct,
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
      .range([MARGIN.left, MARGIN.left + innerW]);

    const yScale = d3
      .scaleLinear()
      .domain([0, yCeiling])
      .range([MARGIN.top + innerH, MARGIN.top]);

    const yTicks = yScale.ticks(5);
    const xTicks = xScale.ticks(6);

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
          MARGIN.left + innerW - 4,
          xScale(parseIsoDay(wave.fieldworkEnd)) + offsetPx,
        ),
      );
      const cy = yScale(wave.votingIntentionPct);

      return { wave, cx, cy };
    });

    // Primary trajectory line: average per distinct fieldwork_end day for clean curve
    const primaryByDay = new Map<string, { date: Date; sum: number; n: number }>();
    for (const w of filteredWaves) {
      if (!w.isPrimaryHypothesis) continue;
      const entry = primaryByDay.get(w.fieldworkEnd) ?? {
        date: parseIsoDay(w.fieldworkEnd),
        sum: 0,
        n: 0,
      };
      entry.sum += w.votingIntentionPct;
      entry.n += 1;
      primaryByDay.set(w.fieldworkEnd, entry);
    }
    const primarySeries = Array.from(primaryByDay.values())
      .sort((a, b) => a.date.getTime() - b.date.getTime())
      .map((d) => ({ date: d.date, pct: d.sum / d.n }));

    const lineGen = d3
      .line<{ date: Date; pct: number }>()
      .x((d) => xScale(d.date))
      .y((d) => yScale(d.pct))
      .curve(d3.curveMonotoneX);

    const primaryPath =
      primarySeries.length >= 2 ? (lineGen(primarySeries) ?? "") : "";

    const weightedY = yScale(weightedPct);

    return {
      xScale,
      yScale,
      yTicks,
      xTicks,
      points,
      primaryPath,
      weightedY,
      plotRight: MARGIN.left + innerW,
      plotBottom: MARGIN.top + innerH,
    };
  }, [filteredWaves, weightedPct]);

  const activeWaveId = hoveredWaveId ?? pinnedWaveId;
  const activePoint = useMemo(() => {
    if (!chartModel || !activeWaveId) return null;
    return chartModel.points.find((p) => p.wave.pollId === activeWaveId) ?? null;
  }, [chartModel, activeWaveId]);

  const primaryStrokeColor = masked ? "var(--masked-ring)" : ringColor;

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

      {/* Bret Victor inline prose controls */}
      <div className="lens-line flex-wrap">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
          <span className="text-[0.82rem] text-[var(--ink-faint)]">
            {copy.pollsFilterPrefix}
          </span>
          {hasPrimaryWaves && hasAltWaves && (
            <>
              <button
                type="button"
                onClick={() => setPrimaryOnly((prev) => !prev)}
                data-filtered={primaryOnly ? "true" : "false"}
                className="lens-phrase"
              >
                {primaryOnly
                  ? copy.pollsFilterPrimaryOnly
                  : copy.pollsFilterAllHypotheses}
              </button>
              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>
            </>
          )}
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
          <span className="inline-flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: primaryStrokeColor }}
            />
            {copy.pollsPrimaryLegend}
          </span>
          {hasAltWaves && !primaryOnly && (
            <span className="inline-flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className="inline-block h-2.5 w-2.5 rounded-full border-[1.5px] border-[var(--ink-faint)] bg-[var(--paper)]"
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
                    className="tabular fill-[var(--ink-faint)] text-[11px]"
                  >
                    {formatPercent(tick, locale, 0)}
                  </text>
                </g>
              );
            })}

            {/* X-axis tick labels directly along bottom baseline */}
            {chartModel.xTicks.map((d) => {
              const x = chartModel.xScale(d);
              return (
                <g key={d.toISOString()}>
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
                    className="tabular fill-[var(--ink-faint)] text-[11px]"
                  >
                    {formatShortAxisMonth(d, locale)}
                  </text>
                </g>
              );
            })}

            {/* Recency-weighted 90-day reference line with direct right-margin label */}
            {weightedPct > 0 && (
              <g>
                <line
                  x1={MARGIN.left}
                  x2={chartModel.plotRight}
                  y1={chartModel.weightedY}
                  y2={chartModel.weightedY}
                  stroke="var(--ochre)"
                  strokeWidth={1.15}
                  strokeDasharray="4 4"
                  opacity={0.85}
                />
                <text
                  x={chartModel.plotRight + 8}
                  y={chartModel.weightedY - 3}
                  className="tabular fill-[var(--ink)] text-[11.5px] font-medium"
                >
                  {formatPercent(weightedPct, locale)}
                </text>
                <text
                  x={chartModel.plotRight + 8}
                  y={chartModel.weightedY + 11}
                  className="fill-[var(--ink-faint)] text-[10px]"
                >
                  {copy.pollsWeightedRef}
                </text>
              </g>
            )}

            {/* Primary chronological trend path */}
            {chartModel.primaryPath && (
              <path
                d={chartModel.primaryPath}
                fill="none"
                stroke={primaryStrokeColor}
                strokeWidth={1.85}
                strokeLinecap="round"
                strokeLinejoin="round"
                opacity={0.88}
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
              />
            )}

            {/* Alternative hypothesis hollow dots first so primary dots sit on top */}
            {chartModel.points
              .filter((pt) => !pt.wave.isPrimaryHypothesis)
              .map(({ wave, cx, cy }) => {
                const isActive = activeWaveId === wave.pollId;
                return (
                  <g key={wave.pollId}>
                    <circle
                      cx={cx}
                      cy={cy}
                      r={isActive ? 6 : 4}
                      fill="var(--paper)"
                      stroke={isActive ? "var(--accent)" : "var(--ink-faint)"}
                      strokeWidth={isActive ? 2 : 1.35}
                      opacity={isActive ? 1 : 0.78}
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

            {/* Primary hypothesis filled dots */}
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
                        r={9.5}
                        fill="none"
                        stroke="var(--ochre)"
                        strokeWidth={1.4}
                      />
                    )}
                    <circle
                      cx={cx}
                      cy={cy}
                      r={isActive ? 5.8 : 4.4}
                      fill={primaryStrokeColor}
                      stroke="var(--paper)"
                      strokeWidth={1.25}
                      className="cursor-pointer"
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

          {/* Desktop floating edge-clamped tooltip (0ms glide, zero overflow) */}
          {activePoint && (
            <div
              className="pointer-events-none hidden sm:block absolute z-20 w-[280px] border border-[var(--rule-axis)] bg-[var(--paper-elevated)] px-3.5 py-3 shadow-[0_6px_20px_rgba(22,29,36,0.08)]"
              style={{
                left: `${Math.min(
                  Math.max((activePoint.cx / CHART_WIDTH) * 100, 10),
                  88,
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
                  {!masked && activePoint.wave.hypothesisLabel
                    ? ` — ${activePoint.wave.hypothesisLabel}`
                    : masked
                      ? ` — ${copy.pollsTooltipMaskedHyp}`
                      : ""}
                </div>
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

          {/* Compact statutory wave ledger */}
          <div className="mt-5 overflow-x-auto">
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
                {ledgerWaves.map((wave) => (
                  <tr
                    key={wave.pollId}
                    onMouseEnter={() => setHoveredWaveId(wave.pollId)}
                    onMouseLeave={() => setHoveredWaveId(null)}
                    className={
                      activeWaveId === wave.pollId
                        ? "bg-[var(--paper-recessed)]/60"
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
                    </td>
                    <td className="py-2 pr-4 text-[var(--ink-muted)]">
                      {wave.isPrimaryHypothesis
                        ? copy.pollsTooltipPrimary
                        : copy.pollsTooltipAlt}
                    </td>
                    <td className="py-2 text-right font-serif text-[0.98rem] text-[var(--ink)]">
                      {formatPercent(wave.votingIntentionPct, locale)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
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
