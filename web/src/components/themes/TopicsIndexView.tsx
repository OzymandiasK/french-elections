"use client";

import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import {
  CORE_DOMAINS,
  type ConsensusStrength,
  type PolicyDomain,
  type TopicBriefSeed,
} from "@/lib/schemas";
import { formatLocalizedUnit, pickLocaleText } from "@/lib/typography";
import {
  formatEmpiricalValue,
  getConsensusColor,
  useThemesCopy,
} from "./copy";
import { EmpiricalRangeMicroBar } from "./EmpiricalRangeMicroBar";

interface TopicsIndexViewProps {
  briefs: readonly TopicBriefSeed[];
  totalCitations: number;
  /** Number of coded candidate stances mapped to each brief via linked core items. */
  stanceCountsByBriefId?: Readonly<Record<string, number>>;
}

const CONSENSUS_FILTERS: readonly ConsensusStrength[] = [
  "high",
  "moderate",
  "contested",
];

export function TopicsIndexView({
  briefs,
  totalCitations,
  stanceCountsByBriefId = {},
}: TopicsIndexViewProps) {
  const locale = useLocale() as AppLocale;
  const copy = useThemesCopy();
  const t = useTranslations("themes");
  const tDomains = useTranslations("domains");
  const tConsensus = useTranslations("consensus");

  const [domainFilter, setDomainFilter] = useState<PolicyDomain | "all">("all");
  const [consensusFilter, setConsensusFilter] = useState<
    ConsensusStrength | "all"
  >("all");

  const domainCounts = useMemo(() => {
    const counts: Partial<Record<PolicyDomain, number>> = {};
    for (const brief of briefs) {
      counts[brief.domain] = (counts[brief.domain] ?? 0) + 1;
    }
    return counts;
  }, [briefs]);

  const consensusCounts = useMemo(() => {
    const scoped =
      domainFilter === "all"
        ? briefs
        : briefs.filter((b) => b.domain === domainFilter);
    const counts: Partial<Record<ConsensusStrength, number>> = {};
    for (const brief of scoped) {
      const key = brief.empirical_range.consensus_strength;
      counts[key] = (counts[key] ?? 0) + 1;
    }
    return counts;
  }, [briefs, domainFilter]);

  const filtered = useMemo(() => {
    return briefs.filter((brief) => {
      if (domainFilter !== "all" && brief.domain !== domainFilter) return false;
      if (
        consensusFilter !== "all" &&
        brief.empirical_range.consensus_strength !== consensusFilter
      ) {
        return false;
      }
      return true;
    });
  }, [briefs, domainFilter, consensusFilter]);

  const filteredCitationsCount = useMemo(
    () => filtered.reduce((acc, b) => acc + b.citations.length, 0),
    [filtered],
  );

  const isFiltered = domainFilter !== "all" || consensusFilter !== "all";

  return (
    <div>
      {/* Editorial Front-Page Broadsheet Header */}
      <header className="pb-4">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          <span className="tabular hidden text-[0.8rem] text-[var(--ink-faint)] sm:inline">
            {t("countSummary", {
              count: briefs.length,
              citations: totalCitations,
            })}
          </span>
        </div>
        <h1 className="enquete-h1">{t("headline")}</h1>
        <p className="enquete-chapo">{t("chapo")}</p>
      </header>

      {/* Whisper-quiet Bret Victor inline domain & consensus-strength filter line (<= 42px) */}
      <nav
        aria-label={tDomains("all")}
        className="lens-line flex-wrap gap-y-2"
      >
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1.5 text-[0.85rem]">
          {/* Inline domain prose selector */}
          <span className="font-serif italic text-[var(--ink-faint)]">
            {copy.filterDomainPrefix}
          </span>
          <label className="relative inline-flex items-center">
            <span className="sr-only">{tDomains("all")}</span>
            <select
              value={domainFilter}
              onChange={(e) =>
                setDomainFilter(e.target.value as PolicyDomain | "all")
              }
              data-filtered={domainFilter !== "all"}
              className="lens-phrase cursor-pointer appearance-none bg-transparent pr-4 outline-none"
            >
              <option
                value="all"
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {tDomains("all")} ({briefs.length})
              </option>
              {CORE_DOMAINS.map((domain) => {
                const count = domainCounts[domain] ?? 0;
                if (count === 0) return null;
                return (
                  <option
                    key={domain}
                    value={domain}
                    className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                  >
                    {tDomains(domain)} ({count})
                  </option>
                );
              })}
            </select>
            <svg
              aria-hidden="true"
              viewBox="0 0 10 6"
              className="pointer-events-none absolute right-0.5 h-[6px] w-[10px] text-[var(--ink-muted)]"
              fill="none"
              stroke="currentColor"
              strokeWidth="1.4"
              strokeLinecap="round"
              strokeLinejoin="round"
            >
              <path d="M1 1.25L5 4.75L9 1.25" />
            </svg>
          </label>

          <span
            aria-hidden="true"
            className="hidden text-[var(--rule-strong)] sm:inline"
          >
            ·
          </span>

          {/* Inline consensus-strength underlined phrase links (zero pills) */}
          <span className="font-serif italic text-[var(--ink-faint)]">
            {copy.filterConsensusPrefix}
          </span>
          <div className="inline-flex flex-wrap items-baseline gap-x-3 gap-y-1">
            <button
              type="button"
              onClick={() => setConsensusFilter("all")}
              aria-pressed={consensusFilter === "all"}
              className={`pb-[1px] transition-colors duration-150 ${
                consensusFilter === "all"
                  ? "border-b-[1.5px] border-[var(--ochre)] font-medium text-[var(--ink)]"
                  : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
              }`}
            >
              {copy.consensusAll}
            </button>
            {CONSENSUS_FILTERS.map((level) => {
              const count = consensusCounts[level] ?? 0;
              const active = consensusFilter === level;
              const color = getConsensusColor(level);
              return (
                <button
                  key={level}
                  type="button"
                  onClick={() =>
                    setConsensusFilter((prev) =>
                      prev === level ? "all" : level,
                    )
                  }
                  aria-pressed={active}
                  className={`tabular pb-[1px] transition-colors duration-150 ${
                    active
                      ? "font-medium text-[var(--ink)]"
                      : "text-[var(--ink-muted)] hover:text-[var(--ink)]"
                  }`}
                  style={
                    active
                      ? { borderBottom: `1.5px solid ${color}` }
                      : undefined
                  }
                >
                  {copy.consensusShort[level]}{" "}
                  <span className="text-[0.76rem] text-[var(--ink-faint)]">
                    ({count})
                  </span>
                </button>
              );
            })}
          </div>

          {isFiltered && (
            <button
              type="button"
              onClick={() => {
                setDomainFilter("all");
                setConsensusFilter("all");
              }}
              className="ml-1 border-b border-[var(--accent)] pb-[1px] text-[0.78rem] text-[var(--accent)] transition-colors duration-150 hover:text-[var(--accent-hover)]"
            >
              {copy.resetFilters}
            </button>
          )}
        </div>

        <div className="tabular text-[0.78rem] text-[var(--ink-faint)]">
          {copy.showingBriefs(
            filtered.length,
            briefs.length,
            filteredCitationsCount,
          )}
        </div>
      </nav>

      {/* Open-Paper Hairline Ledger of the 12 Flagship Evidence Briefs */}
      {filtered.length === 0 ? (
        <div className="border-b border-[var(--rule)] py-12">
          <p className="m-0 font-serif text-[1.25rem] text-[var(--ink)]">
            {copy.emptyFilterHeading}
          </p>
          <p className="mb-4 mt-1.5 max-w-[58ch] text-[0.88rem] text-[var(--ink-muted)]">
            {copy.emptyFilterBody}
          </p>
          <button
            type="button"
            onClick={() => {
              setDomainFilter("all");
              setConsensusFilter("all");
            }}
            className="editorial-link text-[0.86rem]"
          >
            {copy.resetFilters}
          </button>
        </div>
      ) : (
        <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
          {filtered.map((brief) => {
            const range = brief.empirical_range;
            const consensusColor = getConsensusColor(range.consensus_strength);
            const tiers = brief.citations.map((c) => c.tier);
            const minTier = tiers.length > 0 ? Math.min(...tiers) : 1;
            const maxTier = tiers.length > 0 ? Math.max(...tiers) : 3;
            const stancesCount = stanceCountsByBriefId[brief.id] ?? 0;

            const lowFormatted = formatEmpiricalValue(range.low, locale, range);
            const highFormatted = formatEmpiricalValue(
              range.high,
              locale,
              range,
            );
            const centralFormatted = formatEmpiricalValue(
              range.central_estimate,
              locale,
              range,
            );
            const unitText = formatLocalizedUnit(range.unit, locale);

            return (
              <article
                key={brief.id}
                className="grid grid-cols-1 gap-5 py-6 lg:grid-cols-[minmax(0,1.48fr)_minmax(0,1.02fr)] lg:gap-10"
              >
                {/* Left Editorial Column: Surtitre, Spectral Title, Scientific Question */}
                <div className="min-w-0">
                  <div className="mb-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1">
                    <button
                      type="button"
                      onClick={() =>
                        setDomainFilter((prev) =>
                          prev === brief.domain ? "all" : brief.domain,
                        )
                      }
                      className="editorial-kicker text-[var(--ink-muted)] transition-colors duration-150 hover:text-[var(--accent)]"
                    >
                      {tDomains(brief.domain)}
                    </button>
                    <span
                      aria-hidden="true"
                      className="text-[var(--rule-strong)]"
                    >
                      ·
                    </span>
                    <span
                      className="inline-flex items-center gap-1.5 font-serif text-[0.88rem] italic"
                      style={{ color: consensusColor }}
                    >
                      <span
                        aria-hidden="true"
                        className="inline-block h-[2px] w-3"
                        style={{ backgroundColor: consensusColor }}
                      />
                      {tConsensus(range.consensus_strength)}
                    </span>
                  </div>

                  <h2 className="m-0 font-serif text-[1.48rem] font-normal leading-[1.16] tracking-[-0.02em] text-[var(--ink)]">
                    <Link
                      href={`/themes/${brief.slug}`}
                      className="text-inherit no-underline transition-colors duration-150 hover:text-[var(--accent)]"
                    >
                      {pickLocaleText(brief.title, locale)}
                    </Link>
                  </h2>

                  <p className="mb-0 mt-2 max-w-[65ch] font-serif text-[0.96rem] leading-[1.52] text-[var(--ink-muted)]">
                    {pickLocaleText(brief.scientific_question, locale)}
                  </p>

                  <div className="mt-3.5 flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
                    <Link
                      href={`/themes/${brief.slug}`}
                      className="editorial-link text-[0.85rem] font-medium"
                    >
                      {t("readBrief")} →
                    </Link>
                    <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
                      {copy.schoolsCount(brief.schools_of_thought.length)}
                      {stancesCount > 0 && (
                        <> · {copy.stancesMappedCount(stancesCount)}</>
                      )}
                    </span>
                  </div>
                </div>

                {/* Right Analytical Column: Empirical Consensus Range Micro-Bar & Tier 1-3 Sources */}
                <div className="flex flex-col justify-between border-l-0 border-[var(--rule)] pl-0 lg:border-l lg:pl-8">
                  <div>
                    <div className="editorial-kicker mb-1">
                      {t("consensusRangeLabel")}
                    </div>
                    <div className="tabular font-serif text-[1.24rem] leading-tight text-[var(--ink)]">
                      {lowFormatted} – {highFormatted}{" "}
                      <span className="text-[0.86rem] font-normal text-[var(--ink-muted)]">
                        {unitText}
                      </span>
                    </div>
                    <p className="mb-0 mt-1 text-[0.8rem] leading-[1.42] text-[var(--ink-faint)]">
                      {pickLocaleText(range.metric_label, locale)}
                    </p>

                    <EmpiricalRangeMicroBar
                      range={range}
                      locale={locale}
                      briefTitle={pickLocaleText(brief.title, locale)}
                    />
                  </div>

                  <div className="tabular mt-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-t border-[var(--rule)] pt-2.5 text-[0.78rem] text-[var(--ink-faint)]">
                    <span>
                      {t("centralEstimateLabel")}
                      {locale === "fr" ? "\u202F: " : ": "}
                      <strong className="font-medium text-[var(--ink)]">
                        {centralFormatted} {unitText}
                      </strong>
                    </span>
                    <span>
                      {copy.sourcesTierRange(
                        brief.citations.length,
                        minTier,
                        maxTier,
                      )}
                    </span>
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
