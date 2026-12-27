"use client";

import type { RefObject } from "react";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import type { StatementView } from "@/lib/statements";
import { getVerdict } from "@/lib/verdict";
import { STATEMENT_COPY, type Guess } from "./copy";
import { EvidenceScale } from "./EvidenceScale";
import styles from "./statement.module.css";

interface MarginNoteProps {
  statement: StatementView;
  locale: AppLocale;
  /** False: show the guess buttons in place of the answer. */
  open: boolean;
  /** True when the reader opened the note just now: the note fades in. */
  animate: boolean;
  guess: Guess | null;
  onGuess: (guess: Guess | null) => void;
  answerRef: RefObject<HTMLParagraphElement | null>;
  href?: string;
}

/**
 * The note in the margin: the question, the answer in words, one sentence of evidence,
 * the strength of the evidence and the scale. Closed, it asks the reader first.
 */
export function MarginNote({
  statement,
  locale,
  open,
  animate,
  guess,
  onGuess,
  answerRef,
  href,
}: MarginNoteProps) {
  const copy = STATEMENT_COPY[locale];
  const verdict = getVerdict(
    { claimType: statement.claimType, tier: statement.tier, consensus: statement.consensus },
    locale,
  );
  const answerClass =
    verdict.kind === "scored"
      ? styles.answer
      : verdict.kind === "pending"
        ? `${styles.answer} ${styles.answerQuiet}`
        : `${styles.answer} ${styles.answerWide}`;

  return (
    <figcaption className={styles.note}>
      <span className={styles.noteRule} aria-hidden="true" />
      {open && verdict.question && <p className={styles.question}>{verdict.question}</p>}
      <div aria-live="polite">
        {!open ? (
          <div>
            <p className={styles.guessPrompt}>{copy.guessPrompt}</p>
            <ul className={styles.guesses} aria-label={copy.guessPrompt}>
              <li>
                <button type="button" className={styles.guessButton} onClick={() => onGuess("yes")}>
                  {copy.guessYes}
                </button>
              </li>
              <li>
                <button type="button" className={styles.guessButton} onClick={() => onGuess("no")}>
                  {copy.guessNo}
                </button>
              </li>
              <li>
                <button
                  type="button"
                  className={styles.guessButton}
                  onClick={() => onGuess("unsure")}
                >
                  {copy.guessUnsure}
                </button>
              </li>
            </ul>
            <button
              type="button"
              className={`${styles.textButton} ${styles.showAnswer}`}
              onClick={() => onGuess(null)}
            >
              {copy.showAnswer}
            </button>
          </div>
        ) : (
          <div className={styles.reveal} data-animate={animate ? "true" : "false"}>
            <p ref={answerRef} tabIndex={-1} className={answerClass}>
              {verdict.answer}
            </p>
            {guess && <p className={styles.thought}>{copy.youThought(guess)}</p>}
            {verdict.kind === "value" && <p className={styles.valueLine}>{copy.valueLine}</p>}
            {statement.note && <p className={styles.noteText}>{statement.note[locale]}</p>}
            {verdict.evidence && (
              <p className={styles.evidence}>
                <span className={styles.evidenceWord}>{verdict.evidence}</span>
                {statement.citationCount > 0 && ` · ${copy.sources(statement.citationCount)}`}
              </p>
            )}
            <EvidenceScale
              score={statement.score}
              readings={statement.readings}
              consensus={statement.consensus}
              kind={statement.kind}
              size="medium"
            />
            {href && (
              <div>
                <Link href={href} className={styles.more}>
                  {verdict.kind === "value" ? copy.whyNoGrade : copy.demonstration}
                </Link>
              </div>
            )}
          </div>
        )}
      </div>
    </figcaption>
  );
}
