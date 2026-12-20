"use client";

import { useMemo, useState, type CSSProperties } from "react";
import { contours as d3Contours, geoPath, geoTransform } from "d3";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import {
  isPartialStanceCoverage,
  isPilotVeracitySample,
} from "@/lib/coverage";
import type { HydratedCandidate } from "@/lib/data";
import {
  computePollingRadius,
  DENSITY_GRID_BINS,
  mineralSpectrum,
  MIN_ANON_RESPONDENTS,
  resolveCollisions,
  type RankedMatchResult,
} from "@/lib/math";
import { formatCoord, formatNumber, formatPercent } from "@/lib/typography";
import {
  formatIntervalLabel,
  intervalAppliesToScore,
} from "@/lib/veracity-uncertainty";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { getQuizCopy } from "./copy";
import type { QuizStatsSnapshot, SharedQuizPlacement } from "./types";

interface QuizResultsCompassProps {
  candidates: readonly HydratedCandidate[];
  userCoords: { x: number; y: number };
  coreCoords: { x: number; y: number } | null;
  rankedMatches: readonly RankedMatchResult[];
  stats: QuizStatsSnapshot | null;
  sharedPlacement: SharedQuizPlacement | null;
  deepenAddedCount: number;
  selectedCandidateId: string | null;
  onSelectCandidate: (candidateId: string) => void;
}

const SVG_W = 920;
const SVG_H = 540;
const PLOT = {
  left: 118,
  right: SVG_W - 118,
  top: 62,
  bottom: SVG_H - 62,
};
const GRID_TICKS = [-1, -0.5, 0, 0.5, 1] as const;

function mapX(x: number): number {
  return PLOT.left + ((x + 1) / 2) * (PLOT.right - PLOT.left);
}

function mapY(y: number): number {
  return PLOT.bottom - ((y + 1) / 2) * (PLOT.bottom - PLOT.top);
}

/**
 * Light separable 3×3 Gaussian smoothing over the 20×20 discrete respondent grid
 * so D3 topographic contours render as smooth print-quality elevation bands.
 */
function smoothDensityGrid(grid: readonly (readonly number[])[], bins: number): number[] {
  const horiz = new Float64Array(bins * bins);
  const kernel = [0.22, 0.56, 0.22] as const;

  // Note: binY=0 is bottom (y=-1) and binY=bins-1 is top (y=+1); flip Y for SVG top-down row order.
  for (let svgRow = 0; svgRow < bins; svgRow += 1) {
    const binY = bins - 1 - svgRow;
    const row = grid[binY];
    for (let x = 0; x < bins; x += 1) {
      let acc = 0;
      let wSum = 0;
      for (let dx = -1; dx <= 1; dx += 1) {
        const nx = x + dx;
        if (nx >= 0 && nx < bins) {
          const w = kernel[dx + 1] ?? 0;
          acc += (row?.[nx] ?? 0) * w;
          wSum += w;
        }
      }
      horiz[svgRow * bins + x] = wSum > 0 ? acc / wSum : 0;
    }
  }

  const out: number[] = new Array(bins * bins).fill(0);
  for (let svgRow = 0; svgRow < bins; svgRow += 1) {
    for (let x = 0; x < bins; x += 1) {
      let acc = 0;
      let wSum = 0;
      for (let dy = -1; dy <= 1; dy += 1) {
        const ny = svgRow + dy;
        if (ny >= 0 && ny < bins) {
          const w = kernel[dy + 1] ?? 0;
          acc += (horiz[ny * bins + x] ?? 0) * w;
          wSum += w;
        }
      }
      out[svgRow * bins + x] = wSum > 0 ? acc / wSum : 0;
    }
  }
  return out;
}

