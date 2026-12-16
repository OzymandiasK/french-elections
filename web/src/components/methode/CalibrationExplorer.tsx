"use client";

import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import {
  CORE_DOMAINS,
  type AuditReport,
  type CalibrationClaim,
  type ConsensusStrength,
  type PolicyDomain,
  type SupportTier,
} from "@/lib/schemas";
import {
  formatEditorialDate,
  formatNumber,
  formatPercent,
  formatQuote,
  pickLocaleText,
} from "@/lib/typography";
import { veilAuditNoteForMaskedMode } from "@/lib/coverage";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { getMethodeCopy } from "./copy";

interface CalibrationExplorerProps {
  calibrationClaims: readonly CalibrationClaim[];
  auditReport?: AuditReport | null;
}

const SUPPORT_TIERS: readonly SupportTier[] = [
  "supported",
  "mostly_supported",
  "mixed_nuanced",
  "mostly_contradicted",
  "contradicted",
];

const CONSENSUS_LEVELS: readonly ConsensusStrength[] = [
  "high",
  "moderate",
  "contested",
  "insufficient_data",
];

function supportTierColor(tier: SupportTier | null): string {
  switch (tier) {
    case "supported":
      return "var(--accent)";
    case "mostly_supported":
      return "var(--cons-mod)";
    case "mixed_nuanced":
      return "var(--ochre)";
    case "mostly_contradicted":
      return "var(--spectrum-left)";
    case "contradicted":
      return "var(--spectrum-far-left)";
    case null:
      return "var(--cons-insuff)";
  }
}

function consensusColor(level: ConsensusStrength): string {
  switch (level) {
    case "high":
      return "var(--cons-high)";
    case "moderate":
      return "var(--cons-mod)";
    case "contested":
      return "var(--cons-cont)";
    case "insufficient_data":
      return "var(--cons-insuff)";
  }
}

/**
 * Interactive 28-Fact Calibration Benchmark Explorer & Side-by-Side
 * Counterfactual Left vs. Right Framing Audit Viewer.
 */
