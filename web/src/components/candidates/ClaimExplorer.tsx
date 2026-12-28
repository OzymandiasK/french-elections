"use client";

import { useMemo, useState, type ReactNode } from "react";
import type { AppLocale } from "@/i18n/routing";
import {
  CORE_DOMAINS,
  type ClaimSourceType,
  type ClaimType,
  type PolicyDomain,
} from "@/lib/schemas";
import type { StatementView } from "@/lib/statements";
import { StatementRow } from "@/components/statement";
import { CLAIM_LIST_COPY, tallySentences, tallyStatements } from "./copy";

interface ClaimExplorerProps {
  /** The statements of one candidate, made small with `rowStatement`. */
  statements: readonly StatementView[];
  locale: AppLocale;
}

const SOURCE_TYPES: readonly ClaimSourceType[] = [
  "official_program",
  "public_statement",
  "party_platform",
  "parliamentary_record",
];

const CLAIM_TYPES: readonly ClaimType[] = [
  "empirical_fact",
  "causal_policy",
  "fiscal_legal_feasibility",
  "normative_value",
];

type Choice<T extends string> = T | "all";

/** One menu inside the filter sentence. It reads as words, not as a form field. */
function Phrase<T extends string>({
  label,
  value,
  allLabel,
  options,
  onChange,
}: {
  label: string;
  value: Choice<T>;
  allLabel: string;
  options: readonly { value: T; label: string }[];
  onChange: (next: Choice<T>) => void;
}) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(event) => onChange(event.target.value as Choice<T>)}
      data-filtered={value === "all" ? "false" : "true"}
      className="lens-phrase max-w-full cursor-pointer appearance-none bg-transparent [field-sizing:content]"
    >
      <option value="all" className="bg-[var(--paper-elevated)] text-[var(--ink)]">
        {allLabel}
      </option>
      {options.map((option) => (
        <option
          key={option.value}
          value={option.value}
          className="bg-[var(--paper-elevated)] text-[var(--ink)]"
        >
          {option.label}
        </option>
      ))}
    </select>
  );
}

/**
 * The statements of one candidate. Each row links to the page of the statement, where
 * the full check lives. The list starts with the count of each answer, in words.
 */
export function ClaimExplorer({ statements, locale }: ClaimExplorerProps) {
  const copy = CLAIM_LIST_COPY[locale];
  const [type, setType] = useState<Choice<ClaimType>>("all");
  const [domain, setDomain] = useState<Choice<PolicyDomain>>("all");
  const [source, setSource] = useState<Choice<ClaimSourceType>>("all");

  // Each menu offers only the values that this candidate has.
  const menus = useMemo(() => {
    const has = <T,>(values: readonly T[], pick: (s: StatementView) => T) => {
      const present = new Set(statements.map(pick));
      return values.filter((value) => present.has(value));
    };
    return {
      types: has(CLAIM_TYPES, (s) => s.claimType),
      domains: has(CORE_DOMAINS, (s) => s.domain),
      sources: has(SOURCE_TYPES, (s) => s.sourceType),
    };
  }, [statements]);

  const shown = useMemo(
    () =>
      statements.filter(
        (s) =>
          (type === "all" || s.claimType === type) &&
          (domain === "all" || s.domain === domain) &&
          (source === "all" || s.sourceType === source),
      ),
    [statements, type, domain, source],
  );

  const [lead, ...more] = tallySentences(tallyStatements(shown), locale);
  const filtered = type !== "all" || domain !== "all" || source !== "all";

  let body: ReactNode;
  if (statements.length === 0) {
    body = <p className="m-0 font-serif text-[1rem] italic text-[var(--ink-muted)]">{copy.emptyCorpus}</p>;
  } else if (shown.length === 0) {
    body = (
      <p className="mt-6 font-serif text-[1rem] italic text-[var(--ink-muted)]">{copy.emptyFiltered}</p>
    );
  } else {
    body = (
      <ol className="m-0 mt-2 list-none p-0">
        {shown.map((s) => (
          <li key={s.slug}>
            <StatementRow statement={s} href={`/verifications/${s.slug}`} />
          </li>
        ))}
      </ol>
    );
  }

  return (
    <section id="affirmations" className="scroll-mt-16 border-b border-[var(--rule)] py-9">
      <div className="editorial-kicker mb-1.5">{copy.kicker}</div>
      <h2 className="enquete-h2 max-w-[40ch]">{copy.heading}</h2>

      {statements.length > 0 && (
        <>
          {/* The answer first: how many statements got each answer, in words. */}
          <p
            className="tabular mb-0 mt-4 max-w-[60ch] font-serif text-[1.18rem] leading-[1.45] text-[var(--ink)]"
            aria-live="polite"
          >
            {lead}
            {more.length > 0 && (
              <span className="text-[var(--ink-muted)]"> {more.join(" ")}</span>
            )}
          </p>

          {/* The three filters read as one sentence. */}
          <div className="lens-line mt-5 flex-wrap">
            <p className="m-0 flex flex-wrap items-baseline gap-x-2 gap-y-1 text-[0.92rem] text-[var(--ink-muted)]">
              <span>{copy.show}</span>
              <Phrase
                label={copy.menuType}
                value={type}
                allLabel={copy.typeAll}
                options={menus.types.map((v) => ({ value: v, label: copy.types[v] }))}
                onChange={setType}
              />
              <span>{copy.on}</span>
              <Phrase
                label={copy.menuDomain}
                value={domain}
                allLabel={copy.domainAll}
                options={menus.domains.map((v) => ({ value: v, label: copy.domains[v] }))}
                onChange={setDomain}
              />
              <Phrase
                label={copy.menuSource}
                value={source}
                allLabel={copy.sourceAll}
                options={menus.sources.map((v) => ({ value: v, label: copy.sources[v] }))}
                onChange={setSource}
              />
            </p>
            {filtered && (
              <button
                type="button"
                onClick={() => {
                  setType("all");
                  setDomain("all");
                  setSource("all");
                }}
                className="editorial-link text-[0.86rem]"
              >
                {copy.reset}
              </button>
            )}
          </div>
        </>
      )}

      {body}
    </section>
  );
}
