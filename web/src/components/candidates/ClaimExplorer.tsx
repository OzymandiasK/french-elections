"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import {
  CORE_DOMAINS,
  type ClaimSourceType,
  type ClaimType,
  type ConsensusStrength,
  type PolicyDomain,
} from "@/lib/schemas";
import {
  formatEditorialDate,
  formatQuote,
  pickLocaleText,
} from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { formatClaimScorePercent, formatModelScore } from "@/lib/veracity-uncertainty";
import { isUnscoredNormative, normativeClaimText } from "@/lib/claim-status";
import {
  consensusWeightLabel,
  extractYouTubeInfo,
  formatHostLabel,
  getCandidateCopy,
  tierDescription,
  type ExtendedHydratedClaim,
} from "./copy";
import { YouTubeNoCookieFacade } from "./YouTubeNoCookieFacade";

interface ClaimExplorerProps {
  claims: readonly ExtendedHydratedClaim[];
  locale: AppLocale;
}

const SOURCE_TYPES: readonly ClaimSourceType[] = [
  "official_program",
  "public_statement",
  "party_platform",
  "parliamentary_record",
];

const CLAIM_TYPES: readonly ClaimType[] = [
  "empirical_fact",
  "causal_policy",
  "fiscal_legal_feasibility",
  "normative_value",
];

function consensusColorVar(strength: ConsensusStrength): string {
  switch (strength) {
    case "high":
      return "var(--cons-high)";
    case "moderate":
      return "var(--cons-mod)";
    case "contested":
      return "var(--cons-cont)";
    case "insufficient_data":
      return "var(--ink-faint)";
  }
}

