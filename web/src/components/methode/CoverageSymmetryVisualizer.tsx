"use client";

import { useMemo, useState } from "react";
import * as d3 from "d3";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedClaim, HydratedQuizItem } from "@/lib/data";
import {
  CORE_DOMAINS,
  type AuditReport,
  type PolicyDomain,
} from "@/lib/schemas";
import { formatEditorialDate, formatNumber } from "@/lib/typography";
import { partitionSymmetryGaps } from "@/lib/coverage";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { getMethodeCopy } from "./copy";
import type { LightweightCandidate } from "./exporters";

type CoverageLayerMode = "combined" | "claims" | "stances";

interface CoverageSymmetryVisualizerProps {
  activeCandidates: readonly LightweightCandidate[];
  quizItems: readonly HydratedQuizItem[];
  claims: readonly HydratedClaim[];
  auditReport?: AuditReport | null;
}

interface HoveredCell {
  candidateId: string;
  candidateLabel: string;
  domain: PolicyDomain;
  stancesCount: number;
  claimsCount: number;
  displayedCount: number;
}

/**
 * Exact TypeScript mirror of `compute_coverage_symmetry` (`1 - Gini`) from
 * `pipeline/src/french_elections/audits.py`.
 */
function computeGiniSymmetryIndex(cellValues: readonly number[]): number {
  const m = cellValues.length;
  if (m === 0) return 0;
  const total = cellValues.reduce((acc, v) => acc + v, 0);
  if (total <= 0) return 0;

  const sorted = [...cellValues].sort((a, b) => a - b);
  let weightedSum = 0;
  for (let i = 0; i < m; i += 1) {
    const weight = 2 * (i + 1) - m - 1;
    weightedSum += weight * (sorted[i] ?? 0);
  }
  const gini = weightedSum / (m * total);
  return Math.max(0, Math.min(1, 1 - gini));
}

/**
 * Calibrated mineral-ink coverage heatmap ramps for Light (Edition I) and Dark
 * (Édition Nuit) modes.
 *
 * Light empty stop matches `--chart-empty-cell` (`#ECEFF2`).
 * Dark stops (`#1E252F` empty -> `#1B3345` -> `#225474` -> `#2A749C`) guarantee
 * monotonically high WCAG AA/AAA text contrast (>= 4.63:1 to 11.75:1) against
 * `--ink` (`#F1F3F5`) across every populated cell without blinding mid-tones.
 */
export const COVERAGE_HEATMAP_RAMPS = {
  light: ["#ECEFF2", "#D7E6EE", "#5E93AE", "#025E8A"] as const,
  dark: ["#1E252F", "#1B3345", "#225474", "#2A749C"] as const,
} as const;

