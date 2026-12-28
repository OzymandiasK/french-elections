"use client";

import { useLayoutEffect, useRef, useState } from "react";
import type { AppLocale } from "@/i18n/routing";
import {
  formatPilotVeracityLabel,
  isPilotVeracitySample,
} from "@/lib/coverage";
import { intervalAppliesToScore } from "@/lib/veracity-uncertainty";
import { mineralSpectrum } from "@/lib/math";
import { formatCoord, formatPercent } from "@/lib/typography";
import { useTheme } from "@/components/layout/ThemeContext";
import { VeracityUncertainty } from "@/components/veracity/VeracityUncertainty";
import type { CompassCopy } from "./copy";
import type { PlottedCandidateNode } from "./types";
import styles from "./compass.module.css";

export interface TooltipAnchorRect {
  left: number;
  right: number;
  top: number;
  bottom: number;
  width: number;
  height: number;
}

interface CompassTooltipProps {
  entry: PlottedCandidateNode;
  anchorRect: TooltipAnchorRect;
  isGliding: boolean;
  masked: boolean;
  locale: AppLocale;
  copy: CompassCopy;
  maskedCandidateLabel: string;
  maskedPartyLabel: string;
  hasActiveClaimLens: boolean;
  singleAxisNote: string | null;
}

/**
 * Viewport-clamped floating editorial index-card tooltip anchored beside the
 * hovered portrait medallion with 0ms subsequent hover glide and zero identity
 * leakage in Mode Masqué.
 */
