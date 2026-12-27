"use client";

import { useMemo } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { CandidateStatus, SupportTier } from "@/lib/schemas";
import { ANSWERS } from "@/lib/verdict";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { CandidatePortrait } from "@/components/layout/CandidatePortrait";
import { CANDIDATES_INDEX_COPY, TIER_ORDER } from "./candidates-index-copy";

/** One active candidate, ready for the index. The server builds it. */
export interface CandidateIndexEntry {
  id: string;
  name: string;
  party: string;
  letter: string;
  /** Last name without "de", for the alphabetical order. */
  sortKey: string;
  portraitUrl: string;
  sealUrl: string;
  ringColor: string;
  ringColorDark: string;
  checked: number;
  /** Statements with one of the five answers. */
  answered: number;
  tiers: Record<SupportTier, number>;
  quoted: number;
}

export type OtherStatus = Exclude<CandidateStatus, "active">;

/** A person tested in polls who is not in the active list. */
export interface OtherCandidateEntry {
  id: string;
  name: string;
  sortKey: string;
  status: OtherStatus;
}

interface CandidatesIndexViewProps {
  locale: AppLocale;
  candidates: readonly CandidateIndexEntry[];
  others: readonly OtherCandidateEntry[];
}

const byKey = (a: { sortKey: string }, b: { sortKey: string }) =>
  a.sortKey.localeCompare(b.sortKey, "fr", { sensitivity: "base" });

/** A quiet row of strokes: one stroke for each statement. */
function Strokes({ count }: { count: number }) {
  return (
    <span aria-hidden="true" className="mt-1.5 flex h-[10px] gap-[3px]">
      {Array.from({ length: count }, (_, i) => (
        <span key={i} className="block h-full w-[2px] bg-[var(--ink-muted)]" />
      ))}
    </span>
  );
}

