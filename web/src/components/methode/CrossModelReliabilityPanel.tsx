"use client";

import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { AuditReport } from "@/lib/schemas";
import { formatEditorialDate, formatNumber, formatPercent } from "@/lib/typography";
import { getMethodeCopy } from "./copy";

export interface BlindBatchMetadata {
  batchId: string;
  createdAt: string;
  propositionCount: number;
  geminiScoredCount: number;
  geminiEvaluatedAt: string | null;
  claudeScoredCount: number;
}

interface CrossModelReliabilityPanelProps {
  auditReport: AuditReport | null;
  batchMeta: BlindBatchMetadata;
}

/**
 * Cross-Model Inter-Rater Reliability (Krippendorff’s α) Panel.
 * Displays live AuditReport metrics when reconciled, or the transparent
 * pre-reconciliation Batch 001 status — never fabricating reliability numbers.
 */
export function CrossModelReliabilityPanel({
  auditReport,
  batchMeta,
}: CrossModelReliabilityPanelProps) {
  const locale = useLocale() as AppLocale;
  const copy = getMethodeCopy(locale);

  const irr = auditReport?.inter_rater_reliability ?? null;
  const hasLiveAlpha = irr !== null && irr.paired_claim_count > 0;
  const observedAlpha = hasLiveAlpha ? irr.krippendorff_alpha : null;

  // Map alpha in [0, 1] to SVG X coordinate [24, 536]
  const xOf = (val: number) => 24 + Math.max(0, Math.min(1, val)) * 512;

  return (
    <div className="mt-10 border-t border-[var(--rule)] pt-7">
      <div className="editorial-kicker">{copy.irrKicker}</div>
      <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
        {copy.irrTitle}
      </h3>
      <p className="mb-6 mt-2 max-w-[66ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
        {copy.irrIntro}
      </p>

      {/* Threshold benchmarks strip */}
      <div className="grid grid-cols-1 gap-6 border-y border-[var(--rule)] py-4 sm:grid-cols-3">
        <div>
          <div className="editorial-kicker">{copy.irrTargetLabel}</div>
          <div className="tabular mt-0.5 font-serif text-[1.45rem] text-[var(--accent)]">
            α ≥ {formatNumber(0.8, locale, 2)}
          </div>
        </div>
        <div>
          <div className="editorial-kicker">{copy.irrFloorLabel}</div>
          <div className="tabular mt-0.5 font-serif text-[1.45rem] text-[var(--ink)]">
            α ≥ {formatNumber(0.67, locale, 2)}
          </div>
        </div>
        <div>
          <div className="editorial-kicker">{copy.irrEscalationLabel}</div>
          <div className="tabular mt-0.5 font-serif text-[1.45rem] text-[var(--ink)]">
            |ΔS| &gt; 15 pts
          </div>
        </div>
      </div>

      {/* Calibrated Krippendorff α Scale SVG */}
      <div className="mt-5">
        <svg
          viewBox="0 0 560 72"
          className="block w-full max-w-[620px]"
          role="img"
          aria-label={copy.irrScaleCaption}
        >
          {/* Base rail [0, 1] */}
          <rect
            x={24}
            y={26}
            width={512}
            height={8}
            fill="var(--chart-rail)"
          />
          {/* Floor-to-target band [0.67, 0.80] */}
          <rect
            x={xOf(0.67)}
            y={26}
            width={xOf(0.8) - xOf(0.67)}
            height={8}
            fill="var(--ochre)"
            fillOpacity={0.34}
          />
          {/* Target reliable zone [0.80, 1.00] */}
          <rect
            x={xOf(0.8)}
            y={26}
            width={xOf(1) - xOf(0.8)}
            height={8}
            fill="var(--accent)"
            fillOpacity={0.28}
          />

          {/* Reference vertical ticks */}
          {[0, 0.5, 0.67, 0.8, 1].map((tick) => {
            const tx = xOf(tick);
            const isTarget = tick === 0.8;
            const isFloor = tick === 0.67;
            return (
              <g key={tick}>
                <line
                  x1={tx}
                  x2={tx}
                  y1={isTarget || isFloor ? 18 : 24}
                  y2={42}
                  stroke={
                    isTarget
                      ? "var(--accent)"
                      : isFloor
                        ? "var(--ochre)"
                        : "var(--rule-strong)"
                  }
                  strokeWidth={isTarget || isFloor ? 1.5 : 1}
                />
                <text
                  x={tx}
                  y={58}
                  textAnchor="middle"
                  className="tabular font-sans text-[10.5px]"
                  fill={isTarget ? "var(--accent)" : "var(--chart-tick-ink)"}
                  fontWeight={isTarget || isFloor ? 600 : 400}
                >
                  {formatNumber(tick, locale, 2)}
                </text>
              </g>
            );
          })}

          {/* Observed marker if AuditReport has live paired ratings */}
          {observedAlpha !== null && (
            <g>
              <line
                x1={xOf(observedAlpha)}
                x2={xOf(observedAlpha)}
                y1={10}
                y2={40}
                stroke="var(--ink)"
                strokeWidth={2}
              />
              <circle
                cx={xOf(observedAlpha)}
                cy={30}
                r={5.5}
                fill="var(--accent)"
                stroke="var(--surface-canvas)"
                strokeWidth={1.5}
              />
            </g>
          )}
        </svg>
        <div className="text-[0.76rem] text-[var(--ink-faint)]">
          {copy.irrScaleCaption}
        </div>
      </div>

      {/* Live Metrics OR Honest Pre-Reconciliation Batch 001 Ledger */}
      {hasLiveAlpha && auditReport ? (
        <div className="mt-6 grid grid-cols-2 gap-x-8 gap-y-5 border-t border-[var(--rule)] pt-5 md:grid-cols-4">
          <div className="border-t-[2px] border-[var(--accent)] pt-2">
            <div className="editorial-kicker">{copy.irrLiveAlphaLabel}</div>
            <div className="tabular font-serif text-[1.75rem] text-[var(--ink)]">
              {formatNumber(irr.krippendorff_alpha, locale, 3)}
            </div>
          </div>
          <div className="border-t border-[var(--rule-axis)] pt-2">
            <div className="editorial-kicker">{copy.irrPairedCountLabel}</div>
            <div className="tabular font-serif text-[1.75rem] text-[var(--ink)]">
              {irr.paired_claim_count}
            </div>
          </div>
          <div className="border-t border-[var(--rule-axis)] pt-2">
            <div className="editorial-kicker">{copy.irrMeanDeltaLabel}</div>
            <div className="tabular font-serif text-[1.75rem] text-[var(--ink)]">
              {formatNumber(irr.mean_abs_delta, locale, 1)} pts
            </div>
          </div>
          <div className="border-t border-[var(--rule-axis)] pt-2">
            <div className="editorial-kicker">{copy.irrEscalationRateLabel}</div>
            <div className="tabular font-serif text-[1.75rem] text-[var(--ink)]">
              {formatPercent(irr.escalation_rate * 100, locale, 1)}
            </div>
          </div>
          <div>
            <div className="editorial-kicker">{copy.irrCitationGateLabel}</div>
            <div className="tabular mt-0.5 text-[0.94rem] font-medium text-[var(--ink)]">
              {formatPercent(auditReport.citation_gate_pass_rate * 100, locale, 1)}
            </div>
          </div>
          <div>
            <div className="editorial-kicker">{copy.irrBilingualParityLabel}</div>
            <div className="tabular mt-0.5 text-[0.94rem] font-medium text-[var(--ink)]">
              {formatPercent(auditReport.bilingual_parity_pass_rate * 100, locale, 1)}
            </div>
          </div>
          <div>
            <div className="editorial-kicker">{copy.irrTypographyIssuesLabel}</div>
            <div className="tabular mt-0.5 text-[0.94rem] font-medium text-[var(--ink)]">
              {auditReport.french_typography_issue_count}
            </div>
          </div>
        </div>
      ) : (
        <div className="mt-6 grid grid-cols-1 gap-8 border-t border-[var(--rule)] pt-5 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
          <div className="border-l-2 border-[var(--ochre)] pl-4">
            <div className="font-serif text-[1.12rem] italic text-[var(--ink)]">
              {copy.irrPendingHeadline}
            </div>
            <p className="mb-0 mt-2 max-w-[60ch] text-[0.85rem] leading-[1.54] text-[var(--ink-muted)]">
              {copy.irrPendingBody}
            </p>
          </div>

          <dl className="tabular m-0 divide-y divide-[var(--rule)] border-y border-[var(--rule)] text-[0.83rem]">
            <div className="flex items-baseline justify-between gap-4 py-2">
              <dt className="text-[var(--ink-muted)]">{copy.irrBatchIdLabel}</dt>
              <dd className="m-0 font-mono text-[0.78rem] text-[var(--ink)]">
                {batchMeta.batchId}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 py-2">
              <dt className="text-[var(--ink-muted)]">{copy.irrBatchCreatedLabel}</dt>
              <dd className="m-0 text-[var(--ink)]">
                {formatEditorialDate(batchMeta.createdAt.slice(0, 10), locale)}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 py-2">
              <dt className="text-[var(--ink-muted)]">{copy.irrPropositionsLabel}</dt>
              <dd className="m-0 font-medium text-[var(--ink)]">
                {batchMeta.propositionCount}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 py-2">
              <dt className="text-[var(--ink-muted)]">{copy.irrGeminiPassLabel}</dt>
              <dd className="m-0 font-medium text-[var(--accent)]">
                {batchMeta.geminiScoredCount} / {batchMeta.propositionCount} ·{" "}
                {copy.irrDoneLabel}
              </dd>
            </div>
            <div className="flex items-baseline justify-between gap-4 py-2">
              <dt className="text-[var(--ink-muted)]">{copy.irrClaudePassLabel}</dt>
              <dd className="m-0 font-serif italic text-[var(--ink-muted)]">
                {batchMeta.claudeScoredCount} / {batchMeta.propositionCount} ·{" "}
                {copy.irrQueuedLabel}
              </dd>
            </div>
          </dl>
        </div>
      )}
    </div>
  );
}
