"use client";

import type { AppLocale } from "@/i18n/routing";
import { CONSENSUS_WEIGHTS } from "@/lib/math";
import type { ConsensusStrength } from "@/lib/schemas";
import { formatNumber } from "@/lib/typography";
import { ANSWERS, EVIDENCE_WORDS, QUESTION } from "@/lib/verdict";
import { STATEMENT_COPY } from "@/components/statement/copy";
import { ANSWER_ORDER } from "@/components/candidates/copy";
import { VERDICT_READING_COPY } from "./veracity-copy";

const EVIDENCE_ORDER: readonly ConsensusStrength[] = [
  "high",
  "moderate",
  "contested",
  "insufficient_data",
];

/** The weight with no trailing zero: 1, 0,6, 0,25. */
function weightText(weight: number, locale: AppLocale): string {
  const digits = Number.isInteger(weight) ? 0 : Number.isInteger(weight * 10) ? 1 : 2;
  return formatNumber(weight, locale, digits);
}

const TH = "pb-2 pr-4 text-left align-bottom font-sans text-[0.78rem] font-medium text-[var(--ink-muted)]";
const CODE = "font-sans text-[0.8rem] text-[var(--ink-muted)]";

/**
 * How to read an answer: the question, the five words and their bands, the evidence words,
 * and the names of the same values in the open data. The page gives this table one time.
 */
