"use client";

import { useEffect, useRef } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import {
  formatPartialCoverageCaveat,
  formatPilotVeracityLabel,
  isPartialStanceCoverage,
  isPilotVeracitySample,
} from "@/lib/coverage";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  CORE_DOMAINS,
  type ClaimType,
  type ConsensusStrength,
  type TopicBriefSeed,
} from "@/lib/schemas";
import {
  formatCoord,
  formatEditorialDate,
  formatNumber,
  formatPercent,
  pickLocaleText,
} from "@/lib/typography";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import {
  BalancedScoreLine,
  VeracityUncertainty,
} from "@/components/veracity/VeracityUncertainty";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import {
  getCandidateCopy,
  type CandidatePollWave,
  type PollingWindowMeta,
} from "./copy";
import { PollingTrendChart } from "./PollingTrendChart";
import { ClaimExplorer } from "./ClaimExplorer";
import { ParliamentaryRecordPanel } from "./ParliamentaryRecordPanel";
import { MacroFiscalRealityCheck } from "./MacroFiscalRealityCheck";
import { PositionsSection } from "./PositionsSection";
import { getPositionsCopy } from "./positions-copy";
import type { CandidatePositions } from "@/lib/positions";
import type { StatementView } from "@/lib/statements";
import { isChecked } from "@/lib/verdict";

interface CandidateDossierViewProps {
  candidate: HydratedCandidate;
  candidatePolls: readonly CandidatePollWave[];
  pollingMeta: PollingWindowMeta;
  coreItems: readonly HydratedQuizItem[];
  topicBriefs: readonly TopicBriefSeed[];
  positions: CandidatePositions;
  /** The statements of this candidate, made small for the list rows. */
  statements: readonly StatementView[];
}

const CONSENSUS_ORDER: readonly ConsensusStrength[] = [
  "high",
  "moderate",
  "contested",
  "insufficient_data",
];

const VERIFIABLE_CLAIM_TYPES: readonly ClaimType[] = [
  "empirical_fact",
  "causal_policy",
  "fiscal_legal_feasibility",
];