export function ClaimExplorer({ claims, locale }: ClaimExplorerProps) {
  const tDomains = useTranslations("domains");
  const tSources = useTranslations("sourceTypes");
  const tTypes = useTranslations("claimTypes");
  const tConsensus = useTranslations("consensus");
  const tTiers = useTranslations("supportTiers");
  const { masked, setMasked } = useModeMasque();
  const copy = getCandidateCopy(locale);

  const [domainFilter, setDomainFilter] = useState<PolicyDomain | "all">("all");
  const [sourceFilter, setSourceFilter] = useState<ClaimSourceType | "all">(
    "all",
  );
  const [typeFilter, setTypeFilter] = useState<ClaimType | "all">("all");
  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({});

  const hasEvaluated = useMemo(
    () => claims.some((c) => c.evaluation !== null),
    [claims],
  );

  const presentDomains = useMemo(() => {
    const set = new Set(claims.map((c) => c.domain));
    return CORE_DOMAINS.filter((d) => set.has(d));
  }, [claims]);

  const presentSources = useMemo(() => {
    const set = new Set(claims.map((c) => c.sourceType));
    return SOURCE_TYPES.filter((s) => set.has(s));
  }, [claims]);

  const presentTypes = useMemo(() => {
    const set = new Set(claims.map((c) => c.claimType));
    return CLAIM_TYPES.filter((ct) => set.has(ct));
  }, [claims]);

  const filteredClaims = useMemo(() => {
    return claims.filter((c) => {
      if (domainFilter !== "all" && c.domain !== domainFilter) return false;
      if (sourceFilter !== "all" && c.sourceType !== sourceFilter) return false;
      if (typeFilter !== "all" && c.claimType !== typeFilter) return false;
      return true;
    });
  }, [claims, domainFilter, sourceFilter, typeFilter]);

  const isFiltered =
    domainFilter !== "all" || sourceFilter !== "all" || typeFilter !== "all";

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  return (
    <section
      id="affirmations"
      className="scroll-mt-16 border-b border-[var(--rule)] py-8"
    >
      <div className="mb-1 editorial-kicker">{copy.claimsKicker}</div>
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 className="enquete-h2">{copy.claimsHeading}</h2>
        {claims.length > 0 && (
          <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
            {copy.claimsCountLabel
              .replace("{shown}", String(filteredClaims.length))
              .replace("{total}", String(claims.length))}
          </span>
        )}
      </div>

      <p className="mb-4 mt-1.5 max-w-[72ch] text-[0.86rem] leading-[1.5] text-[var(--ink-muted)]">
        {hasEvaluated ? copy.claimsIntroEvaluated : copy.claimsIntroPending}
      </p>

      {claims.length === 0 ? (
        <p className="m-0 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
          {copy.claimsEmptyCorpus}
        </p>
      ) : (
        <>
          {/* Bret Victor Inline Filter Bar */}
          <div className="lens-line flex-wrap">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
              <span className="text-[0.82rem] text-[var(--ink-faint)]">
                {copy.claimsFilterPrefix}
              </span>

              <label className="inline-flex items-center">
                <span className="sr-only">{tDomains("all")}</span>
                <select
                  value={domainFilter}
                  onChange={(e) =>
                    setDomainFilter(e.target.value as PolicyDomain | "all")
                  }
                  data-filtered={domainFilter !== "all" ? "true" : "false"}
                  className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
                >
                  <option
                    value="all"
                    className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                  >
                    {tDomains("all")}
                  </option>
                  {presentDomains.map((dom) => (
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

              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>

              <label className="inline-flex items-center">
                <span className="sr-only">{tSources("all")}</span>
                <select
                  value={sourceFilter}
                  onChange={(e) =>
                    setSourceFilter(e.target.value as ClaimSourceType | "all")
                  }
                  data-filtered={sourceFilter !== "all" ? "true" : "false"}
                  className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
                >
                  <option
                    value="all"
                    className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                  >
                    {tSources("all")}
                  </option>
                  {presentSources.map((src) => (
                    <option
                      key={src}
                      value={src}
                      className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                    >
                      {tSources(src)}
                    </option>
                  ))}
                </select>
              </label>

              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>

              <label className="inline-flex items-center">
                <span className="sr-only">{tTypes("all")}</span>
                <select
                  value={typeFilter}
                  onChange={(e) =>
                    setTypeFilter(e.target.value as ClaimType | "all")
                  }
                  data-filtered={typeFilter !== "all" ? "true" : "false"}
                  className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
                >
                  <option
                    value="all"
                    className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                  >
                    {tTypes("all")}
                  </option>
                  {presentTypes.map((ct) => (
                    <option
                      key={ct}
                      value={ct}
                      className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                    >
                      {tTypes(ct)}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {isFiltered && (
              <button
                type="button"
                onClick={() => {
                  setDomainFilter("all");
                  setSourceFilter("all");
                  setTypeFilter("all");
                }}
                className="editorial-link text-[0.8rem]"
              >
                {copy.claimsReset}
              </button>
            )}
          </div>

          {filteredClaims.length === 0 ? (
            <p className="mt-5 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
              {copy.claimsEmptyFiltered}
            </p>
          ) : (
            <div className="mt-2 divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
              {filteredClaims.map((claim, claimIdx) => {
                const isExpanded = Boolean(expandedIds[claim.id]);
                const detailDomId = masked
                  ? `claim-detail-${claimIdx}`
                  : `claim-detail-${claim.id}`;
                const evaluation = claim.evaluation;
                const youtubeEmbed = extractYouTubeInfo(
                  claim.sourceUrl,
                  claim.youtubeVideoId,
                  claim.youtubeTimestampSeconds,
                );
                const sortedCitations = [...claim.citations].sort(
                  (a, b) => a.tier - b.tier,
                );

                return (
                  <article key={claim.id} className="py-5">
                    {/* Layer 1: At-a-Glance Editorial Claim Card */}
                    <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_210px] md:items-start md:gap-8">
                      <div>
                        <div className="mb-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[0.76rem] text-[var(--ink-faint)]">
                          <span className="editorial-kicker text-[var(--ink-muted)]">
                            {tDomains(claim.domain)}
                          </span>
                          <span aria-hidden="true">·</span>
                          <span>{tTypes(claim.claimType)}</span>
                          <span aria-hidden="true">·</span>
                          <span>{tSources(claim.sourceType)}</span>
                          <span aria-hidden="true">·</span>
                          <time dateTime={claim.statementDate}>
                            {formatEditorialDate(claim.statementDate, locale)}
                          </time>
                          {!masked && claim.sourceOutlet && (
                            <>
                              <span aria-hidden="true">·</span>
                              <span className="text-[var(--ink-muted)]">
                                {claim.sourceOutlet}
                              </span>
                            </>
                          )}
                        </div>

                        <p className="m-0 max-w-[68ch] font-serif text-[1.06rem] leading-[1.48] text-[var(--ink)]">
                          {pickLocaleText(claim.neutralProposition, locale)}
                        </p>

                        <div className="mt-2.5 flex flex-wrap items-center gap-x-5 gap-y-1.5">
                          <button
                            type="button"
                            onClick={() => toggleExpand(claim.id)}
                            aria-expanded={isExpanded}
                            aria-controls={detailDomId}
                            className="inline-flex items-center gap-1.5 border-b border-[var(--ochre)] pb-[1px] text-[0.8rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.98]"
                          >
                            <span>
                              {isExpanded
                                ? copy.claimCollapse
                                : copy.claimExpand}
                            </span>
                            <span
                              aria-hidden="true"
                              className="inline-block text-[0.7rem] transition-transform duration-150"
                              style={{
                                transform: isExpanded
                                  ? "rotate(180deg)"
                                  : "rotate(0deg)",
                              }}
                            >
                              ▾
                            </span>
                          </button>

                          {!masked && (
                            <a
                              href={claim.sourceUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link text-[0.78rem]"
                            >
                              {formatHostLabel(claim.sourceUrl)} ↗
                            </a>
                          )}

                          {!masked && claim.archiveUrl && (
                            <a
                              href={claim.archiveUrl}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link text-[0.78rem]"
                            >
                              {copy.claimArchiveSnapshot} ↗
                            </a>
                          )}

                          {!masked && youtubeEmbed && (
                            <span className="text-[0.76rem] text-[var(--ink-faint)]">
                              ▶ YouTube
                            </span>
                          )}
                        </div>
                      </div>

                      {/* Layer 1 Right Column: Orthogonal 2D Verdict or Honest Pending State */}
                      <div className="border-t border-[var(--rule)] pt-3 md:border-l md:border-t-0 md:pl-5 md:pt-0">
                        {evaluation ? (
                          <div>
                            {evaluation.empirical_support_score != null && (
                              <div className="tabular font-serif text-[1.5rem] leading-none text-[var(--ink)]">
                                {formatClaimScorePercent(
                                  evaluation.empirical_support_score,
                                  locale,
                                )}
                              </div>
                            )}
                            {evaluation.support_tier && (
                              <div className="mt-1 font-serif text-[0.9rem] italic text-[var(--accent)]">
                                {tTiers(evaluation.support_tier)}
                              </div>
                            )}
                            <div
                              className="mt-1 text-[0.76rem] font-medium"
                              style={{
                                color: consensusColorVar(
                                  evaluation.consensus_strength,
                                ),
                              }}
                            >
                              {tConsensus(evaluation.consensus_strength)}
                            </div>
                          </div>
                        ) : (
                          <div>
                            <div className="font-serif text-[0.92rem] italic text-[var(--ink-muted)]">
                              {isUnscoredNormative(claim)
                                ? normativeClaimText(locale).badge
                                : copy.claimPendingBadge}
                            </div>
                            <div className="mt-1 text-[0.75rem] text-[var(--ink-faint)]">
                              {tSources(claim.sourceType)}
                            </div>
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Layer 2: Progressive Documentary Breakdown */}
                    {isExpanded && (
                      <div
                        id={detailDomId}
                        className="mt-5 border-l-2 border-[var(--rule-axis)] pl-4 sm:pl-6"
                      >
                        {/* 1. Verbatim Quote (Mediapart documentary exhibit) */}
                        <div>
                          <div className="editorial-kicker mb-1.5">
                            {copy.claimVerbatimHeading}
                          </div>
                          {masked ? (
                            <div className="flex flex-wrap items-baseline justify-between gap-3 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-3.5 py-2.5 text-[0.82rem] italic text-[var(--ink-muted)]">
                              <span>{copy.claimVerbatimMasked}</span>
                              <button
                                type="button"
                                onClick={() => setMasked(false)}
                                className="not-italic font-medium text-[var(--accent)] border-b border-[var(--ochre)] pb-[1px]"
                              >
                                {copy.unmaskQuickCta}
                              </button>
                            </div>
                          ) : (
                            <>
                              <blockquote className="m-0 max-w-[66ch] border-l-2 border-[var(--accent)] pl-4 font-serif text-[0.98rem] italic leading-[1.55] text-[var(--ink)]">
                                {formatQuote(claim.verbatimQuoteFr, "fr")}
                              </blockquote>
                              {locale === "en" &&
                                claim.verbatimQuoteEn &&
                                claim.verbatimQuoteEn !==
                                  claim.verbatimQuoteFr && (
                                  <p className="mb-0 mt-2 max-w-[66ch] pl-4 text-[0.84rem] leading-[1.5] text-[var(--ink-muted)]">
                                    {formatQuote(claim.verbatimQuoteEn, "en")}
                                  </p>
                                )}
                              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 pl-4 text-[0.78rem] text-[var(--ink-faint)]">
                                <a
                                  href={claim.sourceUrl}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="editorial-link"
                                >
                                  {copy.claimPrimarySource} (
                                  {formatHostLabel(claim.sourceUrl)}) ↗
                                </a>
                                {claim.archiveUrl && (
                                  <a
                                    href={claim.archiveUrl}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="editorial-link"
                                  >
                                    {copy.claimArchiveSnapshot} ↗
                                  </a>
                                )}
                              </div>
                            </>
                          )}
                        </div>

                        {/* Zero-Cookie YouTube Facade whenever claim has YouTube URL/video ID */}
                        {!masked && youtubeEmbed && (
                          <YouTubeNoCookieFacade
                            embed={youtubeEmbed}
                            locale={locale}
                            title={pickLocaleText(
                              claim.neutralProposition,
                              locale,
                            )}
                          />
                        )}

                        {/* 2. Neutral De-Identified Proposition */}
                        <div className="mt-4 border-t border-[var(--rule)] pt-3.5">
                          <div className="flex flex-wrap items-baseline justify-between gap-2">
                            <span className="editorial-kicker">
                              {copy.claimNeutralHeading}
                            </span>
                            {claim.blindId && (
                              <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
                                {copy.claimBlindToken}
                                {locale === "fr" ? "\u202F: " : ": "}
                                {claim.blindId.slice(0, 8)}
                              </span>
                            )}
                          </div>
                          <p className="mb-0 mt-1 max-w-[68ch] text-[0.86rem] leading-[1.52] text-[var(--ink-muted)]">
                            {pickLocaleText(claim.neutralProposition, locale)}
                          </p>
                        </div>

                        {/* 3. Full Scientific Evaluation OR Honest Pending Breakdown */}
                        {evaluation ? (
                          <div className="mt-4 space-y-5 border-t border-[var(--rule)] pt-4">
                            {/* Synthesis + Cross-model check */}
                            <div>
                              <div className="editorial-kicker mb-1">
                                {copy.claimSynthesisHeading}
                              </div>
                              <p className="m-0 max-w-[68ch] font-serif text-[0.96rem] leading-[1.54] text-[var(--ink)]">
                                {pickLocaleText(evaluation.synthesis, locale)}
                              </p>
                              <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[0.76rem] text-[var(--ink-faint)]">
                                <span>
                                  {consensusWeightLabel(
                                    evaluation.consensus_strength,
                                    locale,
                                  )}
                                </span>
                                {evaluation.cross_model_scores && (
                                  <span className="tabular">
                                    · {copy.claimCrossModelLabel}
                                    {locale === "fr" ? "\u202F: " : ": "}
                                    {formatModelScore(evaluation.cross_model_scores.gemini_score, locale)}{" "}
                                    /{" "}
                                    {formatModelScore(evaluation.cross_model_scores.claude_score, locale)}
                                    {evaluation.cross_model_scores
                                      .reconciliation_triggered && (
                                      <span className="ml-1.5 text-[var(--ochre)]">
                                        ({copy.claimCrossModelEscalated})
                                      </span>
                                    )}
                                  </span>
                                )}
                              </div>
                            </div>

                            {/* Steelman & Counter-Evidence side by side */}
                            <div className="grid grid-cols-1 gap-5 border-t border-[var(--rule)] pt-4 md:grid-cols-2">
                              <div>
                                <div className="editorial-kicker mb-1 text-[var(--accent)]">
                                  {copy.claimSteelmanHeading}
                                </div>
                                <p className="m-0 text-[0.85rem] leading-[1.54] text-[var(--ink-muted)]">
                                  {pickLocaleText(evaluation.steelman, locale)}
                                </p>
                              </div>
                              <div className="border-t border-[var(--rule)] pt-4 md:border-l md:border-t-0 md:pl-5 md:pt-0">
                                <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
                                  {copy.claimCounterHeading}
                                </div>
                                <p className="m-0 text-[0.85rem] leading-[1.54] text-[var(--ink-muted)]">
                                  {pickLocaleText(
                                    evaluation.counter_evidence,
                                    locale,
                                  )}
                                </p>
                              </div>
                            </div>

                            {/* Schools of Thought */}
                            {evaluation.schools_of_thought.length > 0 && (
                              <div className="border-t border-[var(--rule)] pt-4">
                                <div className="editorial-kicker mb-2.5">
                                  {copy.claimSchoolsHeading}
                                </div>
                                <div className="divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
                                  {evaluation.schools_of_thought.map(
                                    (school, idx) => (
                                      <div
                                        key={school.id ?? idx}
                                        className="py-3"
                                      >
                                        <div className="font-serif text-[0.96rem] font-medium text-[var(--ink)]">
                                          {pickLocaleText(school.label, locale)}
                                        </div>
                                        <p className="mb-0 mt-1 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                                          <strong className="font-medium text-[var(--ink)]">
                                            {copy.claimAssumptions}
                                            {locale === "fr"
                                              ? "\u202F: "
                                              : ": "}
                                          </strong>
                                          {pickLocaleText(
                                            school.core_assumptions,
                                            locale,
                                          )}
                                        </p>
                                        <p className="mb-0 mt-1 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                                          <strong className="font-medium text-[var(--ink)]">
                                            {copy.claimEmpiricalOrder}
                                            {locale === "fr"
                                              ? "\u202F: "
                                              : ": "}
                                          </strong>
                                          {pickLocaleText(
                                            school.empirical_estimate_summary,
                                            locale,
                                          )}
                                        </p>
                                      </div>
                                    ),
                                  )}
                                </div>
                              </div>
                            )}

                            {/* Verified Tier 1–4 Citations */}
                            {sortedCitations.length > 0 && (
                              <div className="border-t border-[var(--rule)] pt-4">
                                <div className="editorial-kicker mb-2.5">
                                  {copy.claimCitationsHeading}
                                </div>
                                <ol className="m-0 list-none divide-y divide-[var(--rule)] border-y border-[var(--rule)] p-0">
                                  {sortedCitations.map((cit) => (
                                    <li key={cit.id} className="py-2.5">
                                      <div className="flex flex-wrap items-baseline justify-between gap-2 text-[0.74rem] text-[var(--ink-faint)]">
                                        <span className="font-medium text-[var(--ink-muted)]">
                                          {tierDescription(cit.tier, locale)}
                                        </span>
                                        <span>
                                          {cit.stance === "supporting"
                                            ? copy.claimStanceSupporting
                                            : cit.stance === "contradicting"
                                              ? copy.claimStanceContradicting
                                              : copy.claimStanceContextual}
                                        </span>
                                      </div>
                                      <div className="mt-1 text-[0.84rem] text-[var(--ink)]">
                                        <a
                                          href={cit.url}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="editorial-link font-medium"
                                        >
                                          {cit.title} ↗
                                        </a>
                                      </div>
                                      <div className="mt-0.5 text-[0.78rem] text-[var(--ink-muted)]">
                                        {cit.authors.length > 0
                                          ? `${cit.authors.join(", ")} · `
                                          : ""}
                                        {cit.venue_or_institution}
                                        {cit.year ? ` (${cit.year})` : ""}
                                        {cit.doi && (
                                          <>
                                            {" · "}
                                            <a
                                              href={`https://doi.org/${cit.doi}`}
                                              target="_blank"
                                              rel="noopener noreferrer"
                                              className="editorial-link"
                                            >
                                              DOI
                                              {locale === "fr"
                                                ? "\u202F: "
                                                : ": "}
                                              {cit.doi}
                                            </a>
                                          </>
                                        )}
                                        {cit.published_on && (
                                          <>
                                            {" · "}
                                            {copy.claimCitationPublishedOn}{" "}
                                            {formatEditorialDate(
                                              cit.published_on,
                                              locale,
                                            )}
                                          </>
                                        )}
                                        {cit.archive_url ? (
                                          <>
                                            {" · "}
                                            <a
                                              href={cit.archive_url}
                                              target="_blank"
                                              rel="noopener noreferrer"
                                              className="editorial-link"
                                            >
                                              {copy.claimArchiveSnapshot} ↗
                                            </a>
                                          </>
                                        ) : (
                                          cit.archive_local_path && (
                                            <>
                                              {" · "}
                                              <span
                                                title={
                                                  cit.archive_sha256
                                                    ? `SHA-256${locale === "fr" ? "\u202F: " : ": "}${cit.archive_sha256}`
                                                    : undefined
                                                }
                                              >
                                                {copy.claimArchiveLocalCopy}
                                              </span>
                                            </>
                                          )
                                        )}
                                      </div>
                                      {(cit.verbatim_quote || cit.excerpt) &&
                                        (masked ? (
                                          <p className="mb-0 mt-1.5 text-[0.76rem] italic text-[var(--ink-faint)]">
                                            {copy.claimCitationMasked}
                                          </p>
                                        ) : (
                                          <div className="mt-1.5 space-y-1.5">
                                            {cit.verbatim_quote && (
                                              <figure className="m-0">
                                                <figcaption className="text-[0.7rem] uppercase tracking-[0.06em] text-[var(--ink-faint)]">
                                                  {copy.claimCitationQuoteLabel}
                                                </figcaption>
                                                <blockquote
                                                  className="m-0 border-l-2 border-[var(--accent)] pl-3 font-serif text-[0.86rem] italic leading-[1.5] text-[var(--ink)]"
                                                >
                                                  {formatQuote(
                                                    cit.verbatim_quote,
                                                    locale,
                                                  )}
                                                </blockquote>
                                              </figure>
                                            )}
                                            {cit.excerpt && (
                                              <div>
                                                <div className="text-[0.7rem] uppercase tracking-[0.06em] text-[var(--ink-faint)]">
                                                  {copy.claimCitationExcerptLabel}
                                                </div>
                                                <p className="m-0 text-[0.8rem] leading-[1.5] text-[var(--ink-muted)]">
                                                  {cit.excerpt}
                                                </p>
                                                <p className="mb-0 mt-0.5 text-[0.7rem] italic text-[var(--ink-faint)]">
                                                  {copy.claimCitationExcerptNote}
                                                </p>
                                              </div>
                                            )}
                                          </div>
                                        ))}
                                      {cit.tier === 4 &&
                                        cit.orientation_disclosure && (
                                          <p className="mb-0 mt-1 text-[0.76rem] italic text-[var(--ink-faint)]">
                                            {copy.claimTier4Disclosure}
                                            {locale === "fr"
                                              ? "\u202F: "
                                              : ": "}
                                            {pickLocaleText(
                                              cit.orientation_disclosure,
                                              locale,
                                            )}
                                          </p>
                                        )}
                                    </li>
                                  ))}
                                </ol>
                              </div>
                            )}

                            {/* Revision History (veiled in Mode Masqué to prevent source/URL leaks) */}
                            {!masked && claim.revisions && claim.revisions.length > 0 && (
                              <div className="border-t border-[var(--rule)] pt-4">
                                <div className="editorial-kicker mb-2">
                                  {copy.claimRevisionsHeading}
                                </div>
                                <ul className="m-0 list-none space-y-2 p-0 text-[0.8rem] text-[var(--ink-muted)]">
                                  {claim.revisions.map((rev) => (
                                    <li
                                      key={rev.revision_id}
                                      className="flex flex-wrap items-baseline gap-x-2"
                                    >
                                      <time
                                        dateTime={rev.revised_at}
                                        className="tabular text-[var(--ink-faint)]"
                                      >
                                        {formatEditorialDate(
                                          rev.revised_at,
                                          locale,
                                        )}
                                      </time>
                                      <span>·</span>
                                      <span>
                                        {pickLocaleText(rev.reason, locale)}
                                      </span>
                                      {rev.previous_score != null &&
                                        rev.new_score != null && (
                                          <span className="tabular text-[var(--ink)]">
                                            (
                                            {formatClaimScorePercent(rev.previous_score, locale)}{" "}
                                            →{" "}
                                            {formatClaimScorePercent(rev.new_score, locale)}
                                            )
                                          </span>
                                        )}
                                      {!masked && rev.archive_url && (
                                        <a
                                          href={rev.archive_url}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="editorial-link text-[0.76rem]"
                                        >
                                          {copy.claimArchiveSnapshot} ↗
                                        </a>
                                      )}
                                    </li>
                                  ))}
                                </ul>
                              </div>
                            )}
                          </div>
                        ) : isUnscoredNormative(claim) ? (
                          <div className="mt-4 border-t border-[var(--rule)] pt-3.5">
                            <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
                              {normativeClaimText(locale).badge}
                            </div>
                            <p className="m-0 max-w-[66ch] text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
                              {normativeClaimText(locale).body}
                            </p>
                          </div>
                        ) : (
                          <div className="mt-4 border-t border-[var(--rule)] pt-3.5">
                            <div className="editorial-kicker mb-1 text-[var(--ink-muted)]">
                              {copy.claimPendingBreakdownTitle}
                            </div>
                            <p className="m-0 max-w-[66ch] text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
                              {copy.claimPendingBreakdownBody}{" "}
                              <Link href="/methode" className="editorial-link">
                                {copy.claimSeeProtocol} →
                              </Link>
                            </p>
                          </div>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          )}
        </>
      )}
    </section>
  );
}
