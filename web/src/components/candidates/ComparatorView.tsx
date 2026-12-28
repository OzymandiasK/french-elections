"use client";

import { useEffect, useMemo, useState } from "react";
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
import { computeHybridMatch, type LikertResponseMap } from "@/lib/math";
import {
  CORE_DOMAINS,
  type ConsensusStrength,
  type LikertValue,
  type PolicyDomain,
  type TopicBriefSeed,
} from "@/lib/schemas";
import {
  formatCoord,
  formatNumber,
  formatPercent,
  pickLocaleText,
} from "@/lib/typography";
import { isEvidenceUnderReview } from "@/lib/evidence";
import { EvidenceUnderReviewLabel } from "@/components/layout/EvidenceUnderReviewLabel";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { VeracityUncertainty } from "@/components/veracity/VeracityUncertainty";
import {
  formatHostLabel,
  formatParliamentaryStatus,
  getCandidateCopy,
  stanceShortLabel,
} from "./copy";
import { MiniCompassPlot } from "./MiniCompassPlot";
import { PositionQuote, hasQuotedStance } from "./PositionQuote";

interface ComparatorViewProps {
  candidates: readonly HydratedCandidate[];
  coreItems: readonly HydratedQuizItem[];
  topicBriefs: readonly TopicBriefSeed[];
  initialIds?: readonly string[];
}

const PRESET_DEFINITIONS: ReadonlyArray<{
  ids: readonly string[];
  label: string;
}> = [
  { ids: ["lepen", "melenchon", "philippe"], label: "Le Pen · Mélenchon · Philippe" },
  { ids: ["lepen", "glucksmann"], label: "Le Pen · Glucksmann" },
  { ids: ["melenchon", "retailleau"], label: "Mélenchon · Retailleau" },
  { ids: ["philippe", "attal", "lisnard"], label: "Philippe · Attal · Lisnard" },
];

function resolveInitialSelection(
  candidates: readonly HydratedCandidate[],
  initialIds?: readonly string[],
): string[] {
  const validIds = new Set(candidates.map((c) => c.id));
  const picked: string[] = [];

  for (const raw of initialIds ?? []) {
    const cleaned = raw.trim().toLowerCase();
    if (validIds.has(cleaned) && !picked.includes(cleaned) && picked.length < 3) {
      picked.push(cleaned);
    }
  }

  for (const cand of candidates) {
    if (picked.length >= 2) break;
    if (!picked.includes(cand.id)) {
      picked.push(cand.id);
    }
  }

  return picked;
}

function StanceBar({ stance }: { stance: LikertValue | null }) {
  if (stance === null) {
    return (
      <span
        aria-hidden="true"
        className="inline-flex h-2 w-12 items-center border-b border-dashed border-[var(--rule-axis)]"
      />
    );
  }
  const pct = ((stance + 1) / 2) * 100;
  return (
    <span
      aria-hidden="true"
      className="relative inline-flex h-3 w-14 items-center align-middle"
    >
      <span className="block h-[1px] w-full bg-[var(--rule-axis)]" />
      <span className="absolute left-1/2 top-0.5 h-2 w-[1px] -translate-x-1/2 bg-[var(--rule-strong)]" />
      <span
        className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--surface-canvas)]"
        style={{
          left: `${pct}%`,
          backgroundColor:
            stance === 0
              ? "var(--ink-faint)"
              : stance > 0
                ? "var(--accent)"
                : "var(--spectrum-far-left)",
        }}
      />
    </span>
  );
}

function summarizeParliamentaryMandate(
  cand: HydratedCandidate,
  locale: AppLocale,
): string {
  const parl = cand.parliamentary;
  if (!parl) {
    return locale === "fr" ? "Non renseigné" : "Not recorded";
  }
  const parts: string[] = [];
  if (parl.assemblee_nationale_id) {
    parts.push(
      formatParliamentaryStatus(parl.assemblee_nationale_status, "an", locale),
    );
  }
  if (parl.senat_id) {
    parts.push(formatParliamentaryStatus(parl.senat_status, "senat", locale));
  }
  if (parl.european_parliament_mep_id) {
    parts.push(
      formatParliamentaryStatus(parl.european_parliament_status, "ep", locale),
    );
  }
  if (parts.length === 0) {
    return locale === "fr"
      ? "Aucun mandat parlementaire"
      : "No parliamentary seat";
  }
  return parts.join(" · ");
}