export function CompassTooltip({
  entry,
  anchorRect,
  isGliding,
  masked,
  locale,
  copy,
  maskedCandidateLabel,
  maskedPartyLabel,
  hasActiveClaimLens,
  singleAxisNote,
}: CompassTooltipProps) {
  const ref = useRef<HTMLDivElement | null>(null);
  const { theme } = useTheme();
  const [coords, setCoords] = useState<{ left: number; top: number } | null>(
    null,
  );

  const hasVeracityScore =
    entry.veracity.weighted_score != null && entry.veracity.support_tier != null;
  const isPilotVeracity =
    hasVeracityScore && isPilotVeracitySample(entry.veracity.scored_claim_count);
  // The interval is for all claims only. A lens filter changes the score on screen.
  const showsInterval = intervalAppliesToScore(
    entry.cand.veracityUncertainty,
    entry.veracity.weighted_score,
    entry.veracity.scored_claim_count,
  );

  useLayoutEffect(() => {
    const el = ref.current;
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const pad = 12;
    const ttW = el?.offsetWidth || 294;
    const ttH = el?.offsetHeight || 228;

    const preferRight = anchorRect.right + 14 + ttW <= vw - pad;
    const preferLeft = anchorRect.left - 14 - ttW >= pad;

    let left: number;
    let top: number;

    if (preferRight) {
      left = anchorRect.right + 14;
      top = anchorRect.top + anchorRect.height * 0.5 - ttH * 0.5;
    } else if (preferLeft) {
      left = anchorRect.left - 14 - ttW;
      top = anchorRect.top + anchorRect.height * 0.5 - ttH * 0.5;
    } else {
      left = anchorRect.left + anchorRect.width * 0.5 - ttW * 0.5;
      top =
        anchorRect.top - ttH - 14 >= 50
          ? anchorRect.top - ttH - 14
          : anchorRect.bottom + 14;
    }

    left = Math.max(pad, Math.min(vw - ttW - pad, left));
    top = Math.max(50, Math.min(vh - ttH - pad, top));

    setCoords({ left: Math.round(left), top: Math.round(top) });
  }, [
    anchorRect,
    entry.cand.id,
    masked,
    entry.isPartialCoverage,
    isPilotVeracity,
    showsInterval,
  ]);

  const bd = entry.veracity.by_consensus_strength;
  const high = bd.high ?? 0;
  const mod = bd.moderate ?? 0;
  const cont = bd.contested ?? 0;
  const insuff = bd.insufficient_data ?? 0;
  const evaluatedTotal = high + mod + cont + insuff;

  const statusText =
    !masked && entry.isArchived ? copy.statusBadge[entry.cand.status] : null;

  const borderTopColor = masked
    ? "var(--masked-ring)"
    : mineralSpectrum(entry.x, theme);

  return (
    <div
      ref={ref}
      role="tooltip"
      className={`${styles.candidateTooltip} ${
        isGliding ? styles.candidateTooltipGliding : ""
      } hidden md:block`}
      style={{
        borderTopColor,
        opacity: coords ? 1 : 0,
        transform: coords
          ? `translate3d(${coords.left}px, ${coords.top}px, 0) scale(1)`
          : "translate3d(-9999px, -9999px, 0) scale(0.96)",
      }}
    >
      {/* Header: Name & Party (veiled in Mode Masqué) */}
      <div className="flex items-baseline justify-between gap-2 border-b border-[var(--rule)] pb-2">
        <div className="min-w-0">
          <p className="m-0 font-serif text-[1.13rem] font-medium leading-[1.18] text-[var(--ink)]">
            {masked ? maskedCandidateLabel : entry.cand.name}
          </p>
          <p className="m-0 mt-0.5 truncate text-[0.76rem] text-[var(--ink-muted)]">
            {masked ? maskedPartyLabel : entry.cand.party}
          </p>
        </div>
        {statusText && (
          <span className="shrink-0 font-serif text-[0.73rem] italic text-[var(--ink-faint)]">
            {statusText}
          </span>
        )}
      </div>

      {/* Primary Metrics: Weighted Veracity & Recency-Weighted Polling */}
      <div className="grid grid-cols-[1.35fr_0.85fr] gap-3 border-b border-[var(--rule)] py-2">
        <div className="min-w-0">
          <div className="mb-0.5 text-[0.68rem] uppercase tracking-[0.04em] text-[var(--ink-faint)]">
            {copy.tooltip.veracityLabel}
          </div>
          {hasVeracityScore ? (
            <>
              <div className="flex items-baseline gap-1.5">
                <span className="tabular font-serif text-[1.48rem] font-medium leading-[1.06] text-[var(--ink)]">
                  {formatPercent(entry.veracity.weighted_score!, locale, 0)}
                </span>
                <span className="tabular text-[0.72rem] text-[var(--ink-faint)]">
                  ({copy.tooltip.claimsCount(entry.veracity.scored_claim_count)})
                </span>
              </div>
              <div className="mt-0.5 font-serif text-[0.82rem] italic text-[var(--accent)]">
                {copy.supportTierLabels[entry.veracity.support_tier!]}
              </div>
              {isPilotVeracity && (
                <div className="tabular mt-0.5 text-[0.68rem] italic text-[var(--ink-faint)]">
                  {formatPilotVeracityLabel(
                    entry.veracity.scored_claim_count,
                    locale,
                  )}
                </div>
              )}
              <VeracityUncertainty
                uncertainty={entry.cand.veracityUncertainty}
                veracity={entry.veracity}
                locale={locale}
                variant="compact"
              />
            </>
          ) : (
            <>
              <div className="font-serif text-[0.88rem] italic leading-[1.28] text-[var(--ink)]">
                {copy.tooltip.auditPending}
              </div>
              <div className="tabular mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                {entry.filteredClaims.length > 0
                  ? copy.tooltip.extractedPending(entry.filteredClaims.length)
                  : hasActiveClaimLens && entry.cand.extractedClaimsCount > 0
                    ? copy.tooltip.noClaimsInFilter
                    : copy.tooltip.outsideBatchZero}
              </div>
            </>
          )}
        </div>

        <div className="border-l border-[var(--rule)] pl-2.5">
          <div className="mb-0.5 text-[0.68rem] uppercase tracking-[0.04em] text-[var(--ink-faint)]">
            {copy.tooltip.pollingLabel}
          </div>
          {entry.untestedInWindow ? (
            <div className="font-serif text-[0.86rem] italic leading-[1.3] text-[var(--ink-faint)]">
              {copy.untestedShort}
            </div>
          ) : (
            <>
              <div className="tabular font-serif text-[1.32rem] font-medium leading-[1.12] text-[var(--ink)]">
                {formatPercent(entry.snapshotPolling.weightedPct, locale)}
              </div>
              <div className="tabular mt-0.5 text-[0.7rem] text-[var(--ink-faint)]">
                {copy.wavesShort(entry.snapshotPolling.waveCount)}
              </div>
            </>
          )}
        </div>
      </div>

      {/* 4-Part Scientific Consensus Bar (live automatically once evaluated claims land) */}
      <div className="border-b border-[var(--rule)] py-2">
        <div className="mb-1 flex items-baseline justify-between text-[0.69rem] text-[var(--ink-faint)]">
          <span>{copy.tooltip.consensusHeading}</span>
          <span className="tabular">
            {evaluatedTotal > 0
              ? `${entry.veracity.scored_claim_count}/${evaluatedTotal}`
              : `${entry.filteredClaims.length}/${entry.cand.extractedClaimsCount}`}
          </span>
        </div>

        {evaluatedTotal > 0 ? (
          <>
            <div className={styles.consensusBar} aria-hidden="true">
              {high > 0 && (
                <span
                  className={styles.consensusSeg}
                  style={{
                    width: `${(high / evaluatedTotal) * 100}%`,
                    background: "var(--cons-high)",
                  }}
                />
              )}
              {mod > 0 && (
                <span
                  className={styles.consensusSeg}
                  style={{
                    width: `${(mod / evaluatedTotal) * 100}%`,
                    background: "var(--cons-mod)",
                  }}
                />
              )}
              {cont > 0 && (
                <span
                  className={styles.consensusSeg}
                  style={{
                    width: `${(cont / evaluatedTotal) * 100}%`,
                    background: "var(--cons-cont)",
                  }}
                />
              )}
              {insuff > 0 && (
                <span
                  className={styles.consensusSeg}
                  style={{
                    width: `${(insuff / evaluatedTotal) * 100}%`,
                    background: "var(--cons-insuff)",
                  }}
                />
              )}
            </div>
            <div className="tabular mt-1 flex justify-between gap-1 text-[0.67rem] text-[var(--ink-faint)]">
              <span>
                {copy.tooltip.consensusHigh} {high}
              </span>
              <span>
                {copy.tooltip.consensusMod} {mod}
              </span>
              <span>
                {copy.tooltip.consensusCont} {cont}
              </span>
              <span>
                {copy.tooltip.consensusInsuff} {insuff}
              </span>
            </div>
          </>
        ) : (
          <div
            className="h-[3px] w-full bg-[var(--cons-insuff)] opacity-70"
            aria-hidden="true"
          />
        )}
      </div>

      {/* Footer: Exact Coordinates & Action Cue */}
      <div className="tabular flex items-center justify-between gap-2 pt-1.5 text-[0.72rem] text-[var(--ink-faint)]">
        <span>
          X {formatCoord(entry.x, locale)} · Y {formatCoord(entry.y, locale)}
          {entry.isIndicativeCoord && !masked
            ? ` · ${copy.tooltip.indicativeRefBadge}`
            : ""}
        </span>
        <span className="font-medium text-[var(--accent)]">
          {copy.tooltip.inspectCta}
        </span>
      </div>

      {entry.isPartialCoverage && (
        <div className="tabular mt-1.5 border-l-[1.5px] border-[var(--ochre)] pl-2 font-serif text-[0.74rem] italic leading-[1.34] text-[var(--ink-muted)]">
          {copy.tooltip.partialCoverage(
            entry.cand.codedStanceCount,
            entry.cand.stanceItemsTotal,
          )}
        </div>
      )}

      {singleAxisNote && (
        <div className="mt-1 text-[0.67rem] italic text-[var(--ink-faint)]">
          {singleAxisNote}
        </div>
      )}
    </div>
  );
}
