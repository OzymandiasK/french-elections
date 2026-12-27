"use client";

import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import type { StatementView } from "@/lib/statements";
import { EVIDENCE_WORDS } from "@/lib/verdict";
import { curlApostrophes } from "@/components/statement/display";
import { DOSSIER_COPY, scoreText, arbiterReason } from "./copy";
import type { Dossier, DossierText } from "./dossier";
import { SourcesList } from "./SourcesList";
import styles from "./dossier.module.css";

type Readings = Pick<StatementView, "kind" | "score" | "readings" | "arbitrated" | "consensus">;

interface DossierSectionsProps {
  locale: AppLocale;
  masked: boolean;
  statement: Readings;
  dossier: Pick<Dossier, "synthesis" | "steelman" | "counter" | "schools" | "citations">;
}

/** A text of the demonstration. In masked mode a text that names someone is hidden. */
function Passage({
  value,
  locale,
  masked,
  className,
}: {
  value: DossierText;
  locale: AppLocale;
  masked: boolean;
  className: string | undefined;
}) {
  if (masked && value.named) {
    return <p className={styles.quiet}>{DOSSIER_COPY[locale].passageMasked}</p>;
  }
  return <p className={className}>{curlApostrophes(value.text[locale])}</p>;
}

/** How the answer was reached: the two blind readings, the arbiter, the strength of evidence. */
function ReadingsText({ statement, locale }: { statement: Readings; locale: AppLocale }) {
  const copy = DOSSIER_COPY[locale];
  const num = (value: number) => scoreText(value, locale);
  const [a, b] = statement.readings;
  const lines: string[] = [];
  if (a !== undefined && b !== undefined) lines.push(copy.readingsTwo(num(a), num(b)));
  else if (a !== undefined) lines.push(copy.readingsOne(num(a)));
  else lines.push(copy.readingsNone);
  if (statement.kind === "scored" && statement.score !== null) {
    lines.push(
      statement.arbitrated
        ? `${copy.arbiterWhy[arbiterReason(statement.readings)]} ${copy.arbiter(num(statement.score))}`
        : copy.agreed(num(statement.score)),
    );
  } else {
    lines.push(copy.openResult);
  }
  if (statement.consensus) lines.push(copy.evidenceStrength(EVIDENCE_WORDS[locale][statement.consensus]));
  return (
    <>
      {lines.map((line) => (
        <p key={line} className={styles.prose}>
          {line}
        </p>
      ))}
    </>
  );
}

/** The demonstration in open paper: one section for each question a reader asks. */
export function DossierSections({ locale, masked, statement, dossier }: DossierSectionsProps) {
  const copy = DOSSIER_COPY[locale];
  const scorable = statement.kind === "scored" || statement.kind === "open";

  return (
    <div className={styles.main}>
      {dossier.synthesis && (
        <section className={styles.section} aria-labelledby="preuves">
          <h2 id="preuves" className={styles.h2}>
            {copy.synthesis}
          </h2>
          <Passage value={dossier.synthesis} locale={locale} masked={masked} className={styles.lead} />
        </section>
      )}

      {(dossier.steelman || dossier.counter) && (
        <section className={styles.section} aria-label={`${copy.steelman}, ${copy.counter}`}>
          <div className={styles.pair}>
            {dossier.steelman && (
              <div>
                <h2 className={styles.h2}>{copy.steelman}</h2>
                <Passage value={dossier.steelman} locale={locale} masked={masked} className={styles.prose} />
              </div>
            )}
            {dossier.counter && (
              <div>
                <h2 className={styles.h2}>{copy.counter}</h2>
                <Passage value={dossier.counter} locale={locale} masked={masked} className={styles.prose} />
              </div>
            )}
          </div>
        </section>
      )}

      {dossier.schools.length > 0 && (
        <section className={styles.section} aria-labelledby="ecoles">
          <h2 id="ecoles" className={styles.h2}>
            {copy.schools}
          </h2>
          <ul className={styles.schools}>
            {dossier.schools.map((school, i) =>
              masked && school.named ? (
                <li key={i} className={styles.school}>
                  <p className={styles.quiet}>{copy.passageMasked}</p>
                </li>
              ) : (
                <li key={i} className={styles.school}>
                  <h3 className={styles.h3}>{curlApostrophes(school.label[locale])}</h3>
                  <p className={styles.prose}>
                    <span className={styles.term}>
                      {copy.assumptions}
                      {copy.colon}
                    </span>
                    {curlApostrophes(school.assumptions[locale])}
                  </p>
                  <p className={styles.prose}>
                    <span className={styles.term}>
                      {copy.estimate}
                      {copy.colon}
                    </span>
                    {curlApostrophes(school.estimate[locale])}
                  </p>
                  {school.sources.length > 0 && (
                    <p className={styles.meta}>
                      {copy.schoolSources}
                      {school.sources.map((n, j) => (
                        <span key={n}>
                          {j > 0 ? ", " : ""}
                          <a href={`#source-${n}`} className={styles.link}>
                            {n}
                          </a>
                        </span>
                      ))}
                    </p>
                  )}
                </li>
              ),
            )}
          </ul>
        </section>
      )}

      <section className={styles.section} aria-labelledby="lectures">
        {scorable ? (
          <>
            <h2 id="lectures" className={styles.h2}>
              {copy.readings}
            </h2>
            <ReadingsText statement={statement} locale={locale} />
          </>
        ) : statement.kind === "value" ? (
          <>
            <h2 id="lectures" className={styles.h2}>
              {copy.valueTitle}
            </h2>
            <p className={styles.lead}>{copy.valueBody}</p>
          </>
        ) : (
          <>
            <h2 id="lectures" className={styles.h2}>
              {copy.pendingTitle}
            </h2>
            <p className={styles.prose}>{copy.pendingBody}</p>
          </>
        )}
        <p className={styles.meta}>
          <Link href="/methode" className={styles.link}>
            {copy.method}
          </Link>
        </p>
      </section>

      <section className={styles.section} aria-labelledby="sources">
        <h2 id="sources" className={styles.h2}>
          {copy.sources}
        </h2>
        <SourcesList
          citations={dossier.citations}
          locale={locale}
          masked={masked}
          showStance={scorable}
        />
      </section>
    </div>
  );
}
