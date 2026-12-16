"use client";

import { useState } from "react";
import type { AppLocale } from "@/i18n/routing";
import {
  formatSecondsTimestamp,
  getCandidateCopy,
  type YouTubeEmbedInfo,
} from "./copy";

interface YouTubeNoCookieFacadeProps {
  embed: YouTubeEmbedInfo;
  locale: AppLocale;
  title: string;
}

/**
 * Zero-cookie click-to-load YouTube facade.
 * Issues zero third-party network requests or cookies until the reader
 * explicitly activates the excerpt, then mounts a `youtube-nocookie.com` iframe
 * anchored at the exact verified timestamp.
 */
export function YouTubeNoCookieFacade({
  embed,
  locale,
  title,
}: YouTubeNoCookieFacadeProps) {
  const [loaded, setLoaded] = useState(false);
  const copy = getCandidateCopy(locale);

  const iframeSrc =
    embed.startSeconds !== null
      ? `https://www.youtube-nocookie.com/embed/${embed.videoId}?start=${embed.startSeconds}&autoplay=1&rel=0`
      : `https://www.youtube-nocookie.com/embed/${embed.videoId}?autoplay=1&rel=0`;

  return (
    <div className="mt-4 border-t border-[var(--rule)] pt-3.5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="editorial-kicker text-[var(--ink-muted)]">
          {copy.ytKicker}
          {embed.startSeconds !== null && (
            <span className="tabular ml-2 text-[var(--accent)]">
              · {copy.ytTimestampLabel}
              {locale === "fr" ? "\u202F: " : ": "}
              {formatSecondsTimestamp(embed.startSeconds)}
            </span>
          )}
        </span>
        <a
          href={embed.watchUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="editorial-link text-[0.78rem]"
        >
          {copy.ytOpenDirect} ↗
        </a>
      </div>

      {!loaded ? (
        <div className="mt-2.5 flex flex-col items-start justify-between gap-3 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3.5 sm:flex-row sm:items-center">
          <p className="m-0 max-w-[54ch] text-[0.8rem] leading-[1.45] text-[var(--ink-muted)]">
            {copy.ytPrivacyNote}
          </p>
          <button
            type="button"
            onClick={() => setLoaded(true)}
            className="shrink-0 border-b-[1.5px] border-[var(--ochre)] pb-0.5 font-serif text-[0.94rem] font-medium text-[var(--accent)] transition-colors duration-150 hover:border-[var(--accent)] hover:text-[var(--accent-hover)] active:scale-[0.97]"
          >
            ▶ {copy.ytLoadCta}
          </button>
        </div>
      ) : (
        <div className="mt-2.5 aspect-video w-full max-w-[640px] border border-[var(--rule-axis)] bg-[var(--paper-recessed)]">
          <iframe
            src={iframeSrc}
            title={title}
            className="block h-full w-full"
            allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
            referrerPolicy="strict-origin-when-cross-origin"
            allowFullScreen
          />
        </div>
      )}
    </div>
  );
}
