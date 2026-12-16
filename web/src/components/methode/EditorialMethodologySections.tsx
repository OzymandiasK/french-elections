"use client";

import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { getMethodeCopy } from "./copy";

/**
 * Readable Editorial Methodology Sections in locked Edition I — L’Enquête grammar:
 * warm broadsheet open paper, generous measure, crisp 1px hairlines, zero card soup.
 */
export function EditorialMethodologySections() {
  const locale = useLocale() as AppLocale;
  const copy = getMethodeCopy(locale);

  return (
    <section
      id="protocole"
      aria-labelledby="editorial-methodology-heading"
      className="scroll-mt-16 border-b border-[var(--rule)] py-9"
    >
      <div className="mb-8">
        <h2 id="editorial-methodology-heading" className="enquete-h2">
          {copy.editorialHeading}
        </h2>
        <p className="mb-0 mt-2.5 max-w-[68ch] font-serif text-[0.98rem] leading-[1.55] text-[var(--ink-muted)]">
          {copy.editorialLead}
        </p>
      </div>

      {/* 1. Four-Type Claim Taxonomy */}
      <div className="border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.taxonomyKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
          {copy.taxonomyTitle}
        </h3>
        <p className="mb-6 mt-2 max-w-[66ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
          {copy.taxonomyIntro}
        </p>

        <div className="grid grid-cols-1 gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
          {copy.taxonomyTypes.map((item, idx) => {
            const isNormative = idx === 3;
            return (
              <div
                key={item.code}
                className={
                  isNormative
                    ? "border-t-[2px] border-[var(--ochre)] pt-3"
                    : "border-t border-[var(--rule-axis)] pt-3"
                }
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span className="editorial-kicker text-[var(--ink-faint)]">
                    {item.code}
                  </span>
                  <span
                    className={
                      isNormative
                        ? "font-serif text-[0.78rem] italic text-[var(--ink)]"
                        : "font-serif text-[0.78rem] italic text-[var(--accent)]"
                    }
                  >
                    {item.scope}
                  </span>
                </div>
                <h4 className="mb-0 mt-1.5 font-serif text-[1.08rem] font-medium leading-[1.28] text-[var(--ink)]">
                  {item.label}
                </h4>
                <p className="mb-0 mt-2 text-[0.86rem] leading-[1.55] text-[var(--ink-muted)]">
                  {item.description}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* 2. Orthogonal 2D Rubric & Veracity Formula */}
      <div className="mt-9 border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.rubricKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
          {copy.rubricTitle}
        </h3>
        <p className="mb-6 mt-2 max-w-[66ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
          {copy.rubricIntro}
        </p>

        <div className="grid grid-cols-1 gap-x-12 gap-y-8 lg:grid-cols-2">
          {/* Dimension A */}
          <div>
            <h4 className="mb-3 border-b border-[var(--rule-axis)] pb-2 font-serif text-[1.04rem] font-medium text-[var(--ink)]">
              {copy.dimATitle}
            </h4>
            <div className="divide-y divide-[var(--rule)]">
              {copy.dimATiers.map((tier, idx) => {
                const barWidth = 20 + idx * 20;
                const inkTone =
                  idx === 0
                    ? "var(--spectrum-far-left)"
                    : idx === 1
                      ? "var(--spectrum-left)"
                      : idx === 2
                        ? "var(--ochre)"
                        : idx === 3
                          ? "var(--cons-mod)"
                          : "var(--accent)";
                return (
                  <div
                    key={tier.range}
                    className="grid grid-cols-[56px_minmax(0,1fr)] gap-4 py-2.5"
                  >
                    <div className="pt-0.5">
                      <span className="tabular font-sans text-[0.82rem] font-medium text-[var(--ink)]">
                        {tier.range}
                      </span>
                      <div className="mt-1.5 h-[3px] w-full bg-[var(--chart-rail)]">
                        <div
                          className="h-full"
                          style={{
                            width: `${barWidth}%`,
                            backgroundColor: inkTone,
                          }}
                        />
                      </div>
                    </div>
                    <div>
                      <div className="font-serif text-[0.95rem] font-medium text-[var(--ink)]">
                        {tier.label}
                      </div>
                      <p className="mb-0 mt-0.5 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                        {tier.note}
                      </p>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Dimension B */}
          <div>
            <h4 className="mb-3 border-b border-[var(--rule-axis)] pb-2 font-serif text-[1.04rem] font-medium text-[var(--ink)]">
              {copy.dimBTitle}
            </h4>
            <div className="divide-y divide-[var(--rule)]">
              {copy.dimBLevels.map((lvl) => (
                <div
                  key={lvl.level}
                  className="grid grid-cols-[120px_minmax(0,1fr)] gap-4 py-3"
                >
                  <div className="flex items-start gap-2 pt-0.5">
                    <span
                      className="mt-1.5 inline-block h-2.5 w-2.5 shrink-0"
                      style={{ backgroundColor: lvl.colorVar }}
                      aria-hidden="true"
                    />
                    <span className="tabular text-[0.82rem] font-medium text-[var(--ink)]">
                      {lvl.weight}
                    </span>
                  </div>
                  <div>
                    <div className="font-serif text-[0.95rem] font-medium text-[var(--ink)]">
                      {lvl.level}
                    </div>
                    <p className="mb-0 mt-0.5 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                      {lvl.note}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Public Mathematical Equations Block (Open Recessed Paper Band) */}
        <div className="mt-7 grid grid-cols-1 gap-8 border-y border-[var(--rule)] bg-[var(--paper-recessed)] px-5 py-5 lg:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
          <div className="border-l-2 border-[var(--accent)] pl-4">
            <div className="editorial-kicker text-[var(--ink)]">
              {copy.formulaHeading}
            </div>
            <div
              className="tabular mt-3 flex flex-wrap items-center gap-2 font-serif text-[1.15rem] text-[var(--ink)]"
              role="math"
              aria-label={
                locale === "fr"
                  ? "Véracité du candidat k sur le filtre F égale la somme pondérée de w indice c i multiplié par S indice i, divisée par la somme des poids w indice c i"
                  : "Veracity of candidate k on filter F equals the sum of weight w c i times empirical support S i divided by the sum of weights w c i"
              }
            >
              <span className="italic">
                {locale === "fr" ? "Véracité" : "Veracity"}
                <sub className="text-[0.72em] not-italic">k</sub>
                (F)
              </span>
              <span>=</span>
              <span className="inline-flex flex-col items-center leading-tight">
                <span className="border-b border-[var(--ink)] px-2 pb-0.5">
                  ∑<sub className="text-[0.68em]">i ∈ F</sub> w
                  <sub className="text-[0.68em]">cᵢ</sub> · S
                  <sub className="text-[0.68em]">i</sub>
                </span>
                <span className="px-2 pt-0.5">
                  ∑<sub className="text-[0.68em]">i ∈ F</sub> w
                  <sub className="text-[0.68em]">cᵢ</sub>
                </span>
              </span>
            </div>
            <p className="mb-0 mt-3 max-w-[58ch] text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
              {copy.formulaCaption}
            </p>
          </div>

          <div className="border-l-2 border-[var(--ochre)] pl-4">
            <div className="editorial-kicker text-[var(--ink)]">
              {copy.compassMathHeading}
            </div>
            <div
              className="tabular mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 font-serif text-[1.04rem] text-[var(--ink)]"
              role="math"
              aria-label={
                locale === "fr"
                  ? "Proximité pondérée L1 entre répondant u et candidat k égale cent multiplié par un moins la somme des priorités multipliées par la valeur absolue de l’écart entre u et c, divisée par deux fois la somme des priorités"
                  : "Weighted L1 match between user u and candidate k equals 100 times 1 minus sum of priority weights times absolute stance difference divided by 2 times sum of priority weights"
              }
            >
              <span className="italic">
                {locale === "fr" ? "Proximité" : "Match"}(u, k) = 100 ×
              </span>
              <span className="inline-flex items-center gap-1">
                <span>(1 −</span>
                <span className="inline-flex flex-col items-center leading-tight text-[0.92rem]">
                  <span className="border-b border-[var(--ink)] px-1.5 pb-0.5">
                    ∑ p<sub className="text-[0.68em]">j</sub> · |u
                    <sub className="text-[0.68em]">j</sub> − c
                    <sub className="text-[0.68em]">k,j</sub>|
                  </span>
                  <span className="px-1.5 pt-0.5">
                    2 ∑ p<sub className="text-[0.68em]">j</sub>
                  </span>
                </span>
                <span>)</span>
              </span>
            </div>
            <p className="mb-0 mt-3 max-w-[58ch] text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
              {copy.compassMathBody}
            </p>
          </div>
        </div>
      </div>

      {/* 3. Four-Tier Evidence Pyramid */}
      <div className="mt-9 border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.pyramidKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
          {copy.pyramidTitle}
        </h3>
        <p className="mb-5 mt-2 max-w-[66ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
          {copy.pyramidIntro}
        </p>

        <div className="divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
          {copy.pyramidTiers.map((tierItem) => {
            const widthPct = 100 - (tierItem.tier - 1) * 22;
            const accentColor =
              tierItem.tier === 1
                ? "var(--accent)"
                : tierItem.tier === 2
                  ? "var(--cons-mod)"
                  : tierItem.tier === 3
                    ? "var(--ink-muted)"
                    : "var(--ochre)";
            return (
              <div
                key={tierItem.tier}
                className="grid grid-cols-1 gap-3 py-3.5 md:grid-cols-[minmax(0,1.05fr)_minmax(0,1.35fr)_minmax(0,1fr)] md:gap-8"
              >
                <div>
                  <div className="font-serif text-[0.98rem] font-medium text-[var(--ink)]">
                    {tierItem.label}
                  </div>
                  <div className="mt-2 h-[3px] w-full max-w-[180px] bg-[var(--chart-rail)]">
                    <div
                      className="h-full"
                      style={{
                        width: `${widthPct}%`,
                        backgroundColor: accentColor,
                      }}
                    />
                  </div>
                </div>
                <p className="m-0 text-[0.85rem] leading-[1.52] text-[var(--ink-muted)]">
                  {tierItem.examples}
                </p>
                <p className="m-0 font-serif text-[0.85rem] italic leading-[1.48] text-[var(--ink)]">
                  {tierItem.rule}
                </p>
              </div>
            );
          })}
        </div>
      </div>

      {/* 4. Blinded Adversarial Cross-Model Protocol */}
      <div className="mt-9 border-t border-[var(--rule)] pt-7">
        <div className="editorial-kicker">{copy.protocolKicker}</div>
        <h3 className="mt-1.5 font-serif text-[1.32rem] font-normal leading-[1.2] tracking-[-0.015em] text-[var(--ink)]">
          {copy.protocolTitle}
        </h3>
        <p className="mb-6 mt-2 max-w-[66ch] text-[0.9rem] leading-[1.58] text-[var(--ink-muted)]">
          {copy.protocolIntro}
        </p>

        <ol className="m-0 grid list-none grid-cols-1 gap-x-7 gap-y-6 p-0 sm:grid-cols-2 lg:grid-cols-5">
          {copy.protocolStages.map((stage, idx) => (
            <li
              key={stage.stage}
              className={
                idx === 2
                  ? "border-t-[2px] border-[var(--accent)] pt-3"
                  : "border-t border-[var(--rule-axis)] pt-3"
              }
            >
              <div className="editorial-kicker text-[var(--accent)]">
                {stage.stage}
              </div>
              <h4 className="mb-0 mt-1 font-serif text-[1.02rem] font-medium leading-[1.28] text-[var(--ink)]">
                {stage.title}
              </h4>
              <p className="mb-0 mt-2 text-[0.84rem] leading-[1.54] text-[var(--ink-muted)]">
                {stage.body}
              </p>
            </li>
          ))}
        </ol>
      </div>

      {/* 5 & 6. Polling Compliance (Law 1977) & CNIL / GDPR Art. 9 */}
      <div className="mt-9 grid grid-cols-1 gap-x-12 gap-y-8 border-t border-[var(--rule)] pt-7 lg:grid-cols-2">
        <div>
          <div className="editorial-kicker">{copy.pollingKicker}</div>
          <h3 className="mt-1.5 font-serif text-[1.24rem] font-normal leading-[1.2] text-[var(--ink)]">
            {copy.pollingTitle}
          </h3>
          <dl className="mb-0 mt-4 divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {copy.pollingRules.map((row) => (
              <div
                key={row.label}
                className="grid grid-cols-1 gap-1 py-2.5 sm:grid-cols-[170px_minmax(0,1fr)] sm:gap-4"
              >
                <dt className="text-[0.8rem] font-medium text-[var(--ink)]">
                  {row.label}
                </dt>
                <dd className="m-0 text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mb-0 mt-3 border-l-2 border-[var(--accent)] pl-3.5 text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.pollingNote}
          </p>
        </div>

        <div>
          <div className="editorial-kicker">{copy.privacyKicker}</div>
          <h3 className="mt-1.5 font-serif text-[1.24rem] font-normal leading-[1.2] text-[var(--ink)]">
            {copy.privacyTitle}
          </h3>
          <dl className="mb-0 mt-4 divide-y divide-[var(--rule)] border-y border-[var(--rule)]">
            {copy.privacyCommitments.map((row) => (
              <div
                key={row.label}
                className="grid grid-cols-1 gap-1 py-2.5 sm:grid-cols-[170px_minmax(0,1fr)] sm:gap-4"
              >
                <dt className="text-[0.8rem] font-medium text-[var(--ink)]">
                  {row.label}
                </dt>
                <dd className="m-0 text-[0.84rem] leading-[1.48] text-[var(--ink-muted)]">
                  {row.value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="mb-0 mt-3 border-l-2 border-[var(--ochre)] pl-3.5 text-[0.83rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.privacyNote}
          </p>
        </div>
      </div>
    </section>
  );
}
