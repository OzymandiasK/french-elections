"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  computeCoordinates,
  rankCandidateMatches,
  VALID_LIKERT_VALUES,
  type LikertResponseMap,
  type PriorityWeightMap,
} from "@/lib/math";
import type { LikertValue } from "@/lib/schemas";
import { getRecaptchaEnterpriseToken } from "@/lib/recaptcha-client";
import { formatCoord, formatPercent, pickLocaleText } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidateMatchList } from "./CandidateMatchList";
import { formatLikertLabel, getQuizCopy } from "./copy";
import {
  buildCoreCompletionPayload,
  buildDeepenDeltaPayload,
  canReenterDeepen,
  createCryptoSeed,
  createSeededRng,
  isActiveQuestionPhase,
  selectNextDeepenItemDomainAware,
  shuffleCoreItemsInterleaved,
  transitionQuizPhase,
  type QuizPhase,
  type StatsSyncSnapshot,
} from "./ordering";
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
  lastSnapshot: StatsSyncSnapshot;
  submittedItemIds: Set<string>;
}

function createInitialSyncState(): EphemeralSyncState {
  return {
    submittedCore: false,
    lastSnapshot: {
      binX: 10,
      binY: 10,
      topMatchCandidateId: null,
    },
    submittedItemIds: new Set<string>(),
  };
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

  const baseCoreItems = useMemo(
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

  // Unified ephemeral quiz state (strictly in-memory — zero cookies, zero localStorage)
  // Core-15 initializes deterministically for SSR and is randomized client-side on Start / Reset.
  const [phase, setPhase] = useState<QuizPhase>("intro");
  const [coreOrder, setCoreOrder] = useState<HydratedQuizItem[]>(() =>
    quizItems.filter((item) => item.tier === "core_15"),
  );
  const [currentCoreIdx, setCurrentCoreIdx] = useState(0);
  const [deepenOrder, setDeepenOrder] = useState<HydratedQuizItem[]>([]);
  const [currentDeepenIdx, setCurrentDeepenIdx] = useState(0);
  const [deepenSessionStartIdx, setDeepenSessionStartIdx] = useState(0);
  const [hasRevealedResults, setHasRevealedResults] = useState(false);

  const [responses, setResponses] = useState<LikertResponseMap>({});
  const [priorities, setPriorities] = useState<PriorityWeightMap>({});
  const [visitedIds, setVisitedIds] = useState<Set<string>>(() => new Set());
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
  const [statsLoading, setStatsLoading] = useState(false);
  const [showCommunityResults, setShowCommunityResults] = useState(false);
  const [syncStatus, setSyncStatus] = useState<SyncStatus>("idle");
  const syncRef = useRef<EphemeralSyncState>(createInitialSyncState());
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

  const visitedDeepenItems = useMemo(
    () => deepenOrder.filter((item) => visitedIds.has(item.id)),
    [deepenOrder, visitedIds],
  );

  const answeredItems = useMemo(
    () => [...coreOrder, ...visitedDeepenItems],
    [coreOrder, visitedDeepenItems],
  );

  const userCoords = useMemo(
    () => computeCoordinates(responses, quizItems, priorities),
    [responses, quizItems, priorities],
  );

  const rankedMatches = useMemo(
    () => rankCandidateMatches(responses, activeIds, quizItems, priorities),
    [responses, activeIds, quizItems, priorities],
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

  const remainingDeepenCount = Math.max(
    0,
    totalDeepenPool - visitedDeepenItems.length,
  );

  // Active question for the unified full-focus question UI (`active_core` OR `active_deepen`)
  const isDeepenPhase = phase === "active_deepen";
  const activeItem: HydratedQuizItem | null =
    phase === "active_core"
      ? (coreOrder[currentCoreIdx] ?? null)
      : phase === "active_deepen"
        ? (deepenOrder[currentDeepenIdx] ?? null)
        : null;

  // Fetch anonymous aggregate stats when viewing results OR browsing site-wide results from intro
  useEffect(() => {
    const needsStats = phase === "results" || showCommunityResults;
    if (!needsStats || stats !== null) return;
    let cancelled = false;
    setStatsLoading(true);
    void fetch("/api/quiz/stats", { cache: "no-store" })
      .then((res) => (res.ok ? res.json() : null))
      .then((data: QuizStatsSnapshot | null) => {
        if (!cancelled && data && typeof data.totalCompletions === "number") {
          setStats(data);
        }
      })
      .catch(() => {
        // Keep graceful offline fallback
      })
      .finally(() => {
        if (!cancelled) setStatsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [phase, showCommunityResults, stats]);

  // Atomic `core_completion` submission covering all 15..40 pre-results answered items
  const submitCoreCompletion = useCallback(
    async (
      itemsToSubmit: readonly HydratedQuizItem[],
      finalResponses: LikertResponseMap,
      finalPriorities: PriorityWeightMap,
    ) => {
      if (syncRef.current.submittedCore) return;

      const payload = buildCoreCompletionPayload({
        answeredItems: itemsToSubmit,
        allQuizItems: quizItems,
        activeCandidateIds: activeIds,
        responses: finalResponses,
        priorities: finalPriorities,
      });
      if (!payload) return;

      syncRef.current.submittedCore = true;
      syncRef.current.lastSnapshot = {
        binX: payload.binX,
        binY: payload.binY,
        topMatchCandidateId: payload.topMatchCandidateId,
      };
      for (const delta of payload.questionDeltas) {
        syncRef.current.submittedItemIds.add(delta.itemId);
      }

      setSyncStatus("saving");
      const task = async () => {
        try {
          const recaptchaToken = await getRecaptchaEnterpriseToken();
          const res = await fetch("/api/quiz/stats", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ...payload,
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
    [activeIds, quizItems],
  );

  // Incremental zero-double-count `deepen_delta` submission for post-results deepening
  const submitDeepenDeltaBatch = useCallback(
    async (
      candidateNewItems: readonly HydratedQuizItem[],
      finalResponses: LikertResponseMap,
      finalPriorities: PriorityWeightMap,
    ) => {
      if (!syncRef.current.submittedCore) return;

      const payload = buildDeepenDeltaPayload({
        previousSnapshot: syncRef.current.lastSnapshot,
        alreadySubmittedItemIds: syncRef.current.submittedItemIds,
        newItems: candidateNewItems,
        allQuizItems: quizItems,
        activeCandidateIds: activeIds,
        responses: finalResponses,
        priorities: finalPriorities,
      });
      if (!payload) return;

      syncRef.current.lastSnapshot = {
        binX: payload.newBinX,
        binY: payload.newBinY,
        topMatchCandidateId: payload.newTopMatchCandidateId,
      };
      for (const delta of payload.questionDeltas) {
        syncRef.current.submittedItemIds.add(delta.itemId);
      }

      setSyncStatus("saving");
      const task = async () => {
        try {
          const recaptchaToken = await getRecaptchaEnterpriseToken();
          const res = await fetch("/api/quiz/stats", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              ...payload,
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

  // Client-side randomized start (never invoked during SSR render)
  const handleStart = useCallback(() => {
    const shuffled = shuffleCoreItemsInterleaved(
      baseCoreItems,
      createSeededRng(createCryptoSeed()),
    );
    setCoreOrder(shuffled);
    setCurrentCoreIdx(0);
    setDeepenOrder([]);
    setCurrentDeepenIdx(0);
    setDeepenSessionStartIdx(0);
    setHasRevealedResults(false);
    setResponses({});
    setPriorities({});
    setVisitedIds(new Set());
    setCoreCoords(null);
    setExpandedCandidateId(null);
    setShowCommunityResults(false);
    setSyncStatus("idle");
    syncRef.current = createInitialSyncState();
    setPhase((prev) => transitionQuizPhase(prev, "start"));
  }, [baseCoreItems]);

  const handleReset = useCallback(() => {
    const shuffled = shuffleCoreItemsInterleaved(
      baseCoreItems,
      createSeededRng(createCryptoSeed()),
    );
    setCoreOrder(shuffled);
    setCurrentCoreIdx(0);
    setDeepenOrder([]);
    setCurrentDeepenIdx(0);
    setDeepenSessionStartIdx(0);
    setHasRevealedResults(false);
    setResponses({});
    setPriorities({});
    setVisitedIds(new Set());
    setCoreCoords(null);
    setExpandedCandidateId(null);
    setSyncStatus("idle");
    syncRef.current = createInitialSyncState();
    setPhase((prev) => transitionQuizPhase(prev, "reset"));
  }, [baseCoreItems]);

  // Complete Core-15 -> enter candidate-blind Checkpoint (BEFORE showing any results)
  const completeCoreToCheckpoint = useCallback(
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
      setPhase((prev) => transitionQuizPhase(prev, "complete_core"));
    },
    [quizItems],
  );

  // Reveal or return to Results, submitting ONE atomic `core_completion` on first reveal
  // or ONE deduplicated `deepen_delta` on post-results return.
  const finalizeToResults = useCallback(
    (
      finalResponses: LikertResponseMap,
      finalPriorities: PriorityWeightMap,
      finalVisitedIds: ReadonlySet<string>,
      currentDeepenList: readonly HydratedQuizItem[],
    ) => {
      const answeredDeepen = currentDeepenList.filter((item) =>
        finalVisitedIds.has(item.id),
      );
      setDeepenOrder(answeredDeepen);
      setHasRevealedResults(true);

      if (!syncRef.current.submittedCore) {
        const allItemsToSubmit = [...coreOrder, ...answeredDeepen];
        setPhase((prev) => transitionQuizPhase(prev, "reveal_results"));
        void submitCoreCompletion(
          allItemsToSubmit,
          finalResponses,
          finalPriorities,
        );
      } else {
        setPhase((prev) => transitionQuizPhase(prev, "finish_deepen"));
        void submitDeepenDeltaBatch(
          answeredDeepen,
          finalResponses,
          finalPriorities,
        );
      }
    },
    [coreOrder, submitCoreCompletion, submitDeepenDeltaBatch],
  );

  // Enter unified `active_deepen` flow from Checkpoint (pre-results) OR Results (post-results)
  const enterDeepenFlow = useCallback(() => {
    const answeredDeepen = deepenOrder.filter((item) =>
      visitedIds.has(item.id),
    );
    const recentDomains = [...coreOrder, ...answeredDeepen].map(
      (item) => item.domain,
    );
    const nextItem = selectNextDeepenItemDomainAware(
      visitedIds,
      quizItems,
      activeIds,
      recentDomains,
    );

    if (!nextItem) {
      finalizeToResults(responses, priorities, visitedIds, answeredDeepen);
      return;
    }

    const nextList = [...answeredDeepen, nextItem];
    setDeepenOrder(nextList);
    setDeepenSessionStartIdx(answeredDeepen.length);
    setCurrentDeepenIdx(answeredDeepen.length);
    setPhase((prev) => transitionQuizPhase(prev, "start_deepen"));
  }, [
    activeIds,
    coreOrder,
    deepenOrder,
    finalizeToResults,
    priorities,
    quizItems,
    responses,
    visitedIds,
  ]);

  const togglePriority = useCallback((itemId: string) => {
    setPriorities((prev) => ({
      ...prev,
      [itemId]: prev[itemId] === 2 ? 1 : 2,
    }));
  }, []);

  // Unified answer handler for BOTH Core-15 (`active_core`) and Deepen (`active_deepen`)
  const recordActiveAnswer = useCallback(
    (item: HydratedQuizItem, value: LikertValue | null) => {
      const nextResponses: LikertResponseMap = {
        ...responses,
        [item.id]: value,
      };
      const nextVisited = new Set(visitedIds);
      nextVisited.add(item.id);

      setResponses(nextResponses);
      setVisitedIds(nextVisited);

      if (phase === "active_core") {
        if (currentCoreIdx + 1 < coreOrder.length) {
          setCurrentCoreIdx(currentCoreIdx + 1);
        } else {
          completeCoreToCheckpoint(nextResponses, priorities);
        }
        return;
      }

      if (phase === "active_deepen") {
        // If user stepped back with `<-`, move forward through already-loaded deepen items first
        if (currentDeepenIdx + 1 < deepenOrder.length) {
          setCurrentDeepenIdx(currentDeepenIdx + 1);
          return;
        }

        const recentDomains = [...coreOrder, ...deepenOrder].map(
          (entry) => entry.domain,
        );
        const nextDeepen = selectNextDeepenItemDomainAware(
          nextVisited,
          quizItems,
          activeIds,
          recentDomains,
        );

        if (nextDeepen) {
          setDeepenOrder((prev) => [...prev, nextDeepen]);
          setCurrentDeepenIdx(deepenOrder.length);
        } else {
          // Completed all 40 propositions — automatically reveal/return to results
          finalizeToResults(nextResponses, priorities, nextVisited, deepenOrder);
        }
      }
    },
    [
      activeIds,
      completeCoreToCheckpoint,
      coreOrder,
      currentCoreIdx,
      currentDeepenIdx,
      deepenOrder,
      finalizeToResults,
      phase,
      priorities,
      quizItems,
      responses,
      visitedIds,
    ],
  );

  // Unified Previous (`<-`) navigation across Core-15 and current Deepen session
  const canStepBack =
    phase === "active_core"
      ? currentCoreIdx > 0
      : phase === "active_deepen"
        ? currentDeepenIdx > deepenSessionStartIdx ||
          (!hasRevealedResults && currentDeepenIdx === 0)
        : false;

  const handleStepBack = useCallback(() => {
    if (phase === "active_core") {
      if (currentCoreIdx > 0) {
        setCurrentCoreIdx((idx) => Math.max(0, idx - 1));
      }
      return;
    }

    if (phase === "active_deepen") {
      if (currentDeepenIdx > deepenSessionStartIdx) {
        setCurrentDeepenIdx((idx) => Math.max(deepenSessionStartIdx, idx - 1));
        return;
      }
      if (!hasRevealedResults && currentDeepenIdx === 0) {
        setDeepenOrder((prev) => prev.filter((item) => visitedIds.has(item.id)));
        setPhase("checkpoint");
      }
    }
  }, [
    currentCoreIdx,
    currentDeepenIdx,
    deepenSessionStartIdx,
    hasRevealedResults,
    phase,
    visitedIds,
  ]);

  // Unified Forward (`->`) navigation when current item was already answered
  const handleStepForward = useCallback(() => {
    if (!activeItem || !visitedIds.has(activeItem.id)) return;

    if (phase === "active_core") {
      if (currentCoreIdx + 1 < coreOrder.length) {
        setCurrentCoreIdx((idx) => idx + 1);
      } else {
        completeCoreToCheckpoint(responses, priorities);
      }
      return;
    }

    if (phase === "active_deepen") {
      if (currentDeepenIdx + 1 < deepenOrder.length) {
        setCurrentDeepenIdx((idx) => idx + 1);
      } else {
        const recentDomains = [...coreOrder, ...deepenOrder].map(
          (entry) => entry.domain,
        );
        const nextDeepen = selectNextDeepenItemDomainAware(
          visitedIds,
          quizItems,
          activeIds,
          recentDomains,
        );
        if (nextDeepen) {
          setDeepenOrder((prev) => [...prev, nextDeepen]);
          setCurrentDeepenIdx(deepenOrder.length);
        } else {
          finalizeToResults(responses, priorities, visitedIds, deepenOrder);
        }
      }
    }
  }, [
    activeIds,
    activeItem,
    completeCoreToCheckpoint,
    coreOrder,
    currentCoreIdx,
    currentDeepenIdx,
    deepenOrder,
    finalizeToResults,
    phase,
    priorities,
    quizItems,
    responses,
    visitedIds,
  ]);

  const handleStopDeepen = useCallback(() => {
    finalizeToResults(responses, priorities, visitedIds, deepenOrder);
  }, [deepenOrder, finalizeToResults, priorities, responses, visitedIds]);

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

  // Unified keyboard shortcuts across Core-15 AND Deepen Precision (1-5, S, P, <-/->, Escape)
  useEffect(() => {
    if (!isActiveQuestionPhase(phase) || !activeItem) return;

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

      if (event.key === "Escape" && phase === "active_deepen") {
        event.preventDefault();
        handleStopDeepen();
        return;
      }

      if (event.key >= "1" && event.key <= "5") {
        const idx = Number.parseInt(event.key, 10) - 1;
        const val = VALID_LIKERT_VALUES[idx];
        if (val !== undefined && activeItem) {
          event.preventDefault();
          recordActiveAnswer(activeItem, val);
        }
        return;
      }

      if (event.key === "s" || event.key === "S") {
        if (activeItem) {
          event.preventDefault();
          recordActiveAnswer(activeItem, null);
        }
        return;
      }

      if (event.key === "p" || event.key === "P") {
        if (activeItem) {
          event.preventDefault();
          togglePriority(activeItem.id);
        }
        return;
      }

      if (event.key === "ArrowLeft") {
        if (canStepBack) {
          event.preventDefault();
          handleStepBack();
        }
        return;
      }

      if (event.key === "ArrowRight") {
        if (activeItem && visitedIds.has(activeItem.id)) {
          event.preventDefault();
          handleStepForward();
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [
    activeItem,
    canStepBack,
    handleStepBack,
    handleStepForward,
    handleStopDeepen,
    phase,
    recordActiveAnswer,
    togglePriority,
    visitedIds,
  ]);

  // Unified progress metrics for Core-15 (1..15) and Deepen Precision (16..40)
  const totalCombinedCount = coreOrder.length + totalDeepenPool;
  const displayQuestionNum = isDeepenPhase
    ? coreOrder.length + currentDeepenIdx + 1
    : currentCoreIdx + 1;
  const displayQuestionTotal = isDeepenPhase
    ? totalCombinedCount
    : coreOrder.length;
  const activeProgressPct =
    displayQuestionTotal > 0
      ? Math.min(100, (displayQuestionNum / displayQuestionTotal) * 100)
      : 0;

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
            {t("coreCountLabel", { core: baseCoreItems.length })} ·{" "}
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

              <div className="mt-8 flex flex-wrap items-baseline gap-x-8 gap-y-4">
                <button
                  type="button"
                  onClick={handleStart}
                  className="border-b-2 border-[var(--ochre)] pb-1 font-serif text-[1.28rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.98]"
                >
                  {sharedPlacement ? copy.sharedBannerCta : t("startCta")} →
                </button>

                <button
                  type="button"
                  onClick={() => {
                    setShowCommunityResults((prev) => {
                      const next = !prev;
                      if (next && typeof document !== "undefined") {
                        requestAnimationFrame(() => {
                          document
                            .getElementById("quiz-community-results")
                            ?.scrollIntoView({ behavior: "smooth", block: "start" });
                        });
                      }
                      return next;
                    });
                  }}
                  aria-expanded={showCommunityResults}
                  aria-controls="quiz-community-results"
                  className="border-b border-[var(--rule-strong)] pb-1 font-serif text-[1.04rem] font-normal text-[var(--ink-muted)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--ink)] active:scale-[0.98]"
                >
                  {showCommunityResults
                    ? copy.introHideResultsCta
                    : copy.introViewResultsCta}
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

          {showCommunityResults && (
            <div id="quiz-community-results" className="mt-10 scroll-mt-20">
              <RespondentDistributions
                answeredItems={baseCoreItems}
                responses={{}}
                candidates={candidates}
                rankedMatches={[]}
                stats={stats}
                browseOnly
                loading={statsLoading}
                onStartQuiz={handleStart}
              />
            </div>
          )}
        </section>
      )}

      {/* ====================================================================
       * PHASE 2 & 4: UNIFIED FULL-FOCUS QUESTION INTERFACE (CORE-15 & DEEPEN)
       * ==================================================================== */}
      {isActiveQuestionPhase(phase) && activeItem && (
        <section
          aria-label={
            isDeepenPhase
              ? copy.deepenQuestionProgress(
                  displayQuestionNum,
                  displayQuestionTotal,
                )
              : t("progressLabel", {
                  current: displayQuestionNum,
                  total: displayQuestionTotal,
                })
          }
          className="mx-auto max-w-[780px] py-8 sm:py-10"
        >
          {/* Top Kicker + Hairline Progress Counter */}
          <div className="flex flex-wrap items-baseline justify-between gap-3 pb-2.5">
            <span className="editorial-kicker text-[var(--ink-muted)]">
              {tDomains(activeItem.domain)} ·{" "}
              {isDeepenPhase ? copy.deepenTierTag : copy.coreTierTag}
            </span>
            <div className="flex flex-wrap items-baseline gap-3">
              {isDeepenPhase && (
                <span className="hidden text-[0.76rem] italic text-[var(--ink-faint)] sm:inline">
                  {copy.deepenOptionalBadge}
                </span>
              )}
              <span className="tabular text-[0.84rem] font-medium text-[var(--ink)]">
                {isDeepenPhase
                  ? copy.deepenQuestionProgress(
                      displayQuestionNum,
                      displayQuestionTotal,
                    )
                  : t("progressLabel", {
                      current: displayQuestionNum,
                      total: displayQuestionTotal,
                    })}
              </span>
            </div>
          </div>

          {/* Hairline Progress Indicator */}
          <div
            className="h-[2px] w-full bg-[var(--chart-rail)]"
            role="progressbar"
            aria-valuenow={displayQuestionNum}
            aria-valuemin={1}
            aria-valuemax={displayQuestionTotal}
          >
            <div
              className="h-full bg-[var(--accent)] transition-[width] duration-250"
              style={{ width: `${activeProgressPct}%` }}
            />
          </div>

          {/* Persistent Unmistakable Stop-Anytime Bar on EVERY Deepen Question */}
          {isDeepenPhase ? (
            <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 border-b border-[var(--rule)] pb-3">
              <p className="m-0 font-serif text-[0.85rem] italic text-[var(--ink-faint)]">
                {hasRevealedResults
                  ? copy.deepenPostResultsNotice
                  : copy.blindReminderLine}
              </p>
              <button
                type="button"
                onClick={handleStopDeepen}
                className="shrink-0 border-b-2 border-[var(--ochre)] pb-0.5 font-serif text-[0.96rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.99]"
              >
                {hasRevealedResults
                  ? copy.deepenReturnToResultsCta
                  : copy.deepenStopAndViewResultsCta}{" "}
                <span className="font-sans text-[0.73rem] font-normal text-[var(--ink-faint)]">
                  ({copy.deepenStopShortcutHint})
                </span>
              </button>
            </div>
          ) : (
            <p className="mb-0 mt-3 font-serif text-[0.86rem] italic text-[var(--ink-faint)]">
              {copy.blindReminderLine}
            </p>
          )}

          {/* Proposition Headline */}
          <h2 className="mb-0 mt-5 font-serif text-[clamp(1.42rem,2.4vw,2rem)] font-normal leading-[1.28] text-[var(--ink)]">
            {pickLocaleText(activeItem.statement, locale)}
          </h2>

          {/* Clean 5-Point Likert Scale (Identical for Core-15 and Deepen) */}
          <div className="mt-7 divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {VALID_LIKERT_VALUES.map((val, idx) => {
              const selected =
                visitedIds.has(activeItem.id) && responses[activeItem.id] === val;
              return (
                <button
                  key={val}
                  type="button"
                  onClick={() => recordActiveAnswer(activeItem, val)}
                  aria-pressed={selected}
                  className={`group flex w-full items-center justify-between gap-4 border-l-2 py-3.5 pl-3.5 pr-2 text-left text-[0.97rem] transition-colors duration-150 active:scale-[0.99] ${
                    selected
                      ? "border-l-[var(--accent)] bg-[var(--accent-tint)] font-medium text-[var(--accent)]"
                      : "border-l-transparent text-[var(--ink)] hover:border-l-[var(--ochre)] hover:bg-[var(--hover-surface)] hover:text-[var(--accent)]"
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
                onClick={() => togglePriority(activeItem.id)}
                aria-pressed={priorities[activeItem.id] === 2}
                title={copy.priorityShortHint}
                className={`border-b pb-0.5 transition-colors duration-150 ${
                  priorities[activeItem.id] === 2
                    ? "border-[var(--accent)] font-medium text-[var(--accent)]"
                    : "border-dotted border-[var(--rule-strong)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
                }`}
              >
                {priorities[activeItem.id] === 2
                  ? `★ ${copy.priorityActiveLabel}`
                  : `☆ ${copy.priorityIdleLabel}`}{" "}
                <span className="text-[0.74rem] text-[var(--ink-faint)]">
                  ({copy.priorityShortcutHint})
                </span>
              </button>

              <button
                type="button"
                onClick={() => recordActiveAnswer(activeItem, null)}
                className={`underline-offset-2 transition-colors duration-150 hover:text-[var(--ink)] hover:underline ${
                  visitedIds.has(activeItem.id) &&
                  responses[activeItem.id] === null
                    ? "font-medium text-[var(--accent)]"
                    : "text-[var(--ink-faint)]"
                }`}
              >
                {t("skipAction")}{" "}
                <span className="text-[0.74rem]">({copy.skipShortcutHint})</span>
              </button>
            </div>

            <div className="flex items-center gap-5">
              {canStepBack && (
                <button
                  type="button"
                  onClick={handleStepBack}
                  className="text-[var(--ink-muted)] transition-colors duration-150 hover:text-[var(--ink)]"
                >
                  ← {t("prevAction")}
                </button>
              )}

              {visitedIds.has(activeItem.id) && (
                <button
                  type="button"
                  onClick={handleStepForward}
                  className="editorial-link font-medium"
                >
                  {phase === "active_core" &&
                  currentCoreIdx + 1 === coreOrder.length
                    ? `${t("finishAction")} →`
                    : `${copy.nextShortcutHint} →`}
                </button>
              )}
            </div>
          </div>

          {/* Quiet Keyboard Shortcut Footer Hint */}
          <div className="mt-8 hidden border-t border-[var(--rule)] pt-3 text-[0.75rem] text-[var(--ink-faint)] sm:flex sm:items-center sm:justify-between">
            <span>
              {isDeepenPhase ? copy.deepenKeyboardBarHint : copy.keyboardBarHint}
            </span>
            <span>{copy.priorityShortHint}</span>
          </div>
        </section>
      )}

      {/* ====================================================================
       * PHASE 3: PRE-RESULTS ANTI-BIAS CHECKPOINT (100% CANDIDATE-BLIND)
       * ==================================================================== */}
      {phase === "checkpoint" && (
        <section
          aria-label={copy.checkpointKicker}
          className="mx-auto max-w-[740px] py-10 sm:py-12"
        >
          {/* Completed Core-15 Hairline Bar */}
          <div className="flex flex-wrap items-baseline justify-between gap-3 pb-2.5">
            <span className="editorial-kicker text-[var(--accent)]">
              {copy.checkpointKicker}
            </span>
            <span className="tabular text-[0.84rem] font-medium text-[var(--ink)]">
              {t("progressLabel", {
                current: coreOrder.length,
                total: coreOrder.length,
              })}
            </span>
          </div>
          <div
            className="h-[2px] w-full bg-[var(--chart-rail)]"
            role="progressbar"
            aria-valuenow={coreOrder.length}
            aria-valuemin={1}
            aria-valuemax={coreOrder.length}
          >
            <div className="h-full w-full bg-[var(--accent)]" />
          </div>

          <h2 className="mb-0 mt-7 font-serif text-[clamp(1.5rem,2.5vw,2.05rem)] font-normal leading-[1.25] text-[var(--ink)]">
            {copy.checkpointHeading}
          </h2>

          <p className="mb-0 mt-3.5 max-w-[62ch] font-serif text-[1.06rem] leading-[1.58] text-[var(--ink-muted)]">
            {copy.checkpointBody}
          </p>

          <div className="mt-6 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-5 py-4 text-[0.86rem] leading-[1.55] text-[var(--ink)]">
            <p className="m-0">{copy.checkpointAntiBiasNote}</p>
            <p className="tabular mb-0 mt-2 text-[0.8rem] text-[var(--ink-faint)]">
              {copy.answeredCount(opinionStats.answered, opinionStats.skipped)}
            </p>
          </div>

          {/* Primary & Secondary CTAs (zero candidate or coordinate leakage) */}
          <div className="mt-8 flex flex-wrap items-center gap-x-8 gap-y-4">
            {remainingDeepenCount > 0 && (
              <button
                type="button"
                onClick={enterDeepenFlow}
                className="border-b-2 border-[var(--ochre)] pb-1 font-serif text-[1.22rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.98]"
              >
                {copy.checkpointContinueCta(remainingDeepenCount)} →
              </button>
            )}

            <button
              type="button"
              onClick={() =>
                finalizeToResults(responses, priorities, visitedIds, deepenOrder)
              }
              className="border border-[var(--rule-strong)] px-4 py-2 text-[0.9rem] font-medium text-[var(--ink)] transition-colors duration-150 hover:border-[var(--accent)] hover:bg-[var(--hover-surface)] hover:text-[var(--accent)] active:scale-[0.99]"
            >
              {copy.checkpointResultsCta}
            </button>
          </div>

          <div className="mt-8 border-t border-[var(--rule)] pt-4">
            <button
              type="button"
              onClick={() => {
                setCurrentCoreIdx(Math.max(0, coreOrder.length - 1));
                setPhase("active_core");
              }}
              className="text-[0.83rem] text-[var(--ink-muted)] transition-colors duration-150 hover:text-[var(--ink)]"
            >
              ← {copy.checkpointBackToCoreCta}
            </button>
          </div>
        </section>
      )}

      {/* ====================================================================
       * PHASE 5: FULL 5-WIDGET POST-QUIZ RESULTS DASHBOARD
       * ==================================================================== */}
      {phase === "results" && (
        <div className="space-y-10 py-6">
          {/* Quiet Top Editorial Action Bar (Re-enter Unified Deepen + Status + Reset) */}
          <div className="lens-line flex-wrap">
            <div className="flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
              {canReenterDeepen(phase, remainingDeepenCount) ? (
                <button
                  type="button"
                  onClick={enterDeepenFlow}
                  className="border-b-2 border-[var(--ochre)] pb-0.5 font-serif text-[1.02rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
                >
                  {copy.deepenResultsActionCta(remainingDeepenCount)} →
                </button>
              ) : (
                <span className="font-serif text-[0.94rem] italic text-[var(--ink-muted)]">
                  {copy.deepenCompleteNote}
                </span>
              )}

              <span className="tabular text-[0.8rem] text-[var(--ink-muted)]">
                {copy.answeredCount(opinionStats.answered, opinionStats.skipped)}
                {visitedDeepenItems.length > 0
                  ? ` · ${copy.deepenProgress(visitedDeepenItems.length, totalDeepenPool)}`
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

          {/* Edge Case Notice if Respondent Skipped All Answered Items */}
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
              deepenAddedCount={visitedDeepenItems.length}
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
