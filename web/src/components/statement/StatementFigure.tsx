"use client";

import { useEffect, useRef, useState } from "react";
import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { Link } from "@/i18n/navigation";
import type { StatementView } from "@/lib/statements";
import { formatEditorialDate } from "@/lib/typography";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { STATEMENT_COPY, type Guess } from "./copy";
import { figureModel, type SentenceParts } from "./display";
import { MarginNote } from "./MarginNote";
import styles from "./statement.module.css";

export interface StatementFigureProps {
  statement: StatementView;
  size?: "medium" | "large";
  headingLevel?: 1 | 2 | 3;
  /** Address of the full check. The note shows a link to it when set. */
  href?: string;
  /** False: the reader gives a view first. Undefined: the answer is always shown. */
  revealed?: boolean;
  onReveal?: () => void;
}

/** What was said, and what the evidence says: a sentence set large and a note in the margin. */
export function StatementFigure(props: StatementFigureProps) {
  // A new statement starts with a fresh state (closed note, short passage).
  return <FigureBody key={props.statement.id} {...props} />;
}

function Sentence({ parts }: { parts: SentenceParts }) {
  return (
    <>
      {parts.before}
      {parts.focus && <mark className={styles.focus}>{parts.focus}</mark>}
      {parts.after}
    </>
  );
}

function FigureBody({
  statement,
  size = "medium",
  headingLevel,
  href,
  revealed,
  onReveal,
}: StatementFigureProps) {
  const locale = useLocale() as AppLocale;
  const copy = STATEMENT_COPY[locale];
  const { masked } = useModeMasque();
  const model = figureModel(statement, locale, masked);

  const [expanded, setExpanded] = useState(false);
  const [guess, setGuess] = useState<Guess | null>(null);
  const [openedHere, setOpenedHere] = useState(false);
  const answerRef = useRef<HTMLParagraphElement>(null);

  // A value choice or a pending check has no answer to guess.
  const canGuess = statement.kind === "scored" || statement.kind === "open";
  const open = revealed !== false || !canGuess || openedHere;

  // Move the focus to the answer when the reader opens the note.
  useEffect(() => {
    if (openedHere) answerRef.current?.focus();
  }, [openedHere]);

  const reveal = (choice: Guess | null) => {
    setGuess(choice);
    setOpenedHere(true);
    onReveal?.();
  };

  const Tag = headingLevel ? (`h${headingLevel}` as const) : "p";
  const parts = expanded && model.full ? model.full : model.sentence;
  const date = formatEditorialDate(statement.date, locale);

  return (
    <div className={styles.figure}>
      <figure className={styles.grid}>
        <div className={styles.speaker}>
          <CandidatePortrait
            candidateName={statement.speaker.name}
            maskedLetter={statement.speaker.letter}
            portraitPlateUrl={statement.speaker.portraitUrl}
            blindSealUrl={statement.speaker.sealUrl}
            ringColor={statement.speaker.ringColor}
            ringColorDark={statement.speaker.ringColorDark}
            size={size === "large" ? 40 : 34}
          />
          <div className={styles.speakerText}>
            <p className={styles.speakerName}>
              {model.speaker ? (
                <Link href={`/candidats/${model.speaker.id}`} className={styles.nameLink}>
                  {model.speaker.name}
                </Link>
              ) : (
                <span className="font-semibold">{model.letterLabel}</span>
              )}
              <span className={styles.speakerMeta}>
                {model.speaker && ` · ${model.speaker.party}`} · {date}
              </span>
            </p>
            <p className={styles.who}>
              {model.label}
              {model.translated && ` · ${copy.translated}`}
            </p>
          </div>
        </div>

        <div className={styles.body}>
          <Tag className={`${styles.sentence} ${styles[size]} ${styles[model.step]}`}>
            <Sentence parts={parts} />
          </Tag>
          {model.full && (
            <button
              type="button"
              className={styles.textButton}
              aria-expanded={expanded}
              onClick={() => setExpanded((value) => !value)}
            >
              {expanded ? copy.readLess : copy.readAll}
            </button>
          )}
        </div>

        {model.checked && (
          <div className={`${styles.checkedArea} ${styles.checked}`}>
            <span className={`editorial-kicker ${styles.checkedLabel}`}>
              {statement.kind === "value" ? copy.restated : copy.checked}
            </span>
            <p className={styles.checkedText}>{model.checked}</p>
          </div>
        )}

        <MarginNote
          statement={statement}
          locale={locale}
          open={open}
          animate={openedHere}
          guess={guess}
          onGuess={reveal}
          answerRef={answerRef}
          href={href}
        />
      </figure>
    </div>
  );
}
