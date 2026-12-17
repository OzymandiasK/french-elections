"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import type { RankedMatchResult } from "@/lib/math";
import { pickLocaleText } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { useTheme } from "@/components/layout/ThemeContext";
import { getQuizCopy } from "./copy";
import {
  buildQuantizedShareUrl,
  renderShareCardCanvas,
  SHARE_CARD_HEIGHT,
  SHARE_CARD_WIDTH,
} from "./shareCard";
import type { QuizTopicBriefLink } from "./types";

interface ShareAndSciencePanelProps {
  userCoords: { x: number; y: number };
  candidates: readonly HydratedCandidate[];
  rankedMatches: readonly RankedMatchResult[];
  answeredItems: readonly HydratedQuizItem[];
  topicBriefs: readonly QuizTopicBriefLink[];
}

export function ShareAndSciencePanel({
  userCoords,
  candidates,
  rankedMatches,
  answeredItems,
  topicBriefs,
}: ShareAndSciencePanelProps) {
  const locale = useLocale() as AppLocale;
  const copy = getQuizCopy(locale);
  const tDomains = useTranslations("domains");
  const tConsensus = useTranslations("consensus");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const { theme } = useTheme();

  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [downloading, setDownloading] = useState(false);
  const [copiedUrl, setCopiedUrl] = useState(false);
  const [showScience, setShowScience] = useState(false);

  const briefById = useMemo(
    () => new Map(topicBriefs.map((b) => [b.id, b])),
    [topicBriefs],
  );

  const scienceItems = useMemo(
    () => answeredItems.filter((item) => item.scientific_context !== null),
    [answeredItems],
  );

  // Render crisp 1200×630 canvas card whenever quantized inputs or fonts settle
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    let cancelled = false;

    const draw = () => {
      if (cancelled || !canvasRef.current) return;
      renderShareCardCanvas({
        canvas: canvasRef.current,
        locale,
        x: userCoords.x,
        y: userCoords.y,
        candidates,
        rankedMatches,
        masked,
        theme,
        maskedCandidateLabel: (letter) => tMask("candidateCode", { letter }),
      });
    };

    draw();
    if (typeof document !== "undefined" && document.fonts?.ready) {
      void document.fonts.ready.then(draw);
    }

    return () => {
      cancelled = true;
    };
  }, [locale, userCoords.x, userCoords.y, candidates, rankedMatches, masked, theme, tMask]);

  function handleDownloadPng() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    setDownloading(true);
    try {
      const dataUrl = canvas.toDataURL("image/png");
      const link = document.createElement("a");
      link.href = dataUrl;
      link.download =
        locale === "fr"
          ? "bas-les-masques-2027-boussole.png"
          : "bas-les-masques-2027-compass.png";
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
    } finally {
      setDownloading(false);
    }
  }

  async function handleCopyShareUrl() {
    if (typeof window === "undefined") return;
    const url = buildQuantizedShareUrl({
      origin: window.location.origin,
      locale,
      x: userCoords.x,
      y: userCoords.y,
      rankedMatches,
      masked,
    });

    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(url);
      } else {
        const input = document.createElement("textarea");
        input.value = url;
        input.setAttribute("readonly", "");
        input.style.position = "absolute";
        input.style.left = "-9999px";
        document.body.appendChild(input);
        input.select();
        document.execCommand("copy");
        document.body.removeChild(input);
      }
      setCopiedUrl(true);
      window.setTimeout(() => setCopiedUrl(false), 2600);
    } catch {
      setCopiedUrl(false);
    }
  }

  return (
    <section className="border-t border-[var(--rule)] pt-8">
      {/* Widget (5A): Privacy-Safe PNG Share Card & Stateless Share URL */}
      <div className="grid grid-cols-1 gap-8 pb-8 lg:grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] lg:items-start lg:gap-12">
        <div>
          <div className="editorial-kicker">{copy.shareSectionKicker}</div>
          <h2 className="enquete-h2 mt-1">{copy.shareSectionTitle}</h2>
          <p className="mb-0 mt-2.5 max-w-[54ch] text-[0.86rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.sharePrivacyPledge}
          </p>

          {masked && (
            <p className="mb-0 mt-2.5 border-l-2 border-[var(--ochre)] pl-3 text-[0.8rem] italic text-[var(--ink-muted)]">
              {copy.shareMaskedNote}
            </p>
          )}

          <div className="mt-5 flex flex-wrap items-center gap-6">
            <button
              type="button"
              onClick={handleDownloadPng}
              disabled={downloading}
              className="border-b-2 border-[var(--ochre)] pb-1 font-serif text-[1.06rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] disabled:opacity-50"
            >
              {downloading ? copy.shareDownloadingPng : copy.shareDownloadPng} ↓
            </button>

            <button
              type="button"
              onClick={() => void handleCopyShareUrl()}
              className="border-b border-dotted border-[var(--rule-strong)] pb-0.5 text-[0.86rem] text-[var(--ink)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent)]"
            >
              {copiedUrl ? copy.shareCopiedUrl : copy.shareCopyUrl}
            </button>
          </div>
        </div>

        {/* Live 1200×630 Canvas Card Preview */}
        <div className="border border-[var(--rule)] bg-[var(--paper-recessed)] p-2">
          <canvas
            ref={canvasRef}
            width={SHARE_CARD_WIDTH}
            height={SHARE_CARD_HEIGHT}
            className="block h-auto w-full"
            aria-label={copy.shareCanvasTitle}
          />
        </div>
      </div>

      {/* Widget (5B): Opt-in Scientific Literature Accordion (D28) */}
      <div className="border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.scienceSectionKicker}</div>
        <div className="mt-1.5 flex flex-wrap items-baseline justify-between gap-4">
          <button
            type="button"
            onClick={() => setShowScience((v) => !v)}
            aria-expanded={showScience}
            className="border-b-2 border-[var(--ochre)] pb-0.5 text-left font-serif text-[1.28rem] font-normal text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)]"
          >
            {copy.scienceAccordionPrompt(scienceItems.length)}{" "}
            <span aria-hidden="true">{showScience ? "▴" : "▾"}</span>
          </button>
        </div>

        {showScience && (
          <div className="mt-4">
            <p className="mb-4 max-w-[68ch] text-[0.84rem] leading-[1.52] text-[var(--ink-faint)]">
              {copy.scienceAccordionIntro}
            </p>

            <div className="divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
              {scienceItems.map((item) => {
                const brief = item.linkedTopicBriefId
                  ? briefById.get(item.linkedTopicBriefId) ?? null
                  : null;

                return (
                  <article key={item.id} className="py-4">
                    <div className="flex flex-wrap items-baseline justify-between gap-2">
                      <span className="editorial-kicker">
                        {tDomains(item.domain)}
                      </span>
                      {brief && (
                        <span className="text-[0.75rem] text-[var(--ink-faint)]">
                          {tConsensus(brief.consensusStrength)} ·{" "}
                          {copy.scienceCitationsCount(brief.citationCount)}
                        </span>
                      )}
                    </div>

                    <h3 className="mb-0 mt-1 font-serif text-[1.02rem] font-medium leading-[1.35] text-[var(--ink)]">
                      {pickLocaleText(item.statement, locale)}
                    </h3>

                    {item.scientific_context && (
                      <p className="mb-0 mt-1.5 max-w-[72ch] text-[0.85rem] leading-[1.55] text-[var(--ink-muted)]">
                        {pickLocaleText(item.scientific_context, locale)}
                      </p>
                    )}

                    {brief && (
                      <div className="mt-2.5 flex flex-wrap items-baseline gap-2 text-[0.82rem]">
                        <Link
                          href={`/themes/${brief.slug}`}
                          className="editorial-link font-medium"
                        >
                          {copy.scienceReadBriefCta}
                          {locale === "fr" ? "\u202F: " : ": "}
                          {pickLocaleText(brief.title, locale)} →
                        </Link>
                      </div>
                    )}
                  </article>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