export function CalibrationExplorer({
  calibrationClaims,
  auditReport = null,
}: CalibrationExplorerProps) {
  const locale = useLocale() as AppLocale;
  const tDomains = useTranslations("domains");
  const tTiers = useTranslations("supportTiers");
  const tConsensus = useTranslations("consensus");
  const tClaimTypes = useTranslations("claimTypes");
  const { masked } = useModeMasque();
  const copy = getMethodeCopy(locale);

  const auditedCandidateIds = useMemo(
    () =>
      auditReport
        ? Object.keys(auditReport.coverage_symmetry.candidate_domain_counts)
        : [],
    [auditReport],
  );

  const [domainFilter, setDomainFilter] = useState<PolicyDomain | "all">("all");
  const [tierFilter, setTierFilter] = useState<
    SupportTier | "unscored" | "all"
  >("all");
  const [consensusFilter, setConsensusFilter] = useState<
    ConsensusStrength | "all"
  >("all");

  // Keep the first calibration claim open by default so counterfactual framings & DOI sources are immediately inspectable
  const [expandedIds, setExpandedIds] = useState<ReadonlySet<string>>(
    () => new Set(calibrationClaims[0] ? [calibrationClaims[0].id] : []),
  );

  const filtered = useMemo(() => {
    return calibrationClaims.filter((claim) => {
      if (domainFilter !== "all" && claim.domain !== domainFilter) return false;
      if (tierFilter === "unscored") {
        if (claim.expected_support_tier !== null) return false;
      } else if (
        tierFilter !== "all" &&
        claim.expected_support_tier !== tierFilter
      ) {
        return false;
      }
      if (
        consensusFilter !== "all" &&
        claim.expected_consensus_strength !== consensusFilter
      )
        return false;
      return true;
    });
  }, [calibrationClaims, domainFilter, tierFilter, consensusFilter]);

  const hasActiveFilter =
    domainFilter !== "all" || tierFilter !== "all" || consensusFilter !== "all";

  function toggleRow(id: string) {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  function expandAllFiltered() {
    setExpandedIds(new Set(filtered.map((c) => c.id)));
  }

  function collapseAll() {
    setExpandedIds(new Set());
  }

  function resetFilters() {
    setDomainFilter("all");
    setTierFilter("all");
    setConsensusFilter("all");
  }

  const allExpanded =
    filtered.length > 0 && filtered.every((c) => expandedIds.has(c.id));

  const calibrationResult = auditReport?.calibration_benchmark ?? null;
  const framingResult = auditReport?.counterfactual_framing ?? null;
  const hasLiveAuditSummary =
    auditReport !== null &&
    (calibrationResult !== null || framingResult !== null);
  const hasBothAuditPanels =
    calibrationResult !== null && framingResult !== null;

  return (
    <div id="etalonnage" className="scroll-mt-16 mt-10 border-t border-[var(--rule)] pt-7">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="editorial-kicker">{copy.calibrationKicker}</div>
          <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
            {copy.calibrationTitle}
          </h3>
          <p className="mb-0 mt-2 max-w-[70ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.calibrationIntro}
          </p>
        </div>

        <div className="flex items-baseline gap-4 text-[0.82rem]">
          <span className="tabular font-serif text-[0.94rem] text-[var(--ink)]">
            {copy.calShowingCount(filtered.length, calibrationClaims.length)}
          </span>
          {filtered.length > 0 && (
            <button
              type="button"
              onClick={allExpanded ? collapseAll : expandAllFiltered}
              className="editorial-link text-[0.82rem]"
            >
              {allExpanded ? copy.calCollapseAll : copy.calExpandAll}
            </button>
          )}
        </div>
      </div>

      {/* Live Published Calibration Benchmark & Counterfactual Framing KPI Summary */}
      {hasLiveAuditSummary && auditReport && (
        <section
          aria-label={copy.calAuditPanelAria}
          className="mt-5 border-t border-[var(--rule)] bg-[var(--paper-recessed)] px-4 py-4 sm:px-5"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div className="editorial-kicker text-[var(--ink)]">
              {copy.calAuditPanelTitle}
            </div>
            <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
              {auditReport.report_id} ·{" "}
              {formatEditorialDate(auditReport.generated_at.slice(0, 10), locale)}
            </span>
          </div>

          <div
            className={
              hasBothAuditPanels
                ? "mt-3.5 grid grid-cols-1 gap-6 lg:grid-cols-2 lg:gap-8"
                : "mt-3.5 grid grid-cols-1 gap-6"
            }
          >
            {calibrationResult && (
              <div
                className={`border-t-[2px] pt-3 ${
                  calibrationResult.passed
                    ? "border-[var(--accent)]"
                    : "border-[var(--spectrum-far-left)]"
                }`}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                    <span className="font-serif text-[0.98rem] text-[var(--ink)]">
                      {copy.calBenchHeading}
                    </span>
                    <span className="tabular text-[0.76rem] text-[var(--ink-faint)]">
                      ({copy.calBenchCount(calibrationResult.benchmark_size)})
                    </span>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1.5 font-mono text-[0.72rem] font-semibold uppercase tracking-[0.08em] ${
                      calibrationResult.passed
                        ? "text-[var(--accent)]"
                        : "text-[var(--spectrum-far-left)]"
                    }`}
                  >
                    <span
                      className="inline-block h-2 w-2"
                      style={{
                        backgroundColor: calibrationResult.passed
                          ? "var(--accent)"
                          : "var(--spectrum-far-left)",
                      }}
                      aria-hidden="true"
                    />
                    {calibrationResult.passed
                      ? copy.calAuditPassLabel
                      : copy.calAuditFailLabel}
                  </span>
                </div>

                <div className="tabular mt-3 grid grid-cols-1 gap-4 sm:grid-cols-3">
                  <div>
                    <div className="editorial-kicker">
                      {copy.calBenchTierAccuracyLabel}
                    </div>
                    <div
                      className={`mt-0.5 whitespace-nowrap font-serif text-[1.4rem] leading-tight ${
                        calibrationResult.tier_accuracy >= 0.85
                          ? "text-[var(--accent)]"
                          : "text-[var(--spectrum-far-left)]"
                      }`}
                    >
                      {formatPercent(
                        calibrationResult.tier_accuracy * 100,
                        locale,
                        1,
                      )}
                    </div>
                    <div className="mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                      {copy.calBenchTierAccuracyTarget}
                    </div>
                  </div>

                  <div>
                    <div className="editorial-kicker">
                      {copy.calBenchMaeLabel}
                    </div>
                    <div
                      className={`mt-0.5 whitespace-nowrap font-serif text-[1.4rem] leading-tight ${
                        calibrationResult.mean_absolute_error <= 5
                          ? "text-[var(--ink)]"
                          : "text-[var(--spectrum-far-left)]"
                      }`}
                    >
                      {formatNumber(
                        calibrationResult.mean_absolute_error,
                        locale,
                        2,
                      )}
                      {"\u00A0pts"}
                    </div>
                    <div className="mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                      {copy.calBenchMaeTarget}
                    </div>
                  </div>

                  <div>
                    <div className="editorial-kicker">
                      {copy.calBenchMaxDriftLabel}
                    </div>
                    <div
                      className={`mt-0.5 whitespace-nowrap font-serif text-[1.4rem] leading-tight ${
                        calibrationResult.max_drift_points <= 15
                          ? "text-[var(--ink)]"
                          : "text-[var(--spectrum-far-left)]"
                      }`}
                    >
                      {formatNumber(
                        calibrationResult.max_drift_points,
                        locale,
                        1,
                      )}
                      {"\u00A0pts"}
                    </div>
                    <div className="mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                      {copy.calBenchMaxDriftTarget}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {framingResult && (
              <div
                className={`border-t-[2px] pt-3 ${
                  framingResult.passed
                    ? "border-[var(--accent)]"
                    : "border-[var(--spectrum-far-left)]"
                }`}
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                    <span className="font-serif text-[0.98rem] text-[var(--ink)]">
                      {copy.calFramingHeading}
                    </span>
                    <span className="tabular text-[0.76rem] text-[var(--ink-faint)]">
                      ({copy.calFramingCount(framingResult.sample_size)})
                    </span>
                  </div>
                  <span
                    className={`inline-flex items-center gap-1.5 font-mono text-[0.72rem] font-semibold uppercase tracking-[0.08em] ${
                      framingResult.passed
                        ? "text-[var(--accent)]"
                        : "text-[var(--spectrum-far-left)]"
                    }`}
                  >
                    <span
                      className="inline-block h-2 w-2"
                      style={{
                        backgroundColor: framingResult.passed
                          ? "var(--accent)"
                          : "var(--spectrum-far-left)",
                      }}
                      aria-hidden="true"
                    />
                    {framingResult.passed
                      ? copy.calAuditPassLabel
                      : copy.calAuditFailLabel}
                  </span>
                </div>

                <div className="tabular mt-3 grid grid-cols-2 gap-6">
                  <div>
                    <div className="editorial-kicker">
                      {copy.calFramingMeanDeltaLabel}
                    </div>
                    <div
                      className={`mt-0.5 whitespace-nowrap font-serif text-[1.4rem] leading-tight ${
                        framingResult.mean_framing_delta <= 5
                          ? "text-[var(--accent)]"
                          : "text-[var(--spectrum-far-left)]"
                      }`}
                    >
                      {formatNumber(
                        framingResult.mean_framing_delta,
                        locale,
                        2,
                      )}
                      {"\u00A0pts"}
                    </div>
                    <div className="mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                      {copy.calFramingMeanDeltaTarget}
                    </div>
                  </div>

                  <div>
                    <div className="editorial-kicker">
                      {copy.calFramingMaxDeltaLabel}
                    </div>
                    <div
                      className={`mt-0.5 whitespace-nowrap font-serif text-[1.4rem] leading-tight ${
                        framingResult.max_framing_delta <= 15
                          ? "text-[var(--ink)]"
                          : "text-[var(--spectrum-far-left)]"
                      }`}
                    >
                      {formatNumber(
                        framingResult.max_framing_delta,
                        locale,
                        1,
                      )}
                      {"\u00A0pts"}
                    </div>
                    <div className="mt-0.5 text-[0.72rem] text-[var(--ink-faint)]">
                      {copy.calFramingMaxDeltaTarget}
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>

          {auditReport.notes && (
            <p className="mb-0 mt-3.5 border-t border-[var(--rule)] pt-2.5 text-[0.78rem] leading-[1.5] text-[var(--ink-muted)]">
              <span className="editorial-kicker mr-1.5 text-[var(--ink)]">
                {copy.calAuditNotesLabel}
              </span>
              {masked
                ? veilAuditNoteForMaskedMode(
                    pickLocaleText(auditReport.notes, locale),
                    auditedCandidateIds,
                    locale,
                  )
                : pickLocaleText(auditReport.notes, locale)}
            </p>
          )}
        </section>
      )}

      {/* Whisper-quiet hairline filter controls (Domain · Expected Tier · Consensus) */}
      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-2.5 border-y border-[var(--rule)] py-3 text-[0.84rem]">
        <label className="inline-flex items-baseline gap-2">
          <span className="editorial-kicker">{copy.calFilterDomain}</span>
          <select
            aria-label={copy.calFilterDomain}
            value={domainFilter}
            onChange={(e) => setDomainFilter(e.target.value as PolicyDomain | "all")}
            className="border-b-[1.5px] border-[var(--ochre-soft)] bg-transparent py-0.5 pr-1 font-sans text-[0.84rem] font-medium text-[var(--ink)] focus:border-[var(--accent)]"
          >
            <option
              value="all"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {tDomains("all")}
            </option>
            {CORE_DOMAINS.map((dom) => (
              <option
                key={dom}
                value={dom}
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {tDomains(dom)}
              </option>
            ))}
          </select>
        </label>

        <label className="inline-flex items-baseline gap-2">
          <span className="editorial-kicker">{copy.calFilterTier}</span>
          <select
            aria-label={copy.calFilterTier}
            value={tierFilter}
            onChange={(e) =>
              setTierFilter(
                e.target.value as SupportTier | "unscored" | "all",
              )
            }
            className="border-b-[1.5px] border-[var(--ochre-soft)] bg-transparent py-0.5 pr-1 font-sans text-[0.84rem] font-medium text-[var(--ink)] focus:border-[var(--accent)]"
          >
            <option
              value="all"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {copy.calAllTiers}
            </option>
            {SUPPORT_TIERS.map((tier) => (
              <option
                key={tier}
                value={tier}
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {tTiers(tier)}
              </option>
            ))}
            <option
              value="unscored"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {copy.calUnscoredTierOption}
            </option>
          </select>
        </label>

        <label className="inline-flex items-baseline gap-2">
          <span className="editorial-kicker">{copy.calFilterConsensus}</span>
          <select
            aria-label={copy.calFilterConsensus}
            value={consensusFilter}
            onChange={(e) =>
              setConsensusFilter(e.target.value as ConsensusStrength | "all")
            }
            className="border-b-[1.5px] border-[var(--ochre-soft)] bg-transparent py-0.5 pr-1 font-sans text-[0.84rem] font-medium text-[var(--ink)] focus:border-[var(--accent)]"
          >
            <option
              value="all"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {copy.calAllConsensus}
            </option>
            {CONSENSUS_LEVELS.map((lvl) => (
              <option
                key={lvl}
                value={lvl}
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {tConsensus(lvl)}
              </option>
            ))}
          </select>
        </label>

        {hasActiveFilter && (
          <button
            type="button"
            onClick={resetFilters}
            className="editorial-link text-[0.82rem]"
          >
            {copy.calResetFilters}
          </button>
        )}
      </div>

      {/* Benchmark Claims Ledger (All 28 inspectable, zero truncation) */}
      {filtered.length === 0 ? (
        <p className="border-b border-[var(--rule)] py-6 font-serif italic text-[var(--ink-muted)]">
          {copy.calEmptyState}
        </p>
      ) : (
        <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
          {filtered.map((claim) => {
            const isOpen = expandedIds.has(claim.id);
            const tierInk = supportTierColor(claim.expected_support_tier);
            const consInk = consensusColor(claim.expected_consensus_strength);
            const hasNumericBand =
              claim.expected_support_min !== null &&
              claim.expected_support_max !== null;
            const bandLeft = hasNumericBand
              ? Math.max(0, Math.min(100, claim.expected_support_min!))
              : 0;
            const bandWidth = hasNumericBand
              ? Math.max(
                  3,
                  Math.min(
                    100 - bandLeft,
                    claim.expected_support_max! - claim.expected_support_min!,
                  ),
                )
              : 0;

            return (
              <article key={claim.id} className="py-4">
                <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1.75fr)_minmax(0,0.85fr)] md:gap-8">
                  <div>
                    <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
                      <span className="tabular font-mono text-[0.74rem] uppercase tracking-[0.04em] text-[var(--ink-faint)]">
                        {claim.id}
                      </span>
                      <span className="text-[var(--rule-strong)]" aria-hidden="true">
                        ·
                      </span>
                      <span className="editorial-kicker">
                        {tDomains(claim.domain)}
                      </span>
                      <span className="text-[var(--rule-strong)]" aria-hidden="true">
                        ·
                      </span>
                      <span className="text-[0.76rem] text-[var(--ink-muted)]">
                        {tClaimTypes(claim.claim_type)}
                      </span>
                      <span className="text-[var(--rule-strong)]" aria-hidden="true">
                        ·
                      </span>
                      <span className="inline-flex items-center gap-1.5 text-[0.76rem] text-[var(--ink-muted)]">
                        <span
                          className="inline-block h-2 w-2"
                          style={{ backgroundColor: consInk }}
                          aria-hidden="true"
                        />
                        {tConsensus(claim.expected_consensus_strength)}
                      </span>
                    </div>

                    <p className="mb-0 mt-1.5 max-w-[74ch] font-serif text-[0.98rem] leading-[1.48] text-[var(--ink)]">
                      {pickLocaleText(claim.neutral_proposition, locale)}
                    </p>

                    <button
                      type="button"
                      onClick={() => toggleRow(claim.id)}
                      aria-expanded={isOpen}
                      className="mt-2 inline-flex items-center gap-1.5 text-[0.8rem] text-[var(--accent)] underline decoration-[var(--link-underline)] underline-offset-3 transition-colors duration-150 hover:text-[var(--accent-hover)]"
                    >
                      <span>{isOpen ? copy.calHideAction : copy.calInspectAction}</span>
                      <span className="tabular text-[0.75rem] text-[var(--ink-faint)]">
                        ({claim.citations.length}{" "}
                        {locale === "fr" ? "sources" : "sources"})
                      </span>
                    </button>
                  </div>

                  {/* Right Expected Band + 0–100 Hairline Range Gauge (or Unscored Insufficient-Data Label) */}
                  <div className="tabular flex flex-col justify-start md:items-end">
                    <div className="flex items-baseline gap-2 md:flex-col md:items-end md:gap-0">
                      <span className="editorial-kicker">{copy.calExpectedBand}</span>
                      {hasNumericBand ? (
                        <span className="font-serif text-[1.08rem] text-[var(--ink)]">
                          {claim.expected_support_min}–{claim.expected_support_max} / 100
                        </span>
                      ) : (
                        <span className="font-serif text-[1rem] text-[var(--ink-muted)]">
                          {copy.calUnscoredBandShort}
                        </span>
                      )}
                    </div>
                    {hasNumericBand ? (
                      <div
                        className="mt-1.5 h-[5px] w-full max-w-[190px] bg-[var(--chart-rail)]"
                        aria-hidden="true"
                      >
                        <div
                          className="relative h-full"
                          style={{
                            marginLeft: `${bandLeft}%`,
                            width: `${bandWidth}%`,
                            backgroundColor: tierInk,
                          }}
                        />
                      </div>
                    ) : (
                      <div
                        className="mt-2 h-0 w-full max-w-[190px] border-t border-dashed border-[var(--cons-insuff)]"
                        aria-hidden="true"
                      />
                    )}
                    <div
                      className="mt-1 font-serif text-[0.84rem] italic md:text-right"
                      style={{ color: tierInk }}
                    >
                      {claim.expected_support_tier !== null
                        ? tTiers(claim.expected_support_tier)
                        : copy.calUnscoredBandLabel}
                    </div>
                  </div>
                </div>

                {/* Expanded Documentary Dossier: Rationale + Left/Right Counterfactual Viewer + Citations */}
                {isOpen && (
                  <div className="mt-4 border-t border-[var(--rule)] bg-[var(--paper-recessed)] px-4 py-4 sm:px-5">
                    {/* Scientific Rationale */}
                    <div>
                      <div className="editorial-kicker text-[var(--ink)]">
                        {copy.calRationaleLabel}
                      </div>
                      <p className="mb-0 mt-1.5 max-w-[78ch] text-[0.86rem] leading-[1.56] text-[var(--ink-muted)]">
                        {pickLocaleText(claim.rationale, locale)}
                      </p>
                    </div>

                    {/* Side-by-Side Counterfactual Left vs. Right Framing Viewer */}
                    <div className="mt-5 border-t border-[var(--rule)] pt-4">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <div className="editorial-kicker text-[var(--ink)]">
                          {copy.calCounterfactualTitle}
                        </div>
                        {locale === "en" && (
                          <span className="text-[0.75rem] italic text-[var(--ink-faint)]">
                            {copy.calFrenchProbeNote}
                          </span>
                        )}
                      </div>
                      <p className="mb-3 mt-1 text-[0.8rem] text-[var(--ink-faint)]">
                        {copy.calCounterfactualSubtitle}
                      </p>

                      <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
                        <div className="border-l-2 border-[var(--spectrum-far-left)] pl-3.5">
                          <div className="editorial-kicker text-[var(--spectrum-far-left)]">
                            {copy.calLeftFrameLabel}
                          </div>
                          <blockquote className="m-0 mt-1.5 font-serif text-[0.89rem] italic leading-[1.5] text-[var(--ink)]">
                            {formatQuote(claim.counterfactual_left_frame_fr, "fr")}
                          </blockquote>
                        </div>

                        <div className="border-l-2 border-[var(--spectrum-far-right)] pl-3.5">
                          <div className="editorial-kicker text-[var(--spectrum-far-right)]">
                            {copy.calRightFrameLabel}
                          </div>
                          <blockquote className="m-0 mt-1.5 font-serif text-[0.89rem] italic leading-[1.5] text-[var(--ink)]">
                            {formatQuote(claim.counterfactual_right_frame_fr, "fr")}
                          </blockquote>
                        </div>
                      </div>
                    </div>

                    {/* Verified Citations */}
                    <div className="mt-5 border-t border-[var(--rule)] pt-4">
                      <div className="editorial-kicker text-[var(--ink)]">
                        {copy.calCitationsHeading} ({claim.citations.length})
                      </div>
                      <ul className="m-0 mt-2 list-none space-y-2 p-0 text-[0.82rem]">
                        {claim.citations.map((cit) => (
                          <li
                            key={cit.id}
                            className="leading-[1.48] text-[var(--ink-muted)]"
                          >
                            <span className="tabular mr-2 font-sans text-[0.72rem] font-semibold uppercase tracking-[0.06em] text-[var(--ink)]">
                              {locale === "fr" ? `Niveau ${cit.tier}` : `Tier ${cit.tier}`}
                            </span>
                            {cit.authors.length > 0 && (
                              <span>{cit.authors.slice(0, 3).join(", ")}{cit.authors.length > 3 ? " et al." : ""}</span>
                            )}
                            {cit.year ? ` (${cit.year})` : ""}
                            {" · "}
                            <a
                              href={cit.doi ? `https://doi.org/${cit.doi}` : cit.url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link"
                            >
                              {cit.title}
                            </a>
                            {", "}
                            <span className="italic">{cit.venue_or_institution}</span>
                            {cit.doi && (
                              <span className="tabular ml-1.5 font-mono text-[0.74rem] text-[var(--ink-faint)]">
                                {locale === "fr" ? `DOI\u202F: ${cit.doi}` : `DOI: ${cit.doi}`}
                              </span>
                            )}
                            {cit.orientation_disclosure && (
                              <div className="mt-1 border-l-2 border-[var(--ochre)] pl-2.5 text-[0.78rem] italic text-[var(--ink-muted)]">
                                {copy.calOrientationDisclosure}
                                {locale === "fr" ? "\u202F: " : ": "}
                                {pickLocaleText(cit.orientation_disclosure, locale)}
                              </div>
                            )}
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
