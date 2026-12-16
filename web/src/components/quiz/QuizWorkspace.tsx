"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  binCoordinatesToGrid,
  computeCoordinates,
  rankCandidateMatches,
  selectNextDeepenItem,
  VALID_LIKERT_VALUES,
  type LikertResponseMap,
  type PriorityWeightMap,
} from "@/lib/math";
import type { LikertValue } from "@/lib/schemas";
import { getRecaptchaEnterpriseToken } from "@/lib/recaptcha-client";
import { formatCoord, formatPercent, pickLocaleText } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidateMatchList } from "./CandidateMatchList";
import { formatLikertLabel, getQuizCopy, toLikertBucketKey } from "./copy";
import { DeepenPrecisionPanel } from "./DeepenPrecisionPanel";
import { QuizResultsCompass } from "./QuizResultsCompass";
import { RespondentDistributions } from "./RespondentDistributions";
import { ShareAndSciencePanel } from "./ShareAndSciencePanel";
import { parseQuantizedShareUrl } from "./shareCard";
import type {
  QuizStatsSnapshot,
  QuizTopicBriefLink,
  SharedQuizPlacement,
} from "./types";

interface QuizWorkspaceProps {
  quizItems: readonly HydratedQuizItem[];
  candidates: readonly HydratedCandidate[];
  topicBriefs: readonly QuizTopicBriefLink[];
}

type SyncStatus = "idle" | "saving" | "recorded" | "refined" | "offline";

interface EphemeralSyncState {
  submittedCore: boolean;
  lastBinX: number;
  lastBinY: number;
  lastTopMatch: string | null;
}

