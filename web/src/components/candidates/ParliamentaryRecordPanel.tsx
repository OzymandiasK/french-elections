"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  CORE_DOMAINS,
  type LikertValue,
  type PolicyDomain,
  type TopicBriefSeed,
} from "@/lib/schemas";
import {
  formatCoord,
  formatEditorialDate,
  pickLocaleText,
} from "@/lib/typography";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import {
  europarlProfileUrl,
  formatHostLabel,
  formatParliamentaryStatus,
  getCandidateCopy,
  senatProfileUrl,
  stanceShortLabel,
  wikidataUrl,
} from "./copy";

interface ParliamentaryRecordPanelProps {
  candidate: HydratedCandidate;
  coreItems: readonly HydratedQuizItem[];
  topicBriefs: readonly TopicBriefSeed[];
  locale: AppLocale;
}

function StanceMicroTrack({ stance }: { stance: LikertValue | null }) {
  if (stance === null) {
    return (
      <span
        aria-hidden="true"
        className="inline-flex h-2 w-14 items-center border-b border-dashed border-[var(--rule-axis)]"
      />
    );
  }
  const pct = ((stance + 1) / 2) * 100;
  return (
    <span
      aria-hidden="true"
      className="relative inline-flex h-3 w-16 items-center align-middle"
    >
      <span className="block h-[1px] w-full bg-[var(--rule-axis)]" />
      <span className="absolute left-1/2 top-0.5 h-2 w-[1px] -translate-x-1/2 bg-[var(--rule-strong)]" />
      <span
        className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--paper)]"
        style={{
          left: `${pct}%`,
          backgroundColor:
            stance === 0
              ? "var(--ink-faint)"
              : stance > 0
                ? "var(--accent)"
                : "var(--spectrum-far-left)",
        }}
      />
    </span>
  );
}

