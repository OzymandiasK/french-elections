"use client";

import { useEffect, useRef, useState } from "react";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import {
  formatPilotVeracityLabel,
  isPilotVeracitySample,
} from "@/lib/coverage";
import type { HydratedClaim } from "@/lib/data";
import { mineralSpectrum } from "@/lib/math";
import type { PolicyDomain } from "@/lib/schemas";
import { formatClaimScorePercent, formatModelScore } from "@/lib/veracity-uncertainty";
import { isUnscoredNormative, normativeClaimText } from "@/lib/claim-status";
import {
  formatCoord,
  formatEditorialDate,
  formatNumber,
  formatPercent,
  formatQuote,
  pickLocaleText,
} from "@/lib/typography";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { VeracityUncertainty } from "@/components/veracity/VeracityUncertainty";
import type { CompassCopy } from "./copy";
import { parseYouTubeSource, type TimelineSnapshot } from "./timeline";
import type { PlottedCandidateNode } from "./types";
import { YouTubeFacade } from "./YouTubeFacade";
import styles from "./compass.module.css";

interface ClaimSheetProps {
  entry: PlottedCandidateNode | null;
  masked: boolean;
  locale: AppLocale;
  copy: CompassCopy;
  maskedCandidateLabel: string;
  maskedPartyLabel: string;
  unmaskCta: string;
  snapshot: TimelineSnapshot;
  isLatestSnapshot: boolean;
  windowDays: number;
  selectedDomain: PolicyDomain | "all";
  activeLensSummary: string[];
  onClearFilters: () => void;
  onUnmask: () => void;
  onClose: (restoreFocus: boolean) => void;
}