function consensusBarColor(key: ConsensusStrength): string {
  switch (key) {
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

function CoordinateMeter({
  label,
  leftPole,
  rightPole,
  value,
  chesRef,
  color,
  locale,
}: {
  label: string;
  leftPole: string;
  rightPole: string;
  value: number;
  chesRef: number | null;
  color: string;
  locale: AppLocale;
}) {
  const posPct = ((Math.max(-1, Math.min(1, value)) + 1) / 2) * 100;
  const chesPct =
    chesRef !== null
      ? ((Math.max(-1, Math.min(1, chesRef)) + 1) / 2) * 100
      : null;

  return (
    <div className="mt-2">
      <div className="flex items-baseline justify-between text-[0.74rem]">
        <span className="text-[var(--ink-muted)]">{label}</span>
        <span className="tabular font-medium text-[var(--ink)]">
          {formatCoord(value, locale)}
        </span>
      </div>
      <div className="relative mt-1 h-3.5 w-full">
        <div className="absolute left-0 right-0 top-1/2 h-[1px] -translate-y-1/2 bg-[var(--rule-axis)]" />
        <div className="absolute left-1/2 top-0.5 h-2.5 w-[1px] -translate-x-1/2 bg-[var(--rule-strong)]" />
        {chesPct !== null && (
          <span
            title="CHES 2024"
            className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border-[1.5px] border-[var(--ink-muted)] bg-[var(--surface-canvas)]"
            style={{ left: `${chesPct}%` }}
          />
        )}
        <span
          className="absolute top-1/2 h-3 w-3 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--surface-canvas)]"
          style={{ left: `${posPct}%`, backgroundColor: color }}
        />
      </div>
      <div className="flex justify-between text-[0.68rem] text-[var(--ink-faint)]">
        <span>{leftPole}</span>
        <span>{rightPole}</span>
      </div>
    </div>
  );
}

export function CandidateDossierView({
  candidate,
  candidatePolls,
  pollingMeta,
  coreItems,
  topicBriefs,
  positions,
  statements,
}: CandidateDossierViewProps) {
  const locale = useLocale() as AppLocale;
  const t = useTranslations("candidate");
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const tStatus = useTranslations("candidateStatus");
  const tTiers = useTranslations("supportTiers");
  const tConsensus = useTranslations("consensus");
  const tClaimTypes = useTranslations("claimTypes");
  const { masked, setMasked } = useModeMasque();
  const { isDark } = useTheme();
  const copy = getCandidateCopy(locale);
  const posCopy = getPositionsCopy(locale);

  const displayName = masked
    ? tMask("candidateCode", { letter: candidate.maskedLetter })
    : candidate.name;
  const displayParty = masked ? tMask("partyMasked") : candidate.party;

  const originalTitleRef = useRef<string | null>(null);
  useEffect(() => {
    if (typeof document === "undefined") return;
    if (originalTitleRef.current === null) {
      originalTitleRef.current = document.title;
    }
    if (masked) {
      document.title = `${displayName} · France 2027 · Bas les masques`;
    } else if (originalTitleRef.current !== null) {
      document.title = originalTitleRef.current;
    }
    return () => {
      if (originalTitleRef.current !== null) {
        document.title = originalTitleRef.current;
      }
    };
  }, [masked, displayName]);

  const hasAltRange =
    candidate.polling.alt_hypothesis_min_pct != null &&
    candidate.polling.alt_hypothesis_max_pct != null &&
    candidate.polling.alt_hypothesis_min_pct !==
      candidate.polling.alt_hypothesis_max_pct;

  const totalConsensusCounts = CONSENSUS_ORDER.reduce(
    (sum, k) => sum + (candidate.veracity.by_consensus_strength[k] ?? 0),
    0,
  );

  const activeColor = masked
    ? "var(--masked-ring)"
    : isDark
      ? candidate.ringColorDark
      : candidate.ringColor;
  const partialCoverage = isPartialStanceCoverage(
    candidate.codedStanceCount,
    candidate.stanceItemsTotal,
  );
  const pilotVeracity = isPilotVeracitySample(
    candidate.veracity.scored_claim_count,
  );

  return (
    <article>
      {/* Top Utility Row */}
      <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
        <Link href="/candidats" className="editorial-link text-[0.84rem]">
          ← {posCopy.backToAll}
        </Link>

        <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
          <button
            type="button"
            onClick={() => setMasked(!masked)}
            className="border-b-[1.5px] border-[var(--ochre)] pb-[1px] text-[0.82rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.97]"
          >
            {masked ? copy.unmaskQuickCta : copy.maskQuickCta}
          </button>

          {!masked && (
            <Link
              href={
                candidate.hasCoordinates
                  ? `/comparer?c=${candidate.id}`
                  : "/comparer"
              }
              className="editorial-link text-[0.84rem]"
            >
              {t("compareWith")} →
            </Link>
          )}
        </div>
      </div>

      {/* MODULE 1: Dossier Header & Coordinate Audit */}
      <header className="border-b border-[var(--rule)] pb-6">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">
              {t("rubrique")}
              {!masked ? ` · ${tStatus(candidate.status)}` : ""}
            </span>
          </div>
          <span className="tabular text-[0.8rem] text-[var(--ink-faint)]">
            {formatEditorialDate(candidate.polling.as_of_date, locale)}
          </span>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-5 sm:gap-6">
          <CandidatePortrait
            candidateName={candidate.name}
            maskedLetter={candidate.maskedLetter}
            portraitPlateUrl={candidate.portraitPlateUrl}
            blindSealUrl={candidate.blindSealUrl}
            ringColor={candidate.ringColor}
            ringColorDark={candidate.ringColorDark}
            size={92}
            dashedRing={candidate.status !== "active" || partialCoverage}
          />
          <div className="min-w-0 flex-1">
            <h1 className="enquete-h1">{displayName}</h1>
            <p className="mb-0 mt-1.5 font-serif text-[1.08rem] text-[var(--ink-muted)]">
              {displayParty}
            </p>
            {masked ? (
              <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <span className="text-[0.82rem] italic text-[var(--ink-muted)]">
                  {copy.maskedHeaderNote}
                </span>
                <button
                  type="button"
                  onClick={() => setMasked(false)}
                  className="border-b-[1.5px] border-[var(--ochre)] pb-[1px] font-serif text-[0.92rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
                >
                  {copy.unmaskQuickCta}
                </button>
              </div>
            ) : (
              <>
                <p className="mb-0 mt-1 max-w-[70ch] text-[0.86rem] text-[var(--ink-faint)]">
                  {pickLocaleText(candidate.currentRole, locale)}
                </p>
                {candidate.portraitCredit && (
                  <p className="mb-0 mt-1 text-[0.72rem] text-[var(--ink-faint)]">
                    {copy.portraitCreditPrefix}{" "}
                    <a
                      href={candidate.portraitCredit.source_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="editorial-link"
                    >
                      {candidate.portraitCredit.author}
                    </a>{" "}
                    ({candidate.portraitCredit.license})
                  </p>
                )}
              </>
            )}
          </div>
        </div>

        {/* Quiet Editorial Partial-Coverage Caveat (< 50% documented stances, Mode Masqué–safe) */}
        {partialCoverage && (
          <p className="tabular mb-0 mt-4 max-w-[74ch] border-l-2 border-[var(--ochre)] pl-3 font-serif text-[0.88rem] italic leading-[1.46] text-[var(--ink-muted)]">
            <span className="font-medium not-italic text-[var(--ink)]">
              {formatPartialCoverageCaveat(
                candidate.codedStanceCount,
                candidate.stanceItemsTotal,
                locale,
              )}
            </span>
            {locale === "fr" ? "\u202F: " : ": "}
            {copy.partialCoverageDossierDetail}
          </p>
        )}

        {/* Quiet 5-Module Broadsheet Anchor Strip */}
        <nav
          aria-label={copy.jumpToLabel}
          className="mt-5 flex flex-wrap items-center gap-x-5 gap-y-1.5 border-t border-[var(--rule)] pt-3 text-[0.8rem] text-[var(--ink-muted)]"
        >
          <a href="#affirmations" className="editorial-link">
            1. {posCopy.navClaims} ({statements.filter(isChecked).length})
          </a>
          <a href="#positions" className="editorial-link">
            2. {posCopy.navPositions} ({positions.positionCount})
          </a>
          <a href="#reperes" className="editorial-link">
            3. {posCopy.navReferences}
          </a>
          <a href="#sondages" className="editorial-link">
            4. {posCopy.navPolls}
          </a>
          <a href="#programme-votes" className="editorial-link">
            5. {posCopy.navVotes}
          </a>
          <a href="#bilan-budgetaire" className="editorial-link">
            6. {posCopy.navBudget}
          </a>
        </nav>
      </header>

      {/* The page starts with what the candidate says and if it is true. */}
      <ClaimExplorer statements={statements} locale={locale} />

      {/* Positions on the public questions: sourced, not graded. */}
      <PositionsSection
        positions={positions}
        displayName={displayName}
        locale={locale}
        masked={masked}
      />

      {/* Background: three reference blocks (polls, 2D position, weighted veracity). */}
      <section
        id="reperes"
        className="scroll-mt-16 grid grid-cols-1 gap-7 border-b border-[var(--rule)] py-7 lg:grid-cols-3">
        {/* Column 1: Recency-Weighted Polling */}
        <div>
          <div className="editorial-kicker mb-1.5">{t("pollingStat")}</div>
          <div className="tabular font-serif text-[2.25rem] font-normal leading-none text-[var(--ink)]">
            {formatPercent(candidate.polling.weighted_pct, locale)}
          </div>
          <p className="tabular mb-0 mt-2 text-[0.8rem] text-[var(--ink-muted)]">
            {t("wavesMeta", {
              waves: candidate.polling.wave_count_90d,
              institutes: candidate.polling.institute_count_90d,
            })}{" "}
            · {copy.halfLifeNote}
          </p>
          {hasAltRange && (
            <p className="tabular mb-0 mt-1 text-[0.8rem] text-[var(--ink-muted)]">
              {copy.hypothesisRangeLabel}
              {locale === "fr" ? "\u202F: " : ": "}
              <strong className="font-medium text-[var(--ink)]">
                {formatPercent(
                  candidate.polling.alt_hypothesis_min_pct!,
                  locale,
                )}{" "}
                –{" "}
                {formatPercent(
                  candidate.polling.alt_hypothesis_max_pct!,
                  locale,
                )}
              </strong>
            </p>
          )}
          {candidate.polling.scenario_notes && !masked && (
            <p className="mb-0 mt-2 text-[0.78rem] leading-[1.46] text-[var(--ink-muted)]">
              {pickLocaleText(candidate.polling.scenario_notes, locale)}
            </p>
          )}
          <p className="mb-0 mt-2.5 text-[0.73rem] leading-[1.42] text-[var(--ink-faint)]">
            {copy.pollingLawShortNote}
          </p>
        </div>

        {/* Column 2: 2D Coordinate Audit & CHES 2024 Delta */}
        <div className="border-t border-[var(--rule)] pt-5 lg:border-l lg:border-t-0 lg:pl-7 lg:pt-0">
          <div className="editorial-kicker mb-1.5">{t("coordinatesStat")}</div>
          {candidate.coordinates ? (
            <>
              <div className="tabular font-serif text-[1.5rem] font-normal leading-tight text-[var(--ink)]">
                X {formatCoord(candidate.coordinates.x, locale)} · Y{" "}
                {formatCoord(candidate.coordinates.y, locale)}
              </div>
              {partialCoverage && (
                <p className="tabular mb-0 mt-1 font-serif text-[0.78rem] italic text-[var(--ink-muted)]">
                  {formatPartialCoverageCaveat(
                    candidate.codedStanceCount,
                    candidate.stanceItemsTotal,
                    locale,
                  )}
                </p>
              )}

              <CoordinateMeter
                label={copy.axisXShort}
                leftPole={copy.axisXLeft}
                rightPole={copy.axisXRight}
                value={candidate.coordinates.x}
                chesRef={candidate.coordinates.ches_reference_x ?? null}
                color={activeColor}
                locale={locale}
              />
              <CoordinateMeter
                label={copy.axisYShort}
                leftPole={copy.axisYBottom}
                rightPole={copy.axisYTop}
                value={candidate.coordinates.y}
                chesRef={candidate.coordinates.ches_reference_y ?? null}
                color={activeColor}
                locale={locale}
              />

              <div className="mt-3 border-t border-[var(--rule)] pt-2.5 text-[0.77rem] text-[var(--ink-muted)]">
                {candidate.coordinates.ches_delta != null ? (
                  <>
                    <div className="tabular flex flex-wrap items-baseline justify-between gap-2">
                      <span className="font-medium text-[var(--ink)]">
                        {copy.chesRefLabel}
                        {!masked && candidate.chesReference?.ches_party_label
                          ? ` (${candidate.chesReference.ches_party_label})`
                          : ""}
                      </span>
                      <span>
                        {copy.chesDeltaLabel}
                        {locale === "fr" ? "\u202F: " : ": "}
                        <strong className="font-medium text-[var(--ink)]">
                          d ={" "}
                          {formatNumber(
                            candidate.coordinates.ches_delta,
                            locale,
                            3,
                          )}
                        </strong>
                      </span>
                    </div>
                    {candidate.coordinates.ches_reference_x != null &&
                      candidate.coordinates.ches_reference_y != null && (
                        <div className="tabular mt-0.5 text-[0.74rem] text-[var(--ink-faint)]">
                          CHES X{" "}
                          {formatCoord(
                            candidate.coordinates.ches_reference_x,
                            locale,
                          )}{" "}
                          · Y{" "}
                          {formatCoord(
                            candidate.coordinates.ches_reference_y,
                            locale,
                          )}
                        </div>
                      )}
                    {masked ? (
                      <p className="mb-0 mt-1 italic text-[var(--ink-faint)]">
                        {copy.chesMaskedNote}
                      </p>
                    ) : (
                      candidate.chesReference?.note && (
                        <p className="mb-0 mt-1 leading-[1.44] text-[var(--ink-faint)]">
                          {pickLocaleText(candidate.chesReference.note, locale)}
                        </p>
                      )
                    )}
                  </>
                ) : (
                  <span className="italic text-[var(--ink-faint)]">
                    {copy.chesUnavailable}
                  </span>
                )}
              </div>
            </>
          ) : (
            <p className="m-0 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
              {t("stancesPending")}
            </p>
          )}
        </div>

        {/* Column 3: Headline Veracity % & Automatic 2D Consensus Breakdown */}
        <div className="border-t border-[var(--rule)] pt-5 lg:border-l lg:border-t-0 lg:pl-7 lg:pt-0">
          <div className="editorial-kicker mb-1.5">{t("veracityStat")}</div>
          {candidate.veracity.weighted_score != null &&
          candidate.veracity.support_tier ? (
            <div>
              <div className="flex flex-wrap items-baseline gap-x-3">
                <span className="tabular font-serif text-[2.25rem] font-normal leading-none text-[var(--ink)]">
                  {formatPercent(candidate.veracity.weighted_score, locale, 0)}
                </span>
                <span className="font-serif text-[0.96rem] italic text-[var(--accent)]">
                  {tTiers(candidate.veracity.support_tier)}
                </span>
              </div>
              <VeracityUncertainty
                uncertainty={candidate.veracityUncertainty}
                veracity={candidate.veracity}
                locale={locale}
                variant="full"
                showFewClaimsNote={false}
              />
              <p className="tabular mb-0 mt-1.5 text-[0.78rem] text-[var(--ink-muted)]">
                {candidate.veracity.scored_claim_count}{" "}
                {copy.veracityScoredCount}
                {candidate.veracity.normative_claim_count > 0
                  ? ` · ${candidate.veracity.normative_claim_count} ${copy.veracityNormativeExcluded}`
                  : ""}
              </p>
              {pilotVeracity && (
                <p className="tabular mb-0 mt-2 border-l-[1.5px] border-[var(--ochre)] pl-2.5 text-[0.75rem] leading-[1.42] text-[var(--ink-faint)]">
                  <span className="font-medium text-[var(--ink-muted)]">
                    {formatPilotVeracityLabel(
                      candidate.veracity.scored_claim_count,
                      locale,
                    )}
                  </span>
                  {locale === "fr" ? "\u202F: " : ": "}
                  {copy.veracityPilotNote}
                </p>
              )}

              <BalancedScoreLine
                uncertainty={candidate.veracityUncertainty}
                locale={locale}
              />

              {/* 2D Consensus Strength Stacked Hairline Bar */}
              {totalConsensusCounts > 0 && (
                <div className="mt-3 border-t border-[var(--rule)] pt-2.5">
                  <div className="mb-1.5 text-[0.72rem] uppercase tracking-[0.08em] text-[var(--ink-faint)]">
                    {copy.consensusBreakdownTitle}
                  </div>
                  <div className="flex h-2 w-full overflow-hidden bg-[var(--chart-rail)]">
                    {CONSENSUS_ORDER.map((strength) => {
                      const count =
                        candidate.veracity.by_consensus_strength[strength] ?? 0;
                      if (count <= 0) return null;
                      return (
                        <div
                          key={strength}
                          style={{
                            width: `${(count / totalConsensusCounts) * 100}%`,
                            backgroundColor: consensusBarColor(strength),
                          }}
                          title={`${tConsensus(strength)}${locale === "fr" ? "\u202F: " : ": "}${count}`}
                        />
                      );
                    })}
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-0.5 tabular text-[0.73rem] text-[var(--ink-muted)]">
                    {CONSENSUS_ORDER.map((strength) => {
                      const count =
                        candidate.veracity.by_consensus_strength[strength] ?? 0;
                      if (count <= 0) return null;
                      return (
                        <span key={strength}>
                          {tConsensus(strength)}
                          {locale === "fr" ? "\u202F: " : ": "}
                          <strong className="font-medium text-[var(--ink)]">
                            {count}
                          </strong>
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Breakdown by Verifiable Claim Type */}
              {VERIFIABLE_CLAIM_TYPES.some(
                (ct) => candidate.veracity.by_claim_type[ct] != null,
              ) && (
                <div className="mt-3 border-t border-[var(--rule)] pt-2.5">
                  <div className="mb-1 text-[0.72rem] uppercase tracking-[0.08em] text-[var(--ink-faint)]">
                    {copy.veracityByTypeTitle}
                  </div>
                  <dl className="m-0 space-y-1 text-[0.76rem]">
                    {VERIFIABLE_CLAIM_TYPES.map((ct) => {
                      const val = candidate.veracity.by_claim_type[ct];
                      if (val == null) return null;
                      return (
                        <div
                          key={ct}
                          className="flex items-baseline justify-between gap-2"
                        >
                          <dt className="text-[var(--ink-muted)]">
                            {tClaimTypes(ct)}
                          </dt>
                          <dd className="tabular m-0 font-medium text-[var(--ink)]">
                            {formatPercent(val, locale, 0)}
                          </dd>
                        </div>
                      );
                    })}
                  </dl>
                </div>
              )}
            </div>
          ) : (
            <div>
              <p className="m-0 font-serif text-[1.12rem] italic text-[var(--ink-muted)]">
                {t("auditInProgress")}
              </p>
              <p className="mb-0 mt-2 text-[0.8rem] leading-[1.48] text-[var(--ink-muted)]">
                {candidate.extractedClaimsCount > 0 ? (
                  <>
                    <strong className="tabular font-medium text-[var(--ink)]">
                      {candidate.extractedClaimsCount}{" "}
                      {candidate.extractedClaimsCount === 1
                        ? copy.veracityExtractedSingular
                        : copy.veracityExtractedPlural}
                    </strong>
                    {locale === "fr" ? "\u202F: " : ": "}
                    {copy.veracityPendingDetail}
                  </>
                ) : (
                  copy.veracityNoClaimsYet
                )}
              </p>
              <div className="mt-3 border-t border-[var(--rule)] pt-2.5 text-[0.74rem] leading-[1.45] text-[var(--ink-faint)]">
                {copy.veracityRubricLine}
              </div>
            </div>
          )}
        </div>
      </section>

      {/* Per-Domain Coordinate Breakdown Strip */}
      {candidate.coordinates && (
        <section className="border-b border-[var(--rule)] py-6">
          <div className="mb-3 editorial-kicker">
            {t("domainBreakdownHeading")}
          </div>
          <div className="grid grid-cols-2 gap-x-6 gap-y-3.5 sm:grid-cols-4">
            {CORE_DOMAINS.map((domain) => {
              const dc = candidate.coordinates?.domain_breakdowns[domain];
              if (!dc) return null;
              return (
                <div
                  key={domain}
                  className="border-t border-[var(--rule)] pt-2"
                >
                  <div className="text-[0.78rem] font-medium text-[var(--ink)]">
                    {tDomains(domain)}
                  </div>
                  <div className="tabular mt-0.5 font-serif text-[0.95rem] text-[var(--ink-muted)]">
                    X {formatCoord(dc.x, locale)} · Y{" "}
                    {formatCoord(dc.y, locale)}
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}

      {/* MODULE 2: D3/SVG Polling Trend Chart */}
      <PollingTrendChart
        waves={candidatePolls}
        weightedPct={candidate.polling.weighted_pct}
        ringColor={candidate.ringColor}
        ringColorDark={candidate.ringColorDark}
        windowMeta={pollingMeta}
        locale={locale}
      />

      {/* MODULE 4: Stated Program vs. Parliamentary & EU Voting Record Tab */}
      <ParliamentaryRecordPanel
        candidate={candidate}
        coreItems={coreItems}
        topicBriefs={topicBriefs}
        locale={locale}
      />

      {/* MODULE 5: Macro & Fiscal Reality Check Summary */}
      <MacroFiscalRealityCheck
        candidate={candidate}
        coreItems={coreItems}
        topicBriefs={topicBriefs}
        locale={locale}
      />
    </article>
  );
}
