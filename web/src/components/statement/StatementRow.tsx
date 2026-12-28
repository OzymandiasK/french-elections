"use client";

import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import type { StatementView } from "@/lib/statements";
import { formatEditorialDate } from "@/lib/typography";
import { getVerdict, TYPE_WORDS } from "@/lib/verdict";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { EvidenceScale } from "./EvidenceScale";
import { rowModel } from "./display";
import styles from "./statement.module.css";

export interface StatementRowProps {
  statement: StatementView;
  href: string;
  /** Show the name (or the letter in masked mode) above the sentence. */
  showSpeaker?: boolean;
}

/** One statement in a list: the neutral proposition, then the answer and its reason in the margin. */
export function StatementRow({ statement, href, showSpeaker = false }: StatementRowProps) {
  const locale = useLocale() as AppLocale;
  const tDomains = useTranslations("domains");
  const { masked } = useModeMasque();
  const model = rowModel(statement, locale, masked);
  const verdict = getVerdict(
    { claimType: statement.claimType, tier: statement.tier, consensus: statement.consensus },
    locale,
  );
  const kicker = [
    tDomains(statement.domain),
    TYPE_WORDS[locale][statement.claimType],
    formatEditorialDate(statement.date, locale),
  ].join(" · ");

  return (
    <div className={styles.row}>
      <Link href={href} className={styles.rowLink}>
        <div>
          <span className={`editorial-kicker ${styles.rowKicker}`}>{kicker}</span>
          {showSpeaker && (
            <p className={styles.rowSpeaker}>
              <CandidatePortrait
                candidateName={statement.speaker.name}
                maskedLetter={statement.speaker.letter}
                portraitPlateUrl={statement.speaker.portraitUrl}
                blindSealUrl={statement.speaker.sealUrl}
                ringColor={statement.speaker.ringColor}
                ringColorDark={statement.speaker.ringColorDark}
                size={22}
              />
              <span>{model.speakerLabel}</span>
            </p>
          )}
          <p className={styles.rowText}>{model.text}</p>
        </div>
        <div>
          <span
            className={`${styles.rowAnswer} ${verdict.kind === "scored" ? "" : styles.rowAnswerWide}`}
          >
            {verdict.answer}
          </span>
          {model.note && <p className={styles.rowNote}>{model.note}</p>}
          {verdict.evidence && <p className={styles.rowEvidence}>{verdict.evidence}</p>}
          <EvidenceScale
            score={statement.score}
            readings={statement.readings}
            consensus={statement.consensus}
            kind={statement.kind}
            size="small"
          />
        </div>
      </Link>
    </div>
  );
}