function ExhibitItem({
  claim,
  masked,
  locale,
  copy,
}: {
  claim: HydratedClaim;
  masked: boolean;
  locale: AppLocale;
  copy: CompassCopy;
}) {
  const [expanded, setExpanded] = useState(false);

  const ytParsed = !masked
    ? parseYouTubeSource(
        claim.sourceUrl,
        claim.youtubeVideoId,
        claim.youtubeTimestampSeconds,
      )
    : null;

  const verbatimText =
    locale === "en" ? claim.verbatimQuoteEn : claim.verbatimQuoteFr;
  const evaluation = claim.evaluation;

  return (
    <article className="border-t border-[var(--rule)] py-4 first:border-t-0 first:pt-1">
      {/* Metadata kicker */}
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 text-[0.74rem] text-[var(--ink-faint)]">
        <span className="font-medium text-[var(--ink-muted)]">
          {copy.domainShort[claim.domain]} ·{" "}
          {copy.sourceTypeLabels[claim.sourceType]}
        </span>
        <span className="tabular">
          {copy.claimTypeLabels[claim.claimType]} ·{" "}
          {formatEditorialDate(claim.statementDate, locale)}
        </span>
      </div>

      {/* Verbatim Quote & Direct Source (strictly veiled in Mode Masqué) */}
      {!masked ? (
        <div className="mb-3">
          <div className="editorial-kicker mb-1.5">
            {copy.sheet.verbatimLabel}
          </div>
          <blockquote className={styles.exhibitQuote}>
            {formatQuote(verbatimText, locale)}
          </blockquote>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-3 gap-y-1 pl-4 text-[0.77rem] text-[var(--ink-faint)]">
            {claim.sourceOutlet && <span>{claim.sourceOutlet}</span>}
            <a
              href={claim.sourceUrl}
              target="_blank"
              rel="noopener noreferrer"
              className="editorial-link"
            >
              {copy.sheet.sourceLinkLabel} ↗
            </a>
            {claim.archiveUrl && (
              <a
                href={claim.archiveUrl}
                target="_blank"
                rel="noopener noreferrer"
                className="editorial-link"
              >
                {copy.sheet.archiveLinkLabel} ↗
              </a>
            )}
          </div>

          {ytParsed && (
            <YouTubeFacade
              parsed={ytParsed}
              title={pickLocaleText(claim.neutralProposition, locale)}
              copy={copy.sheet.youtube}
            />
          )}
        </div>
      ) : (
        <p className="mb-2.5 mt-0 font-serif text-[0.83rem] italic text-[var(--ink-faint)]">
          {copy.sheet.maskedQuoteNotice}
        </p>
      )}

      {/* Blind-Verified Neutral Proposition (always safe in Mode Masqué) */}
      <div className="mb-2.5">
        <div className="editorial-kicker mb-1">
          {copy.sheet.neutralPropLabel}
        </div>
        <p className="m-0 font-serif text-[0.96rem] leading-[1.52] text-[var(--ink)]">
          {pickLocaleText(claim.neutralProposition, locale)}
        </p>
      </div>

      {/* Layer-2 Evaluation & Verified Citations (auto-renders once processed/claims.json lands) */}
      {evaluation ? (
        <div className="mt-3 border-t border-[var(--rule)] pt-3">
          <div className="grid grid-cols-2 gap-3">
            <div>
              <div className="text-[0.68rem] uppercase tracking-[0.04em] text-[var(--ink-faint)]">
                {copy.sheet.empiricalSupportLabel}
              </div>
              <div className="tabular font-serif text-[1.28rem] font-medium text-[var(--ink)]">
                {evaluation.empirical_support_score != null
                  ? formatClaimScorePercent(evaluation.empirical_support_score, locale)
                  : "–"}
              </div>
              {evaluation.support_tier && (
                <div className="font-serif text-[0.8rem] italic text-[var(--accent)]">
                  {copy.supportTierLabels[evaluation.support_tier]}
                </div>
              )}
            </div>

            <div className="border-l border-[var(--rule)] pl-3">
              <div className="text-[0.68rem] uppercase tracking-[0.04em] text-[var(--ink-faint)]">
                {copy.sheet.consensusStrengthLabel}
              </div>
              <div className="mt-0.5 text-[0.86rem] font-medium text-[var(--ink)]">
                {copy.consensusLabels[evaluation.consensus_strength]}
              </div>
              {evaluation.cross_model_scores && (
                <div className="tabular mt-0.5 text-[0.73rem] text-[var(--ink-faint)]">
                  {copy.sheet.crossModelLabel}
                  {locale === "fr" ? "\u202F: " : ": "}
                  {formatModelScore(evaluation.cross_model_scores.gemini_score, locale)}{" "}
                  /{" "}
                  {formatModelScore(evaluation.cross_model_scores.claude_score, locale)}
                  {evaluation.cross_model_scores.reconciliation_triggered && (
                    <span className="mt-0.5 block text-[0.7rem] font-medium text-[var(--ochre)]">
                      {copy.sheet.reconciliationEscalatedBadge}
                    </span>
                  )}
                </div>
              )}
            </div>
          </div>

          <p className="mb-2 mt-2.5 text-[0.85rem] leading-[1.5] text-[var(--ink-muted)]">
            {pickLocaleText(evaluation.synthesis, locale)}
          </p>

          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            aria-expanded={expanded}
            className="editorial-link text-[0.8rem]"
          >
            {expanded ? copy.sheet.hideAnalysisCta : copy.sheet.showAnalysisCta}
          </button>

          {expanded && (
            <div className="mt-3 space-y-3 border-l-2 border-[var(--rule-axis)] pl-3.5 text-[0.83rem] leading-[1.5] text-[var(--ink-muted)]">
              <div>
                <div className="editorial-kicker mb-1 text-[var(--ink)]">
                  {copy.sheet.steelmanLabel}
                </div>
                <p className="m-0">
                  {pickLocaleText(evaluation.steelman, locale)}
                </p>
              </div>
              <div>
                <div className="editorial-kicker mb-1 text-[var(--ink)]">
                  {copy.sheet.counterEvidenceLabel}
                </div>
                <p className="m-0">
                  {pickLocaleText(evaluation.counter_evidence, locale)}
                </p>
              </div>
              {evaluation.cross_model_scores?.reconciliation_notes && (
                <div className="border-t border-[var(--rule)] pt-2.5">
                  <div className="editorial-kicker mb-1 text-[var(--ochre)]">
                    {copy.sheet.reconciliationNotesLabel}
                  </div>
                  <p className="m-0 text-[0.8rem]">
                    {pickLocaleText(
                      evaluation.cross_model_scores.reconciliation_notes,
                      locale,
                    )}
                  </p>
                </div>
              )}
              {evaluation.schools_of_thought.length > 0 && (
                <div className="border-t border-[var(--rule)] pt-2.5">
                  <div className="editorial-kicker mb-1.5 text-[var(--ink)]">
                    {copy.sheet.schoolsHeading}
                  </div>
                  <div className="divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
                    {evaluation.schools_of_thought.map((school, idx) => (
                      <div key={school.id ?? idx} className="py-2">
                        <div className="font-serif text-[0.9rem] font-medium text-[var(--ink)]">
                          {pickLocaleText(school.label, locale)}
                        </div>
                        <p className="mb-0 mt-1 text-[0.79rem] leading-[1.45]">
                          <strong className="font-medium text-[var(--ink)]">
                            {copy.sheet.schoolAssumptionsLabel}
                            {locale === "fr" ? "\u202F: " : ": "}
                          </strong>
                          {pickLocaleText(school.core_assumptions, locale)}
                        </p>
                        <p className="mb-0 mt-1 text-[0.79rem] leading-[1.45]">
                          <strong className="font-medium text-[var(--ink)]">
                            {copy.sheet.schoolEstimateLabel}
                            {locale === "fr" ? "\u202F: " : ": "}
                          </strong>
                          {pickLocaleText(
                            school.empirical_estimate_summary,
                            locale,
                          )}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}

          {claim.citations.length > 0 && (
            <div className="mt-3 border-t border-[var(--rule)] pt-2.5">
              <div className="editorial-kicker mb-1.5">
                {copy.sheet.citationsHeading}
              </div>
              <ul className="m-0 list-none space-y-1.5 p-0 text-[0.8rem] text-[var(--ink-muted)]">
                {claim.citations.map((cit) => (
                  <li key={cit.id}>
                    <a
                      href={cit.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="editorial-link font-serif text-[0.9rem]"
                    >
                      {cit.title} ↗
                    </a>
                    <div className="text-[0.73rem] text-[var(--ink-faint)]">
                      {cit.venue_or_institution}
                      {cit.year ? ` (${cit.year})` : ""} ·{" "}
                      {copy.sheet.tierLabels[cit.tier]}
                      {cit.doi ? ` · DOI ${cit.doi}` : ""}
                      {cit.archive_url && (
                        <>
                          {" · "}
                          <a
                            href={cit.archive_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="editorial-link"
                          >
                            {copy.sheet.archiveLinkLabel} ↗
                          </a>
                        </>
                      )}
                    </div>
                    {cit.tier === 4 && cit.orientation_disclosure && (
                      <div className="mt-0.5 text-[0.73rem] italic text-[var(--ink-faint)]">
                        {copy.sheet.tier4DisclosurePrefix}{" "}
                        {pickLocaleText(cit.orientation_disclosure, locale)}
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ) : (
        <p className="m-0 border-l border-[var(--ochre)] pl-2.5 font-serif text-[0.82rem] italic text-[var(--ink-faint)]">
          {isUnscoredNormative(claim)
            ? normativeClaimText(locale).body
            : copy.sheet.auditInProgressExhibit}
        </p>
      )}
    </article>
  );
}

/**
 * Apple-curve (`--ease-sheet`) Mediapart-style documentary claim sheet drawer.
 * Completely unmounts when closed so zero candidate names, parties, URLs,
 * or quotes ever linger in hidden DOM.
 */
export function ClaimSheet({
  entry,
  masked,
  locale,
  copy,
  maskedCandidateLabel,
  maskedPartyLabel,
  unmaskCta,
  snapshot,
  isLatestSnapshot,
  windowDays,
  selectedDomain,
  activeLensSummary,
  onClearFilters,
  onUnmask,
  onClose,
}: ClaimSheetProps) {
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const [entered, setEntered] = useState(false);

  const entryId = entry?.cand.id ?? null;

  useEffect(() => {
    if (!entryId) {
      setEntered(false);
      return;
    }
    let raf2 = 0;
    const raf1 = requestAnimationFrame(() => {
      raf2 = requestAnimationFrame(() => {
        setEntered(true);
        closeBtnRef.current?.focus();
      });
    });
    return () => {
      cancelAnimationFrame(raf1);
      if (raf2) cancelAnimationFrame(raf2);
    };
  }, [entryId]);

  if (!entry) return null;

  const { cand, veracity, snapshotPolling } = entry;
  const bd = veracity.by_consensus_strength;
  const high = bd.high ?? 0;
  const mod = bd.moderate ?? 0;
  const cont = bd.contested ?? 0;
  const insuff = bd.insufficient_data ?? 0;
  const evaluatedTotal = high + mod + cont + insuff;
  const hasVeracityScore =
    veracity.weighted_score != null && veracity.support_tier != null;
  const isPilotVeracity =
    hasVeracityScore && isPilotVeracitySample(veracity.scored_claim_count);

  const sortedClaims = [...entry.filteredClaims].sort((a, b) =>
    b.statementDate.localeCompare(a.statementDate),
  );
  const snapshotLabel = locale === "en" ? snapshot.labelEn : snapshot.labelFr;

  return (
    <>
      <div
        className={`${styles.sheetBackdrop} ${
          entered ? styles.sheetBackdropOpen : ""
        }`}
        onClick={() => onClose(true)}
        aria-hidden="true"
      />
      <aside
        role="dialog"
        aria-modal="true"
        aria-labelledby="sheet-cand-heading"
        className={`${styles.claimSheet} ${entered ? styles.claimSheetOpen : ""}`}
        style={{
          backgroundColor: masked ? "var(--paper-masked)" : "var(--paper)",
        }}
      >
        {/* Top bar */}
        <div className="flex items-center justify-between border-b border-[var(--rule)] px-6 py-4">
          <span className="editorial-kicker inline-flex items-center gap-2 text-[var(--ink-muted)]">
            <span
              aria-hidden="true"
              className="inline-block h-[2px] w-3.5 bg-[var(--ochre)]"
            />
            {copy.sheet.kicker}
          </span>
          <button
            ref={closeBtnRef}
            type="button"
            onClick={() => onClose(true)}
            aria-label={copy.sheet.closeAria}
            className={styles.sheetClose}
          >
            ×
          </button>
        </div>

        <div className="flex-1 px-6 py-5">
          {/* Identity Header */}
          <div className="flex items-center gap-4 border-b border-[var(--rule)] pb-4">
            <CandidatePortrait
              candidateName={cand.name}
              maskedLetter={cand.maskedLetter}
              portraitPlateUrl={cand.portraitPlateUrl}
              blindSealUrl={cand.blindSealUrl}
              ringColor={entry.ringColor}
              ringColorDark={
                cand.hasCoordinates && selectedDomain === "all"
                  ? cand.ringColorDark
                  : mineralSpectrum(entry.x, "dark")
              }
              size={64}
              dashedRing={entry.isArchived || entry.isPartialCoverage}
            />
            <div className="min-w-0">
              <h2
                id="sheet-cand-heading"
                className="m-0 font-serif text-[1.6rem] font-normal leading-[1.12] text-[var(--ink)]"
              >
                {masked ? maskedCandidateLabel : cand.name}
              </h2>
              <p className="m-0 mt-1 text-[0.86rem] text-[var(--ink-muted)]">
                {masked ? maskedPartyLabel : cand.party}
              </p>
              {!masked && entry.isArchived && (
                <p className="m-0 mt-1 font-serif text-[0.82rem] italic text-[var(--ink-faint)]">
                  {copy.statusBadge[cand.status]}
                </p>
              )}
              {!masked && !entry.isArchived && (
                <p className="m-0 mt-1 text-[0.78rem] leading-[1.38] text-[var(--ink-faint)]">
                  {pickLocaleText(cand.currentRole, locale)}
                </p>
              )}
            </div>
          </div>

          {/* 3-Column Metrics Strip */}
          <div className="grid grid-cols-2 gap-3.5 border-b border-[var(--rule)] py-4 sm:grid-cols-3">
            <div>
              <div className="text-[0.68rem] uppercase tracking-[0.05em] text-[var(--ink-faint)]">
                {copy.tooltip.pollingLabel}
              </div>
              <div className="tabular font-serif text-[1.36rem] font-medium text-[var(--ink)]">
                {entry.untestedInWindow
                  ? "–"
                  : formatPercent(snapshotPolling.weightedPct, locale)}
              </div>
              <div className="tabular mt-0.5 text-[0.73rem] text-[var(--ink-muted)]">
                {snapshotLabel}
              </div>
            </div>

            <div>
              <div className="text-[0.68rem] uppercase tracking-[0.05em] text-[var(--ink-faint)]">
                X / Y
              </div>
              <div className="tabular font-serif text-[1.12rem] font-medium text-[var(--ink)]">
                {formatCoord(entry.x, locale)} / {formatCoord(entry.y, locale)}
              </div>
              <div className="mt-0.5 text-[0.73rem] text-[var(--ink-muted)]">
                {selectedDomain !== "all"
                  ? copy.domainShort[selectedDomain]
                  : entry.isIndicativeCoord && !masked
                    ? copy.tooltip.indicativeRefBadge
                    : copy.domainShort.all}
              </div>
            </div>

            <div className="col-span-2 sm:col-span-1">
              <div className="text-[0.68rem] uppercase tracking-[0.05em] text-[var(--ink-faint)]">
                {copy.sheet.veracityHeading}
              </div>
              {hasVeracityScore ? (
                <>
                  <div className="flex flex-wrap items-baseline gap-1.5">
                    <span className="tabular font-serif text-[1.36rem] font-medium text-[var(--ink)]">
                      {formatPercent(veracity.weighted_score!, locale, 0)}
                    </span>
                    <span className="tabular text-[0.72rem] text-[var(--ink-faint)]">
                      ({copy.tooltip.claimsCount(veracity.scored_claim_count)})
                    </span>
                  </div>
                  <div className="mt-0.5 font-serif text-[0.76rem] italic text-[var(--accent)]">
                    {copy.supportTierLabels[veracity.support_tier!]}
                  </div>
                  {isPilotVeracity && (
                    <div className="tabular mt-0.5 text-[0.7rem] italic text-[var(--ink-faint)]">
                      {formatPilotVeracityLabel(
                        veracity.scored_claim_count,
                        locale,
                      )}
                    </div>
                  )}
                  <VeracityUncertainty
                    uncertainty={cand.veracityUncertainty}
                    veracity={veracity}
                    locale={locale}
                    variant="compact"
                  />
                </>
              ) : (
                <div className="mt-0.5 font-serif text-[0.9rem] italic leading-[1.3] text-[var(--ink-muted)]">
                  {copy.tooltip.auditPending}
                </div>
              )}
            </div>
          </div>

          {/* 4-Part Consensus Breakdown Bar (visible as soon as evaluated claims exist) */}
          {evaluatedTotal > 0 && (
            <div className="border-b border-[var(--rule)] py-4">
              <h3 className="editorial-kicker mb-2">
                {copy.sheet.consensusHeading}
              </h3>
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
              <div className="tabular mt-1.5 flex justify-between gap-2 text-[0.74rem] text-[var(--ink-muted)]">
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
            </div>
          )}

          {/* Documentary Claim Exhibits (Layer 1 & 2) */}
          <div className="border-b border-[var(--rule)] py-4">
            <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
              <h3 className="editorial-kicker m-0">
                {copy.sheet.exhibitsHeading}
              </h3>
              <span className="tabular text-[0.75rem] text-[var(--ink-faint)]">
                {copy.sheet.exhibitsCount(
                  sortedClaims.length,
                  cand.extractedClaimsCount,
                )}
              </span>
            </div>

            {activeLensSummary.length > 0 && (
              <div className="mb-3 flex flex-wrap items-baseline justify-between gap-2 border-l-2 border-[var(--ochre)] pl-2.5 text-[0.78rem] text-[var(--ink-muted)]">
                <span>
                  <span className="font-serif italic text-[var(--ink-faint)]">
                    {copy.sheet.activeFiltersLabel}
                  </span>{" "}
                  {activeLensSummary.join(" · ")}
                </span>
                <button
                  type="button"
                  onClick={onClearFilters}
                  className="editorial-link text-[0.76rem]"
                >
                  {copy.sheet.clearFiltersCta}
                </button>
              </div>
            )}

            {sortedClaims.length > 0 ? (
              <div>
                {sortedClaims.map((claim) => (
                  <ExhibitItem
                    key={claim.id}
                    claim={claim}
                    masked={masked}
                    locale={locale}
                    copy={copy}
                  />
                ))}
              </div>
            ) : cand.extractedClaimsCount > 0 ? (
              <p className="m-0 font-serif text-[0.9rem] italic text-[var(--ink-muted)]">
                {copy.sheet.noMatchingExhibits}
              </p>
            ) : (
              <p className="m-0 font-serif text-[0.9rem] italic text-[var(--ink-muted)]">
                {copy.sheet.noExtractedExhibits}
              </p>
            )}
          </div>

          {/* Polling Aggregation Provenance */}
          <div className="border-b border-[var(--rule)] py-4">
            <h3 className="editorial-kicker mb-1.5">
              {copy.sheet.pollingHeading}
            </h3>
            {entry.untestedInWindow ? (
              <p className="m-0 text-[0.84rem] text-[var(--ink-muted)]">
                {copy.untestedInWindow}
              </p>
            ) : (
              <p className="m-0 text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
                {copy.sheet.pollingSub(
                  snapshotPolling.waveCount,
                  snapshotPolling.instituteCount,
                  windowDays,
                )}
              </p>
            )}

            {masked ? (
              <p className="mb-0 mt-1.5 font-serif text-[0.8rem] italic text-[var(--ink-faint)]">
                {copy.sheet.maskedPollNote}
              </p>
            ) : (
              <>
                {isLatestSnapshot &&
                  cand.polling.alt_hypothesis_min_pct != null &&
                  cand.polling.alt_hypothesis_max_pct != null && (
                    <p className="mb-0 mt-1.5 text-[0.8rem] text-[var(--ink-faint)]">
                      {copy.sheet.altRange(
                        formatPercent(
                          cand.polling.alt_hypothesis_min_pct,
                          locale,
                        ),
                        formatPercent(
                          cand.polling.alt_hypothesis_max_pct,
                          locale,
                        ),
                      )}
                    </p>
                  )}
                {isLatestSnapshot && cand.polling.scenario_notes && (
                  <p className="mb-0 mt-1.5 text-[0.78rem] leading-[1.45] text-[var(--ink-faint)]">
                    {pickLocaleText(cand.polling.scenario_notes, locale)}
                  </p>
                )}
              </>
            )}
          </div>

          {/* Coordinate Provenance & CHES Calibration */}
          {(entry.isIndicativeCoord ||
            entry.isPartialCoverage ||
            selectedDomain !== "all" ||
            (!masked && cand.coordinates?.ches_delta != null)) && (
            <div className="border-b border-[var(--rule)] py-4">
              <h3 className="editorial-kicker mb-1.5">
                {copy.sheet.coordsHeading}
              </h3>
              {entry.isPartialCoverage && (
                <p className="tabular mb-1.5 mt-0 border-l-[1.5px] border-[var(--ochre)] pl-2.5 font-serif text-[0.83rem] italic leading-[1.46] text-[var(--ink-muted)]">
                  {copy.sheet.coordsPartialCoverageNote(
                    cand.codedStanceCount,
                    cand.stanceItemsTotal,
                  )}
                </p>
              )}
              {selectedDomain !== "all" && (
                <p className="mb-1.5 mt-0 text-[0.83rem] text-[var(--ink-muted)]">
                  {copy.sheet.domainActiveNote(copy.domainShort[selectedDomain])}
                </p>
              )}
              {entry.isIndicativeCoord && (
                <p className="mb-1.5 mt-0 text-[0.82rem] leading-[1.46] text-[var(--ink-faint)]">
                  {copy.sheet.coordsIndicativeNote}
                </p>
              )}
              {!masked && cand.coordinates?.ches_delta != null && (
                <p className="tabular m-0 text-[0.82rem] text-[var(--ink-muted)]">
                  CHES 2024 · d ={" "}
                  {formatNumber(cand.coordinates.ches_delta, locale, 3)}
                </p>
              )}
            </div>
          )}

          {/* Direct Link to Full Candidate Dossier (strictly hidden in Mode Masqué) */}
          <div className="pt-4">
            {masked ? (
              <div className="flex flex-wrap items-baseline justify-between gap-3">
                <p className="m-0 max-w-[36ch] font-serif text-[0.84rem] italic text-[var(--ink-faint)]">
                  {copy.sheet.maskedDossierNotice}
                </p>
                <button
                  type="button"
                  onClick={onUnmask}
                  className="masked-ribbon-cta"
                >
                  {unmaskCta}
                </button>
              </div>
            ) : (
              <Link
                href={`/candidats/${cand.id}`}
                className="editorial-link font-serif text-[1.04rem]"
              >
                {copy.sheet.fullDossierCta} →
              </Link>
            )}
          </div>
        </div>
      </aside>
    </>
  );
}
