"use client";

import { useState } from "react";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import { formatEditorialDate } from "@/lib/typography";
import { DOSSIER_COPY, scoreText } from "./copy";
import type { Dossier } from "./dossier";
import styles from "./dossier.module.css";

interface DossierAsideProps {
  locale: AppLocale;
  masked: boolean;
  onUnmask: () => void;
  original: Dossier["original"];
  revisions: Dossier["revisions"];
  /** Null in masked mode: the page of the candidate gives the name away. */
  candidate: { id: string; name: string } | null;
  subject: { key: string; label: string };
  brief: Dossier["brief"];
}

/** "1:02:05" or "4:12". */
function clock(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, "0");
  return h > 0 ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

/** The video loads only on demand, from the no-cookie host. */
function Video({ video, locale }: { video: NonNullable<Dossier["original"]["video"]>; locale: AppLocale }) {
  const copy = DOSSIER_COPY[locale];
  const [loaded, setLoaded] = useState(false);
  const start = video.startSeconds !== null ? `&start=${video.startSeconds}` : "";
  return (
    <div className={styles.block}>
      <span className={`editorial-kicker ${styles.kicker}`}>
        {copy.video}
        {video.startSeconds !== null && ` · ${copy.videoAt(clock(video.startSeconds))}`}
      </span>
      {loaded ? (
        <iframe
          className={styles.video}
          src={`https://www.youtube-nocookie.com/embed/${video.videoId}?autoplay=1&rel=0${start}`}
          title={copy.video}
          allow="autoplay; encrypted-media; picture-in-picture"
          referrerPolicy="strict-origin-when-cross-origin"
          allowFullScreen
        />
      ) : (
        <>
          <p className={styles.sourceLine}>{copy.videoNote}</p>
          <ul className={`${styles.links} mt-2`}>
            <li>
              <button type="button" className={styles.textButton} onClick={() => setLoaded(true)}>
                {copy.videoLoad}
              </button>
            </li>
            <li>
              <a href={video.watchUrl} target="_blank" rel="noopener noreferrer" className={styles.link}>
                {copy.videoOpen}
              </a>
            </li>
          </ul>
        </>
      )}
    </div>
  );
}

/** The margin column: the original source, the video, the updates, and where to go next. */
export function DossierAside({
  locale,
  masked,
  onUnmask,
  original,
  revisions,
  candidate,
  subject,
  brief,
}: DossierAsideProps) {
  const copy = DOSSIER_COPY[locale];
  const num = (value: number) => scoreText(value, locale);

  return (
    <aside className={styles.aside}>
      <div className={styles.block}>
        <span className={`editorial-kicker ${styles.kicker}`}>{copy.original}</span>
        {masked ? (
          <p className={styles.sourceLine}>
            {copy.originalMasked}{" "}
            <button type="button" className={styles.textButton} onClick={onUnmask}>
              {copy.unmask}
            </button>
          </p>
        ) : (
          <ul className={styles.links}>
            <li>
              <a href={original.url} target="_blank" rel="noopener noreferrer" className={styles.link}>
                {copy.originalLink(original.outlet)}
              </a>
            </li>
            {original.archiveUrl && (
              <li>
                <a href={original.archiveUrl} target="_blank" rel="noopener noreferrer" className={styles.link}>
                  {copy.archive}
                </a>
              </li>
            )}
          </ul>
        )}
      </div>

      {!masked && original.video && <Video video={original.video} locale={locale} />}

      {!masked && revisions.length > 0 && (
        <div className={styles.block}>
          <span className={`editorial-kicker ${styles.kicker}`}>{copy.revisions}</span>
          <ul className={styles.revisions}>
            {revisions.map((r) => (
              <li key={r.id}>
                <time dateTime={r.date} className={styles.date}>
                  {formatEditorialDate(r.date, locale)}
                </time>
                {r.reason[locale]}
                {r.from !== null && r.to !== null && ` (${copy.revisionScore(num(r.from), num(r.to))})`}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className={styles.block}>
        <ul className={styles.links}>
          {candidate && (
            <li>
              <Link href={`/candidats/${candidate.id}`} className={styles.link}>
                {copy.candidatePage(candidate.name)}
              </Link>
            </li>
          )}
          <li>
            <Link
              href={{ pathname: "/verifications", query: { sujet: subject.key } }}
              className={styles.link}
            >
              {copy.subjectPage(subject.label)}
            </Link>
          </li>
          {brief && (
            <li>
              <Link href={`/themes/${brief.slug}`} className={styles.link}>
                {copy.briefPage(brief.title[locale])}
              </Link>
            </li>
          )}
        </ul>
      </div>
    </aside>
  );
}