export function CandidatesIndexView({
  locale,
  candidates,
  others,
}: CandidatesIndexViewProps) {
  const copy = CANDIDATES_INDEX_COPY[locale];
  const answers = ANSWERS[locale];
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();

  // In masked mode the alphabetical order would give the names away.
  const rows = useMemo(
    () =>
      [...candidates].sort(
        masked ? (a, b) => a.letter.localeCompare(b.letter) : byKey,
      ),
    [candidates, masked],
  );
  // Group the other people: withdrawn first, then those tested in polls only.
  const otherGroups = useMemo(() => {
    const order: OtherStatus[] = ["withdrawn", "below_threshold", "non_qualified"];
    return order
      .map((status) => [status, others.filter((o) => o.status === status).sort(byKey)] as const)
      .filter(([, people]) => people.length > 0);
  }, [others]);

  return (
    <div>
      <header className="pb-6">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{copy.rubrique}</span>
          </div>
        </div>
        <h1 className="enquete-h1 max-w-[22ch]">
          {copy.headline(candidates.length)}
        </h1>
        <p className="enquete-chapo">{copy.chapo}</p>
      </header>

      <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2 border-b border-[var(--rule-strong)] pb-2.5">
        <span className="editorial-kicker">
          {masked ? copy.orderMasked : copy.orderAlpha}
        </span>
        <Link href="/comparer" className="editorial-link text-[0.88rem]">
          {copy.compare}
        </Link>
      </div>

      {/* Column heads, once, on wide screens. Narrow screens label each row. */}
      <div
        aria-hidden="true"
        className="hidden border-b border-[var(--rule)] py-2.5 lg:grid lg:grid-cols-[56px_minmax(0,1.25fr)_minmax(0,1fr)_repeat(5,76px)_64px] lg:items-end lg:gap-x-5"
      >
        <span className="col-span-3" />
        <span className="col-span-5 mb-1 font-serif text-[0.9rem] italic text-[var(--ink-muted)]">
          {copy.answersHeading}
        </span>
        <span />
        <span className="col-span-3" />
        {TIER_ORDER.map((tier) => (
          <span key={tier} className="editorial-kicker leading-tight">
            {answers[tier]}
          </span>
        ))}
        <span />
      </div>

      <ol className="m-0 list-none p-0">
        {rows.map((c) => {
          const label = masked ? tMask("candidateCode", { letter: c.letter }) : c.name;
          return (
            <li
              key={c.id}
              className={`group relative grid grid-cols-[48px_minmax(0,1fr)_auto] items-center gap-x-4 gap-y-3 border-b border-[var(--rule)] py-4 lg:grid-cols-[56px_minmax(0,1.25fr)_minmax(0,1fr)_repeat(5,76px)_64px] lg:gap-x-5 ${
                masked ? "" : "transition-colors duration-150 hover:bg-[var(--hover-surface)]"
              }`}
            >
              <CandidatePortrait
                candidateName={c.name}
                maskedLetter={c.letter}
                portraitPlateUrl={c.portraitUrl}
                blindSealUrl={c.sealUrl}
                ringColor={c.ringColor}
                ringColorDark={c.ringColorDark}
                size={48}
              />

              <div className="min-w-0">
                {masked ? (
                  <span className="block font-serif text-[1.16rem] font-medium text-[var(--ink)]">
                    {label}
                  </span>
                ) : (
                  // The link covers the whole row, so the row is one target.
                  <Link
                    href={`/candidats/${c.id}`}
                    className="block font-serif text-[1.16rem] font-medium text-[var(--ink)] no-underline decoration-[var(--ochre)] underline-offset-4 after:absolute after:inset-0 group-hover:underline"
                  >
                    {label}
                  </Link>
                )}
                <span className="block text-[0.82rem] text-[var(--ink-muted)] lg:truncate">
                  {masked ? tMask("partyMasked") : c.party}
                </span>
              </div>

              <span
                aria-hidden="true"
                className="text-[0.82rem] text-[var(--accent)] lg:order-last lg:text-right"
              >
                {masked ? "" : copy.dossier}
              </span>

              <p className="col-span-3 m-0 text-[0.86rem] leading-snug text-[var(--ink-muted)] lg:col-span-1">
                <span className="tabular text-[var(--ink)]">{copy.checked(c.checked)}</span>
                <span className="block text-[0.8rem] text-[var(--ink-faint)]">
                  {copy.answered(c.answered)} · {copy.quoted(c.quoted)}
                </span>
              </p>

              <dl className="col-span-3 m-0 grid grid-cols-5 gap-x-2 lg:contents">
                {TIER_ORDER.map((tier) => (
                  <div key={tier} className="min-w-0">
                    <dt className="sr-only">{answers[tier]}</dt>
                    <span
                      aria-hidden="true"
                      className="editorial-kicker flex min-h-[2.2em] items-end leading-[1.1] lg:hidden"
                    >
                      {answers[tier]}
                    </span>
                    <dd
                      className={`tabular m-0 font-serif text-[1.12rem] leading-none ${
                        c.tiers[tier] === 0 ? "text-[var(--ink-faint)]" : "text-[var(--ink)]"
                      } mt-1 lg:mt-0`}
                    >
                      {c.tiers[tier]}
                      <Strokes count={c.tiers[tier]} />
                    </dd>
                  </div>
                ))}
              </dl>
            </li>
          );
        })}
      </ol>

      {/* People outside the active list, by group. Hidden in masked mode: names are the content. */}
      {!masked && otherGroups.length > 0 && (
        <div className="mt-8 max-w-[90ch] space-y-1.5 text-[0.84rem] leading-relaxed text-[var(--ink-muted)]">
          {otherGroups.map(([status, people]) => (
            <p key={status} className="m-0">
              <span className="text-[var(--ink)]">{copy.otherGroups[status]}</span>{" "}
              {people.map((o, i) => (
                <span key={o.id}>
                  <Link href={`/candidats/${o.id}`} className="editorial-link">
                    {o.name}
                  </Link>
                  {i < people.length - 1 ? ", " : "."}
                </span>
              ))}
            </p>
          ))}
        </div>
      )}
    </div>
  );
}