export function QuizWorkspace({
  quizItems,
  candidates,
  topicBriefs,
}: QuizWorkspaceProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const t = useTranslations("quiz");
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();

  const coreItems = useMemo(
    () => quizItems.filter((item) => item.tier === "core_15"),
    [quizItems],
  );
  const totalDeepenPool = useMemo(
    () => quizItems.filter((item) => item.tier === "deepen_pool").length,
    [quizItems],
  );
  const activeIds = useMemo(() => candidates.map((c) => c.id), [candidates]);
  const validCandidateIdSet = useMemo(() => new Set(activeIds), [activeIds]);
  const candidateById = useMemo(
    () => new Map(candidates.map((c) => [c.id, c])),
    [candidates],
  );

  // Core quiz state (strictly ephemeral in-memory — zero cookies, zero localStorage)
  const [phase, setPhase] = useState<"intro" | "active" | "results">("intro");
  const [currentIdx, setCurrentIdx] = useState(0);
  const [responses, setResponses] = useState<LikertResponseMap>({});
  const [priorities, setPriorities] = useState<PriorityWeightMap>({});
  const [visitedIds, setVisitedIds] = useState<Set<string>>(() => new Set());
  const [deepenOrder, setDeepenOrder] = useState<HydratedQuizItem[]>([]);
  const [deepenOpen, setDeepenOpen] = useState(false);
  const [coreCoords, setCoreCoords] = useState<{ x: number; y: number } | null>(
    null,
  );
  const [expandedCandidateId, setExpandedCandidateId] = useState<string | null>(
    null,
  );

  // Shared quantized placement parsed from stateless URL (`?x=...&y=...&m=...`)
  const [sharedPlacement, setSharedPlacement] =
    useState<SharedQuizPlacement | null>(null);
  const [showSharedBanner, setShowSharedBanner] = useState(true);

  // Live CNIL anonymous stats snapshot from `/api/quiz/stats`
  const [stats, setStats] = useState<QuizStatsSnapshot | null>(null);
  const [syncStatus, setSyncStatus] = useState<SyncStatus>("idle");
  const syncRef = useRef<EphemeralSyncState>({
    submittedCore: false,
    lastBinX: 10,
    lastBinY: 10,
    lastTopMatch: null,
  });
  const syncQueueRef = useRef<Promise<void>>(Promise.resolve());

  // Parse stateless quantized share URL client-side on mount (keeps page statically renderable)
  useEffect(() => {
    if (typeof window === "undefined") return;
    const parsed = parseQuantizedShareUrl(
      window.location.search,
      validCandidateIdSet,
    );
    if (parsed) {
      setSharedPlacement(parsed);
      setShowSharedBanner(true);
    }
  }, [validCandidateIdSet]);

  const currentCoreItem = coreItems[currentIdx] ?? null;

  const userCoords = useMemo(
    () => computeCoordinates(responses, quizItems, priorities),
    [responses, quizItems, priorities],
  );

  const rankedMatches = useMemo(
    () => rankCandidateMatches(responses, activeIds, quizItems, priorities),
    [responses, activeIds, quizItems, priorities],
  );

  const nextDeepenItem = useMemo(
    () => selectNextDeepenItem(visitedIds, quizItems, activeIds),
    [visitedIds, quizItems, activeIds],
  );

  const answeredItems = useMemo(
    () => [...coreItems, ...deepenOrder],
    [coreItems, deepenOrder],
  );

  const opinionStats = useMemo(() => {
    let answered = 0;
    let skipped = 0;
    for (const item of answeredItems) {
      if (!visitedIds.has(item.id)) continue;
      const val = responses[item.id];
      if (val === null || val === undefined) skipped += 1;
      else answered += 1;
    }
    return { answered, skipped };
  }, [answeredItems, visitedIds, responses]);

  const remainingDeepenCount = Math.max(0, totalDeepenPool - deepenOrder.length);

  // Fetch initial anonymous aggregate stats cleanly when entering results if not yet synced
  useEffect(() => {
    if (phase !== "results" || stats !== null) return;
    let cancelled = false;
    void fetch("/api/quiz/stats", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: QuizStatsSnapshot | null) => {
        if (!cancelled && data && typeof data.totalCompletions === "number") {
          setStats(data);
        }
      })
      .catch(() => {
        // Keep graceful offline fallback
      });
    return () => {
      cancelled = true;
    };
  }, [phase, stats]);

  const submitCoreCompletion = useCallback(
    async (
      finalResponses: LikertResponseMap,
      finalPriorities: PriorityWeightMap,
    ) => {
      if (syncRef.current.submittedCore) return;
      syncRef.current.submittedCore = true;

      const coords = computeCoordinates(
        finalResponses,
        quizItems,
        finalPriorities,
      );
      const matches = rankCandidateMatches(
        finalResponses,
        activeIds,
        quizItems,
        finalPriorities,
      );
      const { binX, binY } = binCoordinatesToGrid(coords.x, coords.y);
      const topMatch =
        matches[0]?.matchPct != null ? matches[0].candidateId : null;

      syncRef.current.lastBinX = binX;
      syncRef.current.lastBinY = binY;
      syncRef.current.lastTopMatch = topMatch;

      const questionDeltas = coreItems.map((item) => ({
        itemId: item.id,
        bucket: toLikertBucketKey(finalResponses[item.id]),
        priority2x: finalPriorities[item.id] === 2,
      }));

      setSyncStatus("saving");
      const task = async () => {
        try {
          const recaptchaToken = await getRecaptchaEnterpriseToken();
          const res = await fetch("/api/quiz/stats", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              kind: "core_completion",
              binX,
              binY,
              topMatchCandidateId: topMatch,
              questionDeltas,
              ...(recaptchaToken ? { recaptchaToken } : {}),
            }),
          });
          if (res.ok) {
            const data = (await res.json()) as QuizStatsSnapshot;
            setStats(data);
            setSyncStatus("recorded");
          } else {
            setSyncStatus("offline");
          }
        } catch {
          setSyncStatus("offline");
        }
      };
      syncQueueRef.current = syncQueueRef.current.then(task);
      await syncQueueRef.current;
    },
    [activeIds, coreItems, quizItems],
  );

  const submitDeepenDelta = useCallback(
    async (
      item: HydratedQuizItem,
      value: LikertValue | null,
      nextResponses: LikertResponseMap,
      nextPriorities: PriorityWeightMap,
    ) => {
      if (!syncRef.current.submittedCore) return;

      const coords = computeCoordinates(
        nextResponses,
        quizItems,
        nextPriorities,
      );
      const matches = rankCandidateMatches(
        nextResponses,
        activeIds,
        quizItems,
        nextPriorities,
      );
      const { binX: newBinX, binY: newBinY } = binCoordinatesToGrid(
        coords.x,
        coords.y,
      );
      const newTopMatch =
        matches[0]?.matchPct != null ? matches[0].candidateId : null;

      const oldBinX = syncRef.current.lastBinX;
      const oldBinY = syncRef.current.lastBinY;
      const oldTopMatch = syncRef.current.lastTopMatch;

      syncRef.current.lastBinX = newBinX;
      syncRef.current.lastBinY = newBinY;
      syncRef.current.lastTopMatch = newTopMatch;

      setSyncStatus("saving");
      const task = async () => {
        try {
          const recaptchaToken = await getRecaptchaEnterpriseToken();
          const res = await fetch("/api/quiz/stats", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              kind: "deepen_delta",
              oldBinX,
              oldBinY,
              newBinX,
              newBinY,
              oldTopMatchCandidateId: oldTopMatch,
              newTopMatchCandidateId: newTopMatch,
              questionDeltas: [
                {
                  itemId: item.id,
                  bucket: toLikertBucketKey(value),
                  priority2x: nextPriorities[item.id] === 2,
                },
              ],
              ...(recaptchaToken ? { recaptchaToken } : {}),
            }),
          });
          if (res.ok) {
            const data = (await res.json()) as QuizStatsSnapshot;
            setStats(data);
            setSyncStatus("refined");
          } else {
            setSyncStatus("offline");
          }
        } catch {
          setSyncStatus("offline");
        }
      };
      syncQueueRef.current = syncQueueRef.current.then(task);
      await syncQueueRef.current;
    },
    [activeIds, quizItems],
  );

  const finishCoreQuiz = useCallback(
    (
      finalResponses: LikertResponseMap,
      finalPriorities: PriorityWeightMap,
    ) => {
      const baseline = computeCoordinates(
        finalResponses,
        quizItems,
        finalPriorities,
      );
      setCoreCoords(baseline);
      setPhase("results");
      void submitCoreCompletion(finalResponses, finalPriorities);
    },
    [quizItems, submitCoreCompletion],
  );

  const recordCoreAnswer = useCallback(
    (itemId: string, value: LikertValue | null) => {
      const nextResponses: LikertResponseMap = { ...responses, [itemId]: value };
      setResponses(nextResponses);
      setVisitedIds((prev) => {
        const next = new Set(prev);
        next.add(itemId);
        return next;
      });

      if (currentIdx + 1 < coreItems.length) {
        setCurrentIdx(currentIdx + 1);
      } else {
        finishCoreQuiz(nextResponses, priorities);
      }
    },
    [coreItems.length, currentIdx, finishCoreQuiz, priorities, responses],
  );

  const togglePriority = useCallback((itemId: string) => {
    setPriorities((prev) => ({
      ...prev,
      [itemId]: prev[itemId] === 2 ? 1 : 2,
    }));
  }, []);

  const handleDeepenAnswer = useCallback(
    (item: HydratedQuizItem, value: LikertValue | null) => {
      const nextResponses: LikertResponseMap = { ...responses, [item.id]: value };
      setResponses(nextResponses);
      setVisitedIds((prev) => {
        const next = new Set(prev);
        next.add(item.id);
        return next;
      });
      setDeepenOrder((prev) =>
        prev.some((existing) => existing.id === item.id) ? prev : [...prev, item],
      );
      void submitDeepenDelta(item, value, nextResponses, priorities);
    },
    [priorities, responses, submitDeepenDelta],
  );

  const handleReset = useCallback(() => {
    setCurrentIdx(0);
    setResponses({});
    setPriorities({});
    setVisitedIds(new Set());
    setDeepenOrder([]);
    setDeepenOpen(false);
    setCoreCoords(null);
    setExpandedCandidateId(null);
    setSyncStatus("idle");
    syncRef.current = {
      submittedCore: false,
      lastBinX: 10,
      lastBinY: 10,
      lastTopMatch: null,
    };
    setPhase("intro");
  }, []);

  const handleSelectCandidateFromCompass = useCallback(
    (candidateId: string) => {
      setExpandedCandidateId((prev) =>
        prev === candidateId ? null : candidateId,
      );
      if (typeof document !== "undefined") {
        const cand = candidateById.get(candidateId);
        const anchorId = cand
          ? `quiz-match-${cand.maskedLetter.toLowerCase()}`
          : null;
        const el = anchorId ? document.getElementById(anchorId) : null;
        el?.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    },
    [candidateById],
  );

  // Keyboard shortcuts during strictly blind Core-15 flow (1-5, S, P, ArrowLeft, ArrowRight)
  useEffect(() => {
    if (phase !== "active" || !currentCoreItem) return;

    function handleKeyDown(event: KeyboardEvent) {
      const target = event.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "TEXTAREA" ||
          target.tagName === "SELECT" ||
          target.isContentEditable)
      ) {
        return;
      }
      if (event.metaKey || event.ctrlKey || event.altKey) return;

      if (event.key >= "1" && event.key <= "5") {
        const idx = Number.parseInt(event.key, 10) - 1;
        const val = VALID_LIKERT_VALUES[idx];
        if (val !== undefined && currentCoreItem) {
          event.preventDefault();
          recordCoreAnswer(currentCoreItem.id, val);
        }
        return;
      }

      if (event.key === "s" || event.key === "S") {
        if (currentCoreItem) {
          event.preventDefault();
          recordCoreAnswer(currentCoreItem.id, null);
        }
        return;
      }

      if (event.key === "p" || event.key === "P") {
        if (currentCoreItem) {
          event.preventDefault();
          togglePriority(currentCoreItem.id);
        }
        return;
      }

      if (event.key === "ArrowLeft") {
        if (currentIdx > 0) {
          event.preventDefault();
          setCurrentIdx((idx) => Math.max(0, idx - 1));
        }
        return;
      }

      if (event.key === "ArrowRight") {
        if (currentCoreItem && visitedIds.has(currentCoreItem.id)) {
          event.preventDefault();
          if (currentIdx + 1 < coreItems.length) {
            setCurrentIdx((idx) => idx + 1);
          } else {
            finishCoreQuiz(responses, priorities);
          }
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    coreItems.length,
    currentCoreItem,
    currentIdx,
    finishCoreQuiz,
    phase,
    priorities,
    recordCoreAnswer,
    responses,
    togglePriority,
    visitedIds,
  ]);

  const coreProgressPct =
    coreItems.length > 0 ? ((currentIdx + 1) / coreItems.length) * 100 : 0;

  const syncStatusText =
    syncStatus === "saving"
      ? copy.statsSyncSaving
      : syncStatus === "recorded"
        ? copy.statsSyncRecorded
        : syncStatus === "refined"
          ? copy.statsSyncRefined
          : syncStatus === "offline"
            ? copy.statsSyncOffline
            : null;

  return (
    <div>
      {/* Editorial Broadsheet Page Header */}
      <header className="border-b border-[var(--rule)] pb-5">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          <span className="tabular hidden text-[0.8rem] text-[var(--ink-faint)] sm:inline">
            {t("coreCountLabel", { core: coreItems.length })} ·{" "}
            {t("deepenCountLabel", { deepen: totalDeepenPool })}
          </span>
        </div>
        <h1 className="enquete-h1">{t("headline")}</h1>
        <p className="enquete-chapo">{t("chapo")}</p>
      </header>

      {/* Optional Stateless Shared Placement Preview Banner (`?x=...&y=...&m=...`) */}
      {sharedPlacement && showSharedBanner && phase === "intro" && (
        <aside className="mt-6 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-5 py-4">
          <div className="flex flex-wrap items-baseline justify-between gap-3">
            <span className="editorial-kicker text-[var(--accent)]">
              {copy.sharedBannerKicker}
            </span>
            <button
              type="button"
              onClick={() => setShowSharedBanner(false)}
              className="text-[0.78rem] text-[var(--ink-faint)] hover:text-[var(--ink)] hover:underline"
            >
              {copy.sharedBannerDismiss}
            </button>
          </div>
          <h2 className="mb-0 mt-1 font-serif text-[1.25rem] font-normal text-[var(--ink)]">
            {copy.sharedBannerHeading}
          </h2>
          <p className="mb-0 mt-1 max-w-[64ch] text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
            {copy.sharedBannerSub}
          </p>

          <div className="mt-4 flex flex-wrap items-baseline gap-x-8 gap-y-3 border-t border-[var(--rule)] pt-3.5 text-[0.84rem]">
            <div className="tabular">
              <span className="editorial-kicker mr-2.5">
                {copy.sharedCoordsLabel}
              </span>
              <span className="font-serif text-[1rem] text-[var(--ink)]">
                X {formatCoord(sharedPlacement.x, locale, 2)} · Y{" "}
                {formatCoord(sharedPlacement.y, locale, 2)}
              </span>
            </div>

            {sharedPlacement.topMatches.length > 0 && (
              <div className="tabular flex flex-wrap items-baseline gap-x-4 gap-y-1">
                <span className="editorial-kicker">
                  {copy.sharedTopMatchesLabel}
                </span>
                {sharedPlacement.topMatches.map((entry, idx) => {
                  const cand = candidateById.get(entry.candidateId);
                  if (!cand) return null;
                  const label = masked
                    ? tMask("candidateCode", { letter: cand.maskedLetter })
                    : cand.shortName;
                  return (
                    <span key={entry.candidateId} className="text-[var(--ink)]">
                      {idx + 1}.{" "}
                      <span className="font-serif">{label}</span>{" "}
                      <span className="text-[var(--accent)]">
                        {formatPercent(entry.pct, locale, 0)}
                      </span>
                    </span>
                  );
                })}
              </div>
            )}
          </div>
        </aside>
      )}

      {/* ====================================================================
       * PHASE 1: SERENE EDITORIAL INTRO (ZERO GAMIFICATION, ZERO BOX SOUP)
       * ==================================================================== */}
      {phase === "intro" && (
        <section className="py-9">
          <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,0.85fr)] lg:gap-14">
            <div>
              <p className="m-0 max-w-[60ch] font-serif text-[1.12rem] leading-[1.58] text-[var(--ink)]">
                {copy.introLead}
              </p>

              <p className="mb-0 mt-4 max-w-[60ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
                {copy.introMethodology}
              </p>

              <div className="mt-6 border-l-2 border-[var(--ochre)] pl-4 text-[0.85rem] leading-[1.5] text-[var(--ink)]">
                <p className="m-0">{copy.introBlindPledge}</p>
                <p className="mb-0 mt-1.5 text-[0.8rem] text-[var(--ink-faint)]">
                  {t("optInSampleNotice")}
                </p>
              </div>

              <div className="mt-8 flex flex-wrap items-center gap-6">
                <button
                  type="button"
                  onClick={() => setPhase("active")}
                  className="border-b-2 border-[var(--ochre)] pb-1 font-serif text-[1.28rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.98]"
                >
                  {sharedPlacement ? copy.sharedBannerCta : t("startCta")} →
                </button>
              </div>
            </div>

            {/* Quiet 3-Stage Editorial Outline (separated purely by hairlines) */}
            <aside className="divide-y divide-[var(--rule)] border-t border-[var(--rule)] pt-2 lg:border-l lg:border-t-0 lg:pl-10 lg:pt-0">
              <div className="py-3.5 first:pt-0">
                <h2 className="m-0 font-serif text-[1.06rem] font-medium text-[var(--ink)]">
                  {copy.introStep1Title}
                </h2>
                <p className="mb-0 mt-1 text-[0.83rem] leading-[1.5] text-[var(--ink-muted)]">
                  {copy.introStep1Body}
                </p>
              </div>
              <div className="py-3.5">
                <h2 className="m-0 font-serif text-[1.06rem] font-medium text-[var(--ink)]">
                  {copy.introStep2Title}
                </h2>
                <p className="mb-0 mt-1 text-[0.83rem] leading-[1.5] text-[var(--ink-muted)]">
                  {copy.introStep2Body}
                </p>
              </div>
              <div className="py-3.5">
                <h2 className="m-0 font-serif text-[1.06rem] font-medium text-[var(--ink)]">
                  {copy.introStep3Title}
                </h2>
                <p className="mb-0 mt-1 text-[0.83rem] leading-[1.5] text-[var(--ink-muted)]">
                  {copy.introStep3Body}
                </p>
              </div>
              <div className="py-3.5">
                <div className="editorial-kicker">{copy.keyboardLegendTitle}</div>
                <p className="mb-0 mt-1 text-[0.8rem] text-[var(--ink-faint)]">
                  {copy.keyboardLegendBody}
                </p>
              </div>
            </aside>
          </div>
        </section>
      )}

      {/* ====================================================================
       * PHASE 2: STRICTLY CANDIDATE-BLIND CORE-15 QUESTIONNAIRE
       * ==================================================================== */}
      {phase === "active" && currentCoreItem && (
        <section
          aria-label={t("progressLabel", {
            current: currentIdx + 1,
            total: coreItems.length,
          })}
          className="mx-auto max-w-[780px] py-8 sm:py-10"
        >
          {/* Top Kicker + Hairline Progress Rule */}
          <div className="flex flex-wrap items-baseline justify-between gap-3 pb-2.5">
            <span className="editorial-kicker text-[var(--ink-muted)]">
              {tDomains(currentCoreItem.domain)} · {copy.coreTierTag}
            </span>
            <span className="tabular text-[0.84rem] font-medium text-[var(--ink)]">
              {t("progressLabel", {
                current: currentIdx + 1,
                total: coreItems.length,
              })}
            </span>
          </div>

          <div
            className="h-[2px] w-full bg-[var(--rule)]"
            role="progressbar"
            aria-valuenow={currentIdx + 1}
            aria-valuemin={1}
            aria-valuemax={coreItems.length}
          >
            <div
              className="h-full bg-[var(--accent)] transition-[width] duration-250"
              style={{ width: `${coreProgressPct}%` }}
            />
          </div>

          {/* Blindness Assurance Line */}
          <p className="mb-0 mt-3 font-serif text-[0.86rem] italic text-[var(--ink-faint)]">
            {copy.blindReminderLine}
          </p>

          {/* Proposition Headline */}
          <h2 className="mb-0 mt-5 font-serif text-[clamp(1.42rem,2.4vw,2rem)] font-normal leading-[1.28] text-[var(--ink)]">
            {pickLocaleText(currentCoreItem.statement, locale)}
          </h2>

          {/* Clean 5-Point Likert Scale */}
          <div className="mt-7 divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {VALID_LIKERT_VALUES.map((val, idx) => {
              const selected =
                visitedIds.has(currentCoreItem.id) &&
                responses[currentCoreItem.id] === val;
              return (
                <button
                  key={val}
                  type="button"
                  onClick={() => recordCoreAnswer(currentCoreItem.id, val)}
                  aria-pressed={selected}
                  className={`group flex w-full items-center justify-between gap-4 border-l-2 py-3.5 pl-3.5 pr-2 text-left text-[0.97rem] transition-colors duration-150 active:scale-[0.99] ${
                    selected
                      ? "border-l-[var(--accent)] bg-[var(--paper-recessed)] font-medium text-[var(--accent)]"
                      : "border-l-transparent text-[var(--ink)] hover:border-l-[var(--ochre)] hover:bg-[var(--paper-recessed)] hover:text-[var(--accent)]"
                  }`}
                >
                  <span className="flex items-baseline gap-3.5">
                    <span className="tabular w-4 text-[0.76rem] text-[var(--ink-faint)]">
                      {idx + 1}
                    </span>
                    <span>{formatLikertLabel(val, locale)}</span>
                  </span>
                  <span
                    aria-hidden="true"
                    className="tabular text-[0.76rem] text-[var(--ink-faint)] opacity-70"
                  >
                    {val > 0 ? `+${val}` : val}
                  </span>
                </button>
              );
            })}
          </div>

          {/* Separate Skip + Priority 2x Toggle + Back / Forward Controls */}
          <div className="mt-5 flex flex-wrap items-center justify-between gap-4 text-[0.85rem]">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2.5">
              <button
                type="button"
                onClick={() => togglePriority(currentCoreItem.id)}
                aria-pressed={priorities[currentCoreItem.id] === 2}
                title={copy.priorityShortHint}
                className={`border-b pb-0.5 transition-colors duration-150 ${
                  priorities[currentCoreItem.id] === 2
                    ? "border-[var(--accent)] font-medium text-[var(--accent)]"
                    : "border-dotted border-[var(--rule-strong)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                {priorities[currentCoreItem.id] === 2
                  ? `★ ${copy.priorityActiveLabel}`
                  : `☆ ${copy.priorityIdleLabel}`}{" "}
                <span className="text-[0.74rem] text-[var(--ink-faint)]">
                  ({copy.priorityShortcutHint})
                </span>
              </button>

              <button
                type="button"
                onClick={() => recordCoreAnswer(currentCoreItem.id, null)}
                className={`underline-offset-2 transition-colors duration-150 hover:text-[var(--ink)] hover:underline ${
                  visitedIds.has(currentCoreItem.id) &&
                  responses[currentCoreItem.id] === null
                    ? "font-medium text-[var(--accent)]"
                    : "text-[var(--ink-faint)]"
                }`}
              >
                {t("skipAction")}{" "}
                <span className="text-[0.74rem]">({copy.skipShortcutHint})</span>
              </button>
            </div>

            <div className="flex items-center gap-5">
              {currentIdx > 0 && (
                <button
                  type="button"
                  onClick={() => setCurrentIdx((idx) => Math.max(0, idx - 1))}
                  className="text-[var(--ink-muted)] transition-colors duration-150 hover:text-[var(--ink)]"
                >
                  ← {t("prevAction")}
                </button>
              )}

              {visitedIds.has(currentCoreItem.id) &&
                currentIdx + 1 < coreItems.length && (
                  <button
                    type="button"
                    onClick={() => setCurrentIdx((idx) => idx + 1)}
                    className="editorial-link font-medium"
                  >
                    {copy.nextShortcutHint} →
                  </button>
                )}

              {visitedIds.has(currentCoreItem.id) &&
                currentIdx + 1 === coreItems.length && (
                  <button
                    type="button"
                    onClick={() => finishCoreQuiz(responses, priorities)}
                    className="editorial-link font-medium"
                  >
                    {t("finishAction")} →
                  </button>
                )}
            </div>
          </div>

          {/* Quiet Keyboard Shortcut Footer Hint */}
          <div className="mt-8 hidden border-t border-[var(--rule)] pt-3 text-[0.75rem] text-[var(--ink-faint)] sm:flex sm:items-center sm:justify-between">
            <span>{copy.keyboardBarHint}</span>
            <span>{copy.priorityShortHint}</span>
          </div>
        </section>
      )}

      {/* ====================================================================
       * PHASE 3: FULL 5-WIDGET POST-QUIZ RESULTS DASHBOARD + LIVE DEEPEN
       * ==================================================================== */}
      {phase === "results" && (
        <div className="space-y-10 py-6">
          {/* Quiet Top Editorial Action Bar (Deepen Precision Trigger + Status + Reset) */}
          <div className="lens-line flex-wrap">
            <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
              {remainingDeepenCount > 0 ? (
                <button
                  type="button"
                  onClick={() => setDeepenOpen((open) => !open)}
                  aria-expanded={deepenOpen}
                  className="border-b-2 border-[var(--ochre)] pb-0.5 font-serif text-[1.02rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
                >
                  {deepenOpen
                    ? copy.deepenStopCta
                    : copy.deepenOpenCta(remainingDeepenCount)}
                </button>
              ) : (
                <span className="font-serif text-[0.94rem] italic text-[var(--ink-muted)]">
                  {copy.deepenCompleteNote}
                </span>
              )}

              <span className="tabular text-[0.8rem] text-[var(--ink-muted)]">
                {copy.answeredCount(opinionStats.answered, opinionStats.skipped)}
                {deepenOrder.length > 0
                  ? ` · ${copy.deepenProgress(deepenOrder.length, totalDeepenPool)}`
                  : ""}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-4 text-[0.78rem]">
              {syncStatusText && (
                <span className="text-[var(--ink-faint)]">{syncStatusText}</span>
              )}
              <button
                type="button"
                onClick={handleReset}
                className="text-[var(--ink-faint)] underline-offset-2 hover:text-[var(--ink)] hover:underline"
              >
                {t("resetQuiz")}
              </button>
            </div>
          </div>

          {/* Anytime-Stoppable Inline Deepen Precision Stream (Live Compass Refinement) */}
          {deepenOpen && (
            <DeepenPrecisionPanel
              nextItem={nextDeepenItem}
              deepenAddedCount={deepenOrder.length}
              totalDeepenPool={totalDeepenPool}
              isPriority={
                nextDeepenItem ? priorities[nextDeepenItem.id] === 2 : false
              }
              onTogglePriority={togglePriority}
              onAnswer={handleDeepenAnswer}
              onStop={() => setDeepenOpen(false)}
            />
          )}

          {/* Edge Case Notice if Respondent Skipped All Core-15 Items */}
          {opinionStats.answered === 0 && (
            <div className="border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-5 py-4">
              <h2 className="m-0 font-serif text-[1.12rem] font-normal text-[var(--ink)]">
                {copy.noAnswersHeading}
              </h2>
              <p className="mb-0 mt-1 text-[0.85rem] text-[var(--ink-muted)]">
                {copy.noAnswersBody}
              </p>
            </div>
          )}

          {/* Widgets (1) & (2): Live D3 Compass + Ranked Candidate Alignment List */}
          <div className="grid grid-cols-1 gap-10 xl:grid-cols-[minmax(0,1.12fr)_minmax(0,1fr)] xl:items-start xl:gap-12">
            <QuizResultsCompass
              candidates={candidates}
              userCoords={userCoords}
              coreCoords={coreCoords}
              rankedMatches={rankedMatches}
              stats={stats}
              sharedPlacement={sharedPlacement}
              deepenAddedCount={deepenOrder.length}
              selectedCandidateId={expandedCandidateId}
              onSelectCandidate={handleSelectCandidateFromCompass}
            />

            <CandidateMatchList
              candidates={candidates}
              quizItems={quizItems}
              rankedMatches={rankedMatches}
              expandedCandidateId={expandedCandidateId}
              onToggleExpand={(candId) =>
                setExpandedCandidateId((prev) =>
                  prev === candId ? null : candId,
                )
              }
            />
          </div>

          {/* Widgets (3) & (4): Per-Question Respondent Histograms + Top-Match Chart */}
          <RespondentDistributions
            answeredItems={answeredItems}
            responses={responses}
            candidates={candidates}
            rankedMatches={rankedMatches}
            stats={stats}
          />

          {/* Widget (5): Privacy-Safe PNG Share Card + Stateless URL + Scientific Accordion */}
          <ShareAndSciencePanel
            userCoords={userCoords}
            candidates={candidates}
            rankedMatches={rankedMatches}
            answeredItems={answeredItems}
            topicBriefs={topicBriefs}
          />
        </div>
      )}
    </div>
  );
}
