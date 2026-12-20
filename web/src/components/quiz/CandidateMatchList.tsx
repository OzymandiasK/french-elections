"use client";

import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import {
  isPartialStanceCoverage,
  isPilotVeracitySample,
} from "@/lib/coverage";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  onlyRankedMatches,
  type ItemAlignment,
  type RankedMatchResult,
} from "@/lib/math";
import type { ConsensusStrength } from "@/lib/schemas";
import { isEvidenceUnderReview } from "@/lib/evidence";
import { formatPercent, pickLocaleText } from "@/lib/typography";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { EvidenceUnderReviewLabel } from "@/components/layout/EvidenceUnderReviewLabel";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { VeracityUncertainty } from "@/components/veracity/VeracityUncertainty";
import {
  SUPPORT_TIER_LABELS,
  formatIntervalLabel,
  intervalAppliesToScore,
} from "@/lib/veracity-uncertainty";
import { formatLikertLabel, getQuizCopy } from "./copy";

interface CandidateMatchListProps {
  candidates: readonly HydratedCandidate[];
  quizItems: readonly HydratedQuizItem[];
  rankedMatches: readonly RankedMatchResult[];
  expandedCandidateId: string | null;
  onToggleExpand: (candidateId: string) => void;
}

type DrawerFilter = "all" | "agree" | "disagree";

const CONSENSUS_SEGMENTS: ReadonlyArray<{
  key: ConsensusStrength;
  color: string;
}> = [
  { key: "high", color: "var(--cons-high)" },
  { key: "moderate", color: "var(--cons-mod)" },
  { key: "contested", color: "var(--cons-cont)" },
  { key: "insufficient_data", color: "var(--cons-insuff)" },
];

function alignmentColor(alignment: ItemAlignment): string {
  if (alignment === "agree") return "text-[var(--accent)]";
  if (alignment === "disagree") return "text-[var(--spectrum-far-left)]";
  return "text-[var(--ink-muted)]";
}

