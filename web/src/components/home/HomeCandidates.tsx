"use client";

import { useMemo } from "react";
import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { HOME_COPY } from "./home-copy";
import styles from "./home.module.css";

/** The fields that the candidate list needs, and no more. The server builds them. */
export interface HomeCandidateEntry {
  id: string;
  name: string;
  letter: string;
  /** Last name without "de", for the alphabetical order. */
  sortKey: string;
  portraitUrl: string;
  sealUrl: string;
  ringColor: string;
  ringColorDark: string;
  checked: number;
}

/**
 * The candidates with a portrait and the count of checked statements. No percentage:
 * the order is alphabetical, or by letter in masked mode (the alphabet would give names away).
 */
export function HomeCandidates({ candidates }: { candidates: readonly HomeCandidateEntry[] }) {
  const locale = useLocale() as AppLocale;
  const copy = HOME_COPY[locale];
  const { masked } = useModeMasque();
  const rows = useMemo(
    () =>
      [...candidates].sort((a, b) =>
        masked
          ? a.letter.localeCompare(b.letter)
          : a.sortKey.localeCompare(b.sortKey, "fr", { sensitivity: "base" }),
      ),
    [candidates, masked],
  );

  return (
    <section className={styles.band} aria-labelledby="home-candidates-title">
      <h2 id="home-candidates-title" className={styles.bandTitle}>
        {copy.candidatesTitle}
        <span className={styles.bandNote}>{masked ? copy.orderMasked : copy.orderAlpha}</span>
      </h2>
      <ul className={styles.people}>
        {rows.map((c) => {
          const label = masked ? copy.candidateLetter(c.letter) : c.name;
          const inner = (
            <>
              <CandidatePortrait
                candidateName={masked ? label : c.name}
                maskedLetter={c.letter}
                portraitPlateUrl={masked ? c.sealUrl : c.portraitUrl}
                blindSealUrl={c.sealUrl}
                ringColor={c.ringColor}
                ringColorDark={c.ringColorDark}
                size={44}
              />
              <span className={styles.personText}>
                <span className={styles.personName}>{label}</span>
                <span className={styles.personCount}>{copy.candidateCount(c.checked)}</span>
              </span>
            </>
          );
          return (
            <li key={masked ? c.letter : c.id} className={styles.person}>
              {masked ? (
                <span className={styles.personLink}>{inner}</span>
              ) : (
                <Link href={`/candidats/${c.id}`} className={styles.personLink}>
                  {inner}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </section>
  );
}
