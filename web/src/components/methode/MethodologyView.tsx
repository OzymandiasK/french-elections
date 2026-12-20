"use client";

import { useMemo } from "react";
import { useLocale, useTranslations } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import type {
  CorpusSummary,
  HydratedClaim,
  HydratedQuizItem,
} from "@/lib/data";
import type {
  AuditReport,
  CalibrationClaim,
  Poll,
  PortraitManifestCredit,
  TopicBriefSeed,
  VeracitySummaryFile,
} from "@/lib/schemas";
import { formatEditorialDate } from "@/lib/typography";
import { getMethodeCopy } from "./copy";
import { EditorialMethodologySections } from "./EditorialMethodologySections";
import { VeracityMethodSection } from "./VeracityMethodSection";
import { CoverageSymmetryVisualizer } from "./CoverageSymmetryVisualizer";
import {
  CrossModelReliabilityPanel,
  type BlindBatchMetadata,
} from "./CrossModelReliabilityPanel";
import { CalibrationExplorer } from "./CalibrationExplorer";
import { OpenDataExporterHub } from "./OpenDataExporterHub";
import { RegistriesSection } from "./RegistriesSection";
import type { ExporterCorpusSlice, LightweightCandidate } from "./exporters";

export interface MethodologyViewProps {
  summary: CorpusSummary;
  candidates: readonly LightweightCandidate[];
  polls: readonly Poll[];
  topicBriefs: readonly TopicBriefSeed[];
  quizItems: readonly HydratedQuizItem[];
  calibrationClaims: readonly CalibrationClaim[];
  claims: readonly HydratedClaim[];
  portraitCredits: readonly PortraitManifestCredit[];
  auditReport: AuditReport | null;
  veracitySummary: VeracitySummaryFile;
  batchMeta: BlindBatchMetadata;
}

/**
 * Publication-grade Open-Science Methodology, Self-Audit Suite & Centralized
 * Filtered Open-Data Exporter Hub in locked Edition I — L’Enquête grammar.
 */