const CONSENSUS_SEGMENTS: ReadonlyArray<{
  key: ConsensusStrength;
  color: string;
}> = [
  { key: "high", color: "var(--cons-high)" },
  { key: "moderate", color: "var(--cons-mod)" },
  { key: "contested", color: "var(--cons-cont)" },
  { key: "insufficient_data", color: "var(--cons-insuff)" },
];

export function ComparatorView({
  candidates,
  coreItems,
  topicBriefs,
  initialIds,
}: ComparatorViewProps) {
  const locale = useLocale() as AppLocale;
  const t = useTranslations("compare");
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const tHome = useTranslations("home");
  const tTiers = useTranslations("supportTiers");
  const tConsensus = useTranslations("consensus");
  const { masked } = useModeMasque();
  const copy = getCandidateCopy(locale);

  const [selectedIds, setSelectedIds] = useState<string[]>(() =>
    resolveInitialSelection(candidates, initialIds),
  );
  const [domainFilter, setDomainFilter] = useState<PolicyDomain | "all">("all");
  const [divergencesOnly, setDivergencesOnly] = useState(false);
  const [expandedRows, setExpandedRows] = useState<Record<string, boolean>>({});
  const [highlightedId, setHighlightedId] = useState<string | null>(null);

  // Synchronize selected candidates cleanly into URL query (?c=lepen,melenchon,philippe)
  // without leaking real slugs while Mode Masqué is active.
  useEffect(() => {
    if (typeof window === "undefined") {
      return;
    }
    const url = new URL(window.location.href);
    if (masked) {
      if (
        url.searchParams.has("c") ||
        url.searchParams.has("a") ||
        url.searchParams.has("b")
      ) {
        url.searchParams.delete("c");
        url.searchParams.delete("a");
        url.searchParams.delete("b");
        window.history.replaceState(null, "", url.toString());
      }
      return;
    }
    if (selectedIds.length < 2) {
      return;
    }
    const targetValue = selectedIds.join(",");
    if (
      url.searchParams.get("c") === targetValue &&
      !url.searchParams.has("a") &&
      !url.searchParams.has("b")
    ) {
      return;
    }
    url.searchParams.delete("a");
    url.searchParams.delete("b");
    url.searchParams.set("c", targetValue);
    window.history.replaceState(null, "", url.toString());
  }, [selectedIds, masked]);

  const candidateById = useMemo(
    () => new Map(candidates.map((c) => [c.id, c])),
    [candidates],
  );
  const candidateByLetter = useMemo(
    () => new Map(candidates.map((c) => [c.maskedLetter, c])),
    [candidates],
  );
  const briefById = useMemo(
    () => new Map(topicBriefs.map((b) => [b.id, b])),
    [topicBriefs],
  );

  const selectedCandidates = useMemo(
    () =>
      selectedIds
        .map((id) => candidateById.get(id))
        .filter((c): c is HydratedCandidate => Boolean(c)),
    [selectedIds, candidateById],
  );

  const partialCoverageCandidates = useMemo(
    () =>
      selectedCandidates.filter((cand) =>
        isPartialStanceCoverage(cand.codedStanceCount, cand.stanceItemsTotal),
      ),
    [selectedCandidates],
  );

  const availablePresets = useMemo(() => {
    return PRESET_DEFINITIONS.filter((preset) =>
      preset.ids.every((id) => candidateById.has(id)),
    );
  }, [candidateById]);

  const handleSelectSlot = (slotIdx: number, rawValue: string) => {
    const targetCandidate = masked
      ? candidateByLetter.get(rawValue)
      : candidateById.get(rawValue);
    if (!targetCandidate) return;

    setSelectedIds((prev) => {
      const next = [...prev];
      const existingIdx = next.indexOf(targetCandidate.id);
      if (existingIdx !== -1 && existingIdx !== slotIdx) {
        // Swap cleanly so the user never ends up with duplicate slots
        const displaced = next[slotIdx];
        if (displaced) {
          next[existingIdx] = displaced;
        }
      }
      next[slotIdx] = targetCandidate.id;
      return next;
    });
  };

  const handleAddThird = () => {
    if (selectedIds.length >= 3) return;
    const preferredOrder = ["philippe", "glucksmann", "retailleau", "lisnard"];
    const nextCand =
      preferredOrder.find(
        (id) => candidateById.has(id) && !selectedIds.includes(id),
      ) ?? candidates.find((c) => !selectedIds.includes(c.id))?.id;
    if (nextCand) {
      setSelectedIds((prev) => [...prev, nextCand]);
    }
  };

  const handleRemoveThird = () => {
    if (selectedIds.length <= 2) return;
    setSelectedIds((prev) => prev.slice(0, 2));
  };

  const labelOf = (c: HydratedCandidate) =>
    masked ? tMask("candidateCode", { letter: c.maskedLetter }) : c.name;

  const shortLabelOf = (c: HydratedCandidate) =>
    masked ? tMask("candidateCode", { letter: c.maskedLetter }) : c.shortName;

  // Live pairwise agreement (same symmetric scale as the quiz) & 2D Euclidean distance
  const pairwiseSummaries = useMemo(() => {
    const pairs: Array<{
      key: string;
      left: HydratedCandidate;
      right: HydratedCandidate;
      match: ReturnType<typeof computeHybridMatch>;
      dist2d: number | null;
    }> = [];

    for (let i = 0; i < selectedCandidates.length; i += 1) {
      for (let j = i + 1; j < selectedCandidates.length; j += 1) {
        const left = selectedCandidates[i]!;
        const right = selectedCandidates[j]!;
        const leftMap: LikertResponseMap = {};
        for (const item of coreItems) {
          const pos = item.candidate_positions.find(
            (p) => p.candidate_id === left.id,
          );
          if (pos && pos.stance !== null) {
            leftMap[item.id] = pos.stance;
          }
        }
        const match = computeHybridMatch(leftMap, right.id, coreItems);
        const dist2d =
          left.coordinates && right.coordinates
            ? Math.hypot(
                left.coordinates.x - right.coordinates.x,
                left.coordinates.y - right.coordinates.y,
              )
            : null;
        pairs.push({
          key: `${i}-${j}`,
          left,
          right,
          match,
          dist2d,
        });
      }
    }
    return pairs;
  }, [selectedCandidates, coreItems]);

  // Matrix items annotated with divergence status
  const matrixRows = useMemo(() => {
    return coreItems
      .filter((item) => domainFilter === "all" || item.domain === domainFilter)
      .map((item) => {
        const positions = selectedCandidates.map(
          (cand) =>
            item.candidate_positions.find((p) => p.candidate_id === cand.id) ??
            null,
        );
        const codedValues = positions
          .map((p) => p?.stance ?? null)
          .filter((v): v is LikertValue => v !== null);
        const uniqueCoded = new Set(codedValues);
        const isDivergent =
          uniqueCoded.size > 1 ||
          (codedValues.length > 0 && codedValues.length < positions.length);
        const brief = item.linkedTopicBriefId
          ? (briefById.get(item.linkedTopicBriefId) ?? null)
          : null;

        return { item, positions, isDivergent, brief };
      })
      .filter((row) => !divergencesOnly || row.isDivergent);
  }, [
    coreItems,
    domainFilter,
    selectedCandidates,
    divergencesOnly,
    briefById,
  ]);

  const totalDomainCount = useMemo(
    () =>
      domainFilter === "all"
        ? coreItems.length
        : coreItems.filter((item) => item.domain === domainFilter).length,
    [coreItems, domainFilter],
  );

  const isThreeCol = selectedCandidates.length === 3;

  return (
    <div>
      {/* Broadsheet Titraille */}
      <header className="pb-5">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          {!masked && (
            <span className="hidden text-[0.76rem] text-[var(--ink-faint)] sm:inline">
              {copy.compShareUrlHint}
            </span>
          )}
        </div>
        <h1 className="enquete-h1">{t("headline")}</h1>
        <p className="enquete-chapo">{t("chapo")}</p>
      </header>

      {/* Quick Preset Pairs / Trios (hidden in Mode Masqué) */}
      <div className="lens-line flex-wrap">
        {masked ? (
          <span className="text-[0.8rem] italic text-[var(--ink-faint)]">
            {copy.compMaskedPresetsNote}
          </span>
        ) : (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
            <span className="text-[0.8rem] text-[var(--ink-faint)]">
              {copy.compPresetsLabel}
            </span>
            {availablePresets.map((preset, idx) => {
              const isCurrent =
                preset.ids.length === selectedIds.length &&
                preset.ids.every((id, i) => selectedIds[i] === id);
              return (
                <span key={preset.label} className="inline-flex items-center gap-3">
                  {idx > 0 && (
                    <span
                      aria-hidden="true"
                      className="text-[var(--rule-strong)]"
                    >
                      ·
                    </span>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedIds([...preset.ids])}
                    data-filtered={isCurrent ? "true" : "false"}
                    className="lens-phrase text-[0.82rem]"
                  >
                    {preset.label}
                  </button>
                </span>
              );
            })}
          </div>
        )}

        {selectedCandidates.length < 3 && candidates.length >= 3 && (
          <button
            type="button"
            onClick={handleAddThird}
            className="shrink-0 border-b-[1.5px] border-[var(--ochre)] pb-[1px] text-[0.82rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.97]"
          >
            {copy.compAddThird}
          </button>
        )}
      </div>

      {/* 2 or 3 Candidate Selector Strip */}
      <section
        className={`grid grid-cols-1 gap-6 border-b border-[var(--rule)] py-5 ${
          isThreeCol ? "md:grid-cols-3" : "md:grid-cols-2"
        }`}
      >
        {selectedCandidates.map((cand, slotIdx) => {
          const isPartial = isPartialStanceCoverage(
            cand.codedStanceCount,
            cand.stanceItemsTotal,
          );
          return (
            <div
              key={slotIdx}
              className={`flex items-center gap-4 ${
                slotIdx > 0
                  ? "border-t border-[var(--rule)] pt-4 md:border-l md:border-t-0 md:pl-5 md:pt-0"
                  : ""
              }`}
              onMouseEnter={() => setHighlightedId(cand.id)}
              onMouseLeave={() => setHighlightedId(null)}
            >
              <CandidatePortrait
                candidateName={cand.name}
                maskedLetter={cand.maskedLetter}
                portraitPlateUrl={cand.portraitPlateUrl}
                blindSealUrl={cand.blindSealUrl}
                ringColor={cand.ringColor}
                ringColorDark={cand.ringColorDark}
                size={58}
                dashedRing={isPartial}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center justify-between gap-2">
                  <label
                    htmlFor={`comp-slot-${slotIdx}`}
                    className="editorial-kicker"
                  >
                    {t("slotLabel", { index: slotIdx + 1 })}
                  </label>
                  {slotIdx === 2 && (
                    <button
                      type="button"
                      onClick={handleRemoveThird}
                      className="text-[0.75rem] text-[var(--ink-faint)] underline-offset-2 hover:text-[var(--ink)] hover:underline"
                    >
                      × {copy.compRemoveThird}
                    </button>
                  )}
                </div>
                <select
                  id={`comp-slot-${slotIdx}`}
                  aria-label={copy.compSelectCandidateAria.replace(
                    "{index}",
                    String(slotIdx + 1),
                  )}
                  value={masked ? cand.maskedLetter : cand.id}
                  onChange={(e) => handleSelectSlot(slotIdx, e.target.value)}
                  className="mt-1 block w-full cursor-pointer border-b border-[var(--rule-axis)] bg-transparent pb-1 font-serif text-[1.14rem] font-normal text-[var(--ink)] outline-none focus:border-[var(--accent)]"
                >
                  {candidates.map((optionCand) => (
                    <option
                      key={masked ? optionCand.maskedLetter : optionCand.id}
                      value={masked ? optionCand.maskedLetter : optionCand.id}
                      className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                    >
                      {labelOf(optionCand)}
                    </option>
                  ))}
                </select>
                {!masked && (
                  <div className="mt-1.5 flex flex-wrap items-baseline justify-between gap-2 text-[0.76rem] text-[var(--ink-faint)]">
                    <span className="truncate">{cand.partyShort}</span>
                    <Link
                      href={`/candidats/${cand.id}`}
                      className="editorial-link shrink-0"
                    >
                      {tHome("openDossier")} →
                    </Link>
                  </div>
                )}
                {isPartial && (
                  <div className="tabular mt-1 font-serif text-[0.75rem] italic text-[var(--ink-muted)]">
                    {formatPartialCoverageCaveat(
                      cand.codedStanceCount,
                      cand.stanceItemsTotal,
                      locale,
                    )}
                  </div>
                )}
              </div>
            </div>
          );
        })}
      </section>

      {/* Pairwise Agreement + Metrics Table + Mini 2D Compass Plot */}
      {selectedCandidates.length >= 2 && (
        <section className="grid grid-cols-1 gap-8 border-b border-[var(--rule)] py-7 lg:grid-cols-[minmax(0,1.25fr)_400px] lg:items-start">
          {/* Left Column: Pairwise Agreement + Overview Table */}
          <div>
            <div className="mb-1 editorial-kicker">
              {copy.compAgreementHeading}
            </div>
            <p className="mb-4 mt-0 max-w-[66ch] text-[0.82rem] leading-[1.46] text-[var(--ink-muted)]">
              {copy.compAgreementSub}
            </p>

            {/* Quiet Partial-Coverage Editorial Caveat (strictly Mode Masqué–safe via shortLabelOf) */}
            {partialCoverageCandidates.length > 0 && (
              <p className="tabular mb-4 mt-0 max-w-[68ch] border-l-2 border-[var(--ochre)] pl-3 font-serif text-[0.82rem] italic leading-[1.45] text-[var(--ink-muted)]">
                <span className="font-medium not-italic text-[var(--ink)]">
                  {copy.compPartialCoveragePrefix}{" "}
                  {partialCoverageCandidates
                    .map(
                      (c) =>
                        `${shortLabelOf(c)} (${c.codedStanceCount}/${c.stanceItemsTotal})`,
                    )
                    .join(" · ")}
                </span>
                {locale === "fr" ? "\u202F: " : ": "}
                {copy.compPartialCoverageDetail}
              </p>
            )}

            {/* Pairwise Agreement Strip */}
            <div
              className={`grid grid-cols-1 gap-5 border-y border-[var(--rule)] py-4 ${
                pairwiseSummaries.length === 3 ? "sm:grid-cols-3" : ""
              }`}
            >
              {pairwiseSummaries.map(({ key, left, right, match, dist2d }, idx) => (
                <div
                  key={key}
                  className={
                    idx > 0
                      ? "border-t border-[var(--rule)] pt-4 sm:border-l sm:border-t-0 sm:pl-5 sm:pt-0"
                      : ""
                  }
                >
                  <div className="text-[0.82rem] font-medium text-[var(--ink)]">
                    {shortLabelOf(left)}{" "}
                    <span className="text-[var(--ink-faint)]">↔</span>{" "}
                    {shortLabelOf(right)}
                  </div>
                  <div className="mt-1 flex flex-wrap items-baseline gap-x-3 gap-y-0.5">
                    <span className="tabular font-serif text-[1.9rem] font-normal leading-none text-[var(--ink)]">
                      {match.matchPct != null
                        ? formatPercent(match.matchPct, locale, 0)
                        : "–"}
                    </span>
                    {dist2d !== null && (
                      <span className="tabular text-[0.76rem] text-[var(--ink-faint)]">
                        {copy.compDistance2D}
                        {locale === "fr" ? "\u202F: " : ": "}
                        <strong className="font-medium text-[var(--ink-muted)]">
                          d = {formatNumber(dist2d, locale, 2)}
                        </strong>
                      </span>
                    )}
                  </div>

                  {/* Proportional Agreement Hairline Bar */}
                  {match.matchPct != null && (
                    <div className="mt-2 h-1.5 w-full bg-[var(--chart-rail)]">
                      <div
                        className="h-full bg-[var(--accent)] transition-[width] duration-200"
                        style={{ width: `${Math.round(match.matchPct)}%` }}
                      />
                    </div>
                  )}

                  <div className="tabular mt-1.5 text-[0.74rem] text-[var(--ink-faint)]">
                    {copy.compSharedItems.replace(
                      "{count}",
                      String(match.comparedItemCount),
                    )}
                    {" · "}
                    {copy.compAgreeSplit
                      .replace("{agree}", String(match.agreeCount))
                      .replace("{partial}", String(match.partialCount))
                      .replace("{disagree}", String(match.disagreeCount))}
                    {match.matchPct != null &&
                      isPartialStanceCoverage(
                        match.comparedItemCount,
                        coreItems.length,
                      ) && (
                        <span className="block font-serif italic text-[var(--ink-muted)]">
                          {copy.compIndicativeTag}
                        </span>
                      )}
                  </div>
                </div>
              ))}
            </div>

            {/* Key Metrics Side-by-Side Table */}
            <div className="mt-5 overflow-x-auto">
              <table className="w-full border-collapse text-left text-[0.84rem]">
                <thead>
                  <tr className="border-b border-[var(--rule-axis)] text-[0.72rem] uppercase tracking-[0.08em] text-[var(--ink-faint)]">
                    <th className="py-2 pr-4 font-medium" />
                    {selectedCandidates.map((cand, idx) => (
                      <th
                        key={idx}
                        className="py-2 pr-4 font-medium text-[var(--ink)]"
                      >
                        {shortLabelOf(cand)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)] tabular">
                  <tr>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {t("pollingCol")}
                    </td>
                    {selectedCandidates.map((cand, idx) => (
                      <td key={idx} className="py-2.5 pr-4">
                        <div className="font-serif text-[1.06rem] text-[var(--ink)]">
                          {formatPercent(cand.polling.weighted_pct, locale)}
                        </div>
                        <div className="text-[0.72rem] text-[var(--ink-faint)]">
                          {copy.compTableWaves.replace(
                            "{waves}",
                            String(cand.polling.wave_count_90d),
                          )}
                        </div>
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {t("axisXCol")}
                    </td>
                    {selectedCandidates.map((cand, idx) => (
                      <td key={idx} className="py-2.5 pr-4 text-[var(--ink)]">
                        {cand.coordinates
                          ? formatCoord(cand.coordinates.x, locale)
                          : "–"}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {t("axisYCol")}
                    </td>
                    {selectedCandidates.map((cand, idx) => (
                      <td key={idx} className="py-2.5 pr-4 text-[var(--ink)]">
                        {cand.coordinates
                          ? formatCoord(cand.coordinates.y, locale)
                          : "–"}
                      </td>
                    ))}
                  </tr>
                  <tr>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {t("veracityCol")}
                    </td>
                    {selectedCandidates.map((cand, idx) => {
                      const bd = cand.veracity.by_consensus_strength;
                      const evaluatedTotal = CONSENSUS_SEGMENTS.reduce(
                        (sum, seg) => sum + (bd[seg.key] ?? 0),
                        0,
                      );
                      const claimsLabel =
                        locale === "fr"
                          ? cand.veracity.scored_claim_count === 1
                            ? "1 aff."
                            : `${cand.veracity.scored_claim_count} aff.`
                          : cand.veracity.scored_claim_count === 1
                            ? "1 claim"
                            : `${cand.veracity.scored_claim_count} claims`;

                      return (
                        <td key={idx} className="py-2.5 pr-4 align-top">
                          {cand.veracity.weighted_score != null ? (
                            <div>
                              <div className="flex flex-wrap items-baseline gap-1.5">
                                <span className="font-serif text-[1.06rem] text-[var(--ink)]">
                                  {formatPercent(
                                    cand.veracity.weighted_score,
                                    locale,
                                    0,
                                  )}
                                </span>
                                <span className="text-[0.72rem] text-[var(--ink-faint)]">
                                  ({claimsLabel})
                                </span>
                              </div>
                              {cand.veracity.support_tier && (
                                <div className="font-serif text-[0.74rem] italic text-[var(--accent)]">
                                  {tTiers(cand.veracity.support_tier)}
                                </div>
                              )}
                              <VeracityUncertainty
                                uncertainty={cand.veracityUncertainty}
                                veracity={cand.veracity}
                                locale={locale}
                                variant="compact"
                              />
                              {evaluatedTotal > 0 && (
                                <div
                                  className="mt-1.5 flex h-[4px] w-full max-w-[132px] overflow-hidden bg-[var(--chart-rail)]"
                                  title={CONSENSUS_SEGMENTS.map(
                                    (seg) =>
                                      `${tConsensus(seg.key)}${locale === "fr" ? "\u202F: " : ": "}${bd[seg.key] ?? 0}`,
                                  ).join(" · ")}
                                >
                                  {CONSENSUS_SEGMENTS.map((seg) => {
                                    const count = bd[seg.key] ?? 0;
                                    if (count <= 0) return null;
                                    return (
                                      <span
                                        key={seg.key}
                                        style={{
                                          width: `${(count / evaluatedTotal) * 100}%`,
                                          backgroundColor: seg.color,
                                        }}
                                      />
                                    );
                                  })}
                                </div>
                              )}
                              {isPilotVeracitySample(
                                cand.veracity.scored_claim_count,
                              ) && (
                                <div className="tabular mt-1 text-[0.69rem] italic text-[var(--ink-faint)]">
                                  {formatPilotVeracityLabel(
                                    cand.veracity.scored_claim_count,
                                    locale,
                                  )}
                                </div>
                              )}
                            </div>
                          ) : (
                            <span className="font-serif italic text-[var(--ink-muted)]">
                              {tHome("auditPendingShort")}
                            </span>
                          )}
                        </td>
                      );
                    })}
                  </tr>
                  {!masked && (
                    <tr>
                      <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                        {copy.compTableParliament}
                      </td>
                      {selectedCandidates.map((cand, idx) => (
                        <td
                          key={idx}
                          className="py-2.5 pr-4 font-sans text-[0.78rem] text-[var(--ink-muted)]"
                        >
                          {summarizeParliamentaryMandate(cand, locale)}
                        </td>
                      ))}
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {/* Right Column: Mini Comparative 2D Compass Plot */}
          <div className="border-t border-[var(--rule)] pt-6 lg:border-l lg:border-t-0 lg:pl-7 lg:pt-0">
            <MiniCompassPlot
              allCandidates={candidates}
              selectedCandidates={selectedCandidates}
              locale={locale}
              highlightedId={highlightedId}
              onHoverCandidate={setHighlightedId}
            />
          </div>
        </section>
      )}

      {/* Interactive Domain-Filterable Core-15 Item-by-Item Matrix */}
      {selectedCandidates.length >= 2 && (
        <section className="py-8">
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <h2 className="enquete-h2">{t("domainTableHeading")}</h2>
            <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
              {copy.compMatrixCount
                .replace("{shown}", String(matrixRows.length))
                .replace("{total}", String(totalDomainCount))}
            </span>
          </div>

          {/* Bret Victor Inline Filter Bar + Divergences-Only Toggle */}
          <div className="lens-line mt-3 flex-wrap">
            <div className="flex flex-wrap items-center gap-x-3.5 gap-y-1.5">
              <span className="text-[0.82rem] text-[var(--ink-faint)]">
                {copy.compMatrixFilterPrefix}
              </span>

              <label className="relative inline-flex items-center">
                <span className="sr-only">{tDomains("all")}</span>
                <select
                  value={domainFilter}
                  onChange={(e) =>
                    setDomainFilter(e.target.value as PolicyDomain | "all")
                  }
                  data-filtered={domainFilter !== "all" ? "true" : "false"}
                  className="lens-phrase cursor-pointer appearance-none bg-transparent pr-4 outline-none"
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
                <span
                  aria-hidden="true"
                  className="pointer-events-none -ml-3 text-[0.68rem] text-[var(--ink-faint)]"
                >
                  ▾
                </span>
              </label>

              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>

              <button
                type="button"
                role="switch"
                aria-checked={divergencesOnly}
                onClick={() => setDivergencesOnly((prev) => !prev)}
                data-filtered={divergencesOnly ? "true" : "false"}
                className="lens-phrase"
              >
                <span
                  aria-hidden="true"
                  className="mr-1 inline-block h-2 w-2 rounded-full border border-[var(--accent)]"
                  style={{
                    backgroundColor: divergencesOnly
                      ? "var(--accent)"
                      : "transparent",
                  }}
                />
                {copy.compDivergencesOnly}
              </button>
            </div>

            {(domainFilter !== "all" || divergencesOnly) && (
              <button
                type="button"
                onClick={() => {
                  setDomainFilter("all");
                  setDivergencesOnly(false);
                }}
                className="editorial-link text-[0.8rem]"
              >
                {copy.claimsReset}
              </button>
            )}
          </div>

          {masked && (
            <p className="mb-0 mt-3 text-[0.78rem] italic text-[var(--ink-faint)]">
              {copy.compMaskedRationaleNote}
            </p>
          )}

          {/* Column Header Row (Desktop) */}
          <div
            className={`mt-4 hidden gap-6 border-b border-[var(--rule-axis)] pb-2 text-[0.72rem] font-medium uppercase tracking-[0.09em] text-[var(--ink-faint)] ${
              isThreeCol
                ? "lg:grid lg:grid-cols-[minmax(0,1.35fr)_repeat(3,minmax(0,1fr))]"
                : "md:grid md:grid-cols-[minmax(0,1.45fr)_repeat(2,minmax(0,1fr))]"
            }`}
          >
            <div>{t("propositionCol")}</div>
            {selectedCandidates.map((cand, idx) => (
              <div key={idx} className="text-[var(--ink)]">
                {shortLabelOf(cand)}
              </div>
            ))}
          </div>

          {matrixRows.length === 0 ? (
            <p className="mt-5 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
              {copy.compMatrixEmptyDivergences}
            </p>
          ) : (
            <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
              {matrixRows.map(({ item, positions, isDivergent, brief }) => {
                const isRowExpanded = Boolean(expandedRows[item.id]);
                // A quoted position always shows its rationale.
                // The button is only for the other positions.
                const hasAnyRationale =
                  !masked &&
                  positions.some(
                    (p) => Boolean(p?.rationale) && !hasQuotedStance(p),
                  );

                return (
                  <div key={item.id} className="py-4">
                    <div
                      className={`grid grid-cols-1 gap-4 ${
                        isThreeCol
                          ? "lg:grid-cols-[minmax(0,1.35fr)_repeat(3,minmax(0,1fr))] lg:gap-6"
                          : "md:grid-cols-[minmax(0,1.45fr)_repeat(2,minmax(0,1fr))] md:gap-6"
                      }`}
                    >
                      {/* Proposition Column */}
                      <div>
                        <div className="mb-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[0.73rem]">
                          <span className="editorial-kicker">
                            {tDomains(item.domain)}
                          </span>
                          <span
                            aria-hidden="true"
                            className="text-[var(--rule-strong)]"
                          >
                            ·
                          </span>
                          <span
                            className={
                              isDivergent
                                ? "font-medium text-[var(--ochre)]"
                                : "text-[var(--ink-faint)]"
                            }
                          >
                            {isDivergent
                              ? copy.compDivergenceTag
                              : copy.compConvergenceTag}
                          </span>
                          {brief && (
                            <>
                              <span
                                aria-hidden="true"
                                className="text-[var(--rule-strong)]"
                              >
                                ·
                              </span>
                              <Link
                                href={`/themes/${brief.slug}`}
                                className="editorial-link"
                              >
                                {copy.parlStancesLinkedBrief} →
                              </Link>
                            </>
                          )}
                        </div>
                        <p className="m-0 font-serif text-[0.96rem] leading-[1.45] text-[var(--ink)]">
                          {pickLocaleText(item.statement, locale)}
                        </p>
                        {hasAnyRationale && (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedRows((prev) => ({
                                ...prev,
                                [item.id]: !prev[item.id],
                              }))
                            }
                            aria-expanded={isRowExpanded}
                            className="mt-1.5 border-b border-[var(--rule-axis)] pb-[1px] text-[0.75rem] text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)]"
                          >
                            {isRowExpanded
                              ? `${copy.compHideRationale} ▴`
                              : `${copy.compExpandRationale} ▾`}
                          </button>
                        )}
                      </div>

                      {/* Candidate Stance Cells */}
                      {selectedCandidates.map((cand, idx) => {
                        const pos = positions[idx] ?? null;
                        const stance = pos?.stance ?? null;
                        const isQuoted = hasQuotedStance(pos);
                        return (
                          <div
                            key={idx}
                            className="min-w-0 border-t border-[var(--rule)] pt-2.5 md:border-t-0 md:pt-0"
                          >
                            <div
                              className={`mb-1 text-[0.72rem] font-medium uppercase tracking-[0.06em] text-[var(--ink-faint)] ${
                                isThreeCol ? "lg:hidden" : "md:hidden"
                              }`}
                            >
                              {shortLabelOf(cand)}
                            </div>

                            <div className="flex flex-wrap items-center gap-2">
                              <StanceBar stance={stance} />
                              {stance !== null && (
                                <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
                                  ({formatCoord(stance, locale, 1)})
                                </span>
                              )}
                            </div>

                            <div
                              className={`mt-1 text-[0.83rem] ${
                                stance === null
                                  ? "italic text-[var(--ink-faint)]"
                                  : "font-medium text-[var(--ink)]"
                              }`}
                            >
                              {stanceShortLabel(stance, locale)}
                            </div>

                            {isEvidenceUnderReview(pos) && (
                              <div className="mt-1">
                                <EvidenceUnderReviewLabel />
                              </div>
                            )}

                            {/* Exact quote, source and rationale (veiled in Mode Masqué) */}
                            {hasQuotedStance(pos) && (
                              <PositionQuote
                                position={pos}
                                locale={locale}
                                masked={masked}
                              />
                            )}

                            {/* Primary Source Citations (clickable, hidden in Mode Masqué) */}
                            {!masked && !isQuoted && pos && pos.source_urls.length > 0 && (
                              <div className="mt-1 flex flex-wrap gap-x-2.5 gap-y-0.5 text-[0.72rem]">
                                {pos.source_urls.slice(0, 2).map((url) => (
                                  <a
                                    key={url}
                                    href={url}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="editorial-link"
                                  >
                                    {formatHostLabel(url)} ↗
                                  </a>
                                ))}
                              </div>
                            )}

                            {/* Expandable Documented Rationale */}
                            {isRowExpanded && !masked && !isQuoted && pos?.rationale && (
                              <p className="mb-0 mt-2 border-l-2 border-[var(--rule-axis)] pl-2.5 text-[0.78rem] leading-[1.46] text-[var(--ink-muted)]">
                                {pickLocaleText(pos.rationale, locale)}
                              </p>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
