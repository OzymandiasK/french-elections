"use client";

import { useMemo, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { CORE_DOMAINS, type EvidenceTier, type PolicyDomain } from "@/lib/schemas";
import { useModeMasque } from "@/components/layout/ModeMasqueContext";
import { getMethodeCopy } from "./copy";
import {
  buildApaDocument,
  buildBibtexDocument,
  buildCsvExport,
  buildJsonExport,
  computeFilteredExport,
  formatApaEntry,
  resolveExportArchiveLinks,
  triggerFileDownload,
  type ExportDatasetId,
  type ExporterCorpusSlice,
  type ExportFilterState,
} from "./exporters";

interface OpenDataExporterHubProps {
  corpus: ExporterCorpusSlice;
  exportBaseUrl?: string;
}

/**
 * Centralized Filtered Open-Data & Academic Citation Exporter Hub.
 * All open-data downloads live exclusively here: 6 datasets × Domain / Candidate /
 * Evidence Tier filters × 4 instant client-side formats (JSON, CSV, BibTeX, APA 7th),
 * plus an optional versioned Parquet / SHA-256 open-data archive strip when
 * `NEXT_PUBLIC_EXPORT_BASE_URL` is configured.
 */
export function OpenDataExporterHub({
  corpus,
  exportBaseUrl,
}: OpenDataExporterHubProps) {
  const locale = useLocale() as AppLocale;
  const tDomains = useTranslations("domains");
  const tMask = useTranslations("mask");
  const { masked } = useModeMasque();
  const copy = getMethodeCopy(locale);

  const archiveLinks = useMemo(
    () =>
      resolveExportArchiveLinks(
        exportBaseUrl ?? process.env.NEXT_PUBLIC_EXPORT_BASE_URL,
      ),
    [exportBaseUrl],
  );

  const [dataset, setDataset] = useState<ExportDatasetId>("calibration");
  const [domain, setDomain] = useState<PolicyDomain | "all">("all");
  const [candidateId, setCandidateId] = useState<string | "all">("all");
  const [minEvidenceTier, setMinEvidenceTier] = useState<EvidenceTier>(4);
  const [showPreview, setShowPreview] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const candidateById = useMemo(
    () => new Map(corpus.candidates.map((c) => [c.id, c])),
    [corpus.candidates],
  );
  const candidateByLetter = useMemo(
    () => new Map(corpus.candidates.map((c) => [c.maskedLetter, c])),
    [corpus.candidates],
  );
  const hasClaimCitations = useMemo(
    () => corpus.claims.some((c) => c.citations.length > 0),
    [corpus.claims],
  );
  const evaluatedClaimsCount = useMemo(
    () => corpus.claims.filter((c) => c.auditStatus === "evaluated").length,
    [corpus.claims],
  );
  const resolvedDatasets = useMemo(
    () =>
      copy.exporterDatasets.map((ds) =>
        ds.id === "claims"
          ? {
              ...ds,
              label: copy.exporterClaimsLabel(corpus.claims.length),
              description: copy.exporterClaimsDescription(
                corpus.claims.length,
                evaluatedClaimsCount,
              ),
            }
          : ds,
      ),
    [copy, corpus.claims.length, evaluatedClaimsCount],
  );

  const selectedCandidateOptionValue = useMemo(() => {
    if (candidateId === "all") return "all";
    if (!masked) return candidateId;
    return candidateById.get(candidateId)?.maskedLetter ?? "all";
  }, [candidateId, masked, candidateById]);

  const filters: ExportFilterState = useMemo(
    () => ({
      dataset,
      domain,
      candidateId,
      minEvidenceTier,
    }),
    [dataset, domain, candidateId, minEvidenceTier],
  );

  const filtered = useMemo(
    () => computeFilteredExport(corpus, filters),
    [corpus, filters],
  );

  const activeDatasetMeta = useMemo(
    () =>
      resolvedDatasets.find((d) => d.id === dataset) ?? resolvedDatasets[0],
    [resolvedDatasets, dataset],
  );

  const domainApplies = dataset !== "polls";
  const candidateApplies =
    dataset === "candidates" ||
    dataset === "polls" ||
    dataset === "quiz_items" ||
    dataset === "claims";

  function makeSlugSuffix(): string {
    const parts: string[] = [dataset];
    if (domainApplies && domain !== "all") parts.push(domain);
    if (candidateApplies && candidateId !== "all") {
      const safeCandidateSlug = masked
        ? `candidat-${(candidateById.get(candidateId)?.maskedLetter ?? "x").toLowerCase()}`
        : candidateId;
      parts.push(safeCandidateSlug);
    }
    if (minEvidenceTier < 4) parts.push(`tier1-${minEvidenceTier}`);
    return parts.join("-");
  }

  function handleDownloadJson() {
    const filename = `france2027-${makeSlugSuffix()}.json`;
    const content = buildJsonExport(filtered, filters, corpus.summary.asOfDate);
    triggerFileDownload(filename, content, "application/json;charset=utf-8");
    setStatusMessage(copy.exporterDownloadedMsg(filename, filtered.records.length));
  }

  function handleDownloadCsv() {
    const filename = `france2027-${makeSlugSuffix()}.csv`;
    const content = buildCsvExport(filtered, filters);
    triggerFileDownload(filename, content, "text/csv;charset=utf-8");
    setStatusMessage(copy.exporterDownloadedMsg(filename, filtered.records.length));
  }

  function handleDownloadBibtex() {
    const filename = `france2027-${makeSlugSuffix()}-citations.bib`;
    const content = buildBibtexDocument(
      filtered.citations,
      corpus.summary.asOfDate,
    );
    triggerFileDownload(filename, content, "application/x-bibtex;charset=utf-8");
    setStatusMessage(
      copy.exporterDownloadedMsg(filename, filtered.citations.length),
    );
  }

  function handleDownloadApa() {
    const filename = `france2027-${makeSlugSuffix()}-apa-${locale}.txt`;
    const content = buildApaDocument(
      filtered.citations,
      locale,
      corpus.summary.asOfDate,
    );
    triggerFileDownload(filename, content, "text/plain;charset=utf-8");
    setStatusMessage(
      copy.exporterDownloadedMsg(filename, filtered.citations.length),
    );
  }

  const datasetCounts: Record<ExportDatasetId, number> = {
    candidates: corpus.candidates.length,
    polls: corpus.polls.length,
    topic_briefs: corpus.topicBriefs.length,
    quiz_items: corpus.quizItems.length,
    calibration: corpus.calibrationClaims.length,
    claims: corpus.claims.length,
  };

  return (
    <section
      id="donnees-ouvertes"
      aria-labelledby="open-data-heading"
      className="scroll-mt-16 border-b border-[var(--rule)] py-9"
    >
      <div className="editorial-kicker">{copy.exporterKicker}</div>
      <h2 id="open-data-heading" className="enquete-h2 mt-1.5">
        {copy.exporterTitle}
      </h2>
      <p className="mb-0 mt-2.5 max-w-[70ch] font-serif text-[0.98rem] leading-[1.52] text-[var(--ink-muted)]">
        {copy.exporterLead}
      </p>
      <p className="mb-0 mt-1.5 max-w-[70ch] text-[0.82rem] text-[var(--ink-faint)]">
        {copy.exporterCentralNote}
      </p>

      {/* Dataset Selector Strip (Open Paper Hairline Tabs) */}
      <div className="mt-6 border-t border-[var(--rule)] pt-4">
        <div className="editorial-kicker mb-2.5">{copy.exporterDatasetLabel}</div>
        <div
          className="grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-3"
          role="radiogroup"
          aria-label={copy.exporterDatasetLabel}
        >
          {resolvedDatasets.map((ds) => {
            const active = ds.id === dataset;
            return (
              <button
                key={ds.id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => {
                  setDataset(ds.id);
                  setStatusMessage(null);
                }}
                className={
                  active
                    ? "border-t-[2px] border-[var(--accent)] pt-2.5 text-left transition-transform duration-100 active:scale-[0.99]"
                    : "border-t border-[var(--rule)] pt-2.5 text-left opacity-80 transition-opacity duration-150 hover:opacity-100"
                }
              >
                <div className="flex items-baseline justify-between gap-2">
                  <span
                    className={
                      active
                        ? "font-serif text-[1rem] font-medium text-[var(--accent)]"
                        : "font-serif text-[1rem] font-normal text-[var(--ink)]"
                    }
                  >
                    {ds.label}
                  </span>
                  <span className="tabular font-sans text-[0.78rem] text-[var(--ink-faint)]">
                    {datasetCounts[ds.id]}
                  </span>
                </div>
                <p className="mb-0 mt-1 text-[0.79rem] leading-[1.45] text-[var(--ink-muted)]">
                  {ds.description}
                </p>
              </button>
            );
          })}
        </div>
      </div>

      {/* Filter Bar (Policy Domain · Candidate · Minimum Evidence Tier) */}
      <div className="mt-6 grid grid-cols-1 gap-5 border-y border-[var(--rule)] py-4 md:grid-cols-3">
        <div>
          <label
            htmlFor="export-domain-select"
            className="editorial-kicker block"
          >
            {copy.exporterDomainLabel}
          </label>
          <select
            id="export-domain-select"
            value={domain}
            disabled={!domainApplies}
            onChange={(e) => {
              setDomain(e.target.value as PolicyDomain | "all");
              setStatusMessage(null);
            }}
            className="mt-1.5 w-full border-b-[1.5px] border-[var(--rule-axis)] bg-transparent pb-1.5 font-sans text-[0.88rem] font-medium text-[var(--ink)] focus:border-[var(--accent)] disabled:opacity-45"
          >
            <option
              value="all"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {tDomains("all")}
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
          {!domainApplies && (
            <p className="mb-0 mt-1 text-[0.75rem] italic text-[var(--ink-faint)]">
              {copy.exporterDomainNotApplicable}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="export-candidate-select"
            className="editorial-kicker block"
          >
            {copy.exporterCandidateLabel}
          </label>
          <select
            id="export-candidate-select"
            value={selectedCandidateOptionValue}
            disabled={!candidateApplies}
            onChange={(e) => {
              const raw = e.target.value;
              if (raw === "all") {
                setCandidateId("all");
              } else if (masked) {
                setCandidateId(candidateByLetter.get(raw)?.id ?? "all");
              } else {
                setCandidateId(raw);
              }
              setStatusMessage(null);
            }}
            className="mt-1.5 w-full border-b-[1.5px] border-[var(--rule-axis)] bg-transparent pb-1.5 font-sans text-[0.88rem] font-medium text-[var(--ink)] focus:border-[var(--accent)] disabled:opacity-45"
          >
            <option
              value="all"
              className="bg-[var(--paper-elevated)] text-[var(--ink)]"
            >
              {copy.exporterAllCandidates}
            </option>
            {corpus.candidates.map((cand) => (
              <option
                key={masked ? cand.maskedLetter : cand.id}
                value={masked ? cand.maskedLetter : cand.id}
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {masked
                  ? tMask("candidateCode", { letter: cand.maskedLetter })
                  : `${cand.name} (${cand.partyShort})`}
              </option>
            ))}
          </select>
          {!candidateApplies && (
            <p className="mb-0 mt-1 text-[0.75rem] italic text-[var(--ink-faint)]">
              {copy.exporterCandidateNotApplicable}
            </p>
          )}
        </div>

        <div>
          <label
            htmlFor="export-tier-select"
            className="editorial-kicker block"
          >
            {copy.exporterTierLabel}
          </label>
          <select
            id="export-tier-select"
            value={minEvidenceTier}
            onChange={(e) => {
              setMinEvidenceTier(Number(e.target.value) as EvidenceTier);
              setStatusMessage(null);
            }}
            className="mt-1.5 w-full border-b-[1.5px] border-[var(--rule-axis)] bg-transparent pb-1.5 font-sans text-[0.88rem] font-medium text-[var(--ink)] focus:border-[var(--accent)]"
          >
            {copy.exporterTierOptions.map((opt) => (
              <option
                key={opt.value}
                value={opt.value}
                className="bg-[var(--paper-elevated)] text-[var(--ink)]"
              >
                {opt.label}
              </option>
            ))}
          </select>
          {dataset === "claims" && minEvidenceTier < 4 && !hasClaimCitations && (
            <p className="mb-0 mt-1 text-[0.75rem] italic text-[var(--ink-faint)]">
              {copy.exporterTierPendingNote}
            </p>
          )}
        </div>
      </div>

      {masked && (
        <p className="mb-0 mt-3 font-serif text-[0.82rem] italic text-[var(--ink-muted)]">
          {copy.exporterMaskedExportNote}
        </p>
      )}

      {/* Live Pre-Download Counts & 4 One-Click Download Actions */}
      <div className="mt-6 grid grid-cols-1 gap-8 bg-[var(--paper-recessed)] px-5 py-5 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.35fr)]">
        {/* Live Counts */}
        <div className="grid grid-cols-2 gap-6 border-b border-[var(--rule)] pb-4 lg:border-b-0 lg:border-r lg:pb-0 lg:pr-6">
          <div>
            <div className="editorial-kicker">{copy.exporterRecordsLabel}</div>
            <div className="tabular mt-0.5 font-serif text-[2.2rem] leading-tight text-[var(--ink)]">
              {filtered.records.length}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {activeDatasetMeta?.label}
            </div>
          </div>

          <div>
            <div className="editorial-kicker">{copy.exporterCitationsLabel}</div>
            <div className="tabular mt-0.5 font-serif text-[2.2rem] leading-tight text-[var(--accent)]">
              {filtered.citations.length}
            </div>
            <div className="text-[0.76rem] text-[var(--ink-muted)]">
              {filtered.citationScope === "direct"
                ? copy.exporterCitationsScopeDirect
                : copy.exporterCitationsScopeCorpus}
            </div>
            <div className="tabular mt-1.5 text-[0.74rem] text-[var(--ink-faint)]">
              {locale === "fr"
                ? `N1\u202F: ${filtered.tierBreakdown[1]} · N2\u202F: ${filtered.tierBreakdown[2]} · N3\u202F: ${filtered.tierBreakdown[3]} · N4\u202F: ${filtered.tierBreakdown[4]}`
                : `T1: ${filtered.tierBreakdown[1]} · T2: ${filtered.tierBreakdown[2]} · T3: ${filtered.tierBreakdown[3]} · T4: ${filtered.tierBreakdown[4]}`}
            </div>
          </div>
        </div>

        {/* 4 Format Buttons */}
        <div>
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div className="editorial-kicker text-[var(--ink)]">
              {copy.exporterDownloadHeading}
            </div>
            <button
              type="button"
              onClick={() => setShowPreview((v) => !v)}
              className="editorial-link text-[0.79rem]"
            >
              {showPreview
                ? copy.exporterPreviewToggleHide
                : copy.exporterPreviewToggleShow}
            </button>
          </div>

          <div className="mt-3.5 grid grid-cols-1 gap-3.5 sm:grid-cols-2">
            <button
              type="button"
              onClick={handleDownloadJson}
              className="group border-l-2 border-[var(--accent)] bg-[var(--paper-elevated)] px-3.5 py-2.5 text-left transition-colors duration-100 hover:bg-[var(--hover-surface)] active:scale-[0.98]"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-serif text-[1rem] font-medium text-[var(--accent)] group-hover:underline">
                  JSON (.json)
                </span>
                <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
                  {filtered.records.length}
                </span>
              </div>
              <div className="mt-0.5 text-[0.75rem] text-[var(--ink-muted)]">
                {copy.exporterFormatJsonNote}
              </div>
            </button>

            <button
              type="button"
              onClick={handleDownloadCsv}
              className="group border-l-2 border-[var(--accent)] bg-[var(--paper-elevated)] px-3.5 py-2.5 text-left transition-colors duration-100 hover:bg-[var(--hover-surface)] active:scale-[0.98]"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-serif text-[1rem] font-medium text-[var(--accent)] group-hover:underline">
                  CSV (.csv)
                </span>
                <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
                  {filtered.records.length}
                </span>
              </div>
              <div className="mt-0.5 text-[0.75rem] text-[var(--ink-muted)]">
                {copy.exporterFormatCsvNote}
              </div>
            </button>

            <button
              type="button"
              onClick={handleDownloadBibtex}
              disabled={filtered.citations.length === 0}
              className="group border-l-2 border-[var(--ochre)] bg-[var(--paper-elevated)] px-3.5 py-2.5 text-left transition-colors duration-100 hover:bg-[var(--hover-surface)] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-serif text-[1rem] font-medium text-[var(--ink)] group-hover:text-[var(--accent)] group-hover:underline">
                  BibTeX (.bib)
                </span>
                <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
                  {filtered.citations.length}
                </span>
              </div>
              <div className="mt-0.5 text-[0.75rem] text-[var(--ink-muted)]">
                {copy.exporterFormatBibtexNote}
              </div>
            </button>

            <button
              type="button"
              onClick={handleDownloadApa}
              disabled={filtered.citations.length === 0}
              className="group border-l-2 border-[var(--ochre)] bg-[var(--paper-elevated)] px-3.5 py-2.5 text-left transition-colors duration-100 hover:bg-[var(--hover-surface)] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-45"
            >
              <div className="flex items-baseline justify-between gap-2">
                <span className="font-serif text-[1rem] font-medium text-[var(--ink)] group-hover:text-[var(--accent)] group-hover:underline">
                  APA 7th (.txt)
                </span>
                <span className="tabular text-[0.78rem] text-[var(--ink-faint)]">
                  {filtered.citations.length}
                </span>
              </div>
              <div className="mt-0.5 text-[0.75rem] text-[var(--ink-muted)]">
                {copy.exporterFormatApaNote}
              </div>
            </button>
          </div>

          {statusMessage && (
            <p
              role="status"
              aria-live="polite"
              className="mb-0 mt-3 font-serif text-[0.84rem] italic text-[var(--accent)]"
            >
              {statusMessage}
            </p>
          )}
        </div>
      </div>

      {/* Optional Live Citation Preview */}
      {showPreview && (
        <div className="mt-4 border-t border-[var(--rule)] pt-4">
          {filtered.citations.length === 0 ? (
            <p className="m-0 font-serif text-[0.86rem] italic text-[var(--ink-muted)]">
              {copy.exporterPreviewEmpty}
            </p>
          ) : (
            <ol className="m-0 list-decimal space-y-2 pl-5 text-[0.8rem] leading-[1.52] text-[var(--ink-muted)]">
              {filtered.citations.slice(0, 5).map((cit) => (
                <li key={cit.id}>{formatApaEntry(cit, locale)}</li>
              ))}
            </ol>
          )}
        </div>
      )}

      {/* Optional Versioned GCS Parquet + SHA-256 Archive Strip (Contract D) */}
      {archiveLinks && (
        <div
          data-testid="gcs-open-data-archive-strip"
          className="mt-6 border-t border-[var(--rule)] pt-5"
        >
          <div className="editorial-kicker">{copy.exporterArchiveKicker}</div>
          <h3 className="mt-1 font-serif text-[1.08rem] font-normal leading-[1.25] text-[var(--ink)]">
            {copy.exporterArchiveTitle}
          </h3>
          <p className="mb-0 mt-1.5 max-w-[70ch] text-[0.82rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.exporterArchiveLead}
          </p>

          <div className="mt-4 grid grid-cols-1 gap-x-6 gap-y-3 sm:grid-cols-2 lg:grid-cols-4">
            {copy.exporterArchiveItems.map((item) => {
              const href =
                item.key === "manifest"
                  ? archiveLinks.manifestUrl
                  : item.key === "claimsParquet"
                    ? archiveLinks.claimsParquetUrl
                    : item.key === "pollsParquet"
                      ? archiveLinks.pollsParquetUrl
                      : archiveLinks.auditReportUrl;
              return (
                <a
                  key={item.key}
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="group border-l-2 border-[var(--rule-axis)] pl-3 py-1 transition-colors duration-150 hover:border-[var(--accent)]"
                >
                  <div className="font-mono text-[0.8rem] font-medium text-[var(--accent)] group-hover:underline">
                    {item.filename} ↗
                  </div>
                  <div className="mt-0.5 text-[0.76rem] leading-[1.42] text-[var(--ink-muted)]">
                    {item.description}
                  </div>
                </a>
              );
            })}
          </div>

          <div className="mt-4 border-l-2 border-[var(--ochre)] bg-[var(--paper-recessed)] px-3.5 py-2.5 text-[0.78rem] leading-[1.5] text-[var(--ink-muted)]">
            <span className="editorial-kicker mr-2 text-[var(--ink)]">
              {copy.exporterArchiveVerifyLabel}
            </span>
            <span>{copy.exporterArchiveVerifyBody}</span>
          </div>
        </div>
      )}
    </section>
  );
}
