"use client";

import { useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import type { StatementView } from "@/lib/statements";
import { TYPE_WORDS } from "@/lib/verdict";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { StatementFigure } from "@/components/statement";
import { DOSSIER_COPY } from "./copy";
import type { Dossier, DossierLink } from "./dossier";
import { DossierAside } from "./DossierAside";
import { DossierSections } from "./DossierSections";
import styles from "./dossier.module.css";

interface StatementDossierProps {
  locale: AppLocale;
  statement: StatementView;
  dossier: Dossier;
}

function Around({
  link,
  label,
  side,
  locale,
}: {
  link: DossierLink;
  label: string;
  side: "previous" | "next";
  locale: AppLocale;
}) {
  return (
    <Link
      href={`/verifications/${link.slug}`}
      className={`${styles.aroundLink} ${side === "next" ? styles.aroundNext : ""}`}
    >
      <span className={styles.aroundLabel}>
        {side === "previous" && (
          <span className={`${styles.arrow} ${styles.arrowBack}`} aria-hidden="true">
            {"\u2190\u00A0"}
          </span>
        )}
        {label}
        {side === "next" && (
          <span className={`${styles.arrow} ${styles.arrowNext}`} aria-hidden="true">
            {"\u00A0\u2192"}
          </span>
        )}
      </span>
      <span className={styles.aroundText}>{link.proposition[locale]}</span>
    </Link>
  );
}

/** One statement: the figure set large, then the demonstration and the sources. */
export function StatementDossier({ locale, statement, dossier }: StatementDossierProps) {
  const copy = DOSSIER_COPY[locale];
  const tDomains = useTranslations("domains");
  const { masked, setMasked } = useModeMasque();
  const subject = { key: statement.domain, label: tDomains(statement.domain) };

  return (
    <article className={styles.page}>
      <nav className={styles.trail} aria-label={copy.allChecks}>
        <span className={styles.trailMark} aria-hidden="true" />
        <Link href="/verifications">{copy.back}</Link>
        <span aria-hidden="true">/</span>
        <Link href={{ pathname: "/verifications", query: { sujet: subject.key } }}>{subject.label}</Link>
        <span aria-hidden="true">/</span>
        <span>{TYPE_WORDS[locale][statement.claimType]}</span>
      </nav>

      <StatementFigure statement={statement} size="large" headingLevel={1} />

      <div className={styles.dossier}>
        <div className={styles.grid}>
          <DossierSections locale={locale} masked={masked} statement={statement} dossier={dossier} />
          <DossierAside
            locale={locale}
            masked={masked}
            onUnmask={() => setMasked(false)}
            original={dossier.original}
            revisions={dossier.revisions}
            candidate={masked ? null : { id: statement.speaker.id, name: statement.speaker.name }}
            subject={subject}
            brief={dossier.brief}
          />
        </div>
      </div>

      {(dossier.previous || dossier.next) && (
        <nav className={styles.around} aria-label={copy.around}>
          <span className="editorial-kicker">
            {copy.around}
            {copy.colon}
            {subject.label}
          </span>
          <div className={styles.aroundGrid}>
            {dossier.previous && (
              <Around link={dossier.previous} label={copy.previous} side="previous" locale={locale} />
            )}
            {dossier.next && <Around link={dossier.next} label={copy.next} side="next" locale={locale} />}
          </div>
        </nav>
      )}
    </article>
  );
}
