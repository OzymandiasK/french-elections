"use client";

import { useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { ClaimType, PolicyDomain } from "@/lib/schemas";
import { LIST_COPY } from "./copy";
import type { AnswerKey, Filters } from "./filters";
import styles from "./verifications.module.css";

export interface CandidateOption {
  id: string;
  name: string;
}

interface FilterSentenceProps {
  locale: AppLocale;
  filters: Filters;
  masked: boolean;
  answers: readonly AnswerKey[];
  domains: readonly PolicyDomain[];
  types: readonly ClaimType[];
  candidates: readonly CandidateOption[];
  onChange: (next: Filters) => void;
}

interface PickProps {
  label: string;
  value: string;
  allLabel: string;
  options: readonly { value: string; label: string }[];
  onChange: (value: string) => void;
}

/** One menu inside the sentence. The empty value means "all". */
function Pick({ label, value, allLabel, options, onChange }: PickProps) {
  return (
    <label className={styles.pick}>
      <span className="sr-only">{label}</span>
      <select
        className={styles.select}
        value={value}
        data-filtered={value !== "" ? "true" : "false"}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">{allLabel}</option>
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <svg className={styles.caret} viewBox="0 0 10 10" aria-hidden="true">
        <path d="M1.5 3.5 5 7l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" />
      </svg>
    </label>
  );
}

/**
 * The filters as one sentence: "Montrer [les « Non »] sur [Santé], pour [X], parmi [les faits]."
 * In masked mode the part about the candidate does not exist.
 */
export function FilterSentence({
  locale,
  filters,
  masked,
  answers,
  domains,
  types,
  candidates,
  onChange,
}: FilterSentenceProps) {
  const copy = LIST_COPY[locale];
  const tDomains = useTranslations("domains");

  return (
    <p className={styles.sentence}>
      {copy.show}{" "}
      <Pick
        label={copy.labelAnswer}
        value={filters.reponse ?? ""}
        allLabel={copy.allAnswers}
        options={answers.map((key) => ({ value: key, label: copy.answerWords[key] }))}
        onChange={(value) => onChange({ ...filters, reponse: (value || null) as AnswerKey | null })}
      />{" "}
      {copy.on}{" "}
      <Pick
        label={copy.labelSubject}
        value={filters.sujet ?? ""}
        allLabel={copy.allSubjects}
        options={domains.map((d) => ({ value: d, label: tDomains(d) }))}
        onChange={(value) => onChange({ ...filters, sujet: (value || null) as PolicyDomain | null })}
      />
      {!masked && (
        <>
          , {copy.forWho}{" "}
          <Pick
            label={copy.labelCandidate}
            value={filters.candidat ?? ""}
            allLabel={copy.allCandidates}
            options={candidates.map((c) => ({ value: c.id, label: c.name }))}
            onChange={(value) => onChange({ ...filters, candidat: value || null })}
          />
        </>
      )}
      , {copy.among}{" "}
      <Pick
        label={copy.labelType}
        value={filters.type ?? ""}
        allLabel={copy.allTypes}
        options={types.map((t) => ({ value: t, label: copy.typeWords[t] }))}
        onChange={(value) => onChange({ ...filters, type: (value || null) as ClaimType | null })}
      />
      .
    </p>
  );
}