export function CandidateMatchList({
  candidates,
  quizItems,
  rankedMatches,
  expandedCandidateId,
  onToggleExpand,
}: CandidateMatchListProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const tConsensus = useTranslations("consensus");
  const { masked } = useModeMasque();
  const { isDark } = useTheme();

  const [drawerFilter, setDrawerFilter] = useState<DrawerFilter>("all");

  const candidateById = useMemo(
    () => new Map(candidates.map((c) => [c.id, c])),
    [candidates],
  );
  const itemById = useMemo(
    () => new Map(quizItems.map((q) => [q.id, q])),
    [quizItems],
  );

  const maxCodedCount = useMemo(
    () =>
      rankedMatches.reduce(
        (acc, m) => Math.max(acc, m.comparedItemCount),
        0,
      ),
    [rankedMatches],
  );

  const ranked = onlyRankedMatches(rankedMatches);
  const unranked = rankedMatches.filter((m) => m.rank === null);
  // With no answers, nobody has a rank. That is not a documentation problem.
  const hasAnswers = rankedMatches.some((m) => m.answeredItemCount > 0);

  const renderRow = (match: RankedMatchResult) => {
    const cand = candidateById.get(match.candidateId);
    if (!cand) return null;

    const isExpanded = expandedCandidateId === cand.id;
    const displayName = masked
      ? tMask("candidateCode", { letter: cand.maskedLetter })
      : cand.name;
    const matchPct = match.matchPct;
    const veracityScore = cand.veracity.weighted_score;
    const partialCoverage = isPartialStanceCoverage(
      cand.codedStanceCount,
      cand.stanceItemsTotal,
    );
    const pilotVeracity = isPilotVeracitySample(
      cand.veracity.scored_claim_count,
    );
    const showsInterval = intervalAppliesToScore(
      cand.veracityUncertainty,
      veracityScore,
      cand.veracity.scored_claim_count,
    );
    const consensusBd = cand.veracity.by_consensus_strength;
    const consensusTotal = CONSENSUS_SEGMENTS.reduce(
      (sum, seg) => sum + (consensusBd[seg.key] ?? 0),
      0,
    );
    const claimsTag =
      locale === "fr"
        ? cand.veracity.scored_claim_count === 1
          ? "1 aff."
          : `${cand.veracity.scored_claim_count} aff.`
        : cand.veracity.scored_claim_count === 1
          ? "1 claim"
          : `${cand.veracity.scored_claim_count} claims`;
    const consensusTitle = CONSENSUS_SEGMENTS.map(
      (seg) =>
        `${tConsensus(seg.key)}${locale === "fr" ? "\u202F: " : ": "}${consensusBd[seg.key] ?? 0}`,
    ).join(" · ");

    const filteredBreakdown = isExpanded
      ? match.breakdown.filter((row) => {
          if (drawerFilter === "agree") return row.alignment === "agree";
          if (drawerFilter === "disagree")
            return row.alignment === "disagree";
          return true;
        })
      : [];

    return (
      <div
        key={cand.maskedLetter}
        id={`quiz-match-${cand.maskedLetter.toLowerCase()}`}
        className="py-3"
      >
        <div className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-2 sm:grid-cols-[minmax(0,1.35fr)_80px_144px_68px]">
          {/* Candidate Identity */}
          <div className="flex min-w-0 items-center gap-3">
            <span className="tabular w-5 shrink-0 text-[0.78rem] text-[var(--ink-faint)]">
              {match.rank !== null ? `${match.rank}.` : "–"}
            </span>
            <CandidatePortrait
              candidateName={cand.name}
              maskedLetter={cand.maskedLetter}
              portraitPlateUrl={cand.portraitPlateUrl}
              blindSealUrl={cand.blindSealUrl}
              ringColor={cand.ringColor}
              ringColorDark={cand.ringColorDark}
              size={38}
              dashedRing={partialCoverage}
            />
            <div className="min-w-0">
              {masked ? (
                <div className="truncate font-serif text-[1.02rem] font-medium text-[var(--ink)]">
                  {displayName}
                </div>
              ) : (
                <Link
                  href={`/candidats/${cand.id}`}
                  className="block truncate font-serif text-[1.02rem] font-medium text-[var(--ink)] no-underline transition-colors duration-150 hover:text-[var(--accent)]"
                >
                  {displayName}
                </Link>
              )}
              <div className="flex flex-wrap items-center gap-x-2.5 gap-y-0.5 text-[0.75rem] text-[var(--ink-faint)]">
                <span>{masked ? tMask("partyMasked") : cand.partyShort}</span>
                <span aria-hidden="true">·</span>
                <button
                  type="button"
                  onClick={() => {
                    setDrawerFilter("all");
                    onToggleExpand(cand.id);
                  }}
                  aria-expanded={isExpanded}
                  className="text-[var(--accent)] underline-offset-2 hover:underline"
                >
                  {isExpanded
                    ? copy.drawerToggleClose
                    : copy.drawerToggleOpen}
                </button>
              </div>
              {match.rank === null && hasAnswers && (
                <div className="tabular mt-0.5 text-[0.73rem] text-[var(--ink-muted)]">
                  {copy.matchesUnrankedRow(
                    match.comparedItemCount,
                    match.answeredItemCount,
                  )}
                </div>
              )}
              {partialCoverage && (
                <div className="tabular mt-0.5 font-serif text-[0.73rem] italic text-[var(--ink-muted)]">
                  {copy.partialCoverageCaveat(
                    cand.codedStanceCount,
                    cand.stanceItemsTotal,
                  )}
                </div>
              )}
            </div>
          </div>

          {/* Weighted Agreement % + Hairline Bar */}
          <div className="tabular text-right">
            <div
              className={`font-serif text-[1.18rem] leading-none font-medium ${
                match.rank === 1
                  ? "text-[var(--accent)]"
                  : match.rank === null
                    ? "italic text-[var(--ink-faint)]"
                    : "text-[var(--ink)]"
              }`}
            >
              {matchPct !== null
                ? formatPercent(matchPct, locale, 0)
                : "–"}
            </div>
            <div
              className="mt-1.5 h-[3px] w-full overflow-hidden bg-[var(--chart-rail)]"
              aria-hidden="true"
            >
              <div
                className="h-full transition-[width] duration-300"
                style={{
                  width: `${matchPct !== null ? Math.max(0, Math.min(100, matchPct)) : 0}%`,
                  backgroundColor:
                    match.rank === 1
                      ? "var(--accent)"
                      : match.rank === null
                        ? "var(--ink-faint)"
                        : masked
                          ? "var(--masked-ring)"
                          : isDark
                            ? cand.ringColorDark
                            : cand.ringColor,
                }}
              />
            </div>
          </div>

          {/* Consensus-Weighted Veracity % + N claims + 4-Segment Consensus Bar */}
          <div className="tabular hidden text-right text-[0.82rem] sm:block">
            {veracityScore !== null && veracityScore !== undefined ? (
              <div>
                <div className="flex items-baseline justify-end gap-1">
                  <span className="font-medium text-[var(--ink)]">
                    {formatPercent(veracityScore, locale, 0)}
                  </span>
                  <span className="text-[0.69rem] text-[var(--ink-faint)]">
                    ({claimsTag})
                  </span>
                </div>
                {cand.veracity.support_tier && (
                  <div className="font-serif text-[0.72rem] italic text-[var(--accent)]">
                    {SUPPORT_TIER_LABELS[locale][cand.veracity.support_tier]}
                  </div>
                )}
                <VeracityUncertainty
                  uncertainty={cand.veracityUncertainty}
                  veracity={cand.veracity}
                  locale={locale}
                  variant="compact"
                />
                {consensusTotal > 0 && (
                  <div
                    className="mt-1.5 flex h-[3px] w-full overflow-hidden bg-[var(--chart-rail)]"
                    title={consensusTitle}
                  >
                    {CONSENSUS_SEGMENTS.map((seg) => {
                      const count = consensusBd[seg.key] ?? 0;
                      if (count <= 0) return null;
                      return (
                        <span
                          key={seg.key}
                          style={{
                            width: `${(count / consensusTotal) * 100}%`,
                            backgroundColor: seg.color,
                          }}
                        />
                      );
                    })}
                  </div>
                )}
                {pilotVeracity && (
                  <div className="tabular mt-1 text-[0.67rem] italic text-[var(--ink-faint)]">
                    {copy.pilotVeracityLabel(
                      cand.veracity.scored_claim_count,
                    )}
                  </div>
                )}
              </div>
            ) : (
              <span className="text-[0.74rem] italic text-[var(--ink-faint)]">
                {copy.veracityPendingShort}
              </span>
            )}
          </div>

          {/* Certified Polling % */}
          <div className="tabular hidden text-right text-[0.84rem] text-[var(--ink-muted)] sm:block">
            {formatPercent(cand.polling.weighted_pct, locale, 1)}
          </div>
        </div>

        {/* Compact Mobile Veracity + Polling Metadata Row */}
        <div className="tabular mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1 pl-8 text-[0.74rem] text-[var(--ink-faint)] sm:hidden">
          <span className="inline-flex items-center gap-1.5">
            <span>
              {copy.matchesColVeracity}
              {locale === "fr" ? "\u202F: " : ": "}
              {veracityScore !== null && veracityScore !== undefined
                ? `${formatPercent(veracityScore, locale, 0)} (${claimsTag})${
                    showsInterval && cand.veracityUncertainty
                      ? `, ${formatIntervalLabel(
                          cand.veracityUncertainty.ciLow as number,
                          cand.veracityUncertainty.ciHigh as number,
                          locale,
                        )}`
                      : ""
                  }`
                : copy.veracityPendingShort}
            </span>
            {veracityScore !== null &&
              veracityScore !== undefined &&
              consensusTotal > 0 && (
                <span
                  className="inline-flex h-[3px] w-12 overflow-hidden bg-[var(--chart-rail)]"
                  title={consensusTitle}
                >
                  {CONSENSUS_SEGMENTS.map((seg) => {
                    const count = consensusBd[seg.key] ?? 0;
                    if (count <= 0) return null;
                    return (
                      <span
                        key={seg.key}
                        style={{
                          width: `${(count / consensusTotal) * 100}%`,
                          backgroundColor: seg.color,
                        }}
                      />
                    );
                  })}
                </span>
              )}
            {veracityScore !== null &&
              veracityScore !== undefined &&
              pilotVeracity && (
                <span className="italic text-[var(--ink-faint)]">
                  ·{" "}
                  {copy.pilotVeracityLabel(
                    cand.veracity.scored_claim_count,
                  )}
                </span>
              )}
          </span>
          <span>
            {copy.matchesColPolling}
            {locale === "fr" ? "\u202F: " : ": "}
            {formatPercent(cand.polling.weighted_pct, locale, 1)}
          </span>
        </div>

        {/* Expandable "Where you agree / disagree" Item-by-Item Drawer */}
        {isExpanded && (
          <div className="mt-3.5 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3.5 sm:ml-8">
            <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-[var(--rule)] pb-2.5">
              <div className="tabular text-[0.8rem] text-[var(--ink-muted)]">
                {copy.drawerSummary(
                  match.identicalCount,
                  match.agreeCount - match.identicalCount,
                  match.partialCount,
                  match.disagreeCount,
                )}
              </div>

              <div className="flex flex-wrap items-center gap-3.5 text-[0.78rem]">
                {(
                  [
                    ["all", copy.drawerFilterAll],
                    ["agree", copy.drawerFilterAgree],
                    ["disagree", copy.drawerFilterDisagree],
                  ] as const
                ).map(([filterKey, label]) => (
                  <button
                    key={filterKey}
                    type="button"
                    onClick={() => setDrawerFilter(filterKey)}
                    className={`border-b pb-0.5 transition-colors duration-150 ${
                      drawerFilter === filterKey
                        ? "border-[var(--accent)] font-medium text-[var(--accent)]"
                        : "border-transparent text-[var(--ink-faint)] hover:text-[var(--ink)]"
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            <p className="mb-0 mt-2 text-[0.74rem] leading-[1.45] text-[var(--ink-faint)]">
              {copy.drawerScale}
            </p>

            {filteredBreakdown.length === 0 ? (
              <p className="mb-0 mt-3 text-[0.82rem] italic text-[var(--ink-faint)]">
                {copy.drawerNoMatchesInFilter}
              </p>
            ) : (
              <div className="mt-2 divide-y divide-[var(--rule)]">
                {filteredBreakdown.map((row) => {
                  const item = itemById.get(row.itemId);
                  if (!item) return null;
                  const stanceObj = item.candidate_positions.find(
                    (pos) => pos.candidate_id === cand.id,
                  );
                  const alignmentText =
                    row.alignment === "agree"
                      ? copy.alignmentAgree
                      : row.alignment === "disagree"
                        ? copy.alignmentDisagree
                        : copy.alignmentPartial;

                  return (
                    <div key={row.itemId} className="py-3">
                      <div className="flex flex-wrap items-baseline justify-between gap-2">
                        <span className="editorial-kicker">
                          {tDomains(item.domain)}
                          {row.priority === 2
                            ? ` · ${copy.drawerPriorityBadge}`
                            : ""}
                        </span>
                        <span
                          className={`text-[0.76rem] font-medium ${alignmentColor(row.alignment)}`}
                        >
                          {alignmentText}
                          {" · "}
                          {formatPercent(row.itemAgreementPct, locale, 0)}
                        </span>
                      </div>

                      <p className="mb-0 mt-1 font-serif text-[0.94rem] leading-[1.4] text-[var(--ink)]">
                        {pickLocaleText(item.statement, locale)}
                      </p>

                      <div className="mt-2 grid grid-cols-1 gap-1.5 text-[0.78rem] sm:grid-cols-2">
                        <div>
                          <span className="text-[var(--ink-faint)]">
                            {copy.drawerYourAnswer}
                            {locale === "fr" ? "\u202F: " : ": "}
                          </span>
                          <span className="font-medium text-[var(--accent)]">
                            {formatLikertLabel(row.userStance, locale)}
                          </span>
                        </div>
                        <div>
                          <span className="text-[var(--ink-faint)]">
                            {copy.drawerCandidateStance}
                            {locale === "fr" ? "\u202F: " : ": "}
                          </span>
                          <span className="font-medium text-[var(--ink)]">
                            {formatLikertLabel(row.candidateStance, locale)}
                          </span>
                        </div>
                      </div>

                      {isEvidenceUnderReview(stanceObj) && (
                        <p className="mb-0 mt-1.5">
                          <EvidenceUnderReviewLabel />
                        </p>
                      )}

                      {masked ? (
                        <p className="mb-0 mt-1.5 text-[0.75rem] italic text-[var(--ink-faint)]">
                          {tMask("quoteMaskedNote")}
                        </p>
                      ) : (
                        stanceObj?.rationale && (
                          <p className="mb-0 mt-1.5 max-w-[66ch] text-[0.77rem] leading-[1.45] text-[var(--ink-muted)]">
                            {pickLocaleText(stanceObj.rationale, locale)}
                            {stanceObj.source_urls[0] && (
                              <>
                                {" "}
                                <a
                                  href={stanceObj.source_urls[0]}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="editorial-link whitespace-nowrap"
                                >
                                  {copy.drawerSourceLink} ↗
                                </a>
                              </>
                            )}
                          </p>
                        )
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {!masked && (
              <div className="mt-3 border-t border-[var(--rule)] pt-2.5 text-right text-[0.8rem]">
                <Link
                  href={`/candidats/${cand.id}`}
                  className="editorial-link font-medium"
                >
                  {copy.drawerOpenDossier} →
                </Link>
              </div>
            )}
          </div>
        )}
      </div>
    );
  };
  return (
    <div>
      <div className="border-b border-[var(--rule)] pb-3">
        <h2 className="enquete-h2">{copy.matchesHeading}</h2>
        <p className="mb-0 mt-1 text-[0.82rem] leading-[1.45] text-[var(--ink-faint)]">
          {hasAnswers && copy.matchesSubhead(maxCodedCount)}
        </p>
      </div>

      {/* Column Header Strip */}
      <div className="grid grid-cols-[minmax(0,1fr)_auto] items-baseline gap-4 border-b border-[var(--rule)] py-2 text-[0.72rem] uppercase tracking-[0.12em] text-[var(--ink-faint)] sm:grid-cols-[minmax(0,1.35fr)_80px_144px_68px]">
        <span>{copy.matchesColCandidate}</span>
        <span className="text-right">{copy.matchesColAgreement}</span>
        <span className="hidden text-right sm:block">
          {copy.matchesColVeracity}
        </span>
        <span className="hidden text-right sm:block">
          {copy.matchesColPolling}
        </span>
      </div>

      {/* Ranked Candidate Rows + Expandable Item Breakdown Drawers */}
      <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
        {!hasAnswers ? (
          unranked.map(renderRow)
        ) : ranked.length > 0 ? (
          ranked.map(renderRow)
        ) : (
          <p className="my-3 text-[0.84rem] italic text-[var(--ink-muted)]">
            {copy.matchesNoRanked}
          </p>
        )}
      </div>

      {/* Low-coverage candidates: same detail, no rank, never first (D48) */}
      {hasAnswers && unranked.length > 0 && (
        <section className="mt-7" aria-labelledby="quiz-unranked-heading">
          <h3
            id="quiz-unranked-heading"
            className="m-0 font-serif text-[1.02rem] font-medium text-[var(--ink)]"
          >
            {copy.matchesUnrankedHeading}
          </h3>
          <p className="mb-0 mt-1 max-w-[66ch] text-[0.8rem] leading-[1.45] text-[var(--ink-faint)]">
            {copy.matchesUnrankedBody}
          </p>
          <div className="mt-2 divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {unranked.map(renderRow)}
          </div>
        </section>
      )}
    </div>
  );
}
