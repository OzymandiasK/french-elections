"use client";

import { useMemo } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import type { TopicBriefSeed } from "@/lib/schemas";
import {
  formatEditorialDate,
  formatLocalizedUnit,
  formatNumber,
  pickLocaleText,
} from "@/lib/typography";
import { isEvidenceUnderReview } from "@/lib/evidence";
import { EvidenceUnderReviewLabel } from "@/components/layout/EvidenceUnderReviewLabel";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import {
  formatHostLabel,
  getCandidateCopy,
  stanceShortLabel,
} from "./copy";

interface MacroFiscalRealityCheckProps {
  candidate: HydratedCandidate;
  coreItems: readonly HydratedQuizItem[];
  topicBriefs: readonly TopicBriefSeed[];
  locale: AppLocale;
}

const FLAGSHIP_FISCAL_SLUGS = [
  "public-debt-deficit",
  "pensions-retirement-age",
  "wealth-capital-taxation",
  "nuclear-renewables-grid",
] as const;

export function MacroFiscalRealityCheck({
  candidate,
  coreItems,
  topicBriefs,
  locale,
}: MacroFiscalRealityCheckProps) {
  const tConsensus = useTranslations("consensus");
  const tDomains = useTranslations("domains");
  const { masked } = useModeMasque();
  const copy = getCandidateCopy(locale);

  const fiscalBriefs = useMemo(() => {
    const bySlug = new Map(topicBriefs.map((b) => [b.slug, b]));
    return FLAGSHIP_FISCAL_SLUGS.map((slug) => bySlug.get(slug)).filter(
      (b): b is TopicBriefSeed => Boolean(b),
    );
  }, [topicBriefs]);

  const fiscalClaims = useMemo(
    () =>
      candidate.claims.filter(
        (c) =>
          c.claimType === "fiscal_legal_feasibility" ||
          c.domain === "budget_debt" ||
          c.domain === "economy_tax",
      ),
    [candidate.claims],
  );

  return (
    <section id="bilan-budgetaire" className="scroll-mt-16 py-8">
      <div className="mb-1 editorial-kicker">{copy.fiscalKicker}</div>
      <h2 className="enquete-h2">{copy.fiscalHeading}</h2>
      <p className="mb-6 mt-1.5 max-w-[74ch] text-[0.86rem] leading-[1.52] text-[var(--ink-muted)]">
        {copy.fiscalSubtitle}
      </p>

      {/* Flagship 4-Axis Macro & Fiscal Reality Table */}
      <div className="hidden grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] gap-8 border-b border-[var(--rule-axis)] pb-2 text-[0.72rem] font-medium uppercase tracking-[0.09em] text-[var(--ink-faint)] lg:grid">
        <div>{copy.fiscalCandidateCol}</div>
        <div>{copy.fiscalRealityCol}</div>
      </div>

      <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
        {fiscalBriefs.map((brief) => {
          const linkedItems = coreItems.filter(
            (q) => q.linkedTopicBriefId === brief.id,
          );
          const candidateStances = linkedItems.map((item) => ({
            item,
            pos:
              item.candidate_positions.find(
                (p) => p.candidate_id === candidate.id,
              ) ?? null,
          }));
          const matchingDomainClaims = candidate.claims.filter(
            (c) => c.domain === brief.domain,
          );

          const topInstitutions = Array.from(
            new Set(brief.citations.map((c) => c.venue_or_institution)),
          ).slice(0, 3);

          const unit = formatLocalizedUnit(brief.empirical_range.unit, locale);

          return (
            <div
              key={brief.id}
              className="grid grid-cols-1 gap-6 py-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)] lg:gap-8"
            >
              {/* Candidate Side */}
              <div>
                <div className="mb-1 flex flex-wrap items-baseline justify-between gap-2">
                  <span className="editorial-kicker text-[var(--ink-muted)]">
                    {tDomains(brief.domain)}
                  </span>
                </div>
                <h3 className="m-0 font-serif text-[1.12rem] font-normal leading-[1.28] text-[var(--ink)]">
                  <Link
                    href={`/themes/${brief.slug}`}
                    className="text-[var(--ink)] no-underline hover:text-[var(--accent)] transition-colors duration-150"
                  >
                    {pickLocaleText(brief.title, locale)}
                  </Link>
                </h3>

                {candidateStances.some((s) => s.pos && s.pos.stance !== null) ? (
                  <div className="mt-3 space-y-2.5">
                    {candidateStances.map(({ item, pos }) => {
                      if (!pos || pos.stance === null) return null;
                      return (
                        <div key={item.id}>
                          <div className="text-[0.82rem] font-medium text-[var(--accent)]">
                            {stanceShortLabel(pos.stance, locale)}
                          </div>
                          {isEvidenceUnderReview(pos) && (
                            <div className="mt-1">
                              <EvidenceUnderReviewLabel />
                            </div>
                          )}
                          <p className="mb-0 mt-1 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                            {!masked && pos.rationale
                              ? pickLocaleText(pos.rationale, locale)
                              : pickLocaleText(item.statement, locale)}
                          </p>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <p className="mb-0 mt-2.5 text-[0.82rem] italic text-[var(--ink-faint)]">
                    {copy.fiscalNoStance}
                  </p>
                )}

                {matchingDomainClaims.length > 0 && (
                  <div className="mt-3 border-l-2 border-[var(--ochre)] pl-3 text-[0.8rem] text-[var(--ink-muted)]">
                    {pickLocaleText(
                      matchingDomainClaims[0]!.neutralProposition,
                      locale,
                    )}
                  </div>
                )}
              </div>

              {/* Scientific & Institutional Reality Check Side */}
              <div className="border-t border-[var(--rule)] pt-4 lg:border-l lg:border-t-0 lg:pl-7 lg:pt-0">
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="text-[0.78rem] font-medium text-[var(--ink)]">
                    {pickLocaleText(brief.empirical_range.metric_label, locale)}
                  </span>
                  <span className="text-[0.74rem] text-[var(--accent)]">
                    {tConsensus(brief.empirical_range.consensus_strength)}
                  </span>
                </div>

                <div className="mt-1.5 flex flex-wrap items-baseline gap-x-5 gap-y-1 tabular">
                  <span className="font-serif text-[1.18rem] text-[var(--ink)]">
                    {formatNumber(brief.empirical_range.low, locale, 1)} –{" "}
                    {formatNumber(brief.empirical_range.high, locale, 1)}{" "}
                    <span className="font-sans text-[0.78rem] text-[var(--ink-muted)]">
                      {unit}
                    </span>
                  </span>
                  <span className="text-[0.78rem] text-[var(--ink-faint)]">
                    {copy.fiscalCentralEst}
                    {locale === "fr" ? "\u202F: " : ": "}
                    <strong className="font-medium text-[var(--ink)]">
                      {formatNumber(
                        brief.empirical_range.central_estimate,
                        locale,
                        1,
                      )}
                    </strong>
                  </span>
                </div>

                <p className="mb-0 mt-2 text-[0.82rem] leading-[1.5] text-[var(--ink-muted)]">
                  {pickLocaleText(brief.consensus_summary, locale)}
                </p>

                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-[0.76rem]">
                  <span className="text-[var(--ink-faint)]">
                    {topInstitutions.join(" · ")}
                  </span>
                  <Link
                    href={`/themes/${brief.slug}`}
                    className="editorial-link shrink-0 font-medium"
                  >
                    {copy.fiscalReadBrief} →
                  </Link>
                </div>
              </div>
            </div>
          );
        })}
      </div>

      {/* Tracked Fiscal & Budgetary Feasibility Claims */}
      <div className="mt-6">
        <div className="editorial-kicker mb-2.5">
          {copy.fiscalTrackedClaimsTitle}
        </div>
        {fiscalClaims.length > 0 ? (
          <ul className="m-0 list-none divide-y divide-[var(--rule)] border-y border-[var(--rule)] p-0">
            {fiscalClaims.map((claim) => (
              <li
                key={claim.id}
                className="flex flex-col gap-2 py-3 sm:flex-row sm:items-baseline sm:justify-between sm:gap-6"
              >
                <div className="min-w-0">
                  <div className="text-[0.74rem] text-[var(--ink-faint)]">
                    {tDomains(claim.domain)} ·{" "}
                    <time dateTime={claim.statementDate}>
                      {formatEditorialDate(claim.statementDate, locale)}
                    </time>
                  </div>
                  <p className="mb-0 mt-0.5 font-serif text-[0.95rem] leading-[1.45] text-[var(--ink)]">
                    {pickLocaleText(claim.neutralProposition, locale)}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-3 text-[0.78rem]">
                  <a href="#affirmations" className="editorial-link">
                    {copy.claimExpand} ↑
                  </a>
                  {!masked && (
                    <a
                      href={claim.sourceUrl}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="editorial-link"
                    >
                      {formatHostLabel(claim.sourceUrl)} ↗
                    </a>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="m-0 text-[0.84rem] italic text-[var(--ink-faint)]">
            {copy.fiscalNoClaims}
          </p>
        )}
      </div>
    </section>
  );
}