export function VerdictWordsSection({ locale }: { locale: AppLocale }) {
  const copy = VERDICT_READING_COPY[locale];
  const words = STATEMENT_COPY[locale];
  const placeholder = locale === "fr" ? "un média" : "an outlet";

  return (
    <div id="lire-une-reponse" className="scroll-mt-16 border-t border-[var(--rule)] pt-7">
      <div className="editorial-kicker">{copy.kicker}</div>
      <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
        {copy.title}
      </h3>

      {/* The question, set large, as on the page of each statement. */}
      <figure className="m-0 mt-6 max-w-[46rem]">
        <figcaption className="text-[0.82rem] text-[var(--ink-muted)]">{copy.questionLabel}</figcaption>
        <p className="mb-0 mt-2 font-serif text-[1.5rem] leading-[1.3] text-[var(--ink)] sm:text-[1.75rem]">
          <span className="underline decoration-[var(--ochre)] decoration-2 underline-offset-[6px]">
            {QUESTION[locale]}
          </span>
        </p>
        <p className="mb-0 mt-3 max-w-[64ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
          {copy.questionWhy}
        </p>
      </figure>

      <div className="mt-8 grid max-w-[64rem] grid-cols-1 gap-y-10">
        <table className="w-full border-collapse">
          <caption className="mb-3 text-left font-serif text-[0.98rem] text-[var(--ink)]">
            {copy.answersCaption}
          </caption>
          <thead className="border-b border-[var(--rule-strong)]">
            <tr>
              <th scope="col" className={TH}>{copy.colAnswer}</th>
              <th scope="col" className={TH}>{copy.colBand}</th>
              <th scope="col" className={`${TH} hidden md:table-cell`}>{copy.colData}</th>
              <th scope="col" className={`${TH} hidden md:table-cell`}>{copy.colMeaning}</th>
            </tr>
          </thead>
          <tbody>
            {ANSWER_ORDER.map((tier) => (
              <tr key={tier} className="border-b border-[var(--rule)] align-top">
                <th scope="row" className="py-3 pr-4 text-left font-normal">
                  <span className="block whitespace-nowrap font-serif text-[1.12rem] font-medium text-[var(--ink)]">
                    {ANSWERS[locale][tier]}
                  </span>
                  <span className="mt-1 block text-[0.82rem] leading-[1.45] text-[var(--ink-muted)] md:hidden">
                    {copy.bands[tier].meaning}
                  </span>
                </th>
                <td className="tabular whitespace-nowrap py-3 pr-4 text-[0.88rem] text-[var(--ink)]">
                  {copy.bands[tier].band}
                  <code className={`${CODE} mt-1 block md:hidden`}>{tier}</code>
                </td>
                <td className="hidden py-3 pr-4 md:table-cell">
                  <code className={CODE}>{tier}</code>
                </td>
                <td className="hidden py-3 text-[0.84rem] leading-[1.48] text-[var(--ink-muted)] md:table-cell">
                  {copy.bands[tier].meaning}
                </td>
              </tr>
            ))}
          </tbody>
        </table>

        <table className="w-full border-collapse">
          <caption className="mb-3 text-left font-serif text-[0.98rem] text-[var(--ink)]">
            {copy.evidenceCaption}
          </caption>
          <thead className="border-b border-[var(--rule-strong)]">
            <tr>
              <th scope="col" className={TH}>{copy.colEvidence}</th>
              <th scope="col" className={TH}>{copy.colWeight}</th>
              <th scope="col" className={`${TH} hidden md:table-cell`}>{copy.colData}</th>
              <th scope="col" className={`${TH} hidden md:table-cell`}>{copy.colMeaning}</th>
            </tr>
          </thead>
          <tbody>
            {EVIDENCE_ORDER.map((level) => (
              <tr key={level} className="border-b border-[var(--rule)] align-top">
                <th scope="row" className="py-3 pr-4 text-left font-normal">
                  <span className="block font-serif text-[1.02rem] font-medium text-[var(--ink)] md:whitespace-nowrap">
                    {EVIDENCE_WORDS[locale][level]}
                  </span>
                  <span className="mt-1 block text-[0.82rem] leading-[1.45] text-[var(--ink-muted)] md:hidden">
                    {copy.evidence[level].meaning}
                  </span>
                </th>
                <td className="tabular whitespace-nowrap py-3 pr-4 text-[0.88rem] text-[var(--ink)]">
                  {weightText(CONSENSUS_WEIGHTS[level], locale)}
                  <code className={`${CODE} mt-1 block md:hidden`}>{level}</code>
                </td>
                <td className="hidden py-3 pr-4 md:table-cell">
                  <code className={CODE}>{level}</code>
                </td>
                <td className="hidden py-3 text-[0.84rem] leading-[1.48] text-[var(--ink-muted)] md:table-cell">
                  {copy.evidence[level].meaning}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mb-0 mt-4 max-w-[70ch] text-[0.82rem] leading-[1.5] text-[var(--ink-muted)]">
        {copy.dataNote}
      </p>

      {/* What sits outside the scale, who speaks, and what an answer is about. */}
      <div className="mt-9 grid grid-cols-1 gap-x-10 gap-y-7 md:grid-cols-2">
        {copy.notes.map((note) => (
          <div key={note.title} className="border-t border-[var(--rule-axis)] pt-3">
            <h4 className="m-0 font-serif text-[1.06rem] font-medium leading-[1.3] text-[var(--ink)]">
              {note.title}
            </h4>
            <p className="mb-0 mt-2 max-w-[60ch] text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">
              {note.body}
            </p>
          </div>
        ))}
        <div className="border-t border-[var(--rule-axis)] pt-3">
          <h4 className="m-0 font-serif text-[1.06rem] font-medium leading-[1.3] text-[var(--ink)]">
            {copy.whoTitle}
          </h4>
          <p className="mb-0 mt-2 text-[0.88rem] leading-[1.55] text-[var(--ink-muted)]">{copy.whoIntro}</p>
          <dl className="m-0 mt-2 space-y-1.5 text-[0.88rem] leading-[1.5]">
            {[
              [words.ownWords, copy.whoDirect],
              [words.programme, copy.whoProgramme],
              [words.reportedBy(placeholder), copy.whoReported],
            ].map(([label, text]) => (
              <div key={label}>
                <dt className="inline font-medium text-[var(--ink)]">{label}</dt>
                <dd className="m-0 inline text-[var(--ink-muted)]">
                  {locale === "fr" ? "\u202F: " : ": "}
                  {text}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      </div>
    </div>
  );
}
