"use client";

import { useMemo, useState } from "react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate, HydratedQuizItem } from "@/lib/data";
import {
  CORE_DOMAINS,
  type LikertValue,
  type ParliamentaryConsistencyCheck,
  type ParliamentaryVoteRecord,
  type PolicyDomain,
  type TopicBriefSeed,
} from "@/lib/schemas";
import {
  formatCoord,
  formatEditorialDate,
  formatNumber,
  pickLocaleText,
} from "@/lib/typography";
import { isEvidenceUnderReview } from "@/lib/evidence";
import { EvidenceUnderReviewLabel } from "@/components/layout/EvidenceUnderReviewLabel";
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
import {
  collectCheckCitations,
  consistencyStatusColor,
  formatAlignmentRatioLabel,
  formatChamberLabel,
  formatConsistencyStatusLabel,
  formatVotePositionLabel,
  getParliamentaryConsistencyCopy,
  type ParliamentaryConsistencyCopy,
} from "./parliamentary-copy";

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
        className="absolute top-1/2 h-2.5 w-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full border border-[var(--surface-canvas)]"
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

function VoteCitationGroup({
  heading,
  borderColor,
  votes,
  locale,
  parlCopy,
}: {
  heading: string;
  borderColor: string;
  votes: readonly ParliamentaryVoteRecord[];
  locale: AppLocale;
  parlCopy: ParliamentaryConsistencyCopy;
}) {
  if (votes.length === 0) return null;
  return (
    <div
      className="border-l-2 pl-3"
      style={{ borderColor }}
    >
      <div
        className="editorial-kicker text-[0.7rem]"
        style={{ color: borderColor }}
      >
        {heading}
      </div>
      <ul className="m-0 mt-1.5 list-none space-y-2 p-0">
        {votes.map((vote) => (
          <li
            key={vote.vote_id}
            className="text-[0.78rem] leading-[1.45] text-[var(--ink)]"
          >
            <div className="font-serif text-[0.83rem] leading-[1.38] text-[var(--ink)]">
              {vote.bill_title}
            </div>
            {vote.summary && (
              <p className="mb-0 mt-0.5 text-[0.75rem] leading-[1.42] text-[var(--ink-muted)]">
                {vote.summary}
              </p>
            )}
            <div className="tabular mt-0.5 flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-[0.73rem] text-[var(--ink-muted)]">
              <time dateTime={vote.vote_date}>
                {formatEditorialDate(vote.vote_date, locale)}
              </time>
              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>
              <span>
                {formatChamberLabel(vote.chamber, locale)} (
                {vote.legislature_or_term})
              </span>
              <span aria-hidden="true" className="text-[var(--rule-strong)]">
                ·
              </span>
              <span className="font-medium text-[var(--ink)]">
                {formatVotePositionLabel(vote.position, locale)}
              </span>
              {vote.group_or_party && (
                <>
                  <span
                    aria-hidden="true"
                    className="text-[var(--rule-strong)]"
                  >
                    ·
                  </span>
                  <span>{vote.group_or_party}</span>
                </>
              )}
            </div>
            <div className="mt-0.5 flex flex-wrap gap-x-3 gap-y-0.5 text-[0.73rem]">
              <a
                href={vote.source_url}
                target="_blank"
                rel="noopener noreferrer"
                className="editorial-link"
              >
                {parlCopy.sourceScrutinLink} ({formatHostLabel(vote.source_url)}
                ) ↗
              </a>
              {vote.archive_url && (
                <a
                  href={vote.archive_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="editorial-link"
                >
                  {parlCopy.archiveSnapshotLink} ↗
                </a>
              )}
            </div>
          </li>
        ))}
      </ul>
    </div>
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
  const parlCopy = getParliamentaryConsistencyCopy(locale);

  const [activeTab, setActiveTab] = useState<"matrix" | "stances">("matrix");
  const [stanceDomainFilter, setStanceDomainFilter] = useState<
    PolicyDomain | "all"
  >("all");
  const [expandedDomains, setExpandedDomains] = useState<
    ReadonlySet<PolicyDomain>
  >(() => new Set());

  const briefById = useMemo(
    () => new Map(topicBriefs.map((b) => [b.id, b])),
    [topicBriefs],
  );

  const parl = candidate.parliamentary;
  const consistency = candidate.parliamentaryConsistency;
  const hasStructuredConsistency =
    consistency !== null && consistency.checks.length > 0;
  const hasAn = Boolean(parl?.assemblee_nationale_id);
  const hasSenat = Boolean(parl?.senat_id);
  const hasEp = Boolean(parl?.european_parliament_mep_id);
  const hasAnyMandate = hasAn || hasSenat || hasEp;

  const consistencyByDomain = useMemo(() => {
    const map = new Map<PolicyDomain, ParliamentaryConsistencyCheck>();
    for (const check of consistency?.checks ?? []) {
      map.set(check.domain, check);
    }
    return map;
  }, [consistency]);

  const consistencyStatusCounts = useMemo(() => {
    const counts = { aligned: 0, nuanced: 0, contradicted: 0 };
    for (const check of consistency?.checks ?? []) {
      if (check.status === "aligned") counts.aligned += 1;
      else if (check.status === "nuanced") counts.nuanced += 1;
      else if (check.status === "contradicted") counts.contradicted += 1;
    }
    return counts;
  }, [consistency]);

  function toggleDomainCitations(domain: PolicyDomain) {
    setExpandedDomains((prev) => {
      const next = new Set(prev);
      if (next.has(domain)) {
        next.delete(domain);
      } else {
        next.add(domain);
      }
      return next;
    });
  }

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
      const consistencyCheck = consistencyByDomain.get(domain) ?? null;
      return {
        domain,
        stances,
        statedClaims,
        parlClaims,
        coords,
        consistencyCheck,
      };
    }).filter(
      (row) =>
        row.stances.some((s) => s.position?.stance !== null) ||
        row.statedClaims.length > 0 ||
        row.parlClaims.length > 0 ||
        row.consistencyCheck !== null,
    );
  }, [codedStances, candidate.claims, candidate.coordinates, consistencyByDomain]);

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
              <div className="flex flex-wrap items-baseline justify-between gap-3 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3 text-[0.84rem] italic text-[var(--ink-muted)]">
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

          {/* Structured Roll-Call Consistency Overview Strip (Contract B) */}
          {hasStructuredConsistency && consistency && (
            <div className="mt-6">
              <div className="editorial-kicker mb-2.5">
                {parlCopy.auditStripKicker}
              </div>
              {masked ? (
                <div className="flex flex-wrap items-baseline justify-between gap-3 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-4 py-3 text-[0.83rem] italic text-[var(--ink-muted)]">
                  <span>{parlCopy.maskedAuditStripNotice}</span>
                  <button
                    type="button"
                    onClick={() => setMasked(false)}
                    className="not-italic font-medium text-[var(--accent)] border-b border-[var(--ochre)] pb-[1px]"
                  >
                    {copy.unmaskQuickCta}
                  </button>
                </div>
              ) : (
                <dl className="m-0 grid grid-cols-1 gap-x-8 gap-y-3 border-y border-[var(--rule)] bg-[var(--paper-recessed)] px-4 py-3.5 sm:grid-cols-3">
                  <div>
                    <dt className="editorial-kicker">
                      {parlCopy.chambersAuditedLabel}
                    </dt>
                    <dd className="m-0 mt-1 text-[0.85rem] font-medium text-[var(--ink)]">
                      {consistency.chambers_audited.length > 0
                        ? consistency.chambers_audited
                            .map((ch) => formatChamberLabel(ch, locale))
                            .join(" · ")
                        : "–"}
                    </dd>
                  </div>
                  <div>
                    <dt className="editorial-kicker">
                      {parlCopy.votesIngestedLabel}
                    </dt>
                    <dd className="tabular m-0 mt-1 font-serif text-[1.15rem] leading-tight text-[var(--ink)]">
                      {formatNumber(consistency.total_votes_ingested, locale, 0)}
                    </dd>
                  </div>
                  <div>
                    <dt className="editorial-kicker">
                      {parlCopy.domainsAuditedLabel}
                    </dt>
                    <dd className="tabular m-0 mt-1 text-[0.83rem] text-[var(--ink-muted)]">
                      {parlCopy.statusBreakdownSummary(consistencyStatusCounts)}
                    </dd>
                  </div>
                </dl>
              )}
            </div>
          )}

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
                  ({
                    domain,
                    stances,
                    statedClaims,
                    parlClaims,
                    coords,
                    consistencyCheck,
                  }) => {
                    const hasStatedStances = stances.some(
                      (s) => s.position?.stance !== null,
                    );
                    const ratioLabel = consistencyCheck
                      ? formatAlignmentRatioLabel(
                          consistencyCheck.aligned_vote_count,
                          consistencyCheck.contradicted_vote_count,
                          consistencyCheck.alignment_ratio,
                          locale,
                        )
                      : null;
                    const groupedCitations =
                      consistencyCheck && !masked
                        ? collectCheckCitations(consistencyCheck)
                        : null;
                    const isCitationsOpen =
                      !masked && expandedDomains.has(domain);
                    const localizedSummary = consistencyCheck
                      ? (locale === "fr"
                          ? consistencyCheck.summary_fr ||
                            consistencyCheck.summary_en
                          : consistencyCheck.summary_en ||
                            consistencyCheck.summary_fr)
                      : "";

                    return (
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
                                {isEvidenceUnderReview(position) && (
                                  <div className="mt-1">
                                    <EvidenceUnderReviewLabel />
                                  </div>
                                )}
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

                          {statedClaims.length > 0 && !hasStatedStances && (
                            <div className="text-[0.82rem] text-[var(--ink-muted)]">
                              {pickLocaleText(
                                statedClaims[0]!.neutralProposition,
                                locale,
                              )}
                            </div>
                          )}

                          {!hasStatedStances &&
                            statedClaims.length === 0 &&
                            consistencyCheck && (
                              <p className="m-0 text-[0.82rem] leading-[1.46] text-[var(--ink-muted)]">
                                {masked ? (
                                  <span className="italic text-[var(--ink-faint)]">
                                    {parlCopy.maskedStatedSummaryPlaceholder}
                                  </span>
                                ) : (
                                  consistencyCheck.stated_stance_summary
                                )}
                              </p>
                            )}
                        </div>

                        {/* Parliamentary / EU Voting Record */}
                        <div className="border-t border-[var(--rule)] pt-3 text-[0.82rem] md:border-l md:border-t-0 md:pl-5 md:pt-0">
                          <div className="editorial-kicker mb-1.5 md:hidden">
                            {copy.parlMatrixColRecord}
                          </div>

                          {consistencyCheck ? (
                            <div className="space-y-3">
                              <div
                                className="border-l-2 pl-3"
                                style={{
                                  borderColor: consistencyStatusColor(
                                    consistencyCheck.status,
                                  ),
                                }}
                              >
                                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                                  <span
                                    className="inline-flex items-center gap-1.5 font-sans text-[0.74rem] font-semibold uppercase tracking-[0.07em]"
                                    style={{
                                      color: consistencyStatusColor(
                                        consistencyCheck.status,
                                      ),
                                    }}
                                  >
                                    <span
                                      className="inline-block h-2 w-2"
                                      style={{
                                        backgroundColor:
                                          consistencyStatusColor(
                                            consistencyCheck.status,
                                          ),
                                      }}
                                      aria-hidden="true"
                                    />
                                    {formatConsistencyStatusLabel(
                                      consistencyCheck.status,
                                      locale,
                                    )}
                                  </span>

                                  {ratioLabel ? (
                                    <span className="tabular font-sans text-[0.76rem] font-medium text-[var(--ink)]">
                                      {ratioLabel}
                                    </span>
                                  ) : consistencyCheck.matched_vote_count >
                                    0 ? (
                                    <span className="tabular font-sans text-[0.75rem] text-[var(--ink-muted)]">
                                      {parlCopy.matchedVotesOnlyLabel(
                                        consistencyCheck.matched_vote_count,
                                      )}
                                    </span>
                                  ) : null}
                                </div>

                                {consistencyCheck.abstain_or_absent_count >
                                  0 && (
                                  <div className="tabular mt-0.5 text-[0.73rem] text-[var(--ink-faint)]">
                                    {parlCopy.abstainCountLabel(
                                      consistencyCheck.abstain_or_absent_count,
                                    )}
                                  </div>
                                )}

                                {masked ? (
                                  <p className="mb-0 mt-1.5 text-[0.77rem] italic leading-[1.46] text-[var(--ink-faint)]">
                                    {parlCopy.maskedDomainCheckNotice}
                                  </p>
                                ) : (
                                  <>
                                    {localizedSummary && (
                                      <p className="mb-0 mt-1.5 leading-[1.48] text-[var(--ink)]">
                                        {localizedSummary}
                                      </p>
                                    )}

                                    {groupedCitations &&
                                      groupedCitations.total > 0 && (
                                        <div className="mt-2">
                                          <button
                                            type="button"
                                            onClick={() =>
                                              toggleDomainCitations(domain)
                                            }
                                            aria-expanded={isCitationsOpen}
                                            className="editorial-link text-[0.76rem]"
                                          >
                                            {isCitationsOpen
                                              ? parlCopy.collapseCitationsCta
                                              : parlCopy.expandCitationsCta(
                                                  groupedCitations.total,
                                                )}
                                          </button>

                                          {isCitationsOpen && (
                                            <div className="mt-2.5 space-y-3 border-t border-[var(--rule)] pt-2.5">
                                              <VoteCitationGroup
                                                heading={parlCopy.groupDiscrepancyHeading(
                                                  groupedCitations.discrepancies
                                                    .length,
                                                )}
                                                borderColor="var(--spectrum-far-left)"
                                                votes={
                                                  groupedCitations.discrepancies
                                                }
                                                locale={locale}
                                                parlCopy={parlCopy}
                                              />
                                              <VoteCitationGroup
                                                heading={parlCopy.groupSupportingHeading(
                                                  groupedCitations.supporting
                                                    .length,
                                                )}
                                                borderColor="var(--accent)"
                                                votes={
                                                  groupedCitations.supporting
                                                }
                                                locale={locale}
                                                parlCopy={parlCopy}
                                              />
                                              <VoteCitationGroup
                                                heading={parlCopy.groupAbstainHeading(
                                                  groupedCitations.abstains
                                                    .length,
                                                )}
                                                borderColor="var(--ochre)"
                                                votes={
                                                  groupedCitations.abstains
                                                }
                                                locale={locale}
                                                parlCopy={parlCopy}
                                              />
                                              <VoteCitationGroup
                                                heading={parlCopy.groupNeutralHeading(
                                                  groupedCitations.neutral
                                                    .length,
                                                )}
                                                borderColor="var(--rule-axis)"
                                                votes={groupedCitations.neutral}
                                                locale={locale}
                                                parlCopy={parlCopy}
                                              />
                                            </div>
                                          )}
                                        </div>
                                      )}
                                  </>
                                )}
                              </div>

                              {parlClaims.length > 0 && (
                                <div className="space-y-2.5 border-t border-[var(--rule)] pt-2.5">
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
                              )}
                            </div>
                          ) : parlClaims.length > 0 ? (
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
                                      PE (MEP {parl.european_parliament_mep_id})
                                      ↗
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
                    );
                  },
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
                      <option
                        value="all"
                        className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                      >
                        {copy.parlStancesAllDomains}
                      </option>
                      {CORE_DOMAINS.map((dom) => (
                        <option
                          key={dom}
                          value={dom}
                          className="bg-[var(--paper-elevated)] text-[var(--ink)]"
                        >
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
                      {isEvidenceUnderReview(position) && (
                        <div className="mt-1.5">
                          <EvidenceUnderReviewLabel />
                        </div>
                      )}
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
