"use client";

import { useMemo } from "react";
import { scaleLinear } from "d3";
import type { AppLocale } from "@/i18n/routing";
import type { TopicBriefSeed } from "@/lib/schemas";
import { formatLocalizedUnit } from "@/lib/typography";
import { useTheme } from "@/components/layout/ThemeContext";
import {
  formatEmpiricalValue,
  getConsensusColor,
  useThemesCopy,
} from "./copy";

interface EmpiricalRangeMicroBarProps {
  range: TopicBriefSeed["empirical_range"];
  locale: AppLocale;
  /** Accessible title of the brief for screen-reader context. */
  briefTitle: string;
}

const BAR_W = 360;
const BAR_H = 56;
const PAD_L = 12;
const PAD_R = 12;

/**
 * Compact inline D3/SVG Empirical Consensus Range micro-bar for the Topics
 * Index ledger. Plots `low` → `central_estimate` → `high` along a padded
 * linear scale with an optional zero reference hairline and direct tabular
 * annotations — zero chart frames, zero pill chrome.
 */
export function EmpiricalRangeMicroBar({
  range,
  locale,
  briefTitle,
}: EmpiricalRangeMicroBarProps) {
  const copy = useThemesCopy();
  const { isDark } = useTheme();
  const color = getConsensusColor(range.consensus_strength);

  const geometry = useMemo(() => {
    const low = Math.min(range.low, range.high);
    const high = Math.max(range.low, range.high);
    const span = Math.max(high - low, 0.001);
    const pad = span * 0.24;
    let dMin = low - pad;
    let dMax = high + pad;

    if (low > 0 && low <= span * 0.35) {
      dMin = 0;
    } else if (high < 0 && Math.abs(high) <= span * 0.35) {
      dMax = 0;
    }

    const xScale = scaleLinear().domain([dMin, dMax]).range([PAD_L, BAR_W - PAD_R]);
    const xLow = xScale(low);
    const xHigh = xScale(high);
    const xCentral = xScale(range.central_estimate);
    const showZero = dMin < 0 && dMax > 0;
    const xZero = showZero ? xScale(0) : null;

    // Prevent endpoint labels from colliding with the central label or clipping SVG edges
    const lowLabelAnchor = xCentral - xLow < 54 ? "end" : "middle";
    const lowLabelX =
      lowLabelAnchor === "end"
        ? Math.max(PAD_L + 26, Math.min(BAR_W - 22, xLow - 4))
        : Math.max(22, Math.min(BAR_W - 22, xLow));
    const highLabelAnchor = xHigh - xCentral < 54 ? "start" : "middle";
    const highLabelX =
      highLabelAnchor === "start"
        ? Math.min(BAR_W - PAD_R - 26, Math.max(22, xHigh + 4))
        : Math.max(22, Math.min(BAR_W - 22, xHigh));
    const centralLabelX = Math.max(22, Math.min(BAR_W - 22, xCentral));

    const showZeroLabel =
      xZero !== null &&
      Math.abs(xZero - lowLabelX) > 38 &&
      Math.abs(xZero - highLabelX) > 38;

    return {
      xLow,
      xHigh,
      xCentral,
      centralLabelX,
      xZero,
      showZeroLabel,
      lowLabelX,
      lowLabelAnchor: lowLabelAnchor as "start" | "middle" | "end",
      highLabelX,
      highLabelAnchor: highLabelAnchor as "start" | "middle" | "end",
    };
  }, [range.low, range.high, range.central_estimate]);

  const lowText = formatEmpiricalValue(range.low, locale, range);
  const centralText = formatEmpiricalValue(range.central_estimate, locale, range);
  const highText = formatEmpiricalValue(range.high, locale, range);
  const unitText = formatLocalizedUnit(range.unit, locale);

  return (
    <div className="mt-2.5 w-full">
      <svg
        viewBox={`0 0 ${BAR_W} ${BAR_H}`}
        className="block h-auto w-full max-w-[380px] overflow-visible select-none"
        role="img"
        aria-label={`${briefTitle} · ${copy.lowBoundLabel} ${lowText}, ${copy.centralLabel} ${centralText}, ${copy.highBoundLabel} ${highText} ${unitText}`}
      >
        {/* Subtle full-track baseline rule */}
        <line
          x1={PAD_L}
          x2={BAR_W - PAD_R}
          y1={30}
          y2={30}
          stroke="var(--rule-axis)"
          strokeWidth={1}
        />

        {/* Zero reference tick when range straddles zero */}
        {geometry.xZero !== null && (
          <g>
            <line
              x1={geometry.xZero}
              x2={geometry.xZero}
              y1={19}
              y2={38}
              stroke="var(--rule-strong)"
              strokeWidth={1}
              strokeDasharray="2 2"
            />
            {geometry.showZeroLabel && (
              <text
                x={geometry.xZero}
                y={51}
                textAnchor="middle"
                fill="var(--chart-tick-ink)"
                fontSize={9.5}
                className="tabular"
              >
                0
              </text>
            )}
          </g>
        )}

        {/* Shaded empirical plausibility band */}
        <rect
          x={geometry.xLow}
          y={22}
          width={Math.max(2, geometry.xHigh - geometry.xLow)}
          height={16}
          fill={color}
          fillOpacity={isDark ? 0.25 : 0.18}
        />
        {/* Crisp top band edge */}
        <line
          x1={geometry.xLow}
          x2={geometry.xHigh}
          y1={22}
          y2={22}
          stroke={color}
          strokeWidth={1.6}
          strokeOpacity={0.82}
        />
        {/* Low & high end-cap ticks */}
        <line
          x1={geometry.xLow}
          x2={geometry.xLow}
          y1={21}
          y2={38}
          stroke={color}
          strokeWidth={1.5}
        />
        <line
          x1={geometry.xHigh}
          x2={geometry.xHigh}
          y1={21}
          y2={38}
          stroke={color}
          strokeWidth={1.5}
        />

        {/* Central estimate vertical pin & diamond */}
        <line
          x1={geometry.xCentral}
          x2={geometry.xCentral}
          y1={15}
          y2={39}
          stroke="var(--ochre)"
          strokeWidth={2}
        />
        <polygon
          points={`${geometry.xCentral},18 ${geometry.xCentral + 4},22 ${geometry.xCentral},26 ${geometry.xCentral - 4},22`}
          fill="var(--ink)"
          stroke="var(--surface-canvas)"
          strokeWidth={1}
        />

        {/* Direct tabular numeric callouts */}
        <text
          x={geometry.centralLabelX}
          y={11}
          textAnchor="middle"
          fill="var(--ink)"
          fontSize={10.5}
          fontWeight={600}
          className="tabular"
        >
          {centralText}
        </text>
        <text
          x={geometry.lowLabelX}
          y={51}
          textAnchor={geometry.lowLabelAnchor}
          fill="var(--ink-muted)"
          fontSize={10}
          className="tabular"
        >
          {lowText}
        </text>
        <text
          x={geometry.highLabelX}
          y={51}
          textAnchor={geometry.highLabelAnchor}
          fill="var(--ink-muted)"
          fontSize={10}
          className="tabular"
        >
          {highText}
        </text>
      </svg>
    </div>
  );
}
