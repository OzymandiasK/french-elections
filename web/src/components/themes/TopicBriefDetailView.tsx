"use client";

import { useCallback, useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedClaim, HydratedQuizItem } from "@/lib/data";
import type { EvidenceTier, TopicBriefSeed } from "@/lib/schemas";
import {
  formatEditorialDate,
  formatLocalizedUnit,
  formatQuote,
  pickLocaleText,
} from "@/lib/typography";
import { formatClaimScorePercent } from "@/lib/veracity-uncertainty";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import {
  formatEmpiricalValue,
  formatShortCitationLabel,
  getConsensusColor,
  getTierColor,
  resolveDarkRingColor,
  useThemesCopy,
} from "./copy";
import { EmpiricalConsensusPlot } from "./EmpiricalConsensusPlot";
import type { BriefCandidateSummary, BriefNavLink } from "./types";

interface TopicBriefDetailViewProps {
  brief: TopicBriefSeed;
  linkedQuizItems: readonly HydratedQuizItem[];
  domainClaims: readonly HydratedClaim[];
  hasDirectLinkedClaims: boolean;
  candidatesById: Readonly<Record<string, BriefCandidateSummary>>;
  previousBrief: BriefNavLink | null;
  nextBrief: BriefNavLink | null;
}

export function TopicBriefDetailView({
  brief,
  linkedQuizItems,
  domainClaims,
  hasDirectLinkedClaims,
  candidatesById,
  previousBrief,
  nextBrief,
}: TopicBriefDetailViewProps) {
  const locale = useLocale() as AppLocale;
  const copy = useThemesCopy();
  const t = useTranslations("themes");
  const tDomains = useTranslations("domains");
  const tConsensus = useTranslations("consensus");
  const tClaimTypes = useTranslations("claimTypes");
  const tSupportTiers = useTranslations("supportTiers");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();

  // Interactive citation spotlight state (clickable from Schools of Thought)
  const [highlightedCitationIds, setHighlightedCitationIds] = useState<
    readonly string[]
  >([]);
  const [activeSchoolHighlightId, setActiveSchoolHighlightId] = useState<
    string | null
  >(null);
  const [tierFilter, setTierFilter] = useState<EvidenceTier | "all">("all");

  const range = brief.empirical_range;
  const consensusColor = getConsensusColor(range.consensus_strength);
  const unitText = formatLocalizedUnit(range.unit, locale);
  const lowFormatted = formatEmpiricalValue(range.low, locale, range);
  const centralFormatted = formatEmpiricalValue(
    range.central_estimate,
    locale,
    range,
  );
  const highFormatted = formatEmpiricalValue(range.high, locale, range);

  // Citation lookup maps: 1-based scholarly index + reverse map to citing schools
  const { citationById, indexByCitationId, schoolsByCitationId, presentTiers } =
    useMemo(() => {
      const citMap = new Map(brief.citations.map((c) => [c.id, c]));
      const idxMap = new Map<string, number>();
      brief.citations.forEach((c, idx) => idxMap.set(c.id, idx + 1));

      const schoolReverseMap = new Map<
        string,
        Array<{ schoolKey: string; ordinal: number; label: string }>
      >();
      brief.schools_of_thought.forEach((school, idx) => {
        const schoolKey = school.id ?? `school-${idx}`;
        const label = pickLocaleText(school.label, locale);
        for (const cid of school.citation_ids) {
          const list = schoolReverseMap.get(cid) ?? [];
          list.push({ schoolKey, ordinal: idx + 1, label });
          schoolReverseMap.set(cid, list);
        }
      });

      const tiers = Array.from(
        new Set(brief.citations.map((c) => c.tier)),
      ).sort((a, b) => a - b) as EvidenceTier[];

      return {
        citationById: citMap,
        indexByCitationId: idxMap,
        schoolsByCitationId: schoolReverseMap,
        presentTiers: tiers,
      };
    }, [brief.citations, brief.schools_of_thought, locale]);

  const filteredCitations = useMemo(() => {
    if (tierFilter === "all") return brief.citations;
    return brief.citations.filter((c) => c.tier === tierFilter);
  }, [brief.citations, tierFilter]);

  const scrollToCitation = useCallback((citationId: string) => {
    // Ensure the target citation isn't hidden by a tier filter
    setTierFilter("all");
    setActiveSchoolHighlightId(null);
    setHighlightedCitationIds([citationId]);

    requestAnimationFrame(() => {
      const el = document.getElementById(`ref-${citationId}`);
      if (!el) return;
      const prefersReduced =
        typeof window !== "undefined" &&
        window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      el.scrollIntoView({
        behavior: prefersReduced ? "auto" : "smooth",
        block: "center",
      });
    });
  }, []);

  const toggleSchoolCitationsHighlight = useCallback(
    (schoolKey: string, citationIds: readonly string[]) => {
      if (activeSchoolHighlightId === schoolKey) {
        setActiveSchoolHighlightId(null);
        setHighlightedCitationIds([]);
        return;
      }
      setTierFilter("all");
      setActiveSchoolHighlightId(schoolKey);
      setHighlightedCitationIds(citationIds);

      const firstId = citationIds[0];
      if (firstId) {
        requestAnimationFrame(() => {
          const el = document.getElementById(`ref-${firstId}`);
          if (!el) return;
          const prefersReduced =
            typeof window !== "undefined" &&
            window.matchMedia("(prefers-reduced-motion: reduce)").matches;
          el.scrollIntoView({
            behavior: prefersReduced ? "auto" : "smooth",
            block: "center",
          });
        });
      }
    },
    [activeSchoolHighlightId],
  );

  const minTier = presentTiers[0] ?? 1;
  const maxTier = presentTiers[presentTiers.length - 1] ?? 3;
  const evaluatedDomainClaimsCount = useMemo(
    () => domainClaims.filter((c) => c.evaluation !== null).length,
    [domainClaims],
  );
  const allDomainClaimsEvaluated =
    domainClaims.length > 0 && evaluatedDomainClaimsCount === domainClaims.length;

  return (
    <article>
      {/* Top Return Link + Whisper-Quiet In-Page Section Jump Line */}
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <Link href="/themes" className="editorial-link text-[0.84rem]">
          ← {t("backToThemes")}
        </Link>

        <nav
          aria-label={copy.sectionNavLabel}
          className="hidden flex-wrap items-baseline gap-x-4 text-[0.78rem] text-[var(--ink-faint)] md:flex"
        >
          <a
            href="#consensus"
            className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--ink)]"
          >
            {copy.navConsensus}
          </a>
          <a
            href="#spectrum"
            className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--ink)]"
          >
            {copy.navSpectrum}
          </a>
          {domainClaims.length > 0 && (
            <a
              href="#claims"
              className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--ink)]"
            >
              {copy.navClaims}
            </a>
          )}
          <a
            href="#schools"
            className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--ink)]"
          >
            {copy.navSchools}
          </a>
          <a
            href="#bibliography"
            className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--ink)]"
          >
            {copy.navBibliography} ({brief.citations.length})
          </a>
        </nav>
      </div>

      {/* Editorial Front-Page Broadsheet Header */}
      <header className="border-b border-[var(--rule)] pb-6">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{tDomains(brief.domain)}</span>
            <span aria-hidden="true" className="text-[var(--rule-strong)]">
              ·
            </span>
            <span
              className="font-serif text-[0.9rem] italic"
              style={{ color: consensusColor }}
            >
              {tConsensus(range.consensus_strength)}
            </span>
          </div>
          <span className="tabular hidden text-[0.8rem] text-[var(--ink-faint)] sm:inline">
            {copy.sourcesTierRange(brief.citations.length, minTier, maxTier)}
          </span>
        </div>

        <h1 className="enquete-h1">{pickLocaleText(brief.title, locale)}</h1>
        <p className="enquete-chapo">
          {pickLocaleText(brief.scientific_question, locale)}
        </p>
      </header>

      {/* Section 1: State of Scientific Consensus & Quantified Benchmark Ledger */}
      <section
        id="consensus"
        className="scroll-mt-20 grid grid-cols-1 gap-8 border-b border-[var(--rule)] py-7 lg:grid-cols-[minmax(0,1.45fr)_minmax(0,1fr)] lg:gap-12"
      >
        <div>
          <h2 className="editorial-kicker mb-2.5 text-[var(--ink)]">
            {t("consensusSummaryLabel")}
          </h2>
          <p className="m-0 max-w-[65ch] font-serif text-[1.06rem] leading-[1.64] text-[var(--ink)]">
            {pickLocaleText(brief.consensus_summary, locale)}
          </p>
        </div>

        <dl className="m-0 flex flex-col justify-between gap-4 border-l-0 border-[var(--rule)] pl-0 lg:border-l lg:pl-8">
          <div>
            <dt className="editorial-kicker mb-1">
              {t("centralEstimateLabel")}
            </dt>
            <dd className="tabular m-0 font-serif text-[2.05rem] font-normal leading-tight text-[var(--ink)]">
              {centralFormatted}{" "}
              <span className="text-[1rem] text-[var(--ink-muted)]">
                {unitText}
              </span>
            </dd>
            <p className="mb-0 mt-1 text-[0.82rem] leading-[1.45] text-[var(--ink-muted)]">
              {pickLocaleText(range.metric_label, locale)}
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4 border-t border-[var(--rule)] pt-3.5">
            <div>
              <dt className="editorial-kicker mb-0.5">
                {t("consensusRangeLabel")}
              </dt>
              <dd className="tabular m-0 font-serif text-[1.08rem] text-[var(--ink)]">
                {lowFormatted} – {highFormatted}
              </dd>
            </div>
            <div>
              <dt className="editorial-kicker mb-0.5">
                {copy.filterConsensusPrefix.replace(/[\u202F:]+$/g, "")}
              </dt>
              <dd
                className="m-0 font-serif text-[1.02rem] italic"
                style={{ color: consensusColor }}
              >
                {tConsensus(range.consensus_strength)}
              </dd>
            </div>
          </div>

          <div className="tabular flex flex-wrap gap-x-5 gap-y-1 border-t border-[var(--rule)] pt-3 text-[0.8rem] text-[var(--ink-faint)]">
            <span>{copy.schoolsCount(brief.schools_of_thought.length)}</span>
            <span>
              {copy.sourcesTierRange(brief.citations.length, minTier, maxTier)}
            </span>
          </div>
        </dl>
      </section>

      {/* Section 2: D3/SVG Empirical Consensus Spectrum Plot + Linked Candidates */}
      <EmpiricalConsensusPlot
        brief={brief}
        linkedQuizItems={linkedQuizItems}
        candidatesById={candidatesById}
      />

      {/* Section 3: Linked Campaign Claims (Mediapart Documentary Exhibits, Mode Masqué Safe) */}
      {domainClaims.length > 0 && (
        <section
          id="claims"
          className="scroll-mt-20 border-b border-[var(--rule)] py-7"
        >
          <div className="mb-5">
            <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
              {copy.claimsKicker}
            </div>
            <h2 className="enquete-h2">{copy.claimsHeading}</h2>
            <p className="mb-0 mt-1.5 max-w-[72ch] text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
              {hasDirectLinkedClaims
                ? copy.claimsScopeLinkedNote(domainClaims.length)
                : copy.claimsScopeDomainNote(
                    tDomains(brief.domain),
                    domainClaims.length,
                  )}{" "}
              {evaluatedDomainClaimsCount > 0 ? (
                <span className="font-serif italic text-[var(--accent)]">
                  {copy.claimsEvaluatedSummary(
                    evaluatedDomainClaimsCount,
                    domainClaims.length,
                  )}
                </span>
              ) : null}
              {!allDomainClaimsEvaluated && (
                <>
                  {evaluatedDomainClaimsCount > 0 ? " " : ""}
                  <span className="font-serif italic">
                    {copy.claimAuditPendingExplain}
                  </span>
                </>
              )}
            </p>
          </div>

          <div className="divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {domainClaims.map((claim) => {
              const cand = candidatesById[claim.candidateId];
              const displayName = cand
                ? masked
                  ? tMask("candidateCode", { letter: cand.maskedLetter })
                  : cand.name
                : masked
                  ? tMask("candidateCode", { letter: "?" })
                  : claim.candidateId;

              const evaluation = claim.evaluation;
              const evalScore = evaluation?.empirical_support_score;
              const evalTier = evaluation?.support_tier;

              return (
                <article
                  key={claim.id}
                  className="grid grid-cols-1 gap-4 py-5 lg:grid-cols-[220px_minmax(0,1fr)] lg:gap-8"
                >
                  {/* Candidate Identity Column (Strictly Veiled in Mode Masqué) */}
                  <div className="flex items-start gap-3">
                    {cand && (
                      <CandidatePortrait
                        candidateName={cand.name}
                        maskedLetter={cand.maskedLetter}
                        portraitPlateUrl={cand.portraitPlateUrl}
                        blindSealUrl={cand.blindSealUrl}
                        ringColor={cand.ringColor}
                        ringColorDark={resolveDarkRingColor(
                          cand.ringColor,
                          cand.ringColorDark,
                        )}
                        size={38}
                        dashedRing={cand.status !== "active"}
                      />
                    )}
                    <div className="min-w-0">
                      {!masked && cand ? (
                        <Link
                          href={`/candidats/${cand.id}`}
                          className="font-serif text-[1rem] font-medium text-[var(--ink)] no-underline hover:text-[var(--accent)]"
                        >
                          {displayName}
                        </Link>
                      ) : (
                        <div className="font-serif text-[1rem] font-medium text-[var(--ink)]">
                          {displayName}
                        </div>
                      )}
                      <div className="mt-0.5 text-[0.76rem] text-[var(--ink-faint)]">
                        {!masked && cand ? `${cand.partyShort} · ` : ""}
                        {formatEditorialDate(claim.statementDate, locale)}
                      </div>
                    </div>
                  </div>

                  {/* Documentary Exhibit Body */}
                  <div className="min-w-0">
                    <div className="mb-1.5 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
                      <span className="editorial-kicker text-[var(--ink-muted)]">
                        {tClaimTypes(claim.claimType)}
                      </span>
                      {evaluation ? (
                        <span className="tabular flex flex-wrap items-baseline gap-x-2 text-[0.82rem]">
                          {evalScore != null && evalTier ? (
                            <span className="font-serif italic text-[var(--accent)]">
                              {copy.claimEvaluatedScore(
                                formatClaimScorePercent(evalScore, locale),
                              )}{" "}
                              · {tSupportTiers(evalTier)}
                            </span>
                          ) : null}
                          <span
                            className="font-serif italic"
                            style={{
                              color: getConsensusColor(
                                evaluation.consensus_strength,
                              ),
                            }}
                          >
                            {tConsensus(evaluation.consensus_strength)}
                          </span>
                          {claim.citations.length > 0 && (
                            <span className="text-[0.74rem] text-[var(--ink-faint)]">
                              · {copy.claimCitationsCount(claim.citations.length)}
                            </span>
                          )}
                        </span>
                      ) : (
                        <span className="font-serif text-[0.82rem] italic text-[var(--ink-faint)]">
                          {copy.claimAuditPendingBadge}
                        </span>
                      )}
                    </div>

                    {/* Candidate-blind neutral proposition (always visible) */}
                    <p className="m-0 max-w-[72ch] font-serif text-[1.01rem] leading-[1.54] text-[var(--ink)]">
                      {pickLocaleText(claim.neutralProposition, locale)}
                    </p>

                    {/* Blind-evaluated scientific synthesis (always Mode Masqué safe) */}
                    {evaluation && (
                      <p className="mb-0 mt-2 max-w-[72ch] text-[0.84rem] leading-[1.52] text-[var(--ink-muted)]">
                        {pickLocaleText(evaluation.synthesis, locale)}
                      </p>
                    )}

                    {/* Verbatim quote & outlet: strictly suppressed in Mode Masqué */}
                    {masked ? (
                      <p className="mb-0 mt-2 text-[0.78rem] italic text-[var(--ink-faint)]">
                        {copy.claimMaskedAttribution}
                      </p>
                    ) : (
                      <blockquote className="mb-0 ml-0 mt-2.5 border-l-[2px] border-[var(--accent)] pl-4 font-serif text-[0.9rem] italic leading-[1.5] text-[var(--ink-muted)]">
                        {formatQuote(
                          locale === "fr"
                            ? claim.verbatimQuoteFr
                            : claim.verbatimQuoteEn,
                          locale,
                        )}{" "}
                        <span className="not-italic text-[0.78rem] text-[var(--ink-faint)]">
                          {claim.sourceOutlet ? `· ${claim.sourceOutlet} ` : ""}
                          <a
                            href={claim.sourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="editorial-link"
                          >
                            {copy.claimSourceVerifyLink} ↗
                          </a>
                          {claim.archiveUrl && (
                            <>
                              {" · "}
                              <a
                                href={claim.archiveUrl}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="editorial-link"
                              >
                                {copy.archiveLinkLabel} ↗
                              </a>
                            </>
                          )}
                        </span>
                      </blockquote>
                    )}
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      )}

      {/* Section 4: Schools of Thought Structured Breakdown with Clickable Linked Citations */}
      <section
        id="schools"
        className="scroll-mt-20 border-b border-[var(--rule)] py-7"
      >
        <div className="mb-6">
          <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
            {copy.schoolsKicker}
          </div>
          <h2 className="enquete-h2">{copy.schoolsHeading}</h2>
          <p className="mb-0 mt-1.5 max-w-[74ch] text-[0.86rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.schoolsIntro}
          </p>
        </div>

        <div
          className={`grid grid-cols-1 gap-x-9 gap-y-8 ${
            brief.schools_of_thought.length >= 3
              ? "md:grid-cols-2 lg:grid-cols-3"
              : "md:grid-cols-2"
          }`}
        >
          {brief.schools_of_thought.map((school, idx) => {
            const schoolKey = school.id ?? `school-${idx}`;
            const isSchoolHighlighted = activeSchoolHighlightId === schoolKey;

            return (
              <div
                key={schoolKey}
                className="flex flex-col justify-between border-t-[2px] border-[var(--ochre)] pt-4"
              >
                <div>
                  <div className="editorial-kicker mb-1 text-[var(--ink-faint)]">
                    {copy.schoolOrdinal(idx + 1)}
                  </div>
                  <h3 className="m-0 font-serif text-[1.22rem] font-normal leading-[1.24] tracking-[-0.015em] text-[var(--ink)]">
                    {pickLocaleText(school.label, locale)}
                  </h3>

                  {/* Optional explicit school numeric range when provided */}
                  {(school.estimate_low != null ||
                    school.estimate_high != null) && (
                    <div className="tabular mt-2 text-[0.82rem] text-[var(--accent)]">
                      {copy.schoolEstimateRangeLabel}
                      {locale === "fr" ? "\u202F: " : ": "}
                      {school.estimate_low != null
                        ? formatEmpiricalValue(
                            school.estimate_low,
                            locale,
                            range,
                          )
                        : "–"}
                      {" – "}
                      {school.estimate_high != null
                        ? formatEmpiricalValue(
                            school.estimate_high,
                            locale,
                            range,
                          )
                        : "–"}{" "}
                      {unitText}
                    </div>
                  )}

                  <div className="editorial-kicker mb-1 mt-4">
                    {t("assumptionsLabel")}
                  </div>
                  <p className="m-0 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
                    {pickLocaleText(school.core_assumptions, locale)}
                  </p>

                  <div className="editorial-kicker mb-1 mt-4">
                    {t("estimateLabel")}
                  </div>
                  <p className="m-0 font-serif text-[0.95rem] leading-[1.54] text-[var(--ink)]">
                    {pickLocaleText(school.empirical_estimate_summary, locale)}
                  </p>
                </div>

                {/* Clickable linked scholarly citations (smooth scroll + bibliography highlight) */}
                <div className="mt-5 border-t border-[var(--rule)] pt-3">
                  <div className="editorial-kicker mb-2">
                    {copy.schoolCitationsLabel}
                  </div>
                  <ul className="m-0 flex list-none flex-wrap gap-x-3.5 gap-y-1.5 pl-0 text-[0.8rem]">
                    {school.citation_ids.map((cid) => {
                      const cit = citationById.get(cid);
                      const refIdx = indexByCitationId.get(cid);
                      if (!cit || !refIdx) return null;
                      const shortLabel = formatShortCitationLabel(
                        cit.authors,
                        cit.venue_or_institution,
                        cit.year,
                        locale,
                      );
                      const isActiveCit = highlightedCitationIds.includes(cid);
                      return (
                        <li key={cid}>
                          <button
                            type="button"
                            onClick={() => scrollToCitation(cid)}
                            aria-label={copy.jumpToReferenceAria(
                              refIdx,
                              cit.title,
                            )}
                            className={`tabular inline-flex items-baseline gap-1 pb-[1px] transition-colors duration-150 ${
                              isActiveCit
                                ? "border-b-[1.5px] border-[var(--ochre)] font-medium text-[var(--ink)]"
                                : "border-b border-[var(--link-underline)] text-[var(--accent)] hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
                            }`}
                          >
                            <span className="text-[0.72rem] text-[var(--ink-faint)]">
                              [{refIdx}]
                            </span>
                            <span>{shortLabel}</span>
                            <sup className="text-[0.65rem] text-[var(--ink-faint)]">
                              {locale === "fr" ? `N${cit.tier}` : `T${cit.tier}`}
                            </sup>
                          </button>
                        </li>
                      );
                    })}
                  </ul>

                  <div className="mt-3">
                    <button
                      type="button"
                      onClick={() =>
                        toggleSchoolCitationsHighlight(
                          schoolKey,
                          school.citation_ids,
                        )
                      }
                      className="text-[0.76rem] text-[var(--ink-faint)] underline decoration-[var(--rule-axis)] underline-offset-2 transition-colors duration-150 hover:text-[var(--accent)]"
                    >
                      {isSchoolHighlighted
                        ? copy.schoolClearHighlight
                        : copy.schoolHighlightAll(school.citation_ids.length)}
                    </button>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section 5: Fine-Press Tier 1-3 Primary Bibliography */}
      <section id="bibliography" className="scroll-mt-20 border-b border-[var(--rule)] py-7">
        <div className="mb-4 flex flex-wrap items-end justify-between gap-4">
          <div>
            <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
              {copy.bibliographyKicker}
            </div>
            <h2 className="enquete-h2">{copy.bibliographyHeading}</h2>
            <p className="mb-0 mt-1.5 max-w-[74ch] text-[0.85rem] leading-[1.5] text-[var(--ink-muted)]">
              {copy.bibliographyIntro(brief.citations.length)}
            </p>
          </div>

          {highlightedCitationIds.length > 0 && (
            <div
              className="flex items-baseline gap-3 text-[0.8rem]"
              aria-live="polite"
            >
              {highlightedCitationIds.length === 1 &&
                highlightedCitationIds[0] &&
                indexByCitationId.get(highlightedCitationIds[0]) && (
                  <span className="font-serif italic text-[var(--ink)]">
                    {copy.highlightedRefStatus(
                      indexByCitationId.get(highlightedCitationIds[0]) ?? 1,
                    )}
                  </span>
                )}
              <button
                type="button"
                onClick={() => {
                  setHighlightedCitationIds([]);
                  setActiveSchoolHighlightId(null);
                }}
                className="editorial-link text-[0.78rem]"
              >
                {copy.clearHighlightAction}
              </button>
            </div>
          )}
        </div>

        {/* Whisper-quiet underlined Tier filter (shown when multiple tiers exist) */}
        {presentTiers.length > 1 && (
          <div className="mb-4 flex flex-wrap items-baseline gap-x-4 gap-y-1 border-y border-[var(--rule)] py-2 text-[0.82rem]">
            <span className="font-serif italic text-[var(--ink-faint)]">
              {copy.tierFilterPrefix}
            </span>
            <button
              type="button"
              onClick={() => setTierFilter("all")}
              aria-pressed={tierFilter === "all"}
              className={`pb-[1px] transition-colors duration-150 ${
                tierFilter === "all"
                  ? "border-b-[1.5px] border-[var(--ochre)] font-medium text-[var(--ink)]"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              {copy.tierFilterAll(brief.citations.length)}
            </button>
            {presentTiers.map((tier) => {
              const count = brief.citations.filter(
                (c) => c.tier === tier,
              ).length;
              const active = tierFilter === tier;
              const tierColor = getTierColor(tier);
              return (
                <button
                  key={tier}
                  type="button"
                  onClick={() =>
                    setTierFilter((prev) => (prev === tier ? "all" : tier))
                  }
                  aria-pressed={active}
                  className={`tabular pb-[1px] transition-colors duration-150 ${
                    active
                      ? "font-medium text-[var(--ink)]"
                      : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  }`}
                  style={
                    active
                      ? { borderBottom: `1.5px solid ${tierColor}` }
                      : undefined
                  }
                >
                  {copy.tierShort(tier)}{" "}
                  <span className="text-[0.74rem] text-[var(--ink-faint)]">
                    ({count})
                  </span>
                </button>
              );
            })}
          </div>
        )}

        <ol className="m-0 list-none divide-y divide-[var(--rule)] border-y border-[var(--rule)] pl-0">
          {filteredCitations.map((citation) => {
            const refIndex = indexByCitationId.get(citation.id) ?? 1;
            const isHighlighted = highlightedCitationIds.includes(citation.id);
            const citingSchools = schoolsByCitationId.get(citation.id) ?? [];
            const tierColor = getTierColor(citation.tier);
            const verificationText = citation.verification_source
              ? (copy.verificationLabel[citation.verification_source] ?? null)
              : null;

            return (
              <li
                key={citation.id}
                id={`ref-${citation.id}`}
                data-highlighted={isHighlighted ? "true" : "false"}
                className={`scroll-mt-24 grid grid-cols-1 gap-3 py-4 transition-colors duration-200 md:grid-cols-[44px_minmax(0,1fr)_210px] md:gap-6 ${
                  isHighlighted
                    ? "border-l-[3px] border-l-[var(--ochre)] bg-[var(--paper-recessed)] pl-4 pr-3"
                    : ""
                }`}
              >
                {/* Reference Index Number */}
                <div className="tabular font-serif text-[0.94rem] text-[var(--ink-faint)]">
                  [{String(refIndex).padStart(2, "0")}]
                </div>

                {/* Main Bibliographic Entry */}
                <div className="min-w-0">
                  <a
                    href={citation.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="editorial-link font-serif text-[1.03rem] leading-snug"
                  >
                    {citation.title} ↗
                  </a>

                  <div className="mt-1 text-[0.83rem] leading-[1.45] text-[var(--ink-muted)]">
                    {citation.authors.length > 0 && (
                      <span className="font-medium text-[var(--ink)]">
                        {citation.authors.join(", ")}
                      </span>
                    )}
                    {citation.year ? ` (${citation.year})` : ""}
                    {" · "}
                    <span className="italic">
                      {citation.venue_or_institution}
                    </span>
                  </div>

                  {/* Key excerpt (when provided in corpus) */}
                  {citation.excerpt && (
                    <blockquote className="mb-0 ml-0 mt-2.5 border-l-[1.5px] border-[var(--rule-axis)] pl-3.5 font-serif text-[0.88rem] italic leading-[1.5] text-[var(--ink-muted)]">
                      {formatQuote(citation.excerpt, locale)}
                    </blockquote>
                  )}

                  {/* Clickable DOI / Archive / Verification & School Cross-Reference */}
                  <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1 text-[0.78rem] text-[var(--ink-faint)]">
                    {citation.doi && (
                      <span className="tabular">
                        {copy.doiLabel}{" "}
                        <a
                          href={`https://doi.org/${citation.doi}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {citation.doi}
                        </a>
                      </span>
                    )}
                    {!citation.doi && (
                      <a
                        href={citation.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="editorial-link"
                      >
                        {copy.openSourceLink} ↗
                      </a>
                    )}
                    {citation.archive_url && (
                      <a
                        href={citation.archive_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="editorial-link"
                      >
                        {copy.archiveLinkLabel} ↗
                      </a>
                    )}
                    {verificationText && <span>{verificationText}</span>}
                  </div>

                  {/* School back-references or baseline context role */}
                  <div className="mt-1.5 text-[0.77rem] text-[var(--ink-faint)]">
                    {citingSchools.length > 0 ? (
                      <>
                        <span>{copy.citedBySchoolsPrefix} </span>
                        {citingSchools.map((s, sIdx) => (
                          <span key={s.schoolKey}>
                            {sIdx > 0 ? " · " : ""}
                            <span className="font-serif italic text-[var(--ink-muted)]">
                              {s.label}
                            </span>
                          </span>
                        ))}
                      </>
                    ) : (
                      <span className="font-serif italic">
                        {copy.baselineContextRefNote}
                      </span>
                    )}
                  </div>

                  {/* Tier 4 mandatory orientation disclosure if present */}
                  {citation.orientation_disclosure && (
                    <p className="mb-0 mt-2 border-l-[1.5px] border-[var(--ochre)] pl-2.5 text-[0.77rem] text-[var(--ink-muted)]">
                      {copy.orientationDisclosurePrefix}{" "}
                      {pickLocaleText(citation.orientation_disclosure, locale)}
                    </p>
                  )}
                </div>

                {/* Right Column: Evidence Tier Designation (Hairline Bar, Zero Pills) */}
                <div className="flex flex-col items-start md:items-end md:text-right">
                  <div className="inline-flex items-center gap-2">
                    <span
                      aria-hidden="true"
                      className="inline-block h-[2px] w-4"
                      style={{ backgroundColor: tierColor }}
                    />
                    <span
                      className="editorial-kicker"
                      style={{ color: tierColor }}
                    >
                      {copy.tierShort(citation.tier)}
                    </span>
                  </div>
                  <span className="mt-0.5 text-[0.75rem] leading-[1.35] text-[var(--ink-faint)]">
                    {copy.tierDescriptor[citation.tier]}
                  </span>
                </div>
              </li>
            );
          })}
        </ol>
      </section>

      {/* Section 6: Editorial Foot Navigation Between the 12 Flagship Briefs */}
      {(previousBrief || nextBrief) && (
        <nav
          aria-label={copy.adjacentHeading}
          className="grid grid-cols-1 gap-6 pt-6 sm:grid-cols-2"
        >
          <div>
            {previousBrief && (
              <div>
                <div className="editorial-kicker mb-1">
                  ← {copy.previousBrief}
                </div>
                <Link
                  href={`/themes/${previousBrief.slug}`}
                  className="editorial-link font-serif text-[1.06rem] leading-snug"
                >
                  {pickLocaleText(previousBrief.title, locale)}
                </Link>
              </div>
            )}
          </div>
          <div className="sm:text-right">
            {nextBrief && (
              <div>
                <div className="editorial-kicker mb-1">
                  {copy.nextBrief} →
                </div>
                <Link
                  href={`/themes/${nextBrief.slug}`}
                  className="editorial-link font-serif text-[1.06rem] leading-snug"
                >
                  {pickLocaleText(nextBrief.title, locale)}
                </Link>
              </div>
            )}
          </div>
        </nav>
      )}
    </article>
  );
}
