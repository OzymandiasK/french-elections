"use client";

import { useMemo, type CSSProperties } from "react";
import * as d3 from "d3";
import { useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { isPartialStanceCoverage } from "@/lib/coverage";
import type { HydratedCandidate } from "@/lib/data";
import { resolveCollisions } from "@/lib/math";
import { formatNumber } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { getCandidateCopy } from "./copy";

interface MiniCompassPlotProps {
  allCandidates: readonly HydratedCandidate[];
  selectedCandidates: readonly HydratedCandidate[];
  locale: AppLocale;
  highlightedId?: string | null;
  onHoverCandidate?: (id: string | null) => void;
}

const WIDTH = 460;
const HEIGHT = 390;
const PAD = { top: 44, right: 44, bottom: 44, left: 44 };

export function MiniCompassPlot({
  allCandidates,
  selectedCandidates,
  locale,
  highlightedId = null,
  onHoverCandidate,
}: MiniCompassPlotProps) {
  const tAxes = useTranslations("axes");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const { isDark } = useTheme();
  const copy = getCandidateCopy(locale);

  const selectedIdSet = useMemo(
    () => new Set(selectedCandidates.map((c) => c.id)),
    [selectedCandidates],
  );

  const plot = useMemo(() => {
    const xScale = d3
      .scaleLinear()
      .domain([-1, 1])
      .range([PAD.left, WIDTH - PAD.right]);
    const yScale = d3
      .scaleLinear()
      .domain([-1, 1])
      .range([HEIGHT - PAD.bottom, PAD.top]);

    const selectedWithCoords = selectedCandidates.filter(
      (c) => c.coordinates !== null,
    );

    const resolvedNodes = resolveCollisions(
      selectedWithCoords.map((c) => ({
        id: c.id,
        anchorX: xScale(c.coordinates!.x),
        anchorY: yScale(c.coordinates!.y),
        r: 22,
      })),
      {
        minX: PAD.left + 8,
        maxX: WIDTH - PAD.right - 8,
        minY: PAD.top + 12,
        maxY: HEIGHT - PAD.bottom - 12,
      },
      14,
    );

    const nodeById = new Map(resolvedNodes.map((n) => [n.id, n]));

    // Build connecting chords between every pair of selected candidates
    const chords: Array<{
      key: string;
      x1: number;
      y1: number;
      x2: number;
      y2: number;
      midX: number;
      midY: number;
      dist2d: number;
    }> = [];

    for (let i = 0; i < selectedWithCoords.length; i += 1) {
      for (let j = i + 1; j < selectedWithCoords.length; j += 1) {
        const a = selectedWithCoords[i]!;
        const b = selectedWithCoords[j]!;
        const na = nodeById.get(a.id);
        const nb = nodeById.get(b.id);
        if (!na || !nb || !a.coordinates || !b.coordinates) continue;

        const dist2d = Math.hypot(
          a.coordinates.x - b.coordinates.x,
          a.coordinates.y - b.coordinates.y,
        );
        chords.push({
          key: `${i}-${j}`,
          x1: na.anchorX,
          y1: na.anchorY,
          x2: nb.anchorX,
          y2: nb.anchorY,
          midX: (na.anchorX + nb.anchorX) / 2,
          midY: (na.anchorY + nb.anchorY) / 2,
          dist2d,
        });
      }
    }

    return {
      xScale,
      yScale,
      cx: xScale(0),
      cy: yScale(0),
      selectedWithCoords,
      nodeById,
      chords,
    };
  }, [selectedCandidates]);

  const backgroundCandidates = useMemo(
    () =>
      allCandidates.filter(
        (c) => c.coordinates !== null && !selectedIdSet.has(c.id),
      ),
    [allCandidates, selectedIdSet],
  );

  const hasSelectedPartialCoverage = useMemo(
    () =>
      selectedCandidates.some((c) =>
        isPartialStanceCoverage(c.codedStanceCount, c.stanceItemsTotal),
      ),
    [selectedCandidates],
  );

  const ticks = [-0.5, 0.5];

  return (
    <div>
      <div className="mb-1 editorial-kicker">{copy.compMiniCompassTitle}</div>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={copy.compMiniCompassAria}
        className="block h-auto w-full select-none overflow-visible"
      >
        <defs>
          {plot.selectedWithCoords.map((_, idx) => (
            <clipPath
              key={idx}
              id={`mini-comp-clip-${idx}`}
              clipPathUnits="objectBoundingBox"
            >
              <circle cx="0.5" cy="0.5" r="0.5" />
            </clipPath>
          ))}
        </defs>

        {/* Subliminal gridlines */}
        {ticks.map((t) => (
          <g key={t}>
            <line
              x1={PAD.left}
              x2={WIDTH - PAD.right}
              y1={plot.yScale(t)}
              y2={plot.yScale(t)}
              stroke="var(--rule-grid)"
              strokeWidth={0.8}
            />
            <line
              x1={plot.xScale(t)}
              x2={plot.xScale(t)}
              y1={PAD.top}
              y2={HEIGHT - PAD.bottom}
              stroke="var(--rule-grid)"
              strokeWidth={0.8}
            />
          </g>
        ))}

        {/* Central neutral 0-axes */}
        <line
          x1={PAD.left}
          x2={WIDTH - PAD.right}
          y1={plot.cy}
          y2={plot.cy}
          stroke="var(--rule-axis)"
          strokeWidth={1}
        />
        <line
          x1={plot.cx}
          x2={plot.cx}
          y1={PAD.top}
          y2={HEIGHT - PAD.bottom}
          stroke="var(--rule-axis)"
          strokeWidth={1}
        />

        {/* Neutral D21 axis poles directly in open margins (zero boxes, zero quadrant labels) */}
        <text
          x={plot.cx}
          y={18}
          textAnchor="middle"
          className="fill-[var(--ink-muted)] font-serif text-[11px] italic"
        >
          ↑ {tAxes("yTop")}
        </text>
        <text
          x={plot.cx}
          y={HEIGHT - 12}
          textAnchor="middle"
          className="fill-[var(--ink-muted)] font-serif text-[11px] italic"
        >
          ↓ {tAxes("yBottom")}
        </text>
        <text
          x={PAD.left}
          y={plot.cy - 8}
          textAnchor="start"
          className="fill-[var(--chart-tick-ink)] font-serif text-[10px] italic"
        >
          ← {copy.axisXLeft}
        </text>
        <text
          x={WIDTH - PAD.right}
          y={plot.cy - 8}
          textAnchor="end"
          className="fill-[var(--chart-tick-ink)] font-serif text-[10px] italic"
        >
          {copy.axisXRight} →
        </text>

        {/* Quiet context dots for non-selected active candidates */}
        {backgroundCandidates.map((cand, idx) => {
          const bx = plot.xScale(cand.coordinates!.x);
          const by = plot.yScale(cand.coordinates!.y);
          return (
            <circle
              key={`bg-${idx}`}
              cx={bx}
              cy={by}
              r={3.8}
              fill="var(--chart-tick-ink)"
              opacity={isDark ? 0.34 : 0.24}
            />
          );
        })}

        {/* Dashed distance chords between selected candidates */}
        {plot.chords.map((chord) => (
          <g key={chord.key}>
            <line
              x1={chord.x1}
              y1={chord.y1}
              x2={chord.x2}
              y2={chord.y2}
              stroke="var(--ochre)"
              strokeWidth={1.35}
              strokeDasharray="3.5 3.5"
              opacity={0.85}
            />
            <text
              x={chord.midX}
              y={chord.midY - 5}
              textAnchor="middle"
              className="tabular fill-[var(--ink)] text-[10.5px] font-medium"
              style={{
                paintOrder: "stroke",
                stroke: "var(--surface-canvas)",
                strokeWidth: 4,
                strokeLinejoin: "round",
              }}
            >
              d = {formatNumber(chord.dist2d, locale, 2)}
            </text>
          </g>
        ))}

        {/* Highlighted 2–3 selected candidates with portraits / blind seals */}
        {plot.selectedWithCoords.map((cand, idx) => {
          const node = plot.nodeById.get(cand.id);
          if (!node) return null;

          const isHighlighted =
            highlightedId === null || highlightedId === cand.id;
          const isPartial = isPartialStanceCoverage(
            cand.codedStanceCount,
            cand.stanceItemsTotal,
          );
          const imgHref = masked ? cand.blindSealUrl : cand.portraitPlateUrl;
          const strokeColor = masked
            ? "var(--masked-ring)"
            : isDark
              ? cand.ringColorDark
              : cand.ringColor;
          const ringStyle = masked
            ? undefined
            : ({
                "--ring-light": cand.ringColor,
                "--ring-dark": cand.ringColorDark,
              } as CSSProperties);
          const shortLabel = masked
            ? tMask("candidateCode", { letter: cand.maskedLetter })
            : cand.shortName;

          const otherNodes = plot.selectedWithCoords
            .filter((other) => other.id !== cand.id)
            .map((other) => plot.nodeById.get(other.id))
            .filter((n): n is NonNullable<typeof n> => Boolean(n));
          const hasCloseBelow = otherNodes.some(
            (other) =>
              other.y > node.y &&
              other.y - node.y < 52 &&
              Math.abs(other.x - node.x) < 92,
          );
          const labelBelow =
            !hasCloseBelow && node.y < HEIGHT - PAD.bottom - 30;
          const labelY = labelBelow ? node.y + node.r + 14 : node.y - node.r - 8;
          const labelX = Math.max(
            PAD.left + 38,
            Math.min(WIDTH - PAD.right - 38, node.x),
          );

          return (
            <g
              key={idx}
              opacity={isHighlighted ? 1 : 0.42}
              tabIndex={0}
              role="button"
              aria-label={shortLabel}
              className="candidate-pos transition-opacity duration-150 cursor-pointer"
              onMouseEnter={() => onHoverCandidate?.(cand.id)}
              onMouseLeave={() => onHoverCandidate?.(null)}
              onFocus={() => onHoverCandidate?.(cand.id)}
              onBlur={() => onHoverCandidate?.(null)}
            >
              {/* Exact coordinate tether when displaced */}
              {node.displaced && (
                <>
                  <line
                    x1={node.anchorX}
                    y1={node.anchorY}
                    x2={node.x}
                    y2={node.y}
                    stroke={strokeColor}
                    strokeWidth={1}
                    opacity={0.65}
                  />
                  <circle
                    cx={node.anchorX}
                    cy={node.anchorY}
                    r={2.5}
                    fill={strokeColor}
                  />
                </>
              )}

              <circle
                cx={node.x}
                cy={node.y}
                r={node.r + 2}
                fill="var(--surface-canvas)"
              />
              <image
                href={imgHref}
                x={node.x - node.r}
                y={node.y - node.r}
                width={node.r * 2}
                height={node.r * 2}
                clipPath={`url(#mini-comp-clip-${idx})`}
                preserveAspectRatio="xMidYMid slice"
                className={masked ? "portrait-seal" : "portrait-plate"}
              />
              <circle
                cx={node.x}
                cy={node.y}
                r={node.r}
                fill="none"
                stroke={strokeColor}
                strokeWidth={2.2}
                className={masked ? undefined : "svg-ring-stroke"}
                style={ringStyle}
              />
              {isPartial && (
                <circle
                  cx={node.x}
                  cy={node.y}
                  r={node.r + 3.8}
                  fill="none"
                  stroke={masked ? "var(--masked-ring)" : "var(--ochre)"}
                  strokeWidth={1.35}
                  strokeOpacity={0.85}
                  strokeDasharray="3.2 2.6"
                  data-partial-coverage="true"
                />
              )}

              <text
                x={labelX}
                y={labelY}
                textAnchor="middle"
                className="fill-[var(--ink)] font-serif text-[12px] font-medium"
                style={{
                  paintOrder: "stroke",
                  stroke: "var(--surface-canvas)",
                  strokeWidth: 4,
                  strokeLinejoin: "round",
                }}
              >
                {shortLabel}
              </text>
            </g>
          );
        })}
      </svg>
      <p className="mb-0 mt-1 text-[0.75rem] leading-[1.45] text-[var(--ink-faint)]">
        {copy.compMiniCompassNote}
        {hasSelectedPartialCoverage ? ` ${copy.compMiniCompassPartialLegend}` : ""}
      </p>
    </div>
  );
}