export function ParliamentaryRecordPanel({
  candidate,
  coreItems,
  topicBriefs,
  locale,
}: ParliamentaryRecordPanelProps) {
  const tDomains = useTranslations("domains");
  const { masked, setMasked } = useModeMasque();
  const copy = getCandidateCopy(locale);

  const [activeTab, setActiveTab] = useState<"matrix" | "stances">("matrix");
  const [stanceDomainFilter, setStanceDomainFilter] = useState<
    PolicyDomain | "all"
  >("all");

  const briefById = useMemo(
    () => new Map(topicBriefs.map((b) => [b.id, b])),
    [topicBriefs],
  );

  const parl = candidate.parliamentary;
  const hasAn = Boolean(parl?.assemblee_nationale_id);
  const hasSenat = Boolean(parl?.senat_id);
  const hasEp = Boolean(parl?.european_parliament_mep_id);
  const hasAnyMandate = hasAn || hasSenat || hasEp;

  const codedStances = useMemo(
    () =>
      coreItems.map((item) => ({
        item,
        position:
          item.candidate_positions.find(
            (p) => p.candidate_id === candidate.id,
          ) ?? null,
        brief: item.linkedTopicBriefId
          ? (briefById.get(item.linkedTopicBriefId) ?? null)
          : null,
      })),
    [coreItems, candidate.id, briefById],
  );

  const hasAnyStance = codedStances.some(
    (entry) => entry.position !== null && entry.position.stance !== null,
  );

  const domainRows = useMemo(() => {
    return CORE_DOMAINS.map((domain) => {
      const stances = codedStances.filter((e) => e.item.domain === domain);
      const statedClaims = candidate.claims.filter(
        (c) => c.domain === domain && c.sourceType !== "parliamentary_record",
      );
      const parlClaims = candidate.claims.filter(
        (c) => c.domain === domain && c.sourceType === "parliamentary_record",
      );
      const coords = candidate.coordinates?.domain_breakdowns[domain] ?? null;
      return { domain, stances, statedClaims, parlClaims, coords };
    }).filter(
      (row) =>
        row.stances.some((s) => s.position?.stance !== null) ||
        row.statedClaims.length > 0 ||
        row.parlClaims.length > 0,
    );
  }, [codedStances, candidate.claims, candidate.coordinates]);

  const filteredStances = useMemo(() => {
    if (stanceDomainFilter === "all") return codedStances;
    return codedStances.filter((e) => e.item.domain === stanceDomainFilter);
  }, [codedStances, stanceDomainFilter]);

  return (
    <section
      id="programme-votes"
      className="scroll-mt-16 border-b border-[var(--rule)] py-8"
    >
      <div className="mb-1 editorial-kicker">{copy.parlKicker}</div>
      <h2 className="enquete-h2">{copy.parlHeading}</h2>

      {/* Hairline Editorial Tab Switcher */}
      <div
        role="tablist"
        aria-label={copy.parlHeading}
        className="mt-4 flex flex-wrap gap-x-7 gap-y-2 border-b border-[var(--rule)]"
      >
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "matrix"}
          onClick={() => setActiveTab("matrix")}
          className={`border-b-2 pb-2.5 text-[0.88rem] transition-colors duration-150 ${
            activeTab === "matrix"
              ? "border-[var(--ochre)] font-medium text-[var(--ink)]"
              : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
          }`}
        >
          {copy.parlTabMatrix}
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={activeTab === "stances"}
          onClick={() => setActiveTab("stances")}
          className={`border-b-2 pb-2.5 text-[0.88rem] transition-colors duration-150 ${
            activeTab === "stances"
              ? "border-[var(--ochre)] font-medium text-[var(--ink)]"
              : "border-transparent text-[var(--ink-muted)] hover:text-[var(--ink)]"
          }`}
        >
          {copy.parlTabStances}
        </button>
      </div>

      {activeTab === "matrix" ? (
        <div className="mt-6">
          {/* Verified Parliamentary & Institutional Profiles */}
          <div>
            <div className="editorial-kicker mb-3">
              {copy.parlRegistriesHeading}
            </div>

            {masked ? (
              <div className="flex flex-wrap items-baseline justify-between gap-3 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)]/50 px-4 py-3 text-[0.84rem] italic text-[var(--ink-muted)]">
                <span>{copy.parlMaskedNotice}</span>
                <button
                  type="button"
                  onClick={() => setMasked(false)}
                  className="not-italic font-medium text-[var(--accent)] border-b border-[var(--ochre)] pb-[1px]"
                >
                  {copy.unmaskQuickCta}
                </button>
              </div>
            ) : parl ? (
              <>
                <dl className="m-0 grid grid-cols-1 gap-x-8 gap-y-4 border-y border-[var(--rule)] py-4 sm:grid-cols-2 lg:grid-cols-3">
                  {/* Assemblée nationale */}
                  <div>
                    <dt className="editorial-kicker">{copy.parlAssemblee}</dt>
                    <dd className="m-0 mt-1 text-[0.86rem] text-[var(--ink)]">
                      {hasAn && parl.assemblee_nationale_id ? (
                        <div>
                          <div className="font-medium">
                            {formatParliamentaryStatus(
                              parl.assemblee_nationale_status,
                              "an",
                              locale,
                            )}
                          </div>
                          {parl.assemblee_nationale_url && (
                            <a
                              href={parl.assemblee_nationale_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link tabular mt-0.5 inline-block text-[0.8rem]"
                            >
                              {parl.assemblee_nationale_id} ·{" "}
                              {copy.parlOpenScrutins} ↗
                            </a>
                          )}
                        </div>
                      ) : (
                        <span className="italic text-[var(--ink-faint)]">
                          {formatParliamentaryStatus(null, "an", locale)}
                        </span>
                      )}
                    </dd>
                  </div>

                  {/* Sénat */}
                  <div>
                    <dt className="editorial-kicker">{copy.parlSenat}</dt>
                    <dd className="m-0 mt-1 text-[0.86rem] text-[var(--ink)]">
                      {hasSenat && parl.senat_id ? (
                        <div>
                          <div className="font-medium">
                            {formatParliamentaryStatus(
                              parl.senat_status,
                              "senat",
                              locale,
                            )}
                          </div>
                          <a
                            href={senatProfileUrl(parl.senat_id)}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="editorial-link tabular mt-0.5 inline-block text-[0.8rem]"
                          >
                            {parl.senat_matricule ?? parl.senat_id} · senat.fr ↗
                          </a>
                        </div>
                      ) : (
                        <span className="italic text-[var(--ink-faint)]">
                          {formatParliamentaryStatus(null, "senat", locale)}
                        </span>
                      )}
                    </dd>
                  </div>

                  {/* Parlement européen */}
                  <div>
                    <dt className="editorial-kicker">{copy.parlEuroparl}</dt>
                    <dd className="m-0 mt-1 text-[0.86rem] text-[var(--ink)]">
                      {hasEp && parl.european_parliament_mep_id ? (
                        <div>
                          <div className="font-medium">
                            {formatParliamentaryStatus(
                              parl.european_parliament_status,
                              "ep",
                              locale,
                            )}
                          </div>
                          <div className="mt-0.5 flex flex-wrap gap-x-3 text-[0.8rem]">
                            <a
                              href={europarlProfileUrl(
                                parl.european_parliament_mep_id,
                                locale,
                              )}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link tabular"
                            >
                              MEP {parl.european_parliament_mep_id} ↗
                            </a>
                            {parl.european_parliament_api_url && (
                              <a
                                href={parl.european_parliament_api_url}
                                target="_blank"
                                rel="noopener noreferrer"
                                className="editorial-link"
                              >
                                {copy.parlOpenApi} ↗
                              </a>
                            )}
                          </div>
                        </div>
                      ) : (
                        <span className="italic text-[var(--ink-faint)]">
                          {formatParliamentaryStatus(null, "ep", locale)}
                        </span>
                      )}
                    </dd>
                  </div>

                  {/* Wikidata */}
                  <div>
                    <dt className="editorial-kicker">{copy.parlWikidata}</dt>
                    <dd className="m-0 mt-1 text-[0.84rem]">
                      <a
                        href={wikidataUrl(parl.wikidata_qid)}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="editorial-link tabular"
                      >
                        {parl.wikidata_qid} ↗
                      </a>
                    </dd>
                  </div>

                  {/* Official Party */}
                  {parl.official_party_url && (
                    <div>
                      <dt className="editorial-kicker">
                        {copy.parlOfficialParty}
                      </dt>
                      <dd className="m-0 mt-1 text-[0.84rem]">
                        <a
                          href={parl.official_party_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {formatHostLabel(parl.official_party_url)} ↗
                        </a>
                      </dd>
                    </div>
                  )}

                  {/* Official 2027 Program / Campaign */}
                  {parl.official_program_or_campaign_url && (
                    <div>
                      <dt className="editorial-kicker">
                        {copy.parlOfficialProgram}
                      </dt>
                      <dd className="m-0 mt-1 text-[0.84rem]">
                        <a
                          href={parl.official_program_or_campaign_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="editorial-link"
                        >
                          {formatHostLabel(
                            parl.official_program_or_campaign_url,
                          )}{" "}
                          ↗
                        </a>
                      </dd>
                    </div>
                  )}
                </dl>

                {!hasAnyMandate && (
                  <div className="mt-4 border-l-2 border-[var(--rule-axis)] pl-4">
                    <div className="font-serif text-[0.96rem] font-medium text-[var(--ink)]">
                      {copy.parlNoMandateTitle}
                    </div>
                    <p className="mb-0 mt-1 max-w-[70ch] text-[0.83rem] leading-[1.5] text-[var(--ink-muted)]">
                      {copy.parlNoMandateBody}
                    </p>
                  </div>
                )}
              </>
            ) : null}
          </div>

          {/* Structured Stated-vs-Record Matrix */}
          {domainRows.length > 0 && (
            <div className="mt-6">
              <div className="hidden grid-cols-[175px_minmax(0,1.2fr)_minmax(0,1fr)] gap-6 border-b border-[var(--rule-axis)] pb-2 text-[0.72rem] font-medium uppercase tracking-[0.09em] text-[var(--ink-faint)] md:grid">
                <div>{copy.parlMatrixColDomain}</div>
                <div>{copy.parlMatrixColStated}</div>
                <div>{copy.parlMatrixColRecord}</div>
              </div>

              <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
                {domainRows.map(
                  ({ domain, stances, statedClaims, parlClaims, coords }) => (
                    <div
                      key={domain}
                      className="grid grid-cols-1 gap-4 py-4 md:grid-cols-[175px_minmax(0,1.2fr)_minmax(0,1fr)] md:gap-6"
                    >
                      {/* Domain */}
                      <div>
                        <div className="font-serif text-[0.98rem] font-medium text-[var(--ink)]">
                          {tDomains(domain)}
                        </div>
                        {coords && (
                          <div className="tabular mt-0.5 text-[0.75rem] text-[var(--ink-faint)]">
                            X {formatCoord(coords.x, locale)} · Y{" "}
                            {formatCoord(coords.y, locale)}
                          </div>
                        )}
                      </div>

                      {/* Stated Position */}
                      <div className="space-y-2.5">
                        <div className="editorial-kicker md:hidden">
                          {copy.parlMatrixColStated}
                        </div>
                        {stances
                          .filter((s) => s.position?.stance !== null)
                          .map(({ item, position }) => (
                            <div key={item.id} className="text-[0.83rem]">
                              <div className="flex flex-wrap items-center gap-2">
                                <StanceMicroTrack
                                  stance={position?.stance ?? null}
                                />
                                <span className="font-medium text-[var(--ink)]">
                                  {stanceShortLabel(
                                    position?.stance ?? null,
                                    locale,
                                  )}
                                </span>
                              </div>
                              <p className="mb-0 mt-1 text-[0.8rem] leading-[1.46] text-[var(--ink-muted)]">
                                {!masked && position?.rationale
                                  ? pickLocaleText(position.rationale, locale)
                                  : pickLocaleText(item.statement, locale)}
                              </p>
                              {!masked &&
                                position &&
                                position.source_urls.length > 0 && (
                                  <div className="mt-1 flex flex-wrap gap-x-3 gap-y-0.5 text-[0.74rem]">
                                    {position.source_urls
                                      .slice(0, 2)
                                      .map((url) => (
                                        <a
                                          key={url}
                                          href={url}
                                          target="_blank"
                                          rel="noopener noreferrer"
                                          className="editorial-link"
                                        >
                                          {formatHostLabel(url)} ↗
                                        </a>
                                      ))}
                                  </div>
                                )}
                            </div>
                          ))}

                        {statedClaims.length > 0 &&
                          stances.every((s) => s.position?.stance === null) && (
                            <div className="text-[0.82rem] text-[var(--ink-muted)]">
                              {pickLocaleText(
                                statedClaims[0]!.neutralProposition,
                                locale,
                              )}
                            </div>
                          )}
                      </div>

                      {/* Parliamentary / EU Voting Record */}
                      <div className="border-t border-[var(--rule)] pt-3 text-[0.82rem] md:border-l md:border-t-0 md:pl-5 md:pt-0">
                        <div className="editorial-kicker mb-1.5 md:hidden">
                          {copy.parlMatrixColRecord}
                        </div>
                        {parlClaims.length > 0 ? (
                          <div className="space-y-2.5">
                            {parlClaims.map((cl) => (
                              <div
                                key={cl.id}
                                className="border-l-2 border-[var(--accent)] pl-3"
                              >
                                <div className="flex flex-wrap items-baseline justify-between gap-2 text-[0.72rem] text-[var(--ink-faint)]">
                                  <span className="editorial-kicker text-[var(--accent)]">
                                    {copy.parlRecordClaimTag}
                                  </span>
                                  <time dateTime={cl.statementDate}>
                                    {formatEditorialDate(
                                      cl.statementDate,
                                      locale,
                                    )}
                                  </time>
                                </div>
                                <p className="mb-0 mt-1 leading-[1.46] text-[var(--ink)]">
                                  {pickLocaleText(
                                    cl.neutralProposition,
                                    locale,
                                  )}
                                </p>
                                {!masked && (
                                  <a
                                    href={cl.sourceUrl}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="editorial-link mt-1 inline-block text-[0.75rem]"
                                  >
                                    {formatHostLabel(cl.sourceUrl)} ↗
                                  </a>
                                )}
                              </div>
                            ))}
                          </div>
                        ) : hasAnyMandate ? (
                          <div className="text-[var(--ink-muted)]">
                            <p className="m-0 leading-[1.48]">
                              {copy.parlRecordLinkedChambers}
                            </p>
                            {!masked && parl && (
                              <div className="mt-1.5 flex flex-wrap gap-x-3 gap-y-1 text-[0.75rem]">
                                <span className="text-[var(--ink-faint)]">
                                  {copy.parlRecordCheckLinks}
                                  {locale === "fr" ? "\u202F: " : ": "}
                                </span>
                                {parl.assemblee_nationale_url &&
                                  parl.assemblee_nationale_id && (
                                    <a
                                      href={parl.assemblee_nationale_url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="editorial-link tabular"
                                    >
                                      AN ({parl.assemblee_nationale_id}) ↗
                                    </a>
                                  )}
                                {parl.senat_id && (
                                  <a
                                    href={senatProfileUrl(parl.senat_id)}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="editorial-link"
                                  >
                                    Sénat ↗
                                  </a>
                                )}
                                {parl.european_parliament_mep_id && (
                                  <a
                                    href={europarlProfileUrl(
                                      parl.european_parliament_mep_id,
                                      locale,
                                    )}
                                    target="_blank"
                                    rel="noopener noreferrer"
                                    className="editorial-link tabular"
                                  >
                                    PE (MEP {parl.european_parliament_mep_id}) ↗
                                  </a>
                                )}
                              </div>
                            )}
                          </div>
                        ) : (
                          <p className="m-0 italic text-[var(--ink-faint)]">
                            {copy.parlRecordNoMandateCell}
                          </p>
                        )}
                      </div>
                    </div>
                  ),
                )}
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Tab 2: 15 Core Propositions */
        <div className="mt-5">
          {!hasAnyStance ? (
            <p className="m-0 font-serif text-[0.95rem] italic text-[var(--ink-muted)]">
              {copy.parlStancesEmpty}
            </p>
          ) : (
            <>
              <div className="lens-line mb-3 flex-wrap">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1.5">
                  <span className="text-[0.82rem] text-[var(--ink-faint)]">
                    {copy.claimsFilterPrefix}
                  </span>
                  <label className="inline-flex items-center">
                    <span className="sr-only">{copy.parlStancesAllDomains}</span>
                    <select
                      value={stanceDomainFilter}
                      onChange={(e) =>
                        setStanceDomainFilter(
                          e.target.value as PolicyDomain | "all",
                        )
                      }
                      data-filtered={
                        stanceDomainFilter !== "all" ? "true" : "false"
                      }
                      className="lens-phrase cursor-pointer appearance-none bg-transparent pr-1 outline-none"
                    >
                      <option value="all">{copy.parlStancesAllDomains}</option>
                      {CORE_DOMAINS.map((dom) => (
                        <option key={dom} value={dom}>
                          {tDomains(dom)}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <span className="tabular text-[0.76rem] text-[var(--ink-faint)]">
                  {filteredStances.length} / {codedStances.length}
                </span>
              </div>

              <div className="divide-y divide-[var(--rule)] border-b border-[var(--rule)]">
                {filteredStances.map(({ item, position, brief }) => (
                  <div
                    key={item.id}
                    className="grid grid-cols-1 gap-3 py-4 md:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)] md:gap-8"
                  >
                    <div>
                      <div className="mb-1 flex flex-wrap items-center gap-x-2.5 text-[0.75rem]">
                        <span className="editorial-kicker">
                          {tDomains(item.domain)}
                        </span>
                        {brief && (
                          <>
                            <span
                              aria-hidden="true"
                              className="text-[var(--rule-strong)]"
                            >
                              ·
                            </span>
                            <Link
                              href={`/themes/${brief.slug}`}
                              className="editorial-link text-[0.74rem]"
                            >
                              {copy.parlStancesLinkedBrief} →
                            </Link>
                          </>
                        )}
                      </div>
                      <p className="m-0 font-serif text-[0.98rem] leading-[1.46] text-[var(--ink)]">
                        {pickLocaleText(item.statement, locale)}
                      </p>
                    </div>

                    <div>
                      <div className="flex flex-wrap items-center gap-2.5">
                        <StanceMicroTrack stance={position?.stance ?? null} />
                        <span
                          className={`text-[0.84rem] font-medium ${
                            position?.stance === null || !position
                              ? "italic text-[var(--ink-faint)]"
                              : "text-[var(--accent)]"
                          }`}
                        >
                          {stanceShortLabel(position?.stance ?? null, locale)}
                        </span>
                      </div>
                      {!masked && position?.rationale && (
                        <p className="mb-0 mt-1.5 text-[0.82rem] leading-[1.48] text-[var(--ink-muted)]">
                          {pickLocaleText(position.rationale, locale)}
                        </p>
                      )}
                      {!masked && position && position.source_urls.length > 0 && (
                        <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[0.74rem] text-[var(--ink-faint)]">
                          <span>
                            {copy.parlStancesSources}
                            {locale === "fr" ? "\u202F: " : ": "}
                          </span>
                          {position.source_urls.map((url) => (
                            <a
                              key={url}
                              href={url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="editorial-link"
                            >
                              {formatHostLabel(url)} ↗
                            </a>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  );
}