export function QuizResultsCompass({
  candidates,
  userCoords,
  coreCoords,
  rankedMatches,
  stats,
  sharedPlacement,
  deepenAddedCount,
  selectedCandidateId,
  onSelectCandidate,
}: QuizResultsCompassProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const tAxes = useTranslations("axes");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const { theme, isDark } = useTheme();

  const [showDensity, setShowDensity] = useState(true);
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [activeAxisKey, setActiveAxisKey] = useState<
    "xLeft" | "xRight" | "yTop" | "yBottom" | null
  >(null);

  const matchByCandidateId = useMemo(
    () => new Map(rankedMatches.map((m) => [m.candidateId, m])),
    [rankedMatches],
  );

  const plotted = useMemo(() => {
    const raw = candidates.map((cand) => {
      const x = cand.coordinates?.x ?? 0;
      const y = cand.coordinates?.y ?? 0;
      const r = computePollingRadius(cand.polling.weighted_pct, 16, 33);
      return {
        cand,
        x,
        y,
        r,
        ringColor: mineralSpectrum(x, "light"),
        ringColorDark: mineralSpectrum(x, "dark"),
        activeRingColor: mineralSpectrum(x, theme),
        anchorX: mapX(x),
        anchorY: mapY(y),
      };
    });

    const resolved = resolveCollisions(
      raw.map((item) => ({
        id: item.cand.id,
        anchorX: item.anchorX,
        anchorY: item.anchorY,
        r: item.r,
      })),
      {
        minX: PLOT.left + 8,
        maxX: PLOT.right - 8,
        minY: PLOT.top + 8,
        maxY: PLOT.bottom - 8,
      },
      6,
    );

    const byId = new Map(resolved.map((n) => [n.id, n]));
    return raw.map((item) => {
      const layout = byId.get(item.cand.id);
      return {
        ...item,
        px: layout?.x ?? item.anchorX,
        py: layout?.y ?? item.anchorY,
        displaced: layout?.displaced ?? false,
      };
    });
  }, [candidates, theme]);

  // D3 topographic density contour paths (computed strictly when CNIL N >= 25 threshold is met)
  const contourPaths = useMemo(() => {
    if (!showDensity || !stats?.thresholdMet || !stats.densityGrid) {
      return [];
    }
    const bins = stats.gridBins || DENSITY_GRID_BINS;
    const smoothed = smoothDensityGrid(stats.densityGrid, bins);
    const maxVal = smoothed.reduce((m, v) => (v > m ? v : m), 0);
    if (maxVal <= 0) return [];

    const levels = [0.15, 0.32, 0.52, 0.72, 0.88].map((f) => maxVal * f);
    const polygons = d3Contours().size([bins, bins]).thresholds(levels)(smoothed);

    const scaleX = (PLOT.right - PLOT.left) / bins;
    const scaleY = (PLOT.bottom - PLOT.top) / bins;
    const projection = geoTransform({
      point(px, py) {
        this.stream.point(PLOT.left + px * scaleX, PLOT.top + py * scaleY);
      },
    });
    const pathGen = geoPath(projection);

    return polygons
      .map((poly, idx) => ({
        d: pathGen(poly) ?? "",
        levelIndex: idx,
        totalLevels: polygons.length,
      }))
      .filter((entry) => entry.d.length > 0);
  }, [showDensity, stats]);

  const userPxX = mapX(userCoords.x);
  const userPxY = mapY(userCoords.y);
  const corePxX = coreCoords ? mapX(coreCoords.x) : null;
  const corePxY = coreCoords ? mapY(coreCoords.y) : null;
  const hasRefinementShift =
    coreCoords !== null &&
    deepenAddedCount > 0 &&
    (Math.abs(userCoords.x - coreCoords.x) > 0.004 ||
      Math.abs(userCoords.y - coreCoords.y) > 0.004);

  // Pick the cleanest non-overlapping slot (above / below / right / left) away
  // from neighboring candidate portraits and plot margins.
  const userLabelPlacement = useMemo(() => {
    const labelW = Math.max(36, copy.youMarkerLabel.length * 9 + 6);
    const labelH = 16;

    const candidatesSlots: ReadonlyArray<{
      dx: number;
      dy: number;
      textAnchor: "start" | "middle" | "end";
      bx0: number;
      bx1: number;
      by0: number;
      by1: number;
      bias: number;
    }> = [
      {
        dx: 0,
        dy: -24,
        textAnchor: "middle",
        bx0: userPxX - labelW / 2,
        bx1: userPxX + labelW / 2,
        by0: userPxY - 24 - labelH + 2,
        by1: userPxY - 24 + 2,
        bias: 1.5,
      },
      {
        dx: 0,
        dy: 34,
        textAnchor: "middle",
        bx0: userPxX - labelW / 2,
        bx1: userPxX + labelW / 2,
        by0: userPxY + 34 - labelH + 2,
        by1: userPxY + 34 + 2,
        bias: 1.0,
      },
      {
        dx: 22,
        dy: 5,
        textAnchor: "start",
        bx0: userPxX + 22,
        bx1: userPxX + 22 + labelW,
        by0: userPxY - labelH / 2,
        by1: userPxY + labelH / 2,
        bias: 0.5,
      },
      {
        dx: -22,
        dy: 5,
        textAnchor: "end",
        bx0: userPxX - 22 - labelW,
        bx1: userPxX - 22,
        by0: userPxY - labelH / 2,
        by1: userPxY + labelH / 2,
        bias: 0.5,
      },
    ];

    let bestSlot = candidatesSlots[0]!;
    let bestScore = Number.NEGATIVE_INFINITY;

    for (const slot of candidatesSlots) {
      let minClearance = 140;
      for (const node of plotted) {
        const nearestX = Math.max(slot.bx0, Math.min(node.px, slot.bx1));
        const nearestY = Math.max(slot.by0, Math.min(node.py, slot.by1));
        const dist = Math.hypot(node.px - nearestX, node.py - nearestY);
        const clearance = dist - (node.r + 5);
        if (clearance < minClearance) {
          minClearance = clearance;
        }
      }

      const outOfBoundsPenalty =
        slot.bx0 < PLOT.left - 4 ||
        slot.bx1 > PLOT.right + 4 ||
        slot.by0 < PLOT.top - 4 ||
        slot.by1 > PLOT.bottom + 4
          ? 200
          : 0;

      const score = minClearance + slot.bias - outOfBoundsPenalty;
      if (score > bestScore) {
        bestScore = score;
        bestSlot = slot;
      }
    }

    return bestSlot;
  }, [copy.youMarkerLabel, plotted, userPxX, userPxY]);

  const hoveredEntry = useMemo(
    () => plotted.find((p) => p.cand.id === hoveredId) ?? null,
    [plotted, hoveredId],
  );
  const hoveredMatch = hoveredEntry
    ? matchByCandidateId.get(hoveredEntry.cand.id)
    : undefined;

  const centerX = mapX(0);
  const centerY = mapY(0);

  const totalCompletions = stats?.totalCompletions ?? 0;
  const threshold = stats?.threshold ?? MIN_ANON_RESPONDENTS;
  const thresholdMet = stats?.thresholdMet ?? false;

  const axisDefinitions = {
    xLeft: { title: tAxes("xLeft"), body: tAxes("xLeftDef") },
    xRight: { title: tAxes("xRight"), body: tAxes("xRightDef") },
    yTop: { title: tAxes("yTop"), body: tAxes("yTopDef") },
    yBottom: { title: tAxes("yBottom"), body: tAxes("yBottomDef") },
  };

  return (
    <div>
      {/* Section Header + Coordinate Readout + Density Toggle */}
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-[var(--rule)] pb-3">
        <div>
          <div className="editorial-kicker">{copy.resultsLeadKicker}</div>
          <h2 className="enquete-h2 mt-1">{copy.resultsCoordsSectionTitle}</h2>
        </div>

        <button
          type="button"
          onClick={() => setShowDensity((v) => !v)}
          aria-pressed={showDensity}
          className={`border-b pb-0.5 text-[0.82rem] transition-colors duration-150 ${
            showDensity
              ? "border-[var(--accent)] font-medium text-[var(--accent)]"
              : "border-dotted border-[var(--rule-strong)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
          }`}
        >
          {showDensity ? copy.densityToggleOn : copy.densityToggleOff}
        </button>
      </div>

      {/* Live Numeric Coordinate Strip */}
      <div className="tabular grid grid-cols-2 gap-6 border-b border-[var(--rule)] py-3.5 sm:grid-cols-[auto_auto_minmax(0,1fr)] sm:items-baseline">
        <div>
          <div className="editorial-kicker">{copy.axisEconomicLabel}</div>
          <div className="font-serif text-[1.65rem] leading-[1.1] text-[var(--ink)]">
            {formatCoord(userCoords.x, locale, 2)}
          </div>
        </div>
        <div className="border-l border-[var(--rule)] pl-5">
          <div className="editorial-kicker">{copy.axisCulturalLabel}</div>
          <div className="font-serif text-[1.65rem] leading-[1.1] text-[var(--ink)]">
            {formatCoord(userCoords.y, locale, 2)}
          </div>
        </div>
        {hasRefinementShift && coreCoords && (
          <div className="col-span-2 border-t border-[var(--rule)] pt-2.5 text-[0.8rem] text-[var(--accent)] sm:col-span-1 sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0">
            {copy.refinedDeltaLabel(
              formatCoord(userCoords.x - coreCoords.x, locale, 2),
              formatCoord(userCoords.y - coreCoords.y, locale, 2),
            )}
          </div>
        )}
      </div>

      {/* Main D3/SVG 2D Compass Canvas */}
      <div className="relative mt-2 w-full">
        <svg
          viewBox={`0 0 ${SVG_W} ${SVG_H}`}
          className="block h-auto w-full select-none overflow-visible"
          role="img"
          aria-label={copy.compassAriaLabel}
        >
          <defs>
            {plotted.map(({ cand, r }) => (
              <clipPath
                key={`quiz-clip-${cand.maskedLetter}`}
                id={`quiz-clip-${cand.maskedLetter}`}
              >
                <circle cx={0} cy={0} r={Math.max(7, r - 1.5)} />
              </clipPath>
            ))}
          </defs>

          {/* Horizontal Hairlines Only (zero vertical gridline noise) */}
          {GRID_TICKS.map((tick) => {
            const y = mapY(tick);
            return (
              <line
                key={`qgrid-h-${tick}`}
                x1={PLOT.left}
                x2={PLOT.right}
                y1={y}
                y2={y}
                stroke={
                  tick === 0
                    ? "var(--rule-axis)"
                    : "var(--rule-grid)"
                }
                strokeWidth={1}
                shapeRendering="crispEdges"
              />
            );
          })}

          {/* Central Vertical 0-Axis */}
          <line
            x1={centerX}
            x2={centerX}
            y1={PLOT.top}
            y2={PLOT.bottom}
            stroke="var(--rule-axis)"
            strokeWidth={1}
            shapeRendering="crispEdges"
          />

          {/* Subtle Numeric Ticks */}
          {([-1, -0.5, 0.5, 1] as const).map((tick) => (
            <g key={`qticks-${tick}`}>
              <line
                x1={mapX(tick)}
                x2={mapX(tick)}
                y1={centerY - 3}
                y2={centerY + 3}
                stroke="var(--rule-axis)"
                strokeWidth={1}
              />
              <text
                x={mapX(tick)}
                y={centerY + 14}
                textAnchor="middle"
                className="tabular fill-[var(--chart-tick-ink)] text-[10px]"
              >
                {formatCoord(tick, locale, 1)}
              </text>
            </g>
          ))}

          {/* Anonymous 20×20 D3 Respondent Density Contours (strictly N >= 25) */}
          {contourPaths.length > 0 && (
            <g aria-hidden="true">
              {contourPaths.map(({ d, levelIndex, totalLevels }) => {
                const ratio = levelIndex / Math.max(1, totalLevels);
                const alpha = isDark
                  ? 0.075 + ratio * 0.115
                  : 0.055 + ratio * 0.095;
                return (
                  <path
                    key={`contour-${levelIndex}`}
                    d={d}
                    fill="var(--accent)"
                    fillOpacity={Number(alpha.toFixed(3))}
                    stroke="var(--accent)"
                    strokeOpacity={isDark ? 0.34 : 0.24}
                    strokeWidth={0.8}
                  />
                );
              })}
            </g>
          )}

          {/* Neutral D21 Axis Poles in Open Canvas Margins */}
          <g
            role="button"
            tabIndex={0}
            className="cursor-pointer"
            onClick={() => setActiveAxisKey((k) => (k === "yTop" ? null : "yTop"))}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setActiveAxisKey((k) => (k === "yTop" ? null : "yTop"));
              }
            }}
          >
            <text
              x={centerX}
              y={PLOT.top - 22}
              textAnchor="middle"
              className="fill-[var(--ink-muted)] font-serif text-[13px] italic"
            >
              {tAxes("yTop")}
            </text>
          </g>

          <g
            role="button"
            tabIndex={0}
            className="cursor-pointer"
            onClick={() => setActiveAxisKey((k) => (k === "yBottom" ? null : "yBottom"))}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setActiveAxisKey((k) => (k === "yBottom" ? null : "yBottom"));
              }
            }}
          >
            <text
              x={centerX}
              y={PLOT.bottom + 32}
              textAnchor="middle"
              className="fill-[var(--ink-muted)] font-serif text-[13px] italic"
            >
              {tAxes("yBottom")}
            </text>
          </g>

          <g
            role="button"
            tabIndex={0}
            className="cursor-pointer"
            onClick={() => setActiveAxisKey((k) => (k === "xLeft" ? null : "xLeft"))}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setActiveAxisKey((k) => (k === "xLeft" ? null : "xLeft"));
              }
            }}
          >
            <text
              x={PLOT.left - 12}
              y={centerY - 4}
              textAnchor="end"
              className="fill-[var(--ink-muted)] font-serif text-[12px] italic"
            >
              {locale === "fr" ? "Interventionnisme" : "State intervention"}
            </text>
            <text
              x={PLOT.left - 12}
              y={centerY + 12}
              textAnchor="end"
              className="fill-[var(--ink-faint)] font-serif text-[11.5px] italic"
            >
              {locale === "fr" ? "et redistribution" : "& redistribution"}
            </text>
          </g>

          <g
            role="button"
            tabIndex={0}
            className="cursor-pointer"
            onClick={() => setActiveAxisKey((k) => (k === "xRight" ? null : "xRight"))}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") {
                e.preventDefault();
                setActiveAxisKey((k) => (k === "xRight" ? null : "xRight"));
              }
            }}
          >
            <text
              x={PLOT.right + 12}
              y={centerY - 4}
              textAnchor="start"
              className="fill-[var(--ink-muted)] font-serif text-[12px] italic"
            >
              {locale === "fr" ? "Économie" : "Free market"}
            </text>
            <text
              x={PLOT.right + 12}
              y={centerY + 12}
              textAnchor="start"
              className="fill-[var(--ink-faint)] font-serif text-[11.5px] italic"
            >
              {locale === "fr" ? "de marché" : "& deregulation"}
            </text>
          </g>

          {/* Exact-coordinate anchor tethers for displaced portraits */}
          {plotted.map(
            ({
              cand,
              anchorX,
              anchorY,
              px,
              py,
              displaced,
              activeRingColor,
            }) =>
              displaced ? (
                <g key={`qtether-${cand.id}`} aria-hidden="true">
                  <line
                    x1={anchorX}
                    y1={anchorY}
                    x2={px}
                    y2={py}
                    stroke="var(--rule-axis)"
                    strokeWidth={1}
                    strokeDasharray="2 2.5"
                  />
                  <circle
                    cx={anchorX}
                    cy={anchorY}
                    r={2.5}
                    fill={masked ? "var(--masked-ring)" : activeRingColor}
                  />
                </g>
              ) : null,
          )}

          {/* Active Contender Portrait Nodes */}
          {plotted.map(({ cand, px, py, r, ringColor, ringColorDark, activeRingColor }) => {
            const isHovered = hoveredId === cand.id;
            const isSelected = selectedCandidateId === cand.id;
            const isPartial = isPartialStanceCoverage(
              cand.codedStanceCount,
              cand.stanceItemsTotal,
            );
            const imgSrc = masked ? cand.blindSealUrl : cand.portraitPlateUrl;
            const ariaName = masked
              ? tMask("candidateCode", { letter: cand.maskedLetter })
              : cand.name;
            const match = matchByCandidateId.get(cand.id);
            const matchText =
              match?.matchPct != null
                ? `${formatPercent(match.matchPct, locale, 0)}${match.rank === null ? ` (${copy.matchesUnrankedTag})` : ""}`
                : "–";

            return (
              <g
                key={cand.id}
                className="candidate-pos"
                style={{
                  transform: `translate(${px}px, ${py}px)`,
                  opacity:
                    hoveredId !== null && !isHovered && !isSelected ? 0.45 : 1,
                }}
                role="button"
                tabIndex={0}
                aria-label={`${ariaName} · ${matchText}${isPartial ? `, ${copy.partialCoverageCaveat(cand.codedStanceCount, cand.stanceItemsTotal)}` : ""}`}
                onMouseEnter={() => setHoveredId(cand.id)}
                onMouseLeave={() => setHoveredId((prev) => (prev === cand.id ? null : prev))}
                onFocus={() => setHoveredId(cand.id)}
                onBlur={() => setHoveredId((prev) => (prev === cand.id ? null : prev))}
                onClick={() => onSelectCandidate(cand.id)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") {
                    e.preventDefault();
                    onSelectCandidate(cand.id);
                  }
                }}
              >
                <g className="candidate-visual">
                  {isPartial && (
                    <circle
                      cx={0}
                      cy={0}
                      r={r + (isSelected ? 6.5 : 4)}
                      fill="none"
                      stroke={masked ? "var(--masked-ring)" : "var(--ochre)"}
                      strokeWidth={1.35}
                      strokeOpacity={0.85}
                      strokeDasharray="3.2 2.6"
                      data-partial-coverage="true"
                    />
                  )}
                  <circle
                    cx={0}
                    cy={0}
                    r={r + (isSelected ? 3 : 0)}
                    fill="var(--surface-canvas)"
                    stroke={
                      isSelected
                        ? "var(--accent)"
                        : masked
                          ? "var(--masked-ring)"
                          : activeRingColor
                    }
                    strokeWidth={isSelected || isHovered ? 2.6 : 1.9}
                    className={
                      !isSelected && !masked ? "svg-ring-stroke" : undefined
                    }
                    style={
                      !isSelected && !masked
                        ? ({
                            "--ring-light": ringColor,
                            "--ring-dark": ringColorDark,
                          } as CSSProperties)
                        : undefined
                    }
                  />
                  <image
                    href={imgSrc}
                    x={-r + 1.5}
                    y={-r + 1.5}
                    width={(r - 1.5) * 2}
                    height={(r - 1.5) * 2}
                    preserveAspectRatio="xMidYMid slice"
                    clipPath={`url(#quiz-clip-${cand.maskedLetter})`}
                    className={masked ? "portrait-seal" : "portrait-plate"}
                  />
                </g>
              </g>
            );
          })}

          {/* Shared Friend Placement Reference Marker (if loaded via stateless URL) */}
          {sharedPlacement && (
            <g
              style={{
                transform: `translate(${mapX(sharedPlacement.x)}px, ${mapY(sharedPlacement.y)}px)`,
              }}
              aria-hidden="true"
            >
              <polygon
                points="0,-9 9,0 0,9 -9,0"
                fill="var(--ochre-tint)"
                stroke="var(--ochre)"
                strokeWidth={1.6}
              />
            </g>
          )}

          {/* Core-15 -> Deepen Precision Trajectory Trail */}
          {hasRefinementShift && corePxX !== null && corePxY !== null && (
            <g aria-hidden="true">
              <line
                x1={corePxX}
                y1={corePxY}
                x2={userPxX}
                y2={userPxY}
                stroke="var(--ochre)"
                strokeWidth={1.5}
                strokeDasharray="3 3"
              />
              <circle
                cx={corePxX}
                cy={corePxY}
                r={4.5}
                fill="var(--surface-canvas)"
                stroke="var(--ochre)"
                strokeWidth={1.6}
              />
            </g>
          )}

          {/* User's Live Exact (X, Y) Crosshair & Double Concentric Marker */}
          <g aria-hidden="true">
            <line
              x1={userPxX}
              y1={centerY}
              x2={userPxX}
              y2={userPxY}
              stroke="var(--accent)"
              strokeOpacity={isDark ? 0.42 : 0.3}
              strokeWidth={1}
              strokeDasharray="3 3"
            />
            <line
              x1={centerX}
              y1={userPxY}
              x2={userPxX}
              y2={userPxY}
              stroke="var(--accent)"
              strokeOpacity={isDark ? 0.42 : 0.3}
              strokeWidth={1}
              strokeDasharray="3 3"
            />
          </g>

          <g
            style={{
              transform: `translate(${userPxX}px, ${userPxY}px)`,
              transition: "transform 340ms var(--ease-glide)",
            }}
            aria-label={`${copy.youMarkerLabel}: X ${formatCoord(userCoords.x, locale, 2)}, Y ${formatCoord(userCoords.y, locale, 2)}`}
          >
            <circle
              cx={0}
              cy={0}
              r={16}
              fill="var(--ochre-tint)"
              stroke="var(--ochre)"
              strokeWidth={1.5}
            />
            <circle
              cx={0}
              cy={0}
              r={8.5}
              fill="var(--accent)"
              stroke="var(--surface-canvas)"
              strokeWidth={2.5}
            />
            <text
              x={userLabelPlacement.dx}
              y={userLabelPlacement.dy}
              textAnchor={userLabelPlacement.textAnchor}
              paintOrder="stroke"
              stroke="var(--surface-canvas)"
              strokeWidth={4}
              strokeLinejoin="round"
              style={{ paintOrder: "stroke" }}
              className="fill-[var(--accent)] font-serif text-[14px] font-medium"
            >
              {copy.youMarkerLabel}
            </text>
          </g>
        </svg>

        {/* Zero-Layout-Shift Instant 0ms Inspection / Micro-Key Bar */}
        <div
          role="status"
          aria-live="polite"
          className="mt-2 flex min-h-[40px] flex-wrap items-center justify-between gap-x-4 gap-y-1 border-y border-[var(--rule)] bg-[var(--paper-elevated)] px-3 py-1.5 text-[0.8rem]"
        >
          {hoveredEntry ? (
            <>
              <div className="flex items-baseline gap-2.5">
                <span className="font-serif text-[0.96rem] font-medium text-[var(--ink)]">
                  {masked
                    ? tMask("candidateCode", {
                        letter: hoveredEntry.cand.maskedLetter,
                      })
                    : hoveredEntry.cand.name}
                </span>
                {!masked && (
                  <span className="text-[0.76rem] text-[var(--ink-faint)]">
                    {hoveredEntry.cand.partyShort}
                  </span>
                )}
              </div>
              <div className="tabular flex flex-wrap items-baseline gap-4 text-[0.79rem]">
                <span className="font-medium text-[var(--accent)]">
                  {copy.matchesColAgreement}
                  {locale === "fr" ? "\u202F: " : ": "}
                  {hoveredMatch?.matchPct != null
                    ? formatPercent(hoveredMatch.matchPct, locale, 0)
                    : "–"}
                  {hoveredMatch?.matchPct != null &&
                    hoveredMatch.rank === null &&
                    ` (${copy.matchesUnrankedTag})`}
                </span>
                <span className="text-[var(--ink-muted)]">
                  {copy.matchesColPolling}
                  {locale === "fr" ? "\u202F: " : ": "}
                  {formatPercent(hoveredEntry.cand.polling.weighted_pct, locale, 1)}
                </span>
                <span className="text-[var(--ink-muted)]">
                  {copy.matchesColVeracity}
                  {locale === "fr" ? "\u202F: " : ": "}
                  {hoveredEntry.cand.veracity.weighted_score !== null &&
                  hoveredEntry.cand.veracity.weighted_score !== undefined
                    ? `${formatPercent(
                        hoveredEntry.cand.veracity.weighted_score,
                        locale,
                        0,
                      )}${
                        intervalAppliesToScore(
                          hoveredEntry.cand.veracityUncertainty,
                          hoveredEntry.cand.veracity.weighted_score,
                          hoveredEntry.cand.veracity.scored_claim_count,
                        ) && hoveredEntry.cand.veracityUncertainty
                          ? ` (${formatIntervalLabel(
                              hoveredEntry.cand.veracityUncertainty
                                .ciLow as number,
                              hoveredEntry.cand.veracityUncertainty
                                .ciHigh as number,
                              locale,
                            )}, ${hoveredEntry.cand.veracity.scored_claim_count} ${locale === "fr" ? "aff." : "claims"})`
                          : ""
                      }${
                        isPilotVeracitySample(
                          hoveredEntry.cand.veracity.scored_claim_count,
                        )
                          ? ` (${copy.pilotVeracityLabel(hoveredEntry.cand.veracity.scored_claim_count)})`
                          : ""
                      }`
                    : copy.veracityPendingShort}
                </span>
                {isPartialStanceCoverage(
                  hoveredEntry.cand.codedStanceCount,
                  hoveredEntry.cand.stanceItemsTotal,
                ) && (
                  <span className="font-serif italic text-[var(--ink-muted)]">
                    {copy.partialCoverageCaveat(
                      hoveredEntry.cand.codedStanceCount,
                      hoveredEntry.cand.stanceItemsTotal,
                    )}
                  </span>
                )}
              </div>
            </>
          ) : (
            <>
              <span className="text-[0.77rem] text-[var(--ink-faint)]">
                {copy.compassMicroKey}
                {sharedPlacement
                  ? locale === "fr"
                    ? " · Losange ocre\u202F: position partagée"
                    : " · Ochre diamond: shared placement"
                  : ""}
              </span>
              {showDensity && thresholdMet && (
                <span className="tabular text-[0.77rem] text-[var(--accent)]">
                  {copy.densityLayerLegend(
                    formatNumber(totalCompletions, locale, 0),
                  )}
                </span>
              )}
            </>
          )}
        </div>

        {/* Clickable Axis Definition Drawer (inline editorial marginalia) */}
        {activeAxisKey && (
          <div className="mt-2 flex items-baseline justify-between gap-4 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-3.5 py-2.5 text-[0.82rem]">
            <div>
              <span className="font-serif font-medium text-[var(--ink)]">
                {axisDefinitions[activeAxisKey].title}
              </span>
              <span className="mx-2 text-[var(--ink-faint)]">·</span>
              <span className="text-[var(--ink-muted)]">
                {axisDefinitions[activeAxisKey].body}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setActiveAxisKey(null)}
              className="shrink-0 text-[var(--ink-faint)] hover:text-[var(--ink)]"
              aria-label={locale === "fr" ? "Fermer" : "Close"}
            >
              ×
            </button>
          </div>
        )}
      </div>

      {/* Honest CNIL Density Threshold Notice & Sample Disclaimer */}
      <div className="mt-3 space-y-2.5">
        {showDensity && !thresholdMet && (
          <div className="border-l-2 border-[var(--ochre)] pl-3.5 text-[0.8rem] leading-[1.48] text-[var(--ink-muted)]">
            <div className="tabular font-medium text-[var(--ink)]">
              {copy.densityThresholdTitle(
                formatNumber(totalCompletions, locale, 0),
                formatNumber(threshold, locale, 0),
              )}
            </div>
            <p className="mb-0 mt-0.5 max-w-[68ch] text-[0.78rem] text-[var(--ink-faint)]">
              {copy.densityThresholdBody}
            </p>
          </div>
        )}

        {showDensity && thresholdMet && (
          <p className="m-0 text-[0.76rem] italic text-[var(--ink-faint)]">
            {copy.optInDisclaimerBadge}
          </p>
        )}
      </div>
    </div>
  );
}
