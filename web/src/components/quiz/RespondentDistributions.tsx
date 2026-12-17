"use client";

import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  MIN_ANON_RESPONDENTS,
  type HybridMatchResult,
  type LikertResponseMap,
} from "@/lib/math";
import type { PolicyDomain } from "@/lib/schemas";
import { formatNumber, formatPercent, pickLocaleText } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { getQuizCopy, toLikertBucketKey } from "./copy";
import type { LikertBucketKey, QuizStatsSnapshot } from "./types";

interface RespondentDistributionsProps {
  answeredItems: readonly HydratedQuizItem[];
  responses: LikertResponseMap;
  candidates: readonly HydratedCandidate[];
  rankedMatches: readonly HybridMatchResult[];
  stats: QuizStatsSnapshot | null;
  /** When true, displays site-wide aggregates without requiring user answers. */
  browseOnly?: boolean;
  /** True while `/api/quiz/stats` is actively loading in browse-only mode. */
  loading?: boolean;
  /** Optional callback to start the quiz directly from the browse-only panel. */
  onStartQuiz?: () => void;
}

const BUCKET_ORDER: readonly LikertBucketKey[] = [
  "-1",
  "-0.5",
  "0",
  "0.5",
  "1",
  "skip",
] as const;

export function RespondentDistributions({
  answeredItems,
  responses,
  candidates,
  rankedMatches,
  stats,
  browseOnly = false,
  loading = false,
  onStartQuiz,
}: RespondentDistributionsProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const { isDark } = useTheme();

  const [domainFilter, setDomainFilter] = useState<PolicyDomain | "all">("all");
  const [showAllQuestions, setShowAllQuestions] = useState(false);

  const totalCompletions = stats?.totalCompletions ?? 0;
  const threshold = stats?.threshold ?? MIN_ANON_RESPONDENTS;
  const thresholdMet = stats?.thresholdMet ?? false;

  const availableDomains = useMemo(() => {
    const seen = new Set<PolicyDomain>();
    for (const item of answeredItems) {
      seen.add(item.domain);
    }
    return Array.from(seen);
  }, [answeredItems]);

  const filteredItems = useMemo(() => {
    if (domainFilter === "all") return answeredItems;
    return answeredItems.filter((item) => item.domain === domainFilter);
  }, [answeredItems, domainFilter]);

  const visibleItems = showAllQuestions
    ? filteredItems
    : filteredItems.slice(0, 5);

  const userTopMatchId =
    !browseOnly && rankedMatches[0]?.matchPct != null
      ? rankedMatches[0].candidateId
      : null;

  // Prepare Top-Match distribution entries (sorted descending by aggregate count)
  const topMatchRows = useMemo(() => {
    if (!thresholdMet || !stats?.topMatchCounts) return [];
    const counts = stats.topMatchCounts;
    const sum = Object.values(counts).reduce((acc, v) => acc + v, 0);
    if (sum <= 0) return [];

    return candidates
      .map((cand) => {
        const count = counts[cand.id] ?? 0;
        const pct = (count / sum) * 100;
        return { cand, count, pct };
      })
      .filter((row) => row.count > 0)
      .sort((a, b) => b.count - a.count || a.cand.name.localeCompare(b.cand.name));
  }, [thresholdMet, stats, candidates]);

  const progressRatio = Math.min(100, (totalCompletions / Math.max(1, threshold)) * 100);

  return (
    <section className="border-t border-[var(--rule)] pt-8">
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-3">
        <div>
          <div className="editorial-kicker">{copy.distributionsSectionKicker}</div>
          <h2 className="enquete-h2 mt-1">{copy.distributionsSectionTitle}</h2>
          {browseOnly && (
            <p className="mb-0 mt-1.5 max-w-[66ch] text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
              {copy.browseResultsBannerSub}
              {!loading && stats && (
                <>
                  {" "}
                  <span className="tabular font-medium text-[var(--ink)]">
                    {copy.browseResultsCountBadge(
                      formatNumber(totalCompletions, locale, 0),
                    )}
                  </span>
                </>
              )}
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-baseline gap-4">
          {browseOnly && onStartQuiz && (
            <button
              type="button"
              onClick={onStartQuiz}
              className="border-b-[1.5px] border-[var(--ochre)] pb-0.5 font-serif text-[0.95rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
            >
              {copy.browseStartQuizCta} →
            </button>
          )}
          <span className="text-[0.76rem] italic text-[var(--ink-faint)]">
            {copy.optInDisclaimerBadge}
          </span>
        </div>
      </div>

      {browseOnly && loading && stats === null ? (
        <p className="m-0 py-4 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
          {copy.browseResultsLoading}
        </p>
      ) : (
      <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,0.85fr)] lg:gap-12">
        {/* Widget (3): Per-Question Respondent Histograms */}
        <div>
          <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-[var(--rule)] pb-3">
            <div>
              <h3 className="m-0 font-serif text-[1.25rem] font-normal text-[var(--ink)]">
                {copy.histogramsHeading}
              </h3>
              <p className="mb-0 mt-1 text-[0.8rem] text-[var(--ink-faint)]">
                {browseOnly ? copy.browseHistogramsSub : copy.histogramsSub}
              </p>
            </div>

            {availableDomains.length > 1 && (
              <label className="text-[0.8rem]">
                <span className="sr-only">{copy.histogramsFilterAll}</span>
                <select
                  value={domainFilter}
                  onChange={(e) => {
                    setDomainFilter(e.target.value as PolicyDomain | "all");
                    setShowAllQuestions(false);
                  }}
                  className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
                >
                  <option
                    value="all"
                    className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                  >
                    {copy.histogramsFilterAll}
                  </option>
                  {availableDomains.map((dom) => (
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
            )}
          </div>

          {!thresholdMet && (
            <div className="mt-4 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3 text-[0.81rem] leading-[1.48] text-[var(--ink-muted)]">
              <p className="m-0">
                {(browseOnly
                  ? copy.browseHistogramsGatedNote
                  : copy.histogramsGatedNote)(
                  formatNumber(totalCompletions, locale, 0),
                  formatNumber(threshold, locale, 0),
                )}
              </p>
              <div
                className="mt-2.5 h-[3px] w-full max-w-[260px] bg-[var(--chart-rail)]"
                aria-hidden="true"
              >
                <div
                  className="h-full bg-[var(--ochre)] transition-[width] duration-300"
                  style={{ width: `${progressRatio}%` }}
                />
              </div>
            </div>
          )}

          <div className="mt-2 divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
            {visibleItems.map((item) => {
              const userBucket = toLikertBucketKey(responses[item.id]);
              const agg = thresholdMet
                ? stats?.questionHistograms?.[item.id] ?? null
                : null;
              const aggTotal = agg?.total ?? 0;

              return (
                <div key={item.id} className="py-4">
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="editorial-kicker">
                      {tDomains(item.domain)}
                    </span>
                    {agg && aggTotal > 0 && agg.priority2x > 0 && (
                      <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
                        {copy.histogramsPriorityCount(
                          formatPercent((agg.priority2x / aggTotal) * 100, locale, 0),
                        )}
                      </span>
                    )}
                  </div>

                  <p className="mb-3 mt-1 font-serif text-[0.95rem] leading-[1.38] text-[var(--ink)]">
                    {pickLocaleText(item.statement, locale)}
                  </p>

                  {/* 6-Bucket Hairline Histogram Bars */}
                  <div className="space-y-1.5">
                    {BUCKET_ORDER.map((bucket) => {
                      const isUserBucket = !browseOnly && userBucket === bucket;
                      const count = agg ? agg[bucket] : 0;
                      const pct =
                        agg && aggTotal > 0 ? (count / aggTotal) * 100 : null;

                      return (
                        <div
                          key={bucket}
                          className="grid grid-cols-[118px_minmax(0,1fr)_52px] items-center gap-2.5 text-[0.76rem]"
                        >
                          <span
                            className={`truncate ${
                              isUserBucket
                                ? "font-medium text-[var(--accent)]"
                                : "text-[var(--ink-muted)]"
                            }`}
                          >
                            {copy.likertShort[bucket]}
                            {isUserBucket ? ` · ${copy.histogramsYourPick}` : ""}
                          </span>

                          <div className="relative h-[6px] w-full bg-[var(--chart-rail)]">
                            {pct !== null ? (
                              <div
                                className="h-full transition-[width] duration-300"
                                style={{
                                  width: `${Math.max(0, Math.min(100, pct))}%`,
                                  backgroundColor: isUserBucket
                                    ? "var(--accent)"
                                    : "var(--rule-strong)",
                                }}
                              />
                            ) : isUserBucket ? (
                              <div
                                className="h-full w-full opacity-35"
                                style={{ backgroundColor: "var(--accent)" }}
                              />
                            ) : null}
                          </div>

                          <span
                            className={`tabular text-right ${
                              isUserBucket
                                ? "font-medium text-[var(--accent)]"
                                : "text-[var(--ink-faint)]"
                            }`}
                          >
                            {pct !== null
                              ? formatPercent(pct, locale, 0)
                              : isUserBucket
                                ? copy.histogramsYourPick
                                : "–"}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              );
            })}
          </div>

          {filteredItems.length > 5 && (
            <div className="mt-3">
              <button
                type="button"
                onClick={() => setShowAllQuestions((v) => !v)}
                className="editorial-link text-[0.82rem] font-medium"
              >
                {showAllQuestions
                  ? copy.histogramsShowLess
                  : copy.histogramsShowAll(filteredItems.length)}
              </button>
            </div>
          )}
        </div>

        {/* Widget (4): Top-Match Distribution Chart */}
        <div className="lg:border-l lg:border-[var(--rule)] lg:pl-8">
          <div className="border-b border-[var(--rule)] pb-3">
            <h3 className="m-0 font-serif text-[1.25rem] font-normal text-[var(--ink)]">
              {copy.topMatchHeading}
            </h3>
            <p className="mb-0 mt-1 text-[0.8rem] text-[var(--ink-faint)]">
              {copy.topMatchSub}
            </p>
          </div>

          {!thresholdMet ? (
            <div className="mt-4 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3.5 text-[0.82rem] leading-[1.5] text-[var(--ink-muted)]">
              <p className="m-0">
                {copy.topMatchGatedNote(
                  formatNumber(totalCompletions, locale, 0),
                  formatNumber(threshold, locale, 0),
                )}
              </p>
              <div className="tabular mt-3 flex items-baseline justify-between text-[0.76rem] text-[var(--ink-faint)]">
                <span>
                  {formatNumber(totalCompletions, locale, 0)} /{" "}
                  {formatNumber(threshold, locale, 0)}
                </span>
                <span>{formatPercent(progressRatio, locale, 0)}</span>
              </div>
              <div
                className="mt-1 h-[3px] w-full bg-[var(--chart-rail)]"
                aria-hidden="true"
              >
                <div
                  className="h-full bg-[var(--ochre)] transition-[width] duration-300"
                  style={{ width: `${progressRatio}%` }}
                />
              </div>
            </div>
          ) : (
            <div className="mt-3 space-y-3">
              {topMatchRows.map(({ cand, count, pct }) => {
                const isUserLeader = cand.id === userTopMatchId;
                const label = masked
                  ? tMask("candidateCode", { letter: cand.maskedLetter })
                  : cand.name;

                return (
                  <div key={cand.id}>
                    <div className="flex items-baseline justify-between gap-2 text-[0.84rem]">
                      <div className="min-w-0 truncate">
                        <span
                          className={`font-serif ${
                            isUserLeader
                              ? "font-medium text-[var(--accent)]"
                              : "text-[var(--ink)]"
                          }`}
                        >
                          {label}
                        </span>
                        {isUserLeader && (
                          <span className="ml-2 text-[0.72rem] uppercase tracking-[0.08em] text-[var(--accent)]">
                            · {copy.topMatchYourLeader}
                          </span>
                        )}
                      </div>
                      <span className="tabular shrink-0 text-[0.78rem] text-[var(--ink-muted)]">
                        {copy.topMatchShareLabel(
                          formatPercent(pct, locale, 1),
                          formatNumber(count, locale, 0),
                        )}
                      </span>
                    </div>
                    <div
                      className="mt-1.5 h-[5px] w-full bg-[var(--chart-rail)]"
                      aria-hidden="true"
                    >
                      <div
                        className="h-full transition-[width] duration-300"
                        style={{
                          width: `${Math.max(0, Math.min(100, pct))}%`,
                          backgroundColor: isUserLeader
                            ? "var(--accent)"
                            : masked
                              ? "var(--masked-ring)"
                              : isDark
                                ? cand.ringColorDark
                                : cand.ringColor,
                        }}
                      />
                    </div>
                  </div>
                );
              })}

              {stats?.disclaimer && (
                <p className="mb-0 mt-4 border-t border-[var(--rule)] pt-3 text-[0.76rem] leading-[1.45] text-[var(--ink-faint)]">
                  {pickLocaleText(stats.disclaimer, locale)}
                </p>
              )}
            </div>
          )}
        </div>
      </div>
      )}
    </section>
  );
}
