"use client";

import { useMemo, useState } from "react";
import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { Poll, PortraitManifestCredit } from "@/lib/schemas";
import { formatEditorialDate, formatNumber, formatPercent } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { getMethodeCopy } from "./copy";

interface RegistriesSectionProps {
  polls: readonly Poll[];
  portraitCredits: readonly PortraitManifestCredit[];
}

interface InstituteSummary {
  pollster: string;
  totalHypotheses: number;
  primaryCount: number;
  minSample: number;
  maxSample: number;
  minMoe: number;
  maxMoe: number;
  earliestStart: string;
  latestEnd: string;
  methods: string[];
  commissioners: string[];
}

/**
 * Full Loi du 19 juillet 1977 Poll Registry (8 certified institutes + expandable
 * 74-hypothesis ledger) and Complete 27-Portrait Wikimedia Commons Attribution Registry.
 */
export function RegistriesSection({
  polls,
  portraitCredits,
}: RegistriesSectionProps) {
  const locale = useLocale() as AppLocale;
  const { masked, setMasked } = useModeMasque();
  const copy = getMethodeCopy(locale);

  const [showFullPollLedger, setShowFullPollLedger] = useState(false);

  const instituteSummaries = useMemo<InstituteSummary[]>(() => {
    const byInst = new Map<
      string,
      {
        total: number;
        primary: number;
        samples: number[];
        moes: number[];
        earliest: string;
        latest: string;
        methods: Set<string>;
        commissioners: Set<string>;
      }
    >();

    for (const poll of polls) {
      const existing = byInst.get(poll.pollster) ?? {
        total: 0,
        primary: 0,
        samples: [],
        moes: [],
        earliest: poll.fieldwork_start,
        latest: poll.fieldwork_end,
        methods: new Set<string>(),
        commissioners: new Set<string>(),
      };
      existing.total += 1;
      if (poll.is_primary_hypothesis) existing.primary += 1;
      existing.samples.push(poll.sample_size);
      existing.moes.push(poll.margin_of_error);
      if (poll.fieldwork_start < existing.earliest) {
        existing.earliest = poll.fieldwork_start;
      }
      if (poll.fieldwork_end > existing.latest) {
        existing.latest = poll.fieldwork_end;
      }
      existing.methods.add(poll.sampling_method);
      existing.commissioners.add(poll.commissioner);
      byInst.set(poll.pollster, existing);
    }

    return Array.from(byInst.entries())
      .map(([pollster, data]) => ({
        pollster,
        totalHypotheses: data.total,
        primaryCount: data.primary,
        minSample: Math.min(...data.samples),
        maxSample: Math.max(...data.samples),
        minMoe: Math.min(...data.moes),
        maxMoe: Math.max(...data.moes),
        earliestStart: data.earliest,
        latestEnd: data.latest,
        methods: Array.from(data.methods),
        commissioners: Array.from(data.commissioners).sort((a, b) =>
          a.localeCompare(b, "fr"),
        ),
      }))
      .sort((a, b) => b.totalHypotheses - a.totalHypotheses);
  }, [polls]);

  const sortedPolls = useMemo(
    () =>
      [...polls].sort((a, b) => {
        const dateCmp = b.fieldwork_end.localeCompare(a.fieldwork_end);
        if (dateCmp !== 0) return dateCmp;
        return a.id.localeCompare(b.id);
      }),
    [polls],
  );

  return (
    <section
      id="registres"
      aria-labelledby="registries-heading"
      className="scroll-mt-16 py-9"
    >
      <div className="mb-8">
        <h2 id="registries-heading" className="enquete-h2">
          {copy.registriesHeading}
        </h2>
        <p className="mb-0 mt-2 max-w-[68ch] font-serif text-[0.98rem] leading-[1.52] text-[var(--ink-muted)]">
          {copy.registriesLead}
        </p>
      </div>

      {/* 1. Loi du 19 juillet 1977 Certified Pollster Registry */}
      <div id="registre-sondages" className="border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.pollRegistryKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] text-[var(--ink)]">
          {copy.pollRegistryTitle} ({instituteSummaries.length})
        </h3>
        <p className="mb-5 mt-2 max-w-[68ch] text-[0.87rem] leading-[1.54] text-[var(--ink-muted)]">
          {copy.pollRegistryIntro}
        </p>

        <p className="mb-1.5 mt-0 text-[0.73rem] italic text-[var(--ink-faint)] sm:hidden">
          {locale === "fr"
            ? "Faites glisser horizontalement pour voir toutes les colonnes →"
            : "Swipe horizontally to view all columns →"}
        </p>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[740px] border-collapse text-left text-[0.83rem]">
            <thead>
              <tr className="border-b border-[var(--rule-axis)]">
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColInstitute}
                </th>
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColWaves}
                </th>
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColPeriod}
                </th>
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColSample}
                </th>
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColMoe}
                </th>
                <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.pollColMethod}
                </th>
                <th className="editorial-kicker py-2.5 font-semibold">
                  {copy.pollColCommissioners}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
              {instituteSummaries.map((inst) => (
                <tr key={inst.pollster} className="align-top">
                  <td className="py-3 pr-4 font-serif text-[0.94rem] font-medium text-[var(--ink)]">
                    {inst.pollster}
                  </td>
                  <td className="tabular py-3 pr-4 text-[var(--ink)]">
                    {inst.totalHypotheses}{" "}
                    <span className="text-[var(--ink-faint)]">
                      ({inst.primaryCount})
                    </span>
                  </td>
                  <td className="tabular py-3 pr-4 text-[var(--ink-muted)]">
                    {inst.earliestStart.slice(0, 7)} → {inst.latestEnd.slice(0, 7)}
                  </td>
                  <td className="tabular py-3 pr-4 text-[var(--ink-muted)]">
                    {inst.minSample === inst.maxSample
                      ? formatNumber(inst.minSample, locale, 0)
                      : `${formatNumber(inst.minSample, locale, 0)}–${formatNumber(inst.maxSample, locale, 0)}`}
                  </td>
                  <td className="tabular py-3 pr-4 text-[var(--ink-muted)]">
                    {inst.minMoe === inst.maxMoe
                      ? `±${formatPercent(inst.minMoe, locale, 1)}`
                      : `±${formatNumber(inst.minMoe, locale, 1)}–${formatPercent(inst.maxMoe, locale, 1)}`}
                  </td>
                  <td className="py-3 pr-4 text-[var(--ink-muted)]">
                    {inst.methods.join(" · ")}
                  </td>
                  <td className="py-3 text-[var(--ink-muted)]">
                    {inst.commissioners.join(" · ")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Expandable 74-Hypothesis Full Poll Ledger */}
        <div className="mt-4">
          <button
            type="button"
            onClick={() => setShowFullPollLedger((v) => !v)}
            aria-expanded={showFullPollLedger}
            className="editorial-link text-[0.84rem]"
          >
            {showFullPollLedger
              ? copy.pollLedgerToggleHide
              : copy.pollLedgerToggleShow(polls.length)}
          </button>

          {showFullPollLedger && (
            <div className="mt-4">
              <p className="mb-1.5 mt-0 text-[0.73rem] italic text-[var(--ink-faint)] sm:hidden">
                {locale === "fr"
                  ? "Faites glisser horizontalement pour voir toutes les colonnes →"
                  : "Swipe horizontally to view all columns →"}
              </p>
              <div className="overflow-x-auto">
                <table className="w-full min-w-[740px] border-collapse text-left text-[0.8rem]">
                <thead>
                  <tr className="border-b border-[var(--rule-axis)]">
                    <th className="editorial-kicker py-2 pr-3 font-semibold">
                      {copy.pollLedgerColDate}
                    </th>
                    <th className="editorial-kicker py-2 pr-3 font-semibold">
                      {copy.pollLedgerColPollster}
                    </th>
                    <th className="editorial-kicker py-2 pr-3 font-semibold">
                      {copy.pollLedgerColCommissioner}
                    </th>
                    <th className="editorial-kicker py-2 pr-3 font-semibold">
                      {copy.pollLedgerColSample}
                    </th>
                    <th className="editorial-kicker py-2 pr-3 font-semibold">
                      {copy.pollLedgerColHypothesis}
                    </th>
                    <th className="editorial-kicker py-2 font-semibold">
                      {copy.portraitColSource}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
                  {sortedPolls.map((poll) => (
                    <tr key={poll.id} className="align-top">
                      <td className="tabular whitespace-nowrap py-2 pr-3 text-[var(--ink)]">
                        {formatEditorialDate(poll.fieldwork_end, locale)}
                      </td>
                      <td className="whitespace-nowrap py-2 pr-3 font-medium text-[var(--ink)]">
                        {poll.pollster}
                      </td>
                      <td className="py-2 pr-3 text-[var(--ink-muted)]">
                        {poll.commissioner}
                      </td>
                      <td className="tabular whitespace-nowrap py-2 pr-3 text-[var(--ink-muted)]">
                        n = {formatNumber(poll.sample_size, locale, 0)} (±
                        {formatPercent(poll.margin_of_error, locale, 1)})
                      </td>
                      <td className="py-2 pr-3 text-[var(--ink-muted)]">
                        <span className="mr-2 font-serif italic text-[var(--ink)]">
                          {poll.is_primary_hypothesis
                            ? copy.pollLedgerPrimaryTag
                            : copy.pollLedgerAltTag}
                        </span>
                        {masked ? (
                          <span className="italic text-[var(--ink-faint)]">
                            {copy.pollLedgerMaskedHypothesis}
                          </span>
                        ) : (
                          <span>{poll.hypothesis_label}</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap py-2">
                        <a
                          href={poll.source_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {copy.pollSourceLink}
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* 2. Complete 27-Portrait Wikimedia Commons Attribution Registry */}
      <div id="credits" className="scroll-mt-16 mt-10 border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.portraitRegistryKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] text-[var(--ink)]">
          {copy.portraitRegistryTitle} ({portraitCredits.length})
        </h3>
        <p className="mb-5 mt-2 max-w-[68ch] text-[0.87rem] leading-[1.54] text-[var(--ink-muted)]">
          {copy.portraitRegistryIntro}
        </p>

        {masked ? (
          <div className="border-y border-[var(--rule)] py-5">
            <p className="m-0 font-serif text-[0.94rem] italic text-[var(--ink-muted)]">
              {copy.portraitMaskedNotice}
            </p>
            <button
              type="button"
              onClick={() => setMasked(false)}
              className="editorial-link mt-2 text-[0.84rem]"
            >
              {copy.portraitUnmaskCta}
            </button>
          </div>
        ) : (
          <div>
            <p className="mb-1.5 mt-0 text-[0.73rem] italic text-[var(--ink-faint)] sm:hidden">
              {locale === "fr"
                ? "Faites glisser horizontalement pour voir toutes les colonnes →"
                : "Swipe horizontally to view all columns →"}
            </p>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] border-collapse text-left text-[0.82rem]">
              <thead>
                <tr className="border-b border-[var(--rule-axis)]">
                  <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                    {copy.portraitColCandidate}
                  </th>
                  <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                    {copy.portraitColAuthor}
                  </th>
                  <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                    {copy.portraitColLicense}
                  </th>
                  <th className="editorial-kicker py-2.5 pr-4 font-semibold">
                    {copy.portraitColSource}
                  </th>
                  <th className="editorial-kicker py-2.5 font-semibold">
                    {copy.portraitColDigest}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
                {portraitCredits.map((credit) => (
                  <tr key={credit.candidate_id} className="align-top">
                    <td className="py-2.5 pr-4 font-serif text-[0.92rem] font-medium text-[var(--ink)]">
                      {credit.name}
                    </td>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {credit.author}
                    </td>
                    <td className="py-2.5 pr-4 text-[var(--ink-muted)]">
                      {credit.license_url ? (
                        <a
                          href={credit.license_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {credit.license}
                        </a>
                      ) : (
                        credit.license
                      )}
                    </td>
                    <td className="py-2.5 pr-4">
                      <a
                        href={credit.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="editorial-link"
                      >
                        {copy.portraitSourceLink}
                      </a>
                    </td>
                    <td className="tabular py-2.5 font-mono text-[0.74rem] text-[var(--ink-faint)]">
                      {credit.sha256.slice(0, 12)}…
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
