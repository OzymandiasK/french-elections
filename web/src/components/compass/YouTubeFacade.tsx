"use client";

import { useState } from "react";
import type { CompassCopy } from "./copy";
import type { ParsedYouTubeSource } from "./timeline";
import styles from "./compass.module.css";

interface YouTubeFacadeProps {
  parsed: ParsedYouTubeSource;
  title: string;
  copy: CompassCopy["sheet"]["youtube"];
}

/**
 * D37 Zero-Cookie Click-to-Load YouTube Facade.
 * Emits zero third-party network requests or cookies prior to explicit user click,
 * then mounts a privacy-enhanced `youtube-nocookie.com` iframe anchored to the
 * exact claim timestamp.
 */
export function YouTubeFacade({ parsed, title, copy }: YouTubeFacadeProps) {
  const [loaded, setLoaded] = useState(false);

  const embedUrl = `https://www.youtube-nocookie.com/embed/${parsed.videoId}?rel=0&autoplay=1${
    parsed.startSeconds ? `&start=${parsed.startSeconds}` : ""
  }`;

  if (loaded) {
    return (
      <div className={styles.ytFrameWrap}>
        <iframe
          className={styles.ytFrame}
          src={embedUrl}
          title={title}
          loading="lazy"
          referrerPolicy="strict-origin-when-cross-origin"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture"
          allowFullScreen
        />
      </div>
    );
  }

  return (
    <div className={styles.ytFacade}>
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="editorial-kicker text-[var(--ink-muted)]">
          {copy.kicker}
        </span>
        {parsed.timestampLabel && (
          <span className="tabular text-[0.74rem] text-[var(--ink-faint)]">
            {copy.timestampPrefix} {parsed.timestampLabel}
          </span>
        )}
      </div>

      <p className="mb-3 mt-1.5 text-[0.78rem] leading-[1.42] text-[var(--ink-muted)]">
        {copy.privacyNotice}
      </p>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={() => setLoaded(true)}
          className={styles.ytPlayBtn}
        >
          <svg
            width="13"
            height="13"
            viewBox="0 0 16 16"
            fill="currentColor"
            aria-hidden="true"
          >
            <path d="M4 2.5 13.5 8 4 13.5V2.5Z" />
          </svg>
          <span>
            {copy.playLabel}
            {parsed.timestampLabel ? ` (${parsed.timestampLabel})` : ""}
          </span>
        </button>

        <a
          href={parsed.canonicalWatchUrl}
          target="_blank"
          rel="noopener noreferrer"
          className="editorial-link text-[0.76rem]"
        >
          {copy.openExternal}
        </a>
      </div>
    </div>
  );
}
