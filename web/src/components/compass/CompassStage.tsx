"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type CSSProperties as ReactCSSProperties,
  type FocusEvent as ReactFocusEvent,
  type MouseEvent as ReactMouseEvent,
} from "react";
import { scaleLinear } from "d3";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { CorpusSummary, HydratedCandidate } from "@/lib/data";
import {
  isPartialStanceCoverage,
  isPilotVeracitySample,
} from "@/lib/coverage";
import {
  computePollingRadius,
  filterClaims,
  mineralSpectrum,
  resolveCollisions,
  summarizeCandidateVeracity,
} from "@/lib/math";
import { CORE_DOMAINS, type PolicyDomain } from "@/lib/schemas";
import {
  formatCoord,
  formatEditorialDate,
  formatPercent,
} from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import {
  getCompassCopy,
  type AxisPoleKey,
  type ClaimTypeFilterKey,
  type PopoverKind,
  type SourceFilterKey,
} from "./copy";
import {
  ARCHIVED_REFERENCE_COORDS,
  expandSourceFilter,
  type TimelineSnapshot,
} from "./timeline";
import type { PlottedCandidateNode } from "./types";
import { CompassTooltip, type TooltipAnchorRect } from "./CompassTooltip";
import { ClaimSheet } from "./ClaimSheet";
import styles from "./compass.module.css";

interface CompassStageProps {
  compassCandidates: readonly HydratedCandidate[];
  archivedCompassCandidates: readonly HydratedCandidate[];
  otherCandidates: readonly HydratedCandidate[];
  timelineSnapshots: readonly TimelineSnapshot[];
  summary: CorpusSummary;
}

interface PlotMetrics {
  vbW: number;
  vbH: number;
  left: number;
  right: number;
  top: number;
  bottom: number;
  minR: number;
  maxR: number;
  pad: number;
}

/** Local extension carrying both light and dark mineral spectrum ring hexes for zero-FOUC SVG/portrait theming. */
interface StagePlottedNode extends PlottedCandidateNode {
  ringColorDark: string;
}

const BASE_NODE_R = 40;

const DESKTOP_PLOT: PlotMetrics = {
  vbW: 1280,
  vbH: 526,
  left: 168,
  right: 1112,
  top: 46,
  bottom: 480,
  minR: 19,
  maxR: 41,
  pad: 11,
};

const COMPACT_PLOT: PlotMetrics = {
  vbW: 420,
  vbH: 450,
  left: 30,
  right: 390,
  top: 44,
  bottom: 406,
  minR: 14,
  maxR: 29,
  pad: 5,
};

function splitTwoLines(label: string): string[] {
  const ampIdx = label.indexOf("&");
  if (ampIdx !== -1) {
    return [label.slice(0, ampIdx + 1).trim(), label.slice(ampIdx + 1).trim()];
  }
  const etIdx = label.indexOf(" et ");
  if (etIdx !== -1 && label.length > 22) {
    return [label.slice(0, etIdx + 3).trim(), label.slice(etIdx + 4).trim()];
  }
  const words = label.split(" ");
  if (words.length <= 2) return [label];
  const mid = Math.ceil(words.length / 2);
  return [words.slice(0, mid).join(" "), words.slice(mid).join(" ")];
}

function wrapLines(str: string, maxChars: number): string[] {
  const words = str.split(" ");
  const lines: string[] = [];
  let cur = "";
  for (const word of words) {
    const next = cur ? `${cur} ${word}` : word;
    if (cur && next.length > maxChars) {
      lines.push(cur);
      cur = word;
    } else {
      cur = next;
    }
  }
  if (cur) lines.push(cur);
  return lines;
}

function toAnchorRect(rect: DOMRect): TooltipAnchorRect {
  return {
    left: rect.left,
    right: rect.right,
    top: rect.top,
    bottom: rect.bottom,
    width: rect.width,
    height: rect.height,
  };
}

function computePopoverPosition(
  triggerRect: DOMRect,
  estimatedW = 270,
  estimatedH = 260,
): { left: number; top: number; transformOrigin: string } {
  const pad = 12;
  const vw = typeof window !== "undefined" ? window.innerWidth : 1440;
  const vh = typeof window !== "undefined" ? window.innerHeight : 900;

  const left = Math.max(pad, Math.min(vw - estimatedW - pad, triggerRect.left));
  const openBelow = triggerRect.bottom + 8 + estimatedH <= vh - pad;
  const top = openBelow
    ? triggerRect.bottom + 8
    : Math.max(48, triggerRect.top - estimatedH - 8);
  const originX = Math.max(
    14,
    Math.min(estimatedW - 14, triggerRect.left + triggerRect.width * 0.5 - left),
  );

  return {
    left: Math.round(left),
    top: Math.round(top),
    transformOrigin: `${Math.round(originX)}px ${openBelow ? "top" : "bottom"}`,
  };
}

function computeMarginaliaPosition(
  triggerRect: DOMRect,
  estimatedW = 335,
  estimatedH = 125,
): { left: number; top: number; transformOrigin: string } {
  const pad = 12;
  const vw = typeof window !== "undefined" ? window.innerWidth : 1440;
  const vh = typeof window !== "undefined" ? window.innerHeight : 900;

  const rawLeft = triggerRect.left + triggerRect.width * 0.5 - estimatedW * 0.5;
  const left = Math.max(pad, Math.min(vw - estimatedW - pad, rawLeft));
  const openBelow = triggerRect.bottom + 10 + estimatedH <= vh - pad;
  const top = openBelow
    ? triggerRect.bottom + 10
    : Math.max(48, triggerRect.top - estimatedH - 10);

  return {
    left: Math.round(left),
    top: Math.round(top),
    transformOrigin: `center ${openBelow ? "top" : "bottom"}`,
  };
}