export function CoverageSymmetryVisualizer({
  activeCandidates,
  quizItems,
  claims,
  auditReport = null,
}: CoverageSymmetryVisualizerProps) {
  const locale = useLocale() as AppLocale;
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const { isDark } = useTheme();
  const copy = getMethodeCopy(locale);

  const [layer, setLayer] = useState<CoverageLayerMode>("combined");
  const [hovered, setHovered] = useState<HoveredCell | null>(null);

  const matrix = useMemo(() => {
    const stanceMap = new Map<string, Record<PolicyDomain, number>>();
    const claimMap = new Map<string, Record<PolicyDomain, number>>();

    const emptyDomainRow = (): Record<PolicyDomain, number> => ({
      economy_tax: 0,
      budget_debt: 0,
      energy_climate: 0,
      immigration: 0,
      security_justice: 0,
      education: 0,
      health: 0,
      europe_foreign: 0,
    });

    for (const cand of activeCandidates) {
      stanceMap.set(cand.id, emptyDomainRow());
      claimMap.set(cand.id, emptyDomainRow());
    }

    for (const item of quizItems) {
      for (const pos of item.candidate_positions) {
        if (pos.stance === null) continue;
        const row = stanceMap.get(pos.candidate_id);
        if (row) {
          row[item.domain] += 1;
        }
      }
    }

    for (const claim of claims) {
      const row = claimMap.get(claim.candidateId);
      if (row) {
        row[claim.domain] += 1;
      }
    }

    const rows = activeCandidates.map((cand) => {
      const st = stanceMap.get(cand.id) ?? emptyDomainRow();
      const cl = claimMap.get(cand.id) ?? emptyDomainRow();
      const cells = CORE_DOMAINS.map((dom) => {
        const s = st[dom];
        const c = cl[dom];
        const value = layer === "combined" ? s + c : layer === "claims" ? c : s;
        return { domain: dom, stances: s, claims: c, value };
      });
      const total = cells.reduce((acc, cell) => acc + cell.value, 0);
      return { candidate: cand, cells, total };
    });

    const colTotals: Record<PolicyDomain, number> = emptyDomainRow();
    const allValues: number[] = [];
    let coveredCells = 0;
    let maxCell = 0;

    for (const row of rows) {
      for (const cell of row.cells) {
        colTotals[cell.domain] += cell.value;
        allValues.push(cell.value);
        if (cell.value > 0) coveredCells += 1;
        if (cell.value > maxCell) maxCell = cell.value;
      }
    }

    const rowTotals = rows.map((r) => r.total);
    const minRowTotal = rowTotals.length > 0 ? Math.min(...rowTotals) : 0;
    const maxRowTotal = rowTotals.length > 0 ? Math.max(...rowTotals) : 0;
    const symmetryIndex = computeGiniSymmetryIndex(allValues);
    const grandTotal = allValues.reduce((acc, v) => acc + v, 0);

    return {
      rows,
      colTotals,
      symmetryIndex,
      coveredCells,
      totalCells: allValues.length,
      gapCells: allValues.length - coveredCells,
      minRowTotal,
      maxRowTotal,
      maxCell: Math.max(1, maxCell),
      grandTotal,
    };
  }, [activeCandidates, quizItems, claims, layer]);

  const activeRamp = isDark
    ? COVERAGE_HEATMAP_RAMPS.dark
    : COVERAGE_HEATMAP_RAMPS.light;

  // Calibrated L’Enquête / Édition Nuit mineral ink ramp via d3.scaleLinear (zero neon rainbow)
  const colorScale = useMemo(() => {
    const maxVal = matrix.maxCell;
    return d3
      .scaleLinear<string>()
      .domain([0, 1, Math.max(2, maxVal * 0.55), Math.max(3, maxVal)])
      .range([...activeRamp])
      .clamp(true);
  }, [matrix.maxCell, activeRamp]);

  // SVG geometry
  const labelColW = 148;
  const cellW = 66;
  const cellH = 30;
  const totalColW = 58;
  const padTop = 44;
  const padBottom = 38;
  const svgW = labelColW + CORE_DOMAINS.length * cellW + totalColW + 16;
  const svgH = padTop + matrix.rows.length * cellH + padBottom;

  const getCandidateDisplayName = (cand: LightweightCandidate): string =>
    masked ? tMask("candidateCode", { letter: cand.maskedLetter }) : cand.name;

  const publishedSymmetry = auditReport?.coverage_symmetry ?? null;
  const publishedCandidateCount = publishedSymmetry
    ? Object.keys(publishedSymmetry.candidate_domain_counts).length
    : 0;
  const { blockingGaps, partialProgramNotes } = useMemo(
    () => partitionSymmetryGaps(publishedSymmetry?.gaps ?? []),
    [publishedSymmetry],
  );
  const candidateById = useMemo(
    () => new Map(activeCandidates.map((cand) => [cand.id, cand])),
    [activeCandidates],
  );
  const coveredActiveClaimsCandidates = useMemo(() => {
    const claimCandidateIds = new Set(claims.map((c) => c.candidateId));
    return activeCandidates.filter((cand) => claimCandidateIds.has(cand.id))
      .length;
  }, [activeCandidates, claims]);

  const getModeLabel = (mode: CoverageLayerMode): string => {
    if (mode === "claims") {
      return `${copy.symmetryModes.claims} (${claims.length})`;
    }
    if (mode === "stances") {
      return `${copy.symmetryModes.stances} (${quizItems.length})`;
    }
    return copy.symmetryModes.combined;
  };

  return (
    <div className="border-t border-[var(--rule)] pt-7">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="editorial-kicker">{copy.symmetryKicker}</div>
          <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
            {copy.symmetryTitle}
          </h3>
          <p className="mb-0 mt-2 max-w-[66ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.symmetryIntro}
          </p>
        </div>

        {/* Live Gini-Complement Symmetry KPI */}
        <div className="border-l-2 border-[var(--ochre)] pl-4 md:text-right md:border-l-0 md:border-r-2 md:pl-0 md:pr-4">
          <div className="editorial-kicker">{copy.symmetryIndexLabel}</div>
          <div className="tabular font-serif text-[2.15rem] leading-[1.08] text-[var(--ink)]">
            {formatNumber(matrix.symmetryIndex, locale, 2)}
          </div>
          <div className="text-[0.76rem] text-[var(--ink-faint)]">
            {copy.symmetryFormulaNote}
          </div>
        </div>
      </div>

      {/* Bret Victor inline hairline layer switcher */}
      <div className="lens-line mt-5 flex-wrap">
        <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5 text-[0.84rem]">
          <span className="text-[var(--ink-faint)]">
            {copy.symmetryModeLabel}
          </span>
          {(["combined", "claims", "stances"] as const).map((mode) => (
            <button
              key={mode}
              type="button"
              onClick={() => {
                setLayer(mode);
                setHovered(null);
              }}
              aria-pressed={layer === mode}
              className={
                layer === mode
                  ? "border-b-[1.5px] border-[var(--ochre)] pb-0.5 font-medium text-[var(--ink)]"
                  : "pb-0.5 text-[var(--ink-muted)] transition-colors duration-150 hover:text-[var(--ink)]"
              }
            >
              {getModeLabel(mode)}
            </button>
          ))}
        </div>

        {/* Minimal mineral ink ramp key */}
        <div
          className="flex items-center gap-2 text-[0.75rem] text-[var(--ink-faint)]"
          aria-hidden="true"
        >
          <span>{copy.symmetryLegendLow}</span>
          <div className="flex h-2.5 w-24 overflow-hidden border border-[var(--rule)]">
            <span className="h-full flex-1 bg-[var(--chart-empty-cell)]" />
            <span
              className="h-full flex-1"
              style={{ backgroundColor: activeRamp[1] }}
            />
            <span
              className="h-full flex-1"
              style={{ backgroundColor: activeRamp[2] }}
            />
            <span
              className="h-full flex-1"
              style={{ backgroundColor: activeRamp[3] }}
            />
          </div>
          <span className="tabular">{matrix.maxCell}</span>
        </div>
      </div>

      {masked && (
        <p className="mb-0 mt-2.5 font-serif text-[0.84rem] italic text-[var(--ink-muted)]">
          {copy.symmetryMaskedNotice}
        </p>
      )}

      {/* D3 / SVG Coverage Heatmap Matrix */}
      <figure className="m-0 mt-5">
        <p className="mb-1.5 mt-0 text-[0.73rem] italic text-[var(--ink-faint)] sm:hidden">
          {locale === "fr"
            ? "Faites glisser horizontalement pour explorer toute la matrice →"
            : "Swipe horizontally to inspect the full matrix →"}
        </p>
        <div className="overflow-x-auto pb-2">
          <svg
            viewBox={`0 0 ${svgW} ${svgH}`}
            className="block w-full min-w-[680px] max-w-[820px]"
            role="img"
            aria-label={copy.symmetrySvgAria}
          >
            {/* Column domain headers */}
            {CORE_DOMAINS.map((dom, colIdx) => {
              const x = labelColW + colIdx * cellW + cellW / 2;
              return (
                <text
                  key={dom}
                  x={x}
                  y={26}
                  textAnchor="middle"
                  className="fill-[var(--ink-muted)] font-sans text-[10.5px] font-medium"
                >
                  {copy.symmetryDomainShort[dom] ?? dom}
                </text>
              );
            })}
            <text
              x={labelColW + CORE_DOMAINS.length * cellW + totalColW / 2 + 8}
              y={26}
              textAnchor="middle"
              className="fill-[var(--ink-faint)] font-sans text-[10px] font-semibold uppercase tracking-[0.06em]"
            >
              {copy.symmetryRowTotal}
            </text>

            {/* Top hairline under headers */}
            <line
              x1={0}
              x2={svgW}
              y1={padTop - 8}
              y2={padTop - 8}
              stroke="var(--rule-axis)"
              strokeWidth={1}
            />

            {/* Candidate rows × 8 domain cells */}
            {matrix.rows.map((row, rowIdx) => {
              const y = padTop + rowIdx * cellH;
              const displayName = getCandidateDisplayName(row.candidate);
              const isRowHighlighted = hovered?.candidateId === row.candidate.id;

              return (
                <g key={row.candidate.id}>
                  {/* Candidate label */}
                  <text
                    x={labelColW - 12}
                    y={y + cellH / 2 + 4}
                    textAnchor="end"
                    className={
                      isRowHighlighted
                        ? "fill-[var(--ink)] font-serif text-[12.5px] font-medium"
                        : "fill-[var(--ink)] font-serif text-[12px]"
                    }
                  >
                    {displayName}
                  </text>

                  {/* 8 domain heatmap cells */}
                  {row.cells.map((cell, colIdx) => {
                    const cx = labelColW + colIdx * cellW;
                    const fill =
                      cell.value === 0
                        ? "var(--chart-empty-cell)"
                        : colorScale(cell.value);
                    const isHighDensityCell =
                      cell.value >= Math.max(2, matrix.maxCell * 0.65);
                    const isHovered =
                      hovered?.candidateId === row.candidate.id &&
                      hovered?.domain === cell.domain;
                    const cellTextFill =
                      cell.value === 0
                        ? "var(--chart-tick-ink)"
                        : isDark
                          ? "var(--ink)"
                          : isHighDensityCell
                            ? "var(--paper)"
                            : "var(--ink)";

                    return (
                      <g
                        key={cell.domain}
                        tabIndex={0}
                        role="button"
                        aria-label={
                          locale === "fr"
                            ? `${displayName} · ${tDomains(cell.domain)}\u202F: ${cell.value}`
                            : `${displayName} · ${tDomains(cell.domain)}: ${cell.value}`
                        }
                        className="cursor-pointer outline-none"
                        onMouseEnter={() =>
                          setHovered({
                            candidateId: row.candidate.id,
                            candidateLabel: displayName,
                            domain: cell.domain,
                            stancesCount: cell.stances,
                            claimsCount: cell.claims,
                            displayedCount: cell.value,
                          })
                        }
                        onFocus={() =>
                          setHovered({
                            candidateId: row.candidate.id,
                            candidateLabel: displayName,
                            domain: cell.domain,
                            stancesCount: cell.stances,
                            claimsCount: cell.claims,
                            displayedCount: cell.value,
                          })
                        }
                        onClick={() =>
                          setHovered({
                            candidateId: row.candidate.id,
                            candidateLabel: displayName,
                            domain: cell.domain,
                            stancesCount: cell.stances,
                            claimsCount: cell.claims,
                            displayedCount: cell.value,
                          })
                        }
                      >
                        <rect
                          x={cx + 2}
                          y={y + 2}
                          width={cellW - 4}
                          height={cellH - 4}
                          fill={fill}
                          stroke={
                            isHovered
                              ? "var(--ink)"
                              : cell.value === 0
                                ? "var(--rule)"
                                : "var(--surface-canvas)"
                          }
                          strokeWidth={isHovered ? 1.5 : 1}
                        />
                        <text
                          x={cx + cellW / 2}
                          y={y + cellH / 2 + 4}
                          textAnchor="middle"
                          className="tabular font-sans text-[11px] font-medium pointer-events-none"
                          fill={cellTextFill}
                        >
                          {cell.value}
                        </text>
                      </g>
                    );
                  })}

                  {/* Row total */}
                  <text
                    x={labelColW + CORE_DOMAINS.length * cellW + totalColW / 2 + 8}
                    y={y + cellH / 2 + 4}
                    textAnchor="middle"
                    className="tabular fill-[var(--ink)] font-sans text-[11.5px] font-medium"
                  >
                    {row.total}
                  </text>
                </g>
              );
            })}

            {/* Bottom hairline above domain totals */}
            <line
              x1={0}
              x2={svgW}
              y1={padTop + matrix.rows.length * cellH + 4}
              y2={padTop + matrix.rows.length * cellH + 4}
              stroke="var(--rule-axis)"
              strokeWidth={1}
            />

            {/* Column totals footer */}
            <text
              x={labelColW - 12}
              y={padTop + matrix.rows.length * cellH + 24}
              textAnchor="end"
              className="fill-[var(--ink-faint)] font-sans text-[10.5px] font-semibold uppercase tracking-[0.05em]"
            >
              {copy.symmetryColTotal}
            </text>
            {CORE_DOMAINS.map((dom, colIdx) => (
              <text
                key={dom}
                x={labelColW + colIdx * cellW + cellW / 2}
                y={padTop + matrix.rows.length * cellH + 24}
                textAnchor="middle"
                className="tabular fill-[var(--ink)] font-sans text-[11.5px] font-medium"
              >
                {matrix.colTotals[dom]}
              </text>
            ))}
            <text
              x={labelColW + CORE_DOMAINS.length * cellW + totalColW / 2 + 8}
              y={padTop + matrix.rows.length * cellH + 24}
              textAnchor="middle"
              className="tabular fill-[var(--accent)] font-sans text-[12px] font-semibold"
            >
              {matrix.grandTotal}
            </text>
          </svg>
        </div>

        {/* Live Hover Specimen Strip + Summary Metrics */}
        <figcaption className="mt-3 grid grid-cols-1 gap-4 border-t border-[var(--rule)] pt-3.5 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div className="min-h-[38px] text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
            {hovered ? (
              <div>
                <strong className="font-serif text-[0.94rem] font-medium text-[var(--ink)]">
                  {hovered.candidateLabel}
                </strong>
                {" · "}
                <span className="text-[var(--ink)]">
                  {tDomains(hovered.domain)}
                </span>
                <span className="tabular ml-2 text-[var(--accent)]">
                  {locale === "fr"
                    ? `${hovered.stancesCount} positions codées · ${hovered.claimsCount} affirmations extraites`
                    : `${hovered.stancesCount} coded stances · ${hovered.claimsCount} extracted claims`}
                </span>
              </div>
            ) : (
              <span>{copy.symmetryHoverPrompt}</span>
            )}
            <p className="mb-0 mt-1 text-[0.79rem] text-[var(--ink-faint)]">
              {layer === "claims"
                ? copy.symmetryClaimsCohortNote(
                    claims.length,
                    coveredActiveClaimsCandidates,
                    activeCandidates.length,
                  )
                : copy.symmetryActiveCohortNote(
                    activeCandidates.length,
                    matrix.totalCells,
                  )}
            </p>
          </div>

          <div className="tabular grid grid-cols-3 gap-4 border-t border-[var(--rule)] pt-3 text-[0.8rem] md:border-l md:border-t-0 md:pl-5 md:pt-0">
            <div>
              <div className="editorial-kicker">{copy.symmetryCellsCoveredLabel}</div>
              <div className="mt-0.5 font-serif text-[1.12rem] text-[var(--ink)]">
                {matrix.coveredCells} / {matrix.totalCells}
              </div>
            </div>
            <div>
              <div className="editorial-kicker">{copy.symmetryGapCountLabel}</div>
              <div className="mt-0.5 font-serif text-[1.12rem] text-[var(--ink)]">
                {matrix.gapCells}
              </div>
            </div>
            <div>
              <div className="editorial-kicker">{copy.symmetryMinMaxLabel}</div>
              <div className="mt-0.5 font-serif text-[1.12rem] text-[var(--ink)]">
                {matrix.minRowTotal} / {matrix.maxRowTotal}
              </div>
            </div>
          </div>
        </figcaption>

        {/* Published AuditReport Coverage Symmetry Ledger (live once audit_report.json lands) */}
        {publishedSymmetry && auditReport && (
          <div className="mt-4 border-t border-[var(--rule)] bg-[var(--paper-recessed)] px-4 py-3.5">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <div className="editorial-kicker text-[var(--ink)]">
                {copy.symmetryAuditStripTitle}
              </div>
              <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
                {auditReport.report_id} ·{" "}
                {formatEditorialDate(auditReport.generated_at.slice(0, 10), locale)}{" "}
                · {publishedCandidateCount}{" "}
                {locale === "fr" ? "candidats" : "contenders"} ·{" "}
                {auditReport.total_claims}{" "}
                {locale === "fr" ? "affirmations" : "claims"}
              </span>
            </div>

            <div
              className={`tabular mt-2.5 grid grid-cols-2 gap-4 text-[0.82rem] ${
                partialProgramNotes.length > 0 ? "sm:grid-cols-4" : "sm:grid-cols-3"
              }`}
            >
              <div>
                <div className="editorial-kicker">
                  {copy.symmetryAuditIndexLabel}
                </div>
                <div className="mt-0.5 font-serif text-[1.25rem] text-[var(--accent)]">
                  {formatNumber(publishedSymmetry.symmetry_index, locale, 3)}
                </div>
              </div>
              <div>
                <div className="editorial-kicker">
                  {copy.symmetryAuditMinMaxLabel}
                </div>
                <div className="mt-0.5 font-serif text-[1.25rem] text-[var(--ink)]">
                  {publishedSymmetry.min_claims_per_candidate} /{" "}
                  {publishedSymmetry.max_claims_per_candidate}
                </div>
              </div>
              <div>
                <div className="editorial-kicker">
                  {copy.symmetryAuditGapsLabel}
                </div>
                <div
                  data-testid="symmetry-blocking-gaps-count"
                  className={`mt-0.5 font-serif text-[1.25rem] ${
                    blockingGaps.length === 0
                      ? "text-[var(--accent)]"
                      : "text-[var(--ink)]"
                  }`}
                >
                  {blockingGaps.length}
                </div>
              </div>
              {partialProgramNotes.length > 0 && (
                <div>
                  <div className="editorial-kicker">
                    {copy.symmetryAuditPartialProgramLabel}
                  </div>
                  <div
                    data-testid="symmetry-partial-program-count"
                    className="mt-0.5 font-serif text-[1.25rem] text-[var(--ink)]"
                  >
                    {partialProgramNotes.length}
                  </div>
                </div>
              )}
            </div>

            {blockingGaps.length > 0 && masked && (
              <p className="mb-0 mt-2 text-[0.75rem] italic text-[var(--ink-faint)]">
                {copy.symmetryAuditGapsMaskedNote(blockingGaps.length)}
              </p>
            )}

            {partialProgramNotes.length > 0 && (
              <div
                data-testid="symmetry-partial-program-caveats"
                className="mt-3 border-l-[1.5px] border-[var(--ochre)] pl-3 text-[0.77rem] leading-[1.48] text-[var(--ink-muted)]"
              >
                <div className="font-medium text-[var(--ink)]">
                  {copy.symmetryAuditPartialProgramHeading(
                    partialProgramNotes.length,
                  )}
                </div>
                <ul className="mb-0 mt-1 list-none space-y-1 p-0">
                  {partialProgramNotes.map((note, idx) => {
                    const matchedCandidate = candidateById.get(note.candidateId);
                    const candidateLabel = masked
                      ? matchedCandidate
                        ? tMask("candidateCode", {
                            letter: matchedCandidate.maskedLetter,
                          })
                        : copy.symmetryAuditPartialProgramFallbackLabel
                      : (matchedCandidate?.name ?? note.candidateId);
                    const undocLabels = note.undocumentedDomains.map((dom) =>
                      tDomains(dom),
                    );
                    return (
                      <li key={masked ? `partial-${idx}` : note.raw}>
                        {copy.symmetryAuditPartialProgramEntry(
                          candidateLabel,
                          note.documentedCount,
                          note.totalDomains,
                          undocLabels,
                        )}
                      </li>
                    );
                  })}
                </ul>
                <p className="mb-0 mt-1 font-serif text-[0.75rem] italic text-[var(--ink-faint)]">
                  {copy.symmetryAuditPartialProgramExplain}
                </p>
              </div>
            )}
          </div>
        )}
      </figure>
    </div>
  );
}