export function MethodologyView({
  summary,
  candidates,
  polls,
  topicBriefs,
  quizItems,
  calibrationClaims,
  claims,
  portraitCredits,
  auditReport,
  veracitySummary,
  batchMeta,
}: MethodologyViewProps) {
  const locale = useLocale() as AppLocale;
  const t = useTranslations("methode");
  const copy = getMethodeCopy(locale);

  const activeCandidates = useMemo(
    () => candidates.filter((c) => c.status === "active"),
    [candidates],
  );

  const exporterSlice = useMemo<ExporterCorpusSlice>(
    () => ({
      summary,
      candidates,
      polls,
      topicBriefs,
      quizItems,
      calibrationClaims,
      claims,
    }),
    [
      summary,
      candidates,
      polls,
      topicBriefs,
      quizItems,
      calibrationClaims,
      claims,
    ],
  );

  return (
    <div>
      {/* Broadsheet Titraille Header */}
      <header className="border-b border-[var(--rule)] pb-5">
        <div className="rubrique-row">
          <div className="rubrique-left">
            <span className="rubrique-mark" aria-hidden="true" />
            <span className="rubrique-text">{t("rubrique")}</span>
          </div>
          <span className="tabular text-[0.8rem] text-[var(--ink-faint)]">
            {formatEditorialDate(summary.asOfDate, locale)}
          </span>
        </div>
        <h1 className="enquete-h1">{t("headline")}</h1>
        <p className="enquete-chapo">{t("chapo")}</p>

        {/* Whisper-quiet inline broadsheet section index */}
        <nav
          aria-label={copy.tocAriaLabel}
          className="mt-5 flex flex-wrap items-baseline gap-x-6 gap-y-2 border-t border-[var(--rule)] pt-3 text-[0.83rem]"
        >
          {copy.tocItems.map((item, idx) => (
            <a
              key={item.id}
              href={`#${item.id}`}
              className="inline-flex items-baseline gap-1.5 text-[var(--ink-muted)] no-underline transition-colors duration-150 hover:text-[var(--accent)]"
            >
              <span className="tabular font-mono text-[0.72rem] text-[var(--ink-faint)]">
                0{idx + 1}
              </span>
              <span className="border-b border-transparent pb-0.5 hover:border-[var(--ochre)]">
                {item.label}
              </span>
            </a>
          ))}
        </nav>
      </header>

      {/* Live Verified Corpus Inventory Strip (Open-Paper Hairlines) */}
      <section
        aria-labelledby="corpus-inventory-heading"
        className="border-b border-[var(--rule)] py-7"
      >
        <h2 id="corpus-inventory-heading" className="enquete-h2 mb-5">
          {t("corpusHeading")}
        </h2>
        <div className="grid grid-cols-2 gap-x-8 gap-y-6 md:grid-cols-3 lg:grid-cols-6">
          <div className="border-t-[2px] border-[var(--ochre)] pt-2.5">
            <div className="editorial-kicker">{t("statCandidates")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalCandidates}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {t("statActive", { active: summary.activeCandidatesCount })}
            </div>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-2.5">
            <div className="editorial-kicker">{t("statPolls")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalPolls}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {t("statInstitutes", {
                count: summary.certifiedInstitutes.length,
              })}
            </div>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-2.5">
            <div className="editorial-kicker">{t("statBriefs")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalTopicBriefs}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {t("statBriefCitations", { count: summary.totalTopicCitations })}
            </div>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-2.5">
            <div className="editorial-kicker">{t("statQuiz")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalQuizItems}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {t("statQuizDetail", {
                core: summary.coreQuizItemsCount,
                deepen: summary.deepenQuizItemsCount,
              })}
            </div>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-2.5">
            <div className="editorial-kicker">{t("statCalibration")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalCalibrationClaims}
            </div>
            <div className="text-[0.78rem] text-[var(--ink-muted)]">
              {t("statCalibrationDetail")}
            </div>
          </div>

          <div className="border-t border-[var(--rule-axis)] pt-2.5">
            <div className="editorial-kicker">{t("statClaims")}</div>
            <div className="tabular font-serif text-[2rem] leading-tight text-[var(--ink)]">
              {summary.totalExtractedClaims}
            </div>
            <div
              className={
                summary.totalEvaluatedClaims > 0
                  ? "tabular text-[0.78rem] font-medium text-[var(--accent)]"
                  : "text-[0.78rem] italic text-[var(--ink-muted)]"
              }
            >
              {summary.totalEvaluatedClaims > 0
                ? t("statClaimsEvaluated", {
                    evaluated: summary.totalEvaluatedClaims,
                    total: summary.totalExtractedClaims,
                  })
                : t("statClaimsDetail")}
            </div>
          </div>
        </div>
      </section>

      {/* Quiz positions: one fixed retrieval method */}
      <section
        aria-labelledby="quiz-positions-heading"
        className="border-b border-[var(--rule)] py-7"
      >
        <h2 id="quiz-positions-heading" className="enquete-h2">
          {t("positionsHeading")}
        </h2>
        <p className="mb-0 mt-2.5 max-w-[68ch] font-serif text-[0.98rem] leading-[1.55] text-[var(--ink-muted)]">
          {t("positionsBody")}
        </p>
      </section>

      {/* 1. Readable Editorial Methodology Sections */}
      <EditorialMethodologySections />

      {/* 1b. Score uncertainty: interval, separability, band edges, sensitivity */}
      <VeracityMethodSection
        summary={veracitySummary}
        candidates={candidates}
      />

      {/* 2. Interactive Self-Audit Suite Dashboard */}
      <section
        id="auto-audit"
        aria-labelledby="self-audit-heading"
        className="scroll-mt-16 border-b border-[var(--rule)] py-9"
      >
        <div className="mb-8">
          <h2 id="self-audit-heading" className="enquete-h2">
            {copy.auditSuiteHeading}
          </h2>
          <p className="mb-0 mt-2.5 max-w-[68ch] font-serif text-[0.98rem] leading-[1.52] text-[var(--ink-muted)]">
            {copy.auditSuiteLead}
          </p>
        </div>

        {/* 2A. Coverage Symmetry Matrix (D3/SVG) */}
        <CoverageSymmetryVisualizer
          activeCandidates={activeCandidates}
          quizItems={quizItems}
          claims={claims}
          auditReport={auditReport}
        />

        {/* 2B. Cross-Model Reliability (Krippendorff’s α) Panel */}
        <CrossModelReliabilityPanel
          auditReport={auditReport}
          batchMeta={batchMeta}
        />

        {/* 2C. 28-Fact Calibration Benchmark Explorer & Counterfactual Framing Viewer */}
        <CalibrationExplorer
          calibrationClaims={calibrationClaims}
          auditReport={auditReport}
        />
      </section>

      {/* 3. Centralized User-Friendly Filtered Open-Data & Citation Exporter Hub */}
      <OpenDataExporterHub corpus={exporterSlice} />

      {/* 4. Loi 1977 Poll Registry (8 Certified Institutes) & 27-Portrait Wikimedia Attribution Registry */}
      <RegistriesSection polls={polls} portraitCredits={portraitCredits} />
    </div>
  );
}
