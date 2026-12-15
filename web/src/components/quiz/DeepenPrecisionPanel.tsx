"use client";

import { useEffect } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedQuizItem } from "@/lib/data";
import { VALID_LIKERT_VALUES } from "@/lib/math";
import type { LikertValue } from "@/lib/schemas";
import { pickLocaleText } from "@/lib/typography";
import { formatLikertLabel, getQuizCopy } from "./copy";

interface DeepenPrecisionPanelProps {
  nextItem: HydratedQuizItem | null;
  deepenAddedCount: number;
  totalDeepenPool: number;
  isPriority: boolean;
  onTogglePriority: (itemId: string) => void;
  onAnswer: (item: HydratedQuizItem, value: LikertValue | null) => void;
  onStop: () => void;
}

export function DeepenPrecisionPanel({
  nextItem,
  deepenAddedCount,
  totalDeepenPool,
  isPriority,
  onTogglePriority,
  onAnswer,
  onStop,
}: DeepenPrecisionPanelProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const t = useTranslations("quiz");
  const tDomains = useTranslations("domains");

  // Keyboard support while inline Deepen Precision stream is open (1-5, S, P, Escape)
  useEffect(() => {
    if (!nextItem) return;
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

      if (event.key === "Escape") {
        event.preventDefault();
        onStop();
        return;
      }
      if (event.key >= "1" && event.key <= "5") {
        const idx = Number.parseInt(event.key, 10) - 1;
        const val = VALID_LIKERT_VALUES[idx];
        if (val !== undefined && nextItem) {
          event.preventDefault();
          onAnswer(nextItem, val);
        }
        return;
      }
      if (event.key === "s" || event.key === "S") {
        if (nextItem) {
          event.preventDefault();
          onAnswer(nextItem, null);
        }
        return;
      }
      if (event.key === "p" || event.key === "P") {
        if (nextItem) {
          event.preventDefault();
          onTogglePriority(nextItem.id);
        }
      }
    }

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [nextItem, onAnswer, onStop, onTogglePriority]);

  const progressPct = Math.min(
    100,
    (deepenAddedCount / Math.max(1, totalDeepenPool)) * 100,
  );

  if (!nextItem) {
    return (
      <div className="mb-7 border-y border-[var(--rule)] bg-[var(--paper-recessed)] px-5 py-4">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <p className="m-0 font-serif text-[1rem] text-[var(--ink)]">
            {copy.deepenCompleteNote}
          </p>
          <button
            type="button"
            onClick={onStop}
            className="editorial-link text-[0.84rem]"
          >
            {copy.deepenStopCta}
          </button>
        </div>
      </div>
    );
  }

  return (
    <section
      aria-label={copy.deepenPanelKicker}
      className="mb-8 border-y border-[var(--rule-axis)] bg-[var(--paper-recessed)] px-5 py-5 sm:px-7"
    >
      {/* Top Kicker + Progress + Anytime Stop CTA */}
      <div className="flex flex-wrap items-baseline justify-between gap-3 border-b border-[var(--rule)] pb-2.5">
        <div className="flex flex-wrap items-baseline gap-3">
          <span className="editorial-kicker text-[var(--accent)]">
            {copy.deepenPanelKicker}
          </span>
          <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
            {copy.deepenProgress(deepenAddedCount, totalDeepenPool)}
          </span>
        </div>

        <button
          type="button"
          onClick={onStop}
          className="border-b border-[var(--rule-strong)] pb-0.5 text-[0.82rem] font-medium text-[var(--ink)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent)]"
        >
          {copy.deepenStopCta}
        </button>
      </div>

      {/* Hairline Refinement Progress Rule */}
      <div className="h-[2px] w-full bg-[var(--rule)]" aria-hidden="true">
        <div
          className="h-full bg-[var(--ochre)] transition-[width] duration-300"
          style={{ width: `${progressPct}%` }}
        />
      </div>

      {/* Proposition Header */}
      <div className="mt-4 flex flex-wrap items-baseline justify-between gap-2">
        <span className="editorial-kicker text-[var(--ink-muted)]">
          {tDomains(nextItem.domain)} · {copy.deepenTierTag}
        </span>
        <span className="text-[0.75rem] italic text-[var(--ink-faint)]">
          {copy.deepenLiveWatchHint}
        </span>
      </div>

      <h3 className="mb-0 mt-1.5 max-w-[66ch] font-serif text-[clamp(1.2rem,1.9vw,1.5rem)] font-normal leading-[1.3] text-[var(--ink)]">
        {pickLocaleText(nextItem.statement, locale)}
      </h3>

      {/* Clean 5-Point Horizontal-on-Desktop / Stacked-on-Mobile Likert Strip */}
      <div className="mt-4 grid grid-cols-1 divide-y divide-[var(--rule)] border-y border-[var(--rule)] bg-[var(--paper)] sm:grid-cols-5 sm:divide-x sm:divide-y-0">
        {VALID_LIKERT_VALUES.map((val, idx) => (
          <button
            key={val}
            type="button"
            onClick={() => onAnswer(nextItem, val)}
            className="flex items-center justify-between gap-2 px-3.5 py-3 text-left text-[0.82rem] text-[var(--ink)] transition-colors duration-150 hover:bg-[var(--paper-recessed)] hover:text-[var(--accent)] active:scale-[0.98] sm:flex-col sm:items-start sm:justify-between sm:py-3"
          >
            <span className="tabular text-[0.7rem] text-[var(--ink-faint)]">
              {idx + 1}
            </span>
            <span className="leading-[1.3]">{formatLikertLabel(val, locale)}</span>
          </button>
        ))}
      </div>

      {/* Priority 2x Toggle + Separate Skip + Keyboard Cue */}
      <div className="mt-3.5 flex flex-wrap items-center justify-between gap-4 text-[0.8rem]">
        <div className="flex flex-wrap items-center gap-5">
          <button
            type="button"
            onClick={() => onTogglePriority(nextItem.id)}
            aria-pressed={isPriority}
            className={`border-b pb-0.5 transition-colors duration-150 ${
              isPriority
                ? "border-[var(--accent)] font-medium text-[var(--accent)]"
                : "border-dotted border-[var(--rule-strong)] text-[var(--ink-muted)] hover:text-[var(--ink)]"
            }`}
          >
            {isPriority ? `★ ${copy.priorityActiveLabel}` : `☆ ${copy.priorityIdleLabel}`}
          </button>

          <button
            type="button"
            onClick={() => onAnswer(nextItem, null)}
            className="text-[var(--ink-faint)] underline-offset-2 hover:text-[var(--ink)] hover:underline"
          >
            {t("skipAction")} ({copy.skipShortcutHint})
          </button>
        </div>

        <span className="hidden text-[0.74rem] text-[var(--ink-faint)] md:inline">
          {copy.deepenVarianceHint}
        </span>
      </div>
    </section>
  );
}