export function CompassStage({
  compassCandidates,
  archivedCompassCandidates,
  otherCandidates,
  timelineSnapshots,
  summary,
}: CompassStageProps) {
  const locale = useLocale() as AppLocale;
  const t = useTranslations("home");
  const tAxes = useTranslations("axes");
  const tMask = useTranslations("mask");
  const tStatus = useTranslations("candidateStatus");
  const copy = useMemo(() => getCompassCopy(locale), [locale]);

  const { masked, setMasked, toggleMasked, unmaskVersion } = useModeMasque();

  // All 5 Bret Victor lens states
  const latestSnapshotIdx = Math.max(0, timelineSnapshots.length - 1);
  const [selectedDomain, setSelectedDomain] = useState<PolicyDomain | "all">(
    "all",
  );
  const [selectedSource, setSelectedSource] = useState<SourceFilterKey>("all");
  const [selectedClaimType, setSelectedClaimType] =
    useState<ClaimTypeFilterKey>("all");
  const [timelineIndex, setTimelineIndex] = useState<number>(latestSnapshotIdx);
  const [showArchived, setShowArchived] = useState<boolean>(false);

  // Interactive popovers, marginalia, 0ms-glide tooltip & documentary sheet
  const [openPopover, setOpenPopover] = useState<{
    kind: PopoverKind;
    left: number;
    top: number;
    transformOrigin: string;
  } | null>(null);

  const [axisMarginalia, setAxisMarginalia] = useState<{
    key: AxisPoleKey;
    pinned: boolean;
    left: number;
    top: number;
    transformOrigin: string;
  } | null>(null);

  const [hoveredState, setHoveredState] = useState<{
    id: string;
    anchorRect: TooltipAnchorRect;
    isGliding: boolean;
  } | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [isCompactLayout, setIsCompactLayout] = useState<boolean>(false);
  const [isUnmaskAnimating, setIsUnmaskAnimating] = useState<boolean>(false);

  // Refs for hover session timing, outside-click dismissal, and focus restoration
  const hoverSessionRef = useRef<boolean>(false);
  const hoverIntentTimerRef = useRef<ReturnType<typeof setTimeout> | null>(
    null,
  );
  const hoverLeaveTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const axisHoverTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const popoverRef = useRef<HTMLDivElement | null>(null);
  const marginaliaRef = useRef<HTMLDivElement | null>(null);
  const lastTriggerRef = useRef<SVGGElement | null>(null);

  const clearHoverTimers = useCallback(() => {
    if (hoverIntentTimerRef.current) {
      clearTimeout(hoverIntentTimerRef.current);
      hoverIntentTimerRef.current = null;
    }
    if (hoverLeaveTimerRef.current) {
      clearTimeout(hoverLeaveTimerRef.current);
      hoverLeaveTimerRef.current = null;
    }
  }, []);

  const hideTooltipImmediate = useCallback(() => {
    clearHoverTimers();
    hoverSessionRef.current = false;
    setHoveredState(null);
  }, [clearHoverTimers]);

  // Sync compact viewport breakpoint cleanly post-hydration
  useEffect(() => {
    const mq = window.matchMedia("(max-width: 640px)");
    const update = () => {
      setIsCompactLayout(mq.matches);
      hideTooltipImmediate();
      setOpenPopover(null);
      setAxisMarginalia(null);
    };
    setIsCompactLayout(mq.matches);
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, [hideTooltipImmediate]);

  // Trigger crisp staggered unmask bloom and clear cleanly so hover scale stays active
  useEffect(() => {
    if (unmaskVersion > 0 && !masked) {
      setIsUnmaskAnimating(true);
      const timer = setTimeout(() => setIsUnmaskAnimating(false), 390);
      return () => clearTimeout(timer);
    }
    setIsUnmaskAnimating(false);
    return undefined;
  }, [unmaskVersion, masked]);

  // Immediately scrub tooltip whenever Mode Masqué toggles or lenses change
  useEffect(() => {
    hideTooltipImmediate();
  }, [
    masked,
    selectedDomain,
    selectedSource,
    selectedClaimType,
    timelineIndex,
    showArchived,
    hideTooltipImmediate,
  ]);

  // Cleanup pending timers on unmount
  useEffect(() => {
    return () => {
      clearHoverTimers();
      if (axisHoverTimerRef.current) clearTimeout(axisHoverTimerRef.current);
    };
  }, [clearHoverTimers]);

  // Global outside-click, Escape key, and scroll hygiene
  useEffect(() => {
    const handleDocClick = (ev: MouseEvent) => {
      const target = ev.target as Node | null;
      if (
        openPopover &&
        popoverRef.current &&
        target &&
        !popoverRef.current.contains(target)
      ) {
        setOpenPopover(null);
      }
      if (
        axisMarginalia?.pinned &&
        marginaliaRef.current &&
        target &&
        !marginaliaRef.current.contains(target)
      ) {
        setAxisMarginalia(null);
      }
    };

    const handleKeyDown = (ev: KeyboardEvent) => {
      if (ev.key !== "Escape") return;
      if (selectedId) {
        setSelectedId(null);
        lastTriggerRef.current?.focus();
      } else if (openPopover) {
        setOpenPopover(null);
      } else if (axisMarginalia) {
        setAxisMarginalia(null);
      } else if (hoveredState) {
        hideTooltipImmediate();
      }
    };

    const handleScroll = () => {
      if (hoveredState) hideTooltipImmediate();
      if (openPopover) setOpenPopover(null);
      if (axisMarginalia) setAxisMarginalia(null);
    };

    document.addEventListener("click", handleDocClick);
    document.addEventListener("keydown", handleKeyDown);
    window.addEventListener("scroll", handleScroll, { passive: true });
    return () => {
      document.removeEventListener("click", handleDocClick);
      document.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("scroll", handleScroll);
    };
  }, [openPopover, axisMarginalia, selectedId, hoveredState, hideTooltipImmediate]);

  const activeSnapshot: TimelineSnapshot = useMemo(
    () =>
      timelineSnapshots[timelineIndex] ??
      timelineSnapshots[latestSnapshotIdx] ?? {
        id: summary.asOfDate.slice(0, 7),
        asOfDate: summary.asOfDate,
        shortTickFr: "Déc. 26",
        shortTickEn: "Dec 26",
        labelFr: "Décembre 2026",
        labelEn: "December 2026",
        windowWavesTotal: 0,
        cumulativeWavesTotal: 0,
        byCandidate: {},
      },
    [timelineSnapshots, timelineIndex, latestSnapshotIdx, summary.asOfDate],
  );

  const isLatestSnapshot = timelineIndex === latestSnapshotIdx;
  const hasActiveClaimLens =
    selectedSource !== "all" || selectedClaimType !== "all";
  const isDirty =
    selectedDomain !== "all" ||
    selectedSource !== "all" ||
    selectedClaimType !== "all" ||
    !isLatestSnapshot ||
    showArchived;

  // Visible candidate pool (active 12 + optional withdrawn/below-threshold overlay)
  const visibleCandidates = useMemo(() => {
    if (!showArchived) return compassCandidates;
    return [...compassCandidates, ...archivedCompassCandidates];
  }, [compassCandidates, archivedCompassCandidates, showArchived]);

  // Detect whether selected domain measures X only, Y only, or both 2D axes
  const domainAxisCoverage = useMemo(() => {
    if (selectedDomain === "all") {
      return { hasX: true, hasY: true, singleAxisNote: null as string | null };
    }
    let hasX = false;
    let hasY = false;
    for (const cand of compassCandidates) {
      const bd = cand.coordinates?.domain_breakdowns[selectedDomain];
      if (!bd) continue;
      if (Math.abs(bd.x) > 0.001) hasX = true;
      if (Math.abs(bd.y) > 0.001) hasY = true;
    }
    const singleAxisNote =
      hasX && !hasY
        ? copy.tooltip.singleAxisNoteX
        : !hasX && hasY
          ? copy.tooltip.singleAxisNoteY
          : null;
    return { hasX, hasY, singleAxisNote };
  }, [compassCandidates, selectedDomain, copy.tooltip]);

  // D3 Linear Scales for exact Cartesian projection
  const plot = isCompactLayout ? COMPACT_PLOT : DESKTOP_PLOT;

  const { xScale, yScale } = useMemo(
    () => ({
      xScale: scaleLinear().domain([-1, 1]).range([plot.left, plot.right]),
      yScale: scaleLinear().domain([-1, 1]).range([plot.bottom, plot.top]),
    }),
    [plot],
  );

  // Compute live coordinates, recency-weighted snapshot polling, claim filters, veracity & collision resolution
  const plotted: StagePlottedNode[] = useMemo(() => {
    const sourceFilter = expandSourceFilter(selectedSource);
    const claimTypeFilter =
      selectedClaimType === "all" ? "all" : selectedClaimType;

    const raw = visibleCandidates.map((cand) => {
      const isArchived = cand.status !== "active";
      const archivedRef = ARCHIVED_REFERENCE_COORDS[cand.id];
      const overallX = cand.coordinates?.x ?? archivedRef?.x ?? 0;
      const overallY = cand.coordinates?.y ?? archivedRef?.y ?? 0;
      const isIndicativeCoord = !cand.hasCoordinates;
      const isPartialCoverage = isPartialStanceCoverage(
        cand.codedStanceCount,
        cand.stanceItemsTotal,
      );

      const domainCoord =
        selectedDomain !== "all"
          ? cand.coordinates?.domain_breakdowns[selectedDomain]
          : undefined;

      const x =
        domainCoord && domainAxisCoverage.hasX ? domainCoord.x : overallX;
      const y =
        domainCoord && domainAxisCoverage.hasY ? domainCoord.y : overallY;

      const snap = activeSnapshot.byCandidate[cand.id] ?? {
        weightedPct: isLatestSnapshot ? cand.polling.weighted_pct : 0,
        waveCount: isLatestSnapshot ? cand.polling.wave_count_90d : 0,
        instituteCount: isLatestSnapshot ? cand.polling.institute_count_90d : 0,
        usedAltFallback: false,
      };
      const untestedInWindow = snap.waveCount === 0;
      const effectivePct = untestedInWindow ? 0 : snap.weightedPct;

      // Filter candidate claims across active lenses & timeline asOfDate
      const claimRecords = cand.claims.map((c) => ({
        raw: c,
        candidate_id: c.candidateId,
        domain: c.domain,
        source_type: c.sourceType,
        claim_type: c.claimType,
        statement_date: c.statementDate,
        evaluation: c.evaluation,
      }));

      const matched = filterClaims(claimRecords, {
        candidateId: cand.id,
        domain: selectedDomain,
        sourceType: sourceFilter,
        claimType: claimTypeFilter,
        // The latest stop shows the whole corpus: claims recorded after the polling
        // date must count, or the score differs from the candidate page (v0.3.3 review).
        asOf: isLatestSnapshot ? null : activeSnapshot.asOfDate,
      });

      const filteredClaims = matched.map((m) => m.raw);
      const veracity = summarizeCandidateVeracity(cand.id, matched);
      const mutedByClaimLens = hasActiveClaimLens && filteredClaims.length === 0;

      const r = computePollingRadius(
        effectivePct,
        plot.minR,
        plot.maxR,
      );
      const ringColor = mineralSpectrum(x, "light");
      const ringColorDark = mineralSpectrum(x, "dark");

      return {
        cand,
        x,
        y,
        isIndicativeCoord,
        isPartialCoverage,
        isArchived,
        snapshotPolling: snap,
        untestedInWindow,
        filteredClaims,
        veracity,
        mutedByClaimLens,
        r,
        ringColor,
        ringColorDark,
        anchorX: xScale(x),
        anchorY: yScale(y),
      };
    });

    const resolved = resolveCollisions(
      raw.map((item) => ({
        id: item.cand.id,
        anchorX: item.anchorX,
        anchorY: item.anchorY,
        r: item.r,
      })),
      {
        minX: plot.left + 8,
        maxX: plot.right - 8,
        minY: plot.top + 8,
        maxY: plot.bottom - 8,
      },
      plot.pad,
    );

    const byId = new Map(resolved.map((n) => [n.id, n]));
    const merged: StagePlottedNode[] = raw.map((item) => {
      const layout = byId.get(item.cand.id);
      return {
        ...item,
        px: layout?.x ?? item.anchorX,
        py: layout?.y ?? item.anchorY,
        displaced: layout?.displaced ?? false,
      };
    });

    // Paint largest circles FIRST so smaller contenders always sit cleanly on top
    merged.sort((a, b) => b.r - a.r || a.cand.id.localeCompare(b.cand.id));
    return merged;
  }, [
    visibleCandidates,
    selectedDomain,
    selectedSource,
    selectedClaimType,
    activeSnapshot,
    isLatestSnapshot,
    domainAxisCoverage,
    hasActiveClaimLens,
    plot,
    xScale,
    yScale,
  ]);

  // Close sheet automatically if selected archived candidate gets toggled off
  useEffect(() => {
    if (selectedId && !plotted.some((p) => p.cand.id === selectedId)) {
      setSelectedId(null);
    }
  }, [plotted, selectedId]);

  // Live claim counts for popover options (grounded in real corpus)
  const popoverCounts = useMemo(() => {
    const allClaims = visibleCandidates.flatMap((c) =>
      c.claims.map((cl) => ({
        candidate_id: cl.candidateId,
        domain: cl.domain,
        source_type: cl.sourceType,
        claim_type: cl.claimType,
        statement_date: cl.statementDate,
      })),
    );
    const withinDate = filterClaims(allClaims, {
      asOf: isLatestSnapshot ? null : activeSnapshot.asOfDate,
    });

    const byDomain: Record<string, number> = { all: withinDate.length };
    for (const dom of CORE_DOMAINS) {
      byDomain[dom] = filterClaims(withinDate, { domain: dom }).length;
    }

    const bySource: Record<SourceFilterKey, number> = {
      all: filterClaims(withinDate, { domain: selectedDomain }).length,
      official_program: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter("official_program"),
      }).length,
      public_statement: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter("public_statement"),
      }).length,
    };

    const byClaimType: Record<ClaimTypeFilterKey, number> = {
      all: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter(selectedSource),
      }).length,
      empirical_fact: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter(selectedSource),
        claimType: "empirical_fact",
      }).length,
      causal_policy: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter(selectedSource),
        claimType: "causal_policy",
      }).length,
      fiscal_legal_feasibility: filterClaims(withinDate, {
        domain: selectedDomain,
        sourceType: expandSourceFilter(selectedSource),
        claimType: "fiscal_legal_feasibility",
      }).length,
    };

    return { byDomain, bySource, byClaimType };
  }, [visibleCandidates, activeSnapshot.asOfDate, isLatestSnapshot, selectedDomain, selectedSource]);

  // Non-occluding anchor pin classification (open-paper pin vs cluster rim cue)
  const tetherSpecs = useMemo(() => {
    const isOccludedByAnyNode = (ax: number, ay: number) => {
      for (const other of plotted) {
        if (Math.hypot(ax - other.px, ay - other.py) < other.r + 3.2) {
          return true;
        }
      }
      return false;
    };

    const openPins: Array<{
      id: string;
      x1: number;
      y1: number;
      ax: number;
      ay: number;
    }> = [];
    const rimCues: Array<{
      id: string;
      x1: number;
      y1: number;
      x2: number;
      y2: number;
    }> = [];

    for (const node of plotted) {
      if (!node.displaced) continue;
      const dx = node.anchorX - node.px;
      const dy = node.anchorY - node.py;
      const len = Math.hypot(dx, dy) || 1;
      const ux = dx / len;
      const uy = dy / len;

      if (!isOccludedByAnyNode(node.anchorX, node.anchorY)) {
        openPins.push({
          id: node.cand.id,
          x1: node.px + ux * (node.r + 1.2),
          y1: node.py + uy * (node.r + 1.2),
          ax: node.anchorX,
          ay: node.anchorY,
        });
      } else {
        rimCues.push({
          id: node.cand.id,
          x1: node.px + ux * (node.r + 1.4),
          y1: node.py + uy * (node.r + 1.4),
          x2: node.px + ux * (node.r + 6.4),
          y2: node.py + uy * (node.r + 6.4),
        });
      }
    }

    return { openPins, rimCues };
  }, [plotted]);

  const hoveredEntry = useMemo(
    () =>
      hoveredState
        ? (plotted.find((item) => item.cand.id === hoveredState.id) ?? null)
        : null,
    [plotted, hoveredState],
  );

  const selectedEntry = useMemo(
    () =>
      selectedId
        ? (plotted.find((item) => item.cand.id === selectedId) ?? null)
        : null,
    [plotted, selectedId],
  );

  const showAnnotations =
    !isCompactLayout &&
    !masked &&
    selectedDomain === "all" &&
    selectedSource === "all" &&
    selectedClaimType === "all" &&
    isLatestSnapshot &&
    !showArchived;

  const hasPartialCoverageNode = useMemo(
    () => plotted.some((node) => node.isPartialCoverage),
    [plotted],
  );

  // Lens Popover opener
  const handleTogglePopover = (
    kind: PopoverKind,
    ev: ReactMouseEvent<HTMLButtonElement>,
  ) => {
    ev.stopPropagation();
    if (openPopover?.kind === kind) {
      setOpenPopover(null);
      return;
    }
    hideTooltipImmediate();
    setAxisMarginalia(null);
    const pos = computePopoverPosition(ev.currentTarget.getBoundingClientRect());
    setOpenPopover({ kind, ...pos });
  };

  // Axis Marginalia hover/click handlers
  const handleAxisEnter = (
    key: AxisPoleKey,
    ev: ReactMouseEvent<SVGGElement>,
  ) => {
    if (!window.matchMedia("(hover: hover)").matches) return;
    if (axisHoverTimerRef.current) clearTimeout(axisHoverTimerRef.current);
    const pos = computeMarginaliaPosition(
      ev.currentTarget.getBoundingClientRect(),
    );
    setAxisMarginalia((prev) =>
      prev?.pinned && prev.key !== key ? prev : { key, pinned: false, ...pos },
    );
  };

  const handleAxisLeave = (key: AxisPoleKey) => {
    if (axisHoverTimerRef.current) clearTimeout(axisHoverTimerRef.current);
    axisHoverTimerRef.current = setTimeout(() => {
      setAxisMarginalia((prev) =>
        prev && prev.key === key && !prev.pinned ? null : prev,
      );
    }, 120);
  };

  const handleAxisClick = (
    key: AxisPoleKey,
    ev: ReactMouseEvent<SVGGElement> | React.KeyboardEvent<SVGGElement>,
  ) => {
    ev.stopPropagation();
    setOpenPopover(null);
    hideTooltipImmediate();
    const rect = ev.currentTarget.getBoundingClientRect();
    setAxisMarginalia((prev) => {
      if (prev && prev.key === key && prev.pinned) return null;
      const pos = computeMarginaliaPosition(rect);
      return { key, pinned: true, ...pos };
    });
  };

  // Instrument-grade 0ms-glide candidate hover/focus handlers
  const handleNodeMouseEnter = (
    candId: string,
    ev: ReactMouseEvent<SVGGElement>,
  ) => {
    if (!window.matchMedia("(hover: hover)").matches) return;
    clearHoverTimers();
    const rect = toAnchorRect(ev.currentTarget.getBoundingClientRect());

    if (hoverSessionRef.current) {
      setHoveredState({ id: candId, anchorRect: rect, isGliding: true });
      return;
    }

    hoverIntentTimerRef.current = setTimeout(() => {
      hoverSessionRef.current = true;
      setHoveredState({ id: candId, anchorRect: rect, isGliding: false });
    }, 55);
  };

  const handleNodeMouseLeave = (candId: string) => {
    if (!window.matchMedia("(hover: hover)").matches) return;
    clearHoverTimers();
    hoverLeaveTimerRef.current = setTimeout(() => {
      setHoveredState((cur) => {
        if (cur?.id === candId) {
          hoverSessionRef.current = false;
          return null;
        }
        return cur;
      });
    }, 110);
  };

  const handleNodeFocus = (
    candId: string,
    ev: ReactFocusEvent<SVGGElement>,
  ) => {
    if (!ev.currentTarget.matches(":focus-visible")) return;
    clearHoverTimers();
    const rect = toAnchorRect(ev.currentTarget.getBoundingClientRect());
    hoverSessionRef.current = true;
    setHoveredState({ id: candId, anchorRect: rect, isGliding: false });
  };

  const handleNodeBlur = (candId: string) => {
    setHoveredState((cur) => {
      if (cur?.id === candId) {
        hoverSessionRef.current = false;
        return null;
      }
      return cur;
    });
  };

  const handleOpenSheet = (candId: string, triggerEl: SVGGElement | null) => {
    setOpenPopover(null);
    setAxisMarginalia(null);
    hideTooltipImmediate();
    lastTriggerRef.current = triggerEl;
    setSelectedId(candId);
  };

  const handleCloseSheet = useCallback((restoreFocus: boolean) => {
    setSelectedId(null);
    if (restoreFocus) {
      requestAnimationFrame(() => {
        lastTriggerRef.current?.focus();
      });
    }
  }, []);

  const handleResetFilters = useCallback(() => {
    setSelectedDomain("all");
    setSelectedSource("all");
    setSelectedClaimType("all");
    setTimelineIndex(latestSnapshotIdx);
    setShowArchived(false);
    setOpenPopover(null);
  }, [latestSnapshotIdx]);

  // Active lens labels for ClaimSheet feedback
  const activeLensSummary = useMemo(() => {
    const parts: string[] = [];
    if (selectedDomain !== "all") parts.push(copy.domainShort[selectedDomain]);
    if (selectedSource !== "all") {
      const opt = copy.sourceOptions.find((o) => o.id === selectedSource);
      if (opt) parts.push(opt.label);
    }
    if (selectedClaimType !== "all") {
      const opt = copy.claimTypeOptions.find((o) => o.id === selectedClaimType);
      if (opt) parts.push(opt.label);
    }
    if (!isLatestSnapshot) {
      parts.push(locale === "en" ? activeSnapshot.labelEn : activeSnapshot.labelFr);
    }
    return parts;
  }, [
    selectedDomain,
    selectedSource,
    selectedClaimType,
    isLatestSnapshot,
    activeSnapshot,
    locale,
    copy,
  ]);

  // Labels for Bret Victor inline lens phrases
  const domainLabel = copy.domainShort[selectedDomain];
  const sourceLabel =
    copy.sourceOptions.find((o) => o.id === selectedSource)?.label ??
    copy.sourceOptions[0]!.label;
  const claimTypeLabel =
    copy.claimTypeOptions.find((o) => o.id === selectedClaimType)?.label ??
    copy.claimTypeOptions[0]!.label;
  const waveShortLabel =
    locale === "en" ? activeSnapshot.shortTickEn : activeSnapshot.shortTickFr;

  const centerX = xScale(0);
  const centerY = yScale(0);
  const yPlusHalf = yScale(0.5);
  const yMinusHalf = yScale(-0.5);
  const xMinusHalf = xScale(-0.5);
  const xPlusHalf = xScale(0.5);

  const timelineProgressRatio =
    timelineSnapshots.length > 1
      ? timelineIndex / (timelineSnapshots.length - 1)
      : 1;

  // Directory list ordered by descending snapshot polling %
  const directoryNodes = useMemo(
    () =>
      [...plotted].sort(
        (a, b) =>
          b.snapshotPolling.weightedPct - a.snapshotPolling.weightedPct ||
          a.cand.name.localeCompare(b.cand.name),
      ),
    [plotted],
  );

  // Helper for rendering open-margin axis pole labels cleanly
  const renderAxisPole = (
    key: AxisPoleKey,
    x: number,
    y: number,
    anchor: "start" | "middle" | "end",
    lines: string[],
  ) => {
    const isOpen = axisMarginalia?.key === key;
    const lineH = isCompactLayout ? 13 : 16;
    const startY =
      lines.length > 1 ? y - (lineH * (lines.length - 1)) / 2 : y;
    const firstLen = lines[0]?.length ?? 12;
    const ulWidth = isCompactLayout
      ? 68
      : Math.min(156, Math.max(88, firstLen * 6.2));
    const ulX1 =
      anchor === "middle" ? x - ulWidth / 2 : anchor === "end" ? x - ulWidth : x;
    const ulY = startY + (lines.length - 1) * lineH + 5;

    return (
      <g
        key={key}
        role="button"
        tabIndex={0}
        aria-label={copy.axisDetails[key].pole}
        aria-expanded={isOpen}
        className={`${styles.axisPole} ${isOpen ? styles.axisPoleOpen : ""}`}
        onMouseEnter={(e) => handleAxisEnter(key, e)}
        onMouseLeave={() => handleAxisLeave(key)}
        onClick={(e) => handleAxisClick(key, e)}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            handleAxisClick(key, e);
          }
        }}
      >
        {lines.map((line, idx) => (
          <text
            key={`${key}-${idx}`}
            x={x}
            y={startY + idx * lineH}
            textAnchor={anchor}
            className={`${styles.axisPoleText} ${
              isCompactLayout ? styles.axisPoleTextCompact : ""
            }`}
          >
            {line}
          </text>
        ))}
        <line
          className={styles.axisUnderline}
          x1={ulX1}
          y1={ulY}
          x2={ulX1 + ulWidth}
          y2={ulY}
        />
      </g>
    );
  };

  return (
    <div>
      {/* 1. Front-Page Broadsheet Titraille */}
      <header className={styles.titraille}>
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          <span className="tabular hidden text-[0.8rem] text-[var(--ink-faint)] sm:inline">
            {isLatestSnapshot
              ? t("editionLabel", {
                  date: formatEditorialDate(summary.asOfDate, locale),
                })
              : `${locale === "en" ? activeSnapshot.labelEn : activeSnapshot.labelFr} · ${copy.snapshotWaveTag(
                  activeSnapshot.windowWavesTotal,
                  activeSnapshot.cumulativeWavesTotal,
                )}`}
          </span>
        </div>

        <div className={styles.mastheadGrid}>
          <div className={styles.headlineCol}>
            <h1 className="enquete-h1">{t("headline")}</h1>
            <p className="enquete-chapo">{t("chapo")}</p>
          </div>

          {/* Paired side-by-side editorial action group: Mode Masqué toggle + Citizen Quiz entry */}
          <div className={styles.heroActions}>
            <aside
              className={`mask-invitation ${styles.heroActionCard}`}
              aria-label={tMask("ariaLabel")}
            >
              <button
                type="button"
                onClick={toggleMasked}
                aria-pressed={masked}
                className={`mask-trigger ${styles.heroActionTrigger}`}
              >
                <svg
                  className="h-[17px] w-[17px] shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <path d="M2.5 12s3.5-6.5 9.5-6.5S21.5 12 21.5 12s-3.5 6.5-9.5 6.5S2.5 12 2.5 12Z" />
                  <circle cx="12" cy="12" r="2.6" />
                  {masked && <line x1="4" y1="20" x2="20" y2="4" />}
                </svg>
                <span>{masked ? tMask("unmaskCta") : tMask("inviteCta")}</span>
              </button>
              <p className={styles.maskWhisper}>
                {masked ? copy.sheet.maskWhisperOff : tMask("inviteWhisper")}
              </p>
            </aside>

            <aside
              className={`quiz-invitation ${styles.heroActionCard}`}
              aria-label={t("quizInviteAriaLabel")}
            >
              <Link
                href="/quiz"
                className={`quiz-trigger ${styles.heroActionTrigger}`}
                data-testid="hero-quiz-cta"
              >
                <svg
                  className="h-[17px] w-[17px] shrink-0"
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.4"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  aria-hidden="true"
                >
                  <circle cx="12" cy="12" r="8.5" />
                  <polygon points="15.6,8.4 13.5,13.5 8.4,15.6 10.5,10.5" />
                </svg>
                <span>{t("quizInviteCta")}</span>
              </Link>
              <p className={styles.maskWhisper}>{t("quizInviteWhisper")}</p>
            </aside>
          </div>
        </div>
      </header>

      {/* 2. All 5 Bret Victor Inline Editorial Lenses (<= 42px single hairline) */}
      <nav className={styles.lensBar} aria-label={copy.lensNavAriaLabel}>
        <div className={styles.lensSentence}>
          <span className={styles.lensPrefix}>{copy.lensPrefix}</span>

          <button
            type="button"
            className="lens-phrase"
            data-filtered={selectedDomain !== "all"}
            aria-haspopup="listbox"
            aria-expanded={openPopover?.kind === "domain"}
            onClick={(e) => handleTogglePopover("domain", e)}
          >
            <span>{domainLabel}</span>
            <span
              className={`${styles.lensCaret} ${
                openPopover?.kind === "domain" ? styles.lensCaretOpen : ""
              }`}
              aria-hidden="true"
            >
              ▾
            </span>
          </button>

          <span className={styles.lensSep} aria-hidden="true">
            ·
          </span>

          <button
            type="button"
            className="lens-phrase"
            data-filtered={selectedSource !== "all"}
            aria-haspopup="listbox"
            aria-expanded={openPopover?.kind === "source"}
            onClick={(e) => handleTogglePopover("source", e)}
          >
            <span>{sourceLabel}</span>
            <span
              className={`${styles.lensCaret} ${
                openPopover?.kind === "source" ? styles.lensCaretOpen : ""
              }`}
              aria-hidden="true"
            >
              ▾
            </span>
          </button>

          <span className={styles.lensSep} aria-hidden="true">
            ·
          </span>

          <button
            type="button"
            className="lens-phrase"
            data-filtered={selectedClaimType !== "all"}
            aria-haspopup="listbox"
            aria-expanded={openPopover?.kind === "claimType"}
            onClick={(e) => handleTogglePopover("claimType", e)}
          >
            <span>{claimTypeLabel}</span>
            <span
              className={`${styles.lensCaret} ${
                openPopover?.kind === "claimType" ? styles.lensCaretOpen : ""
              }`}
              aria-hidden="true"
            >
              ▾
            </span>
          </button>

          <span className={styles.lensSep} aria-hidden="true">
            ·
          </span>

          <button
            type="button"
            className="lens-phrase tabular"
            data-filtered={!isLatestSnapshot}
            aria-haspopup="listbox"
            aria-expanded={openPopover?.kind === "timeline"}
            onClick={(e) => handleTogglePopover("timeline", e)}
          >
            <span>{waveShortLabel}</span>
            <span
              className={`${styles.lensCaret} ${
                openPopover?.kind === "timeline" ? styles.lensCaretOpen : ""
              }`}
              aria-hidden="true"
            >
              ▾
            </span>
          </button>
        </div>

        <div className={styles.lensTrailing}>
          {archivedCompassCandidates.length > 0 && (
            <button
              type="button"
              aria-pressed={showArchived}
              onClick={() => {
                setShowArchived((prev) => !prev);
                setOpenPopover(null);
              }}
              className={`${styles.archivedToggle} ${
                showArchived ? styles.archivedToggleActive : ""
              }`}
            >
              {showArchived && <span aria-hidden="true">✓</span>}
              <span>
                {copy.archivedToggle(archivedCompassCandidates.length)}
              </span>
            </button>
          )}

          {isDirty && (
            <button
              type="button"
              onClick={handleResetFilters}
              className={styles.lensReset}
            >
              {copy.resetLabel}
            </button>
          )}
        </div>
      </nav>

      {/* 3. Open-Paper D3/SVG 2D Cartesian Compass Stage (>= 55% Viewport Dominance) */}
      <section
        className={styles.compassStage}
        aria-label={t("compassAriaLabel")}
      >
        <div className={styles.compassCanvasWrap}>
          <svg
            viewBox={`0 0 ${plot.vbW} ${plot.vbH}`}
            className={styles.compassSvg}
            role="img"
            aria-label={t("compassAriaLabel")}
          >
            {/* Circular clipPath shared across medallions (zero candidate slug leaks in Mode Masqué) */}
            <defs>
              <clipPath id="compass-medallion-clip">
                <circle cx={0} cy={0} r={BASE_NODE_R - 1.2} />
              </clipPath>
            </defs>

            {/* Layer 1: Economist / FT Calm Grid — horizontal hairlines only, zero vertical gridlines */}
            <g aria-hidden="true">
              <line
                x1={plot.left}
                x2={plot.right}
                y1={yPlusHalf}
                y2={yPlusHalf}
                stroke="var(--rule-grid)"
                strokeWidth={1}
                shapeRendering="crispEdges"
              />
              <line
                x1={plot.left}
                x2={plot.right}
                y1={yMinusHalf}
                y2={yMinusHalf}
                stroke="var(--rule-grid)"
                strokeWidth={1}
                shapeRendering="crispEdges"
              />

              {/* Central 0-axes */}
              <line
                x1={plot.left}
                x2={plot.right}
                y1={centerY}
                y2={centerY}
                stroke="var(--rule-axis)"
                strokeWidth={1}
                shapeRendering="crispEdges"
              />
              <line
                x1={centerX}
                x2={centerX}
                y1={plot.top}
                y2={plot.bottom}
                stroke="var(--rule-axis)"
                strokeWidth={1}
                shapeRendering="crispEdges"
              />

              {/* Subtle tabular numeric ticks along central X and Y axes */}
              {[
                { val: -0.5, pos: xMinusHalf },
                { val: 0.5, pos: xPlusHalf },
              ].map(({ val, pos }) => (
                <g key={`xtick-${val}`}>
                  <line
                    x1={pos}
                    x2={pos}
                    y1={centerY - 3.5}
                    y2={centerY + 3.5}
                    stroke="var(--rule-axis)"
                    strokeWidth={1}
                  />
                  <text
                    x={pos}
                    y={centerY + 16}
                    textAnchor="middle"
                    className={`tabular ${styles.axisTickText}`}
                  >
                    {formatCoord(val, locale, 1)}
                  </text>
                </g>
              ))}

              {[
                { val: 0.5, pos: yPlusHalf },
                { val: -0.5, pos: yMinusHalf },
              ].map(({ val, pos }) => (
                <g key={`ytick-${val}`}>
                  <line
                    x1={centerX - 3.5}
                    x2={centerX + 3.5}
                    y1={pos}
                    y2={pos}
                    stroke="var(--rule-axis)"
                    strokeWidth={1}
                  />
                  <text
                    x={centerX + 7}
                    y={pos + 3.5}
                    textAnchor="start"
                    className={`tabular ${styles.axisTickText}`}
                  >
                    {formatCoord(val, locale, 1)}
                  </text>
                </g>
              ))}
            </g>

            {/* Layer 2: Neutral D21 Axis Poles in Open Margins (zero bordered (i)/? buttons!) */}
            <g>
              {renderAxisPole("yTop", centerX, plot.top - 18, "middle", [
                tAxes("yTop"),
              ])}
              {renderAxisPole("yBottom", centerX, plot.bottom + 26, "middle", [
                tAxes("yBottom"),
              ])}
              {isCompactLayout ? (
                <>
                  {renderAxisPole(
                    "xLeft",
                    plot.left + 2,
                    centerY - 18,
                    "start",
                    splitTwoLines(tAxes("xLeft")),
                  )}
                  {renderAxisPole(
                    "xRight",
                    plot.right - 2,
                    centerY + 36,
                    "end",
                    splitTwoLines(tAxes("xRight")),
                  )}
                </>
              ) : (
                <>
                  {renderAxisPole(
                    "xLeft",
                    plot.left - 16,
                    centerY - 4,
                    "end",
                    splitTwoLines(tAxes("xLeft")),
                  )}
                  {renderAxisPole(
                    "xRight",
                    plot.right + 16,
                    centerY - 4,
                    "start",
                    splitTwoLines(tAxes("xRight")),
                  )}
                </>
              )}
            </g>

            {/* Layer 3: 3 Calm NYT Direct On-Canvas Editorial Callouts (default desktop view only) */}
            {showAnnotations && (
              <g className={styles.annotationsLayer} aria-hidden="true">
                {copy.annotations.map((annot) => {
                  const ax = xScale(annot.anchorDataX);
                  const ay = yScale(annot.anchorDataY);
                  const lx = annot.labelX;
                  const ly = annot.labelY;
                  const ctrlX = (ax + lx) * 0.5;
                  const ctrlY = ly;
                  const pathD = `M ${ax.toFixed(1)} ${ay.toFixed(1)} Q ${ctrlX.toFixed(1)} ${ctrlY.toFixed(1)} ${lx.toFixed(1)} ${(ly - 4).toFixed(1)}`;
                  const textX = annot.textAnchor === "end" ? lx - 6 : lx + 6;
                  const subLines = wrapLines(annot.subtext, annot.maxChars);

                  return (
                    <g key={annot.id}>
                      <path className={styles.annotLeader} d={pathD} />
                      <circle
                        className={styles.annotDot}
                        cx={ax}
                        cy={ay}
                        r={2.1}
                      />
                      <text
                        className={styles.annotTitle}
                        x={textX}
                        y={ly - 2}
                        textAnchor={annot.textAnchor}
                      >
                        {annot.title}
                      </text>
                      {subLines.map((line, idx) => (
                        <text
                          key={`${annot.id}-sub-${idx}`}
                          className={styles.annotSub}
                          x={textX}
                          y={ly + 12 + idx * 13}
                          textAnchor={annot.textAnchor}
                        >
                          {line}
                        </text>
                      ))}
                    </g>
                  );
                })}
              </g>
            )}

            {/* Layer 4: Open-Paper Exact-Coordinate Anchor Pins & Hairline Tethers */}
            <g aria-hidden="true">
              {tetherSpecs.openPins.map((pin) => {
                const isHot =
                  hoveredState?.id === pin.id || selectedId === pin.id;
                return (
                  <g
                    key={`tether-${pin.id}`}
                    className={isHot ? styles.tetherHot : undefined}
                  >
                    <line
                      className={styles.tetherLine}
                      x1={pin.x1}
                      y1={pin.y1}
                      x2={pin.ax}
                      y2={pin.ay}
                    />
                    <circle
                      className={styles.anchorPin}
                      cx={pin.ax}
                      cy={pin.ay}
                      r={isHot ? 3.4 : 2.6}
                    />
                  </g>
                );
              })}
            </g>

            {/* Layer 5: Candidate Monochrome Copperplate Medallions (stable keys, GPU transforms) */}
            <g>
              {plotted.map((node, idx) => {
                const {
                  cand,
                  px,
                  py,
                  r,
                  ringColor,
                  ringColorDark,
                  isArchived,
                  isPartialCoverage,
                  untestedInWindow,
                  mutedByClaimLens,
                  snapshotPolling,
                  veracity,
                } = node;
                const isHovered = hoveredState?.id === cand.id;
                const isSelected = selectedId === cand.id;
                const isDimmedByOtherHover =
                  hoveredState !== null && hoveredState.id !== cand.id;

                // Strict Mode Masqué ARIA hygiene — ZERO candidate names or parties when masked!
                const safeName = masked
                  ? tMask("candidateCode", { letter: cand.maskedLetter })
                  : cand.name;
                const pollingAria = untestedInWindow
                  ? copy.untestedShort
                  : formatPercent(snapshotPolling.weightedPct, locale);
                const veracityAria =
                  veracity.weighted_score != null
                    ? `${copy.tooltip.veracityLabel} ${formatPercent(veracity.weighted_score, locale, 0)}`
                    : copy.tooltip.auditPending;
                const partialAria = isPartialCoverage
                  ? `, ${copy.tooltip.partialCoverage(cand.codedStanceCount, cand.stanceItemsTotal)}`
                  : "";
                const ariaLabel = `${safeName} · ${copy.tooltip.pollingLabel} ${pollingAria}, ${veracityAria}${partialAria}`;

                const imageHref = masked
                  ? cand.blindSealUrl
                  : cand.portraitPlateUrl;
                const ringVars = masked
                  ? undefined
                  : ({
                      "--ring-light": ringColor,
                      "--ring-dark": ringColorDark,
                    } as ReactCSSProperties);

                const posClass = [
                  "candidate-pos",
                  styles.nodeHoverable,
                  isDimmedByOtherHover
                    ? styles.nodeDimmed
                    : untestedInWindow
                      ? styles.nodeUntested
                      : mutedByClaimLens
                        ? styles.nodeFilteredOut
                        : isArchived
                          ? styles.nodeArchived
                          : "",
                ]
                  .filter(Boolean)
                  .join(" ");

                const radiusScale = r / BASE_NODE_R;

                return (
                  <g
                    key={cand.id}
                    role="button"
                    tabIndex={0}
                    aria-label={ariaLabel}
                    className={posClass}
                    style={{ transform: `translate(${px}px, ${py}px)` }}
                    onMouseEnter={(e) => handleNodeMouseEnter(cand.id, e)}
                    onMouseLeave={() => handleNodeMouseLeave(cand.id)}
                    onFocus={(e) => handleNodeFocus(cand.id, e)}
                    onBlur={() => handleNodeBlur(cand.id)}
                    onClick={(e) => {
                      e.stopPropagation();
                      handleOpenSheet(cand.id, e.currentTarget);
                    }}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleOpenSheet(cand.id, e.currentTarget);
                      }
                    }}
                  >
                    {/* Tactile transparent hit target for small polling circles */}
                    <circle
                      cx={0}
                      cy={0}
                      r={Math.max(22, r + 4)}
                      fill="transparent"
                    />
                    <g
                      className={styles.nodeScale}
                      style={{
                        transform: `scale(${radiusScale.toFixed(4)})`,
                      }}
                    >
                      <g
                        key={`vis-${unmaskVersion}`}
                        className={`candidate-visual ${
                          isUnmaskAnimating ? "is-unmasking" : ""
                        }`}
                        style={
                          isUnmaskAnimating
                            ? { animationDelay: `${Math.min(idx * 12, 140)}ms` }
                            : undefined
                        }
                      >
                        {/* Hover / Selected precision halo */}
                        <circle
                          cx={0}
                          cy={0}
                          r={
                            BASE_NODE_R +
                            (isPartialCoverage ? 7.5 : 4.5) /
                              Math.max(0.3, radiusScale)
                          }
                          vectorEffect="non-scaling-stroke"
                          className={`${styles.nodeHalo} ${
                            isSelected
                              ? styles.nodeHaloSelected
                              : isHovered
                                ? styles.nodeHaloActive
                                : ""
                          }`}
                        />
                        {/* Quiet L’Enquête dashed outer ring for partial-coverage candidates (< 50% documented stances) */}
                        {isPartialCoverage && (
                          <circle
                            cx={0}
                            cy={0}
                            r={BASE_NODE_R + 4 / Math.max(0.3, radiusScale)}
                            stroke={masked ? "var(--masked-ring)" : "var(--ochre)"}
                            strokeDasharray="3.5 2.8"
                            vectorEffect="non-scaling-stroke"
                            data-partial-coverage="true"
                            className={styles.nodeRingPartialOuter}
                          />
                        )}
                        {/* Surface-canvas medallion backing (tracks light/dark and Mode Masqué ground) */}
                        <circle
                          cx={0}
                          cy={0}
                          r={BASE_NODE_R}
                          fill="var(--surface-canvas)"
                        />
                        {/* Monochrome Copperplate Portrait (.portrait-plate: restrained luminance, never inverted)
                            OR Engraved Guilloché Blind Seal (.portrait-seal: luminous silver-on-obsidian in dark) */}
                        <image
                          href={imageHref}
                          x={-BASE_NODE_R}
                          y={-BASE_NODE_R}
                          width={BASE_NODE_R * 2}
                          height={BASE_NODE_R * 2}
                          preserveAspectRatio="xMidYMid slice"
                          clipPath="url(#compass-medallion-clip)"
                          className={masked ? "portrait-seal" : "portrait-plate"}
                        />
                        {/* Desaturated Mineral-Ink Ring (.svg-ring-stroke switches --ring-light/--ring-dark with zero FOUC) */}
                        <circle
                          cx={0}
                          cy={0}
                          r={BASE_NODE_R}
                          stroke={masked ? "var(--masked-ring)" : undefined}
                          style={ringVars}
                          vectorEffect="non-scaling-stroke"
                          className={[
                            styles.nodeRing,
                            masked ? "" : "svg-ring-stroke",
                            untestedInWindow
                              ? styles.nodeRingUntested
                              : isArchived
                                ? styles.nodeRingArchived
                                : "",
                          ]
                            .filter(Boolean)
                            .join(" ")}
                        />
                      </g>
                    </g>
                  </g>
                );
              })}
            </g>

            {/* Layer 6: Non-Occluding Inter-Circle Cluster Rim Anchor Cues (outside faces!) */}
            <g aria-hidden="true">
              {tetherSpecs.rimCues.map((cue) => {
                const isHot =
                  hoveredState?.id === cue.id || selectedId === cue.id;
                return (
                  <g
                    key={`rim-${cue.id}`}
                    className={isHot ? styles.tetherHot : undefined}
                  >
                    <line
                      className={styles.rimTetherLine}
                      x1={cue.x1}
                      y1={cue.y1}
                      x2={cue.x2}
                      y2={cue.y2}
                    />
                    <circle
                      className={styles.rimAnchorPin}
                      cx={cue.x2}
                      cy={cue.y2}
                      r={2.3}
                    />
                  </g>
                );
              })}
            </g>
          </svg>
        </div>

        {/* 4. Quiet Canvas Foot: Real Multi-Wave Gold-Ochre Campaign Timeline Scrubber + Micro-Key */}
        <div className={styles.compassFoot}>
          <div
            className={styles.timelineRail}
            role="group"
            aria-label={copy.timelineAriaLabel}
          >
            <span className={styles.timelineLabel}>{copy.timelineLabel}</span>
            <div className={styles.timelineTrackWrap}>
              <div className={styles.timelineHairline} aria-hidden="true" />
              <div
                className={styles.timelineProgress}
                aria-hidden="true"
                style={{
                  width: `calc((100% - 32px) * ${timelineProgressRatio.toFixed(4)})`,
                }}
              />
              {timelineSnapshots.map((snap, idx) => {
                const isCurrent = idx === timelineIndex;
                const isPast = idx < timelineIndex;
                const fullLabel = locale === "en" ? snap.labelEn : snap.labelFr;
                const tickLabel =
                  locale === "en" ? snap.shortTickEn : snap.shortTickFr;
                return (
                  <button
                    key={snap.id}
                    type="button"
                    aria-pressed={isCurrent}
                    aria-label={`${fullLabel} · ${copy.snapshotWaveTag(
                      snap.windowWavesTotal,
                      snap.cumulativeWavesTotal,
                    )}`}
                    onClick={() => {
                      setTimelineIndex(idx);
                      setOpenPopover(null);
                    }}
                    className={`${styles.timelineStop} ${
                      isCurrent
                        ? styles.timelineStopCurrent
                        : isPast
                          ? styles.timelineStopPast
                          : ""
                    }`}
                  >
                    <span className={styles.timelineDot} aria-hidden="true" />
                    <span className={styles.timelineDate}>{tickLabel}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className={styles.footRight}>
            <div className={styles.canvasMicrokey}>{copy.microKey}</div>
            {hasPartialCoverageNode && (
              <div className={styles.partialCoverageLegend}>
                <svg
                  width="12"
                  height="12"
                  viewBox="0 0 12 12"
                  aria-hidden="true"
                  className={styles.partialLegendGlyph}
                >
                  <circle
                    cx="6"
                    cy="6"
                    r="4.5"
                    fill="none"
                    stroke={masked ? "var(--masked-ring)" : "var(--ochre)"}
                    strokeWidth="1.35"
                    strokeDasharray="2.3 1.9"
                  />
                </svg>
                <span>{copy.partialCoverageLegend}</span>
              </div>
            )}
            <Link href="/quiz" className="editorial-link text-[0.79rem]">
              {copy.quizCta}
            </Link>
          </div>
        </div>
      </section>

      {/* Origin-Aware Bret Victor Lens Popover */}
      {openPopover && (
        <div
          ref={popoverRef}
          role="dialog"
          aria-label={copy.popoverTitles[openPopover.kind]}
          className={styles.editorialPopover}
          style={{
            left: openPopover.left,
            top: openPopover.top,
            transformOrigin: openPopover.transformOrigin,
          }}
        >
          <div className={styles.popoverHeading}>
            {copy.popoverTitles[openPopover.kind]}
          </div>
          <ul className={styles.popoverList} role="listbox">
            {openPopover.kind === "domain" &&
              (["all", ...CORE_DOMAINS] as const).map((dom) => {
                const isSelected = selectedDomain === dom;
                const count = popoverCounts.byDomain[dom] ?? 0;
                return (
                  <li key={dom}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedDomain(dom);
                        setOpenPopover(null);
                      }}
                      className={`${styles.popoverOption} ${
                        isSelected ? styles.popoverOptionSelected : ""
                      }`}
                    >
                      <span>{copy.domainShort[dom]}</span>
                      <span className={styles.popoverMeta}>
                        <span>{count}</span>
                        {isSelected && <span aria-hidden="true">✓</span>}
                      </span>
                    </button>
                  </li>
                );
              })}

            {openPopover.kind === "source" &&
              copy.sourceOptions.map((opt) => {
                const isSelected = selectedSource === opt.id;
                const count = popoverCounts.bySource[opt.id] ?? 0;
                return (
                  <li key={opt.id}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedSource(opt.id);
                        setOpenPopover(null);
                      }}
                      className={`${styles.popoverOption} ${
                        isSelected ? styles.popoverOptionSelected : ""
                      }`}
                    >
                      <span>{opt.label}</span>
                      <span className={styles.popoverMeta}>
                        <span>{count}</span>
                        {isSelected && <span aria-hidden="true">✓</span>}
                      </span>
                    </button>
                  </li>
                );
              })}

            {openPopover.kind === "claimType" &&
              copy.claimTypeOptions.map((opt) => {
                const isSelected = selectedClaimType === opt.id;
                const count = popoverCounts.byClaimType[opt.id] ?? 0;
                return (
                  <li key={opt.id}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedClaimType(opt.id);
                        setOpenPopover(null);
                      }}
                      className={`${styles.popoverOption} ${
                        isSelected ? styles.popoverOptionSelected : ""
                      }`}
                    >
                      <span>{opt.label}</span>
                      <span className={styles.popoverMeta}>
                        <span>{count}</span>
                        {isSelected && <span aria-hidden="true">✓</span>}
                      </span>
                    </button>
                  </li>
                );
              })}

            {openPopover.kind === "timeline" &&
              timelineSnapshots.map((snap, idx) => {
                const isSelected = timelineIndex === idx;
                return (
                  <li key={snap.id}>
                    <button
                      type="button"
                      role="option"
                      aria-selected={isSelected}
                      onClick={(e) => {
                        e.stopPropagation();
                        setTimelineIndex(idx);
                        setOpenPopover(null);
                      }}
                      className={`${styles.popoverOption} ${
                        isSelected ? styles.popoverOptionSelected : ""
                      }`}
                    >
                      <span>
                        {locale === "en" ? snap.labelEn : snap.labelFr}
                      </span>
                      <span className={styles.popoverMeta}>
                        <span>{copy.wavesShort(snap.windowWavesTotal)}</span>
                        {isSelected && <span aria-hidden="true">✓</span>}
                      </span>
                    </button>
                  </li>
                );
              })}
          </ul>
        </div>
      )}

      {/* Floating Axis Marginalia Definition Popover */}
      {axisMarginalia && (
        <div
          ref={marginaliaRef}
          role="note"
          className={styles.axisMarginalia}
          style={{
            left: axisMarginalia.left,
            top: axisMarginalia.top,
            transformOrigin: axisMarginalia.transformOrigin,
          }}
        >
          <div className="mb-1 flex items-baseline justify-between gap-3">
            <h3 className={styles.axisMargTitle}>
              {copy.axisDetails[axisMarginalia.key].axisTitle}
            </h3>
            {axisMarginalia.pinned && (
              <button
                type="button"
                onClick={() => setAxisMarginalia(null)}
                aria-label={copy.sheet.closeAria}
                className="text-[0.95rem] leading-none text-[var(--ink-faint)] hover:text-[var(--ink)]"
              >
                ×
              </button>
            )}
          </div>
          <p className={styles.axisMargBody}>
            {copy.axisDetails[axisMarginalia.key].body}
          </p>
        </div>
      )}

      {/* Instrument-Grade 0ms-Glide Floating Editorial Index-Card Tooltip */}
      {hoveredEntry && hoveredState && (
        <CompassTooltip
          entry={hoveredEntry}
          anchorRect={hoveredState.anchorRect}
          isGliding={hoveredState.isGliding}
          masked={masked}
          locale={locale}
          copy={copy}
          maskedCandidateLabel={tMask("candidateCode", {
            letter: hoveredEntry.cand.maskedLetter,
          })}
          maskedPartyLabel={tMask("partyMasked")}
          hasActiveClaimLens={hasActiveClaimLens}
          singleAxisNote={domainAxisCoverage.singleAxisNote}
        />
      )}

      {/* 5. Open-Paper Directory Below the Fold (Strict Mode Masqué Zero-Leak Parity) */}
      <section className="mt-12 border-t border-[var(--rule)] pt-7">
        <div className="mb-4 flex flex-wrap items-baseline justify-between gap-4">
          <div>
            <h2 className="enquete-h2">{t("viewAllCandidates")}</h2>
            {showArchived && (
              <p className="mb-0 mt-1 text-[0.82rem] text-[var(--ink-faint)]">
                {copy.directory.archivedIncludedNote}
              </p>
            )}
          </div>
          <Link href="/comparer" className="editorial-link text-[0.86rem]">
            {copy.compareCta}
          </Link>
        </div>

        <div className="border-y border-[var(--rule)]">
          {/* Single column header row (never repeated per candidate) */}
          <div className="grid grid-cols-[minmax(0,1fr)_76px_84px] items-end gap-x-3 border-b border-[var(--rule)] py-2.5 text-[0.68rem] font-medium uppercase tracking-[0.07em] text-[var(--ink-faint)] sm:grid-cols-[minmax(0,1fr)_130px_148px_126px] sm:gap-x-5">
            <div>{locale === "fr" ? "Candidat" : "Candidate"}</div>
            <div className="text-right leading-tight">{t("pollingLabel")}</div>
            <div className="text-right leading-tight">{t("veracityLabel")}</div>
            <div className="hidden text-right sm:block" aria-hidden="true" />
          </div>

          <div className="divide-y divide-[var(--rule)]">
            {directoryNodes.map((node) => {
              const {
                cand,
                ringColor,
                ringColorDark,
                isArchived,
                isPartialCoverage,
                snapshotPolling,
                untestedInWindow,
                filteredClaims,
                veracity,
              } = node;
              const portraitRingDark =
                cand.hasCoordinates && selectedDomain === "all"
                  ? cand.ringColorDark
                  : ringColorDark;
              const isPilotVeracity =
                veracity.weighted_score != null &&
                isPilotVeracitySample(veracity.scored_claim_count);
              const dossierAction = masked ? (
                <button
                  type="button"
                  onClick={() => handleOpenSheet(cand.id, null)}
                  className="editorial-link text-[0.82rem]"
                >
                  {t("openDossier")}
                </button>
              ) : (
                <Link
                  href={`/candidats/${cand.id}`}
                  className="editorial-link text-[0.82rem]"
                >
                  {t("openDossier")}
                </Link>
              );

              return (
                <div
                  key={cand.id}
                  className="grid grid-cols-[minmax(0,1fr)_76px_84px] items-center gap-x-3 py-3 sm:grid-cols-[minmax(0,1fr)_130px_148px_126px] sm:gap-x-5"
                >
                  <div className="flex min-w-0 items-center gap-3 sm:gap-3.5">
                    <CandidatePortrait
                      candidateName={cand.name}
                      maskedLetter={cand.maskedLetter}
                      portraitPlateUrl={cand.portraitPlateUrl}
                      blindSealUrl={cand.blindSealUrl}
                      ringColor={ringColor}
                      ringColorDark={portraitRingDark}
                      size={44}
                      dashedRing={isArchived || isPartialCoverage}
                    />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-baseline gap-x-2 font-serif text-[1.04rem] font-medium text-[var(--ink)] sm:text-[1.08rem]">
                        <span className="truncate">
                          {masked
                            ? tMask("candidateCode", {
                                letter: cand.maskedLetter,
                              })
                            : cand.name}
                        </span>
                        {!masked && isArchived && (
                          <span className="font-serif text-[0.78rem] font-normal italic text-[var(--ink-faint)]">
                            {copy.statusBadge[cand.status]}
                          </span>
                        )}
                      </div>
                      <div className="truncate text-[0.8rem] text-[var(--ink-muted)]">
                        {masked ? tMask("partyMasked") : cand.party}
                      </div>
                      {isPartialCoverage && (
                        <div className="font-serif text-[0.72rem] italic text-[var(--ink-faint)]">
                          {copy.directory.partialCoverageShort(
                            cand.codedStanceCount,
                            cand.stanceItemsTotal,
                          )}
                        </div>
                      )}
                      <div className="mt-1 sm:hidden">{dossierAction}</div>
                    </div>
                  </div>

                  <div className="tabular text-right">
                    <div className="font-serif text-[1.02rem] text-[var(--ink)] sm:text-[1.05rem]">
                      {untestedInWindow
                        ? "–"
                        : formatPercent(snapshotPolling.weightedPct, locale)}
                    </div>
                  </div>

                  <div className="tabular text-right">
                    <div
                      className={
                        veracity.weighted_score != null
                          ? "font-serif text-[1.02rem] text-[var(--ink)] sm:text-[1.05rem]"
                          : "text-[0.82rem] text-[var(--ink-muted)]"
                      }
                    >
                      {veracity.weighted_score != null
                        ? formatPercent(veracity.weighted_score, locale, 0)
                        : copy.directory.claimsMeta(filteredClaims.length)}
                    </div>
                    {isPilotVeracity && (
                      <div className="text-[0.68rem] italic text-[var(--ink-faint)]">
                        {copy.tooltip.pilotVeracitySample(
                          veracity.scored_claim_count,
                        )}
                      </div>
                    )}
                  </div>

                  <div className="hidden text-right sm:block">
                    {dossierAction}
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* Remaining tracked figures (strictly hidden in Mode Masqué) */}
        {!masked && otherCandidates.length > 0 && (
          <div className="mt-8">
            <h3 className="editorial-kicker mb-1.5 text-[var(--ink)]">
              {t("otherTrackedHeading")}
            </h3>
            <p className="mb-3 mt-0 text-[0.84rem] text-[var(--ink-muted)]">
              {t("otherTrackedNote")}
            </p>
            <div className="flex flex-wrap gap-x-5 gap-y-2 text-[0.84rem]">
              {otherCandidates.map((cand) => (
                <Link
                  key={cand.id}
                  href={`/candidats/${cand.id}`}
                  className="editorial-link tabular"
                >
                  {cand.name} (
                  {formatPercent(cand.polling.weighted_pct, locale)} ·{" "}
                  {tStatus(cand.status)})
                </Link>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* 6. Apple-Curve Mediapart Documentary Claim Sheet Drawer (0 DOM leaks when closed) */}
      <ClaimSheet
        entry={selectedEntry}
        masked={masked}
        locale={locale}
        copy={copy}
        maskedCandidateLabel={
          selectedEntry
            ? tMask("candidateCode", { letter: selectedEntry.cand.maskedLetter })
            : ""
        }
        maskedPartyLabel={tMask("partyMasked")}
        unmaskCta={tMask("unmaskCta")}
        snapshot={activeSnapshot}
        isLatestSnapshot={isLatestSnapshot}
        windowDays={summary.windowDays}
        selectedDomain={selectedDomain}
        activeLensSummary={activeLensSummary}
        onClearFilters={handleResetFilters}
        onUnmask={() => setMasked(false)}
        onClose={handleCloseSheet}
      />
    </div>
  );
}
