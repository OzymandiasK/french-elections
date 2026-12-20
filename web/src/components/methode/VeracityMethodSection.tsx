"use client";

import { useMemo } from "react";
import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type { LightweightCandidate } from "./exporters";
import type { VeracitySummaryFile } from "@/lib/schemas";
import {
  buildSensitivityRows,
  formatHeadlineScore,
} from "@/lib/veracity-uncertainty";
import { formatNumber } from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { getVeracityMethodCopy } from "./veracity-copy";

interface VeracityMethodSectionProps {
  summary: VeracitySummaryFile;
  candidates: readonly LightweightCandidate[];
}

/**
 * Method section on score uncertainty: interval, separability, band-edge rule,
 * balanced score and the weight-sensitivity table.
 * Rows are in alphabetical order. They are never sorted by score.
 * In Mode Masqué, rows show "Candidat A" style labels and follow the letter order.
 */
export function VeracityMethodSection({
  summary,
  candidates,
}: VeracityMethodSectionProps) {
  const locale = useLocale() as AppLocale;
  const { masked } = useModeMasque();
  const { method, separability, sensitivity } = summary;

  const copy = getVeracityMethodCopy(locale, {
    resamples: method.bootstrap_resamples,
    ciLevel: method.ci_level,
    seed: method.seed,
    pairsSeparable: separability.pairs_separable,
    pairsTotal: separability.pairs_total,
    threshold: method.few_claims_threshold,
    margin: method.near_band_edge_margin,
  });

  const rows = useMemo(
    () =>
      buildSensitivityRows(
        summary.candidates.map((c) => c.candidate_id),
        candidates,
        masked,
        locale,
      ),
    [summary.candidates, candidates, masked, locale],
  );

  const markedLabels = rows
    .filter(
      (row) =>
        summary.candidates.find((c) => c.candidate_id === row.id)
          ?.near_band_edge,
    )
    .map((row) => row.label);

  const weightsText = (w: { high: number; moderate: number; contested: number }) =>
    [w.high, w.moderate, w.contested]
      .map((v) => formatNumber(v, locale, 2))
      .join(" / ");

  return (
    <section
      id="incertitude"
      aria-labelledby="veracity-uncertainty-heading"
      className="scroll-mt-16 border-b border-[var(--rule)] py-9"
      data-testid="veracity-method-section"
    >
      <div className="editorial-kicker">{copy.kicker}</div>
      <h2 id="veracity-uncertainty-heading" className="enquete-h2 mt-1.5">
        {copy.heading}
      </h2>
      <p className="mb-0 mt-2.5 max-w-[68ch] font-serif text-[0.98rem] leading-[1.55] text-[var(--ink-muted)]">
        {copy.lead}
      </p>

      <div className="mt-6 grid grid-cols-1 gap-x-10 gap-y-6 md:grid-cols-2">
        <div className="border-t border-[var(--rule-axis)] pt-3">
          <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
            {copy.intervalTitle}
          </h3>
          <p className="mb-0 mt-1.5 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.intervalBody}
          </p>
        </div>

        <div className="border-t border-[var(--rule-axis)] pt-3">
          <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
            {copy.separabilityTitle}
          </h3>
          <p
            className="mb-0 mt-1.5 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]"
            data-testid="veracity-separability"
          >
            {copy.separabilityBody}
          </p>
        </div>

        <div className="border-t border-[var(--rule-axis)] pt-3">
          <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
            {copy.fewClaimsTitle}
          </h3>
          <p className="mb-0 mt-1.5 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.fewClaimsBody}
          </p>
        </div>

        <div className="border-t border-[var(--rule-axis)] pt-3">
          <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
            {copy.bandsTitle}
          </h3>
          <p className="mb-0 mt-1.5 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.bandsBody}
          </p>
          <p
            className="mb-0 mt-2 text-[0.82rem] leading-[1.5] text-[var(--ink-muted)]"
            data-testid="veracity-marked-scores"
          >
            <span className="font-medium text-[var(--ink)]">
              {copy.markedLabel}
              {locale === "fr" ? "\u202F: " : ": "}
            </span>
            {markedLabels.length > 0 ? markedLabels.join(", ") : copy.markedNone}
          </p>
        </div>

        <div className="border-t border-[var(--rule-axis)] pt-3 md:col-span-2">
          <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
            {copy.balancedTitle}
          </h3>
          <p className="mb-0 mt-1.5 max-w-[68ch] text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
            {copy.balancedBody}
          </p>
        </div>
      </div>

      <div className="mt-8">
        <h3 className="m-0 font-serif text-[1.05rem] font-medium text-[var(--ink)]">
          {copy.sensitivityTitle}
        </h3>
        <p className="mb-0 mt-1.5 max-w-[68ch] text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
          {copy.sensitivityBody}
        </p>
        <p className="mb-2 mt-2 text-[0.76rem] italic text-[var(--ink-faint)] md:hidden">
          {copy.swipeHint}
        </p>
        <div className="mt-3 overflow-x-auto">
          <table
            className="w-full min-w-[760px] border-collapse text-left text-[0.83rem]"
            data-testid="veracity-sensitivity-table"
          >
            <caption className="sr-only">{copy.tableCaption}</caption>
            <thead>
              <tr className="border-b border-[var(--rule-axis)] align-bottom">
                <th scope="col" className="editorial-kicker py-2.5 pr-4 font-semibold">
                  {copy.candidateCol}
                </th>
                {sensitivity.schemes.map((scheme) => (
                  <th
                    key={scheme.id}
                    scope="col"
                    className="py-2.5 pr-4 align-bottom font-normal"
                  >
                    <div className="font-serif text-[0.86rem] font-medium text-[var(--ink)]">
                      {scheme.label[locale]}
                    </div>
                    <div className="tabular text-[0.7rem] text-[var(--ink-faint)]">
                      {weightsText(scheme.weights)}
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
              {rows.map((row) => (
                <tr key={row.id}>
                  <th
                    scope="row"
                    className="py-2 pr-4 font-normal text-[var(--ink)]"
                  >
                    {row.label}
                  </th>
                  {sensitivity.schemes.map((scheme) => {
                    const score = scheme.scores[row.id];
                    const rank = scheme.ranks[row.id];
                    return (
                      <td key={scheme.id} className="tabular py-2 pr-4">
                        {score == null ? (
                          "–"
                        ) : (
                          <>
                            <span className="text-[var(--ink)]">
                              {formatHeadlineScore(score, locale)}
                            </span>
                            {rank != null && (
                              <span className="ml-1 text-[0.74rem] text-[var(--ink-faint)]">
                                ({copy.rankWord} {rank})
                              </span>
                            )}
                          </>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-[var(--rule-axis)]">
                <th
                  scope="row"
                  className="py-2.5 pr-4 text-[0.78rem] font-medium text-[var(--ink-muted)]"
                >
                  {copy.spearmanRow} (ρ)
                </th>
                {sensitivity.schemes.map((scheme) => (
                  <td
                    key={scheme.id}
                    className="tabular py-2.5 pr-4 text-[var(--ink)]"
                  >
                    {scheme.spearman_vs_base == null
                      ? "–"
                      : formatNumber(scheme.spearman_vs_base, locale, 2)}
                  </td>
                ))}
              </tr>
            </tfoot>
          </table>
        </div>
        <p className="mb-0 mt-2 text-[0.74rem] text-[var(--ink-faint)]">
          {copy.weightsNote}
        </p>
      </div>
    </section>
  );
}
