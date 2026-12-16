import fs from "node:fs";
import path from "node:path";
import { cache } from "react";
import { z } from "zod";
import {
  computeCandidateCoordinates,
  mineralSpectrum,
  summarizeCandidateVeracity,
} from "./math";
import {
  AuditReportSchema,
  CalibrationBenchmarkFileSchema,
  CandidateStancesSeedFileSchema,
  CandidatesPollingFileSchema,
  CandidatesSeedFileSchema,
  ClaimSchema,
  InitialClaimsSeedFileSchema,
  ParliamentaryConsistencyFileSchema,
  ParliamentaryIdsFileSchema,
  PollsExportFileSchema,
  PortraitManifestFileSchema,
  PortraitSourcesFileSchema,
  QuizItemsSeedFileSchema,
  TopicBriefsSeedFileSchema,
  type AuditReport,
  type BilingualText,
  type CalibrationClaim,
  type CandidateCoordinates,
  type CandidateParliamentaryConsistency,
  type CandidatePolling,
  type CandidateStatus,
  type CandidateVeracitySummary,
  type ChesReferenceRecord,
  type Claim,
  type ClaimSourceType,
  type ClaimType,
  type ParliamentaryRecord,
  type PolicyDomain,
  type Poll,
  type PortraitManifestCredit,
  type QuizItem,
  type TopicBriefSeed,
} from "./schemas";

/**
 * Server-side build-time corpus loader reading real validated JSON directly from
 * `../data/` via strict Zod schemas. Never fabricates claim verdicts: un-relinked
 * Stage-1 claims are surfaced transparently with `evaluation: null`.
 */

const DATA_ROOT = path.resolve(process.cwd(), "..", "data");

const BLIND_LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ".split("");

export interface HydratedClaim {
  id: string;
  blindId: string | null;
  candidateId: string;
  domain: PolicyDomain;
  sourceType: ClaimSourceType;
  claimType: ClaimType;
  verbatimQuoteFr: string;
  verbatimQuoteEn: string;
  sourceUrl: string;
  sourceOutlet: string | null;
  archiveUrl: string | null;
  youtubeVideoId: string | null;
  youtubeTimestampSeconds: number | null;
  statementDate: string;
  neutralProposition: BilingualText;
  evaluation: Claim["evaluation"] | null;
  citations: Claim["citations"];
  revisions: Claim["revisions"];
  auditStatus: "evaluated" | "blind_audit_in_progress";
}

export interface HydratedQuizItem extends QuizItem {
  chesDimension: string;
  marporCodes: string[];
  linkedTopicBriefId: string | null;
}

export interface HydratedCandidate {
  id: string;
  name: string;
  shortName: string;
  party: string;
  partyShort: string;
  politicalFamily: string;
  status: CandidateStatus;
  currentRole: BilingualText;
  maskedLetter: string;
  portraitPlateUrl: string;
  blindSealUrl: string;
  hasBakedPlate: boolean;
  portraitCredit: PortraitManifestCredit | null;
  polling: CandidatePolling;
  coordinates: CandidateCoordinates | null;
  hasCoordinates: boolean;
  ringColor: string;
  chesReference: ChesReferenceRecord | null;
  codedStanceCount: number;
  stanceItemsTotal: number;
  coreCodedStanceCount: number;
  coreItemsTotal: number;
  parliamentary: ParliamentaryRecord | null;
  parliamentaryConsistency: CandidateParliamentaryConsistency | null;
  veracity: CandidateVeracitySummary;
  extractedClaimsCount: number;
  claims: HydratedClaim[];
}

export interface CorpusSummary {
  asOfDate: string;
  totalCandidates: number;
  activeCandidatesCount: number;
  compassCandidatesCount: number;
  archivedCandidatesCount: number;
  totalPolls: number;
  certifiedInstitutes: string[];
  totalTopicBriefs: number;
  totalTopicCitations: number;
  totalQuizItems: number;
  coreQuizItemsCount: number;
  deepenQuizItemsCount: number;
  totalCalibrationClaims: number;
  totalExtractedClaims: number;
  totalEvaluatedClaims: number;
  totalPortraitCredits: number;
  windowDays: number;
  halfLifeDays: number;
}

export interface CorpusData {
  candidates: HydratedCandidate[];
  activeCandidates: HydratedCandidate[];
  compassCandidates: HydratedCandidate[];
  archivedCandidates: HydratedCandidate[];
  polls: Poll[];
  topicBriefs: TopicBriefSeed[];
  quizItems: HydratedQuizItem[];
  calibrationClaims: CalibrationClaim[];
  claims: HydratedClaim[];
  portraitCredits: PortraitManifestCredit[];
  auditReport: AuditReport | null;
  summary: CorpusSummary;
}

function readJsonFile<Schema extends z.ZodTypeAny>(
  relativePath: string,
  schema: Schema,
): z.output<Schema> {
  const fullPath = path.join(DATA_ROOT, relativePath);
  const raw = fs.readFileSync(fullPath, "utf-8");
  const parsed: unknown = JSON.parse(raw);
  const result = schema.safeParse(parsed);
  if (!result.success) {
    throw new Error(
      `Zod validation failed for data/${relativePath}: ${result.error.issues
        .slice(0, 5)
        .map((iss) => `${iss.path.join(".")}: ${iss.message}`)
        .join("; ")}`,
    );
  }
  return result.data as z.output<Schema>;
}

function readOptionalJsonFile<Schema extends z.ZodTypeAny>(
  relativePath: string,
  schema: Schema,
): z.output<Schema> | null {
  const fullPath = path.join(DATA_ROOT, relativePath);
  if (!fs.existsSync(fullPath)) {
    return null;
  }
  return readJsonFile(relativePath, schema);
}

function derivePartyShort(party: string): string {
  const match = /\(([^)]+)\)/.exec(party);
  if (match?.[1]) {
    return match[1].trim();
  }
  return party.length <= 16 ? party : party.split(/\s+/).slice(0, 2).join(" ");
}

function deriveShortName(name: string): string {
  const parts = name.trim().split(/\s+/);
  if (parts.length <= 1) return name;
  return parts.slice(1).join(" ");
}

const ProcessedClaimsEnvelopeSchema = z.union([
  z.array(ClaimSchema),
  z.object({ records: z.array(ClaimSchema) }),
  z.object({ claims: z.array(ClaimSchema) }),
]);

function loadCorpusUncached(): CorpusData {
  const pollingFile = readJsonFile(
    "processed/candidates_polling.json",
    CandidatesPollingFileSchema,
  );
  const pollsFile = readJsonFile("processed/polls.json", PollsExportFileSchema);
  const candidatesSeed = readJsonFile(
    "raw/candidates_2027_seed.json",
    CandidatesSeedFileSchema,
  );
  const parliamentaryFile = readJsonFile(
    "raw/parliamentary_ids.json",
    ParliamentaryIdsFileSchema,
  );
  // Validate portrait_sources.json strictly at build time (credits read from portraits/manifest.json)
  readJsonFile("raw/portrait_sources.json", PortraitSourcesFileSchema);
  const stancesSeed = readJsonFile(
    "seeds/candidate_stances_seed.json",
    CandidateStancesSeedFileSchema,
  );
  const topicBriefsFile = readJsonFile(
    "seeds/topic_briefs_seed.json",
    TopicBriefsSeedFileSchema,
  );
  const quizItemsFile = readJsonFile(
    "seeds/quiz_items_seed.json",
    QuizItemsSeedFileSchema,
  );
  const calibrationFile = readJsonFile(
    "calibration/benchmark_claims.json",
    CalibrationBenchmarkFileSchema,
  );
  const initialClaimsFile = readOptionalJsonFile(
    "raw/initial_claims_seed.json",
    InitialClaimsSeedFileSchema,
  );
  const batch002ClaimsFile = readOptionalJsonFile(
    "raw/claims_batch_002_seed.json",
    InitialClaimsSeedFileSchema,
  );
  const portraitManifest = readOptionalJsonFile(
    "portraits/manifest.json",
    PortraitManifestFileSchema,
  );
  const processedClaimsRaw = readOptionalJsonFile(
    "processed/claims.json",
    ProcessedClaimsEnvelopeSchema,
  );
  const auditReport = readOptionalJsonFile(
    "exports/latest/audit_report.json",
    AuditReportSchema,
  );
  const parliamentaryConsistencyFile = readOptionalJsonFile(
    "processed/parliamentary_consistency.json",
    ParliamentaryConsistencyFileSchema,
  );

  // Merge quiz items with verified candidate stances from candidate_stances_seed.json
  const quizItems: HydratedQuizItem[] = quizItemsFile.quiz_items.map((item) => {
    const positions = stancesSeed.stances_by_quiz_item[item.id] ?? [];
    return {
      id: item.id,
      tier: item.tier,
      domain: item.domain,
      statement: item.statement,
      axis_weights: item.axis_weights,
      polarity: item.polarity,
      information_gain: null,
      candidate_positions: positions,
      scientific_context: item.scientific_context,
      linked_topic_brief_ids: item.linked_topic_brief_id
        ? [item.linked_topic_brief_id]
        : [],
      linked_claim_ids: [],
      chesDimension: item.ches_dimension,
      marporCodes: item.marpor_codes,
      linkedTopicBriefId: item.linked_topic_brief_id,
    };
  });

  // Load evaluated claims if available, otherwise expose extracted Stage-1 claims honestly
  // with evaluation=null ("Blinded audit in progress") — never inventing scores.
  const evaluatedClaims: Claim[] = processedClaimsRaw
    ? Array.isArray(processedClaimsRaw)
      ? processedClaimsRaw
      : "records" in processedClaimsRaw
        ? processedClaimsRaw.records
        : processedClaimsRaw.claims
    : [];

  const evaluatedById = new Map(evaluatedClaims.map((c) => [c.id, c]));
  // Resolve exact French source outlet names across both Batch 001 and Batch 002 seed files
  const seedOutletById = new Map<string, string>();
  for (const seedClaim of [
    ...(initialClaimsFile?.claims ?? []),
    ...(batch002ClaimsFile?.claims ?? []),
  ]) {
    seedOutletById.set(seedClaim.id, seedClaim.source_outlet);
  }
  const claims: HydratedClaim[] = [];

  for (const evaluated of evaluatedClaims) {
    claims.push({
      id: evaluated.id,
      blindId: evaluated.blind_id,
      candidateId: evaluated.candidate_id,
      domain: evaluated.domain,
      sourceType: evaluated.source_type,
      claimType: evaluated.claim_type,
      verbatimQuoteFr: evaluated.verbatim_quote_fr,
      verbatimQuoteEn: evaluated.verbatim_quote_en,
      sourceUrl: evaluated.source_url,
      sourceOutlet: seedOutletById.get(evaluated.id) ?? null,
      archiveUrl: evaluated.archive_url ?? null,
      youtubeVideoId: evaluated.youtube_video_id ?? null,
      youtubeTimestampSeconds: evaluated.youtube_timestamp_seconds ?? null,
      statementDate: evaluated.statement_date,
      neutralProposition: evaluated.neutral_proposition,
      evaluation: evaluated.evaluation ?? null,
      citations: evaluated.citations,
      revisions: evaluated.revisions,
      auditStatus: evaluated.evaluation
        ? "evaluated"
        : "blind_audit_in_progress",
    });
  }

  for (const seedClaim of initialClaimsFile?.claims ?? []) {
    if (evaluatedById.has(seedClaim.id)) continue;
    claims.push({
      id: seedClaim.id,
      blindId: null,
      candidateId: seedClaim.candidate_id,
      domain: seedClaim.domain,
      sourceType: seedClaim.source_type,
      claimType: seedClaim.claim_type,
      verbatimQuoteFr: seedClaim.verbatim_quote_fr,
      verbatimQuoteEn: seedClaim.verbatim_quote_en,
      sourceUrl: seedClaim.source_url,
      sourceOutlet: seedClaim.source_outlet,
      archiveUrl: seedClaim.archive_url ?? null,
      youtubeVideoId: null,
      youtubeTimestampSeconds: null,
      statementDate: seedClaim.statement_date,
      neutralProposition: seedClaim.neutral_proposition,
      evaluation: null,
      citations: [],
      revisions: [],
      auditStatus: "blind_audit_in_progress",
    });
  }

  // Lookup maps
  const seedById = new Map(candidatesSeed.candidates.map((c) => [c.id, c]));
  const parlById = new Map(
    parliamentaryFile.candidates.map((p) => [p.candidate_id, p]),
  );
  const parlConsistencyById = new Map(
    (parliamentaryConsistencyFile?.candidates ?? []).map((entry) => [
      entry.candidate_id,
      entry,
    ]),
  );
  const manifestCreditById = new Map(
    (portraitManifest?.credits ?? []).map((c) => [c.candidate_id, c]),
  );
  const coreQuizItems = quizItems.filter((q) => q.tier === "core_15");
  const coreItemsTotal = coreQuizItems.length;
  const hydratedStanceQuizItems = quizItems.filter(
    (q) => q.candidate_positions.length > 0,
  );
  const coverageQuizItems =
    hydratedStanceQuizItems.length > 0 ? hydratedStanceQuizItems : coreQuizItems;
  const stanceItemsTotal = coverageQuizItems.length;

  // Build hydrated candidate list ordered by polling weight desc (from candidates_polling.json)
  const candidates: HydratedCandidate[] = pollingFile.candidates.map(
    (entry, idx) => {
      const seed = seedById.get(entry.candidate_id);
      const parl = parlById.get(entry.candidate_id) ?? null;
      const portraitCredit = manifestCreditById.get(entry.candidate_id) ?? null;
      const ches = stancesSeed.ches_reference_coords[entry.candidate_id] ?? null;
      const chesRef =
        ches &&
        ches.ches_available &&
        ches.normalized_x !== null &&
        ches.normalized_y !== null
          ? { x: ches.normalized_x, y: ches.normalized_y }
          : null;

      const coords = computeCandidateCoordinates(
        entry.candidate_id,
        quizItems,
        chesRef,
      );

      const codedStanceCount = coverageQuizItems.reduce((count, item) => {
        const position = item.candidate_positions.find(
          (pos) => pos.candidate_id === entry.candidate_id,
        );
        return position && position.stance !== null ? count + 1 : count;
      }, 0);

      const coreCodedStanceCount = coreQuizItems.reduce((count, item) => {
        const position = item.candidate_positions.find(
          (pos) => pos.candidate_id === entry.candidate_id,
        );
        return position && position.stance !== null ? count + 1 : count;
      }, 0);

      const candidateClaims = claims.filter(
        (c) => c.candidateId === entry.candidate_id,
      );

      // Compute consensus-weighted veracity strictly over evaluated claims
      const veracity = summarizeCandidateVeracity(
        entry.candidate_id,
        candidateClaims.map((c) => ({
          candidate_id: c.candidateId,
          domain: c.domain,
          source_type: c.sourceType,
          claim_type: c.claimType,
          statement_date: c.statementDate,
          evaluation: c.evaluation,
        })),
      );

      const maskedLetter = BLIND_LETTERS[idx % BLIND_LETTERS.length] ?? "A";
      const name = seed?.name ?? parl?.name ?? entry.candidate_id;
      const party = seed?.party ?? parl?.party ?? "";

      return {
        id: entry.candidate_id,
        name,
        shortName: deriveShortName(name),
        party,
        partyShort: derivePartyShort(party),
        politicalFamily: seed?.political_family ?? "unclassified",
        status: entry.status,
        currentRole: {
          fr: seed?.current_role_fr ?? party,
          en: seed?.current_role_en ?? party,
        },
        maskedLetter,
        portraitPlateUrl: `/portraits/plates/${entry.candidate_id}.webp`,
        blindSealUrl: `/portraits/seals/seal_${maskedLetter.toLowerCase()}.svg`,
        hasBakedPlate: portraitCredit !== null,
        portraitCredit,
        polling: entry.polling,
        coordinates: coords,
        hasCoordinates: coords !== null,
        ringColor: coords ? mineralSpectrum(coords.x) : "#6E6A62",
        chesReference: ches,
        codedStanceCount,
        stanceItemsTotal,
        coreCodedStanceCount,
        coreItemsTotal,
        parliamentary: parl,
        parliamentaryConsistency: parlConsistencyById.get(entry.candidate_id) ?? null,
        veracity,
        extractedClaimsCount: candidateClaims.length,
        claims: candidateClaims,
      };
    },
  );

  const activeCandidates = candidates.filter((c) => c.status === "active");
  const compassCandidates = activeCandidates.filter((c) => c.hasCoordinates);
  const archivedCandidates = candidates.filter((c) => c.status !== "active");

  const totalTopicCitations = topicBriefsFile.topic_briefs.reduce(
    (acc, brief) => acc + brief.citations.length,
    0,
  );
  const coreQuizItemsCount = quizItems.filter((q) => q.tier === "core_15").length;
  const deepenQuizItemsCount = quizItems.filter(
    (q) => q.tier === "deepen_pool",
  ).length;
  const totalEvaluatedClaims = claims.filter(
    (c) => c.auditStatus === "evaluated",
  ).length;

  return {
    candidates,
    activeCandidates,
    compassCandidates,
    archivedCandidates,
    polls: pollsFile.records,
    topicBriefs: topicBriefsFile.topic_briefs,
    quizItems,
    calibrationClaims: calibrationFile.claims,
    claims,
    portraitCredits: portraitManifest?.credits ?? [],
    auditReport,
    summary: {
      asOfDate: pollingFile.as_of_date,
      totalCandidates: candidates.length,
      activeCandidatesCount: activeCandidates.length,
      compassCandidatesCount: compassCandidates.length,
      archivedCandidatesCount: archivedCandidates.length,
      totalPolls: pollsFile.record_count,
      certifiedInstitutes: pollingFile.certified_institutes,
      totalTopicBriefs: topicBriefsFile.topic_briefs.length,
      totalTopicCitations,
      totalQuizItems: quizItems.length,
      coreQuizItemsCount,
      deepenQuizItemsCount,
      totalCalibrationClaims: calibrationFile.claims.length,
      totalExtractedClaims: claims.length,
      totalEvaluatedClaims,
      totalPortraitCredits: portraitManifest?.credits.length ?? 0,
      windowDays: pollingFile.window_days,
      halfLifeDays: pollingFile.half_life_days,
    },
  };
}

/**
 * Memoized build-time & server-request corpus loader.
 */
export const getCorpusData = cache(loadCorpusUncached);

export function getCandidateById(slug: string): HydratedCandidate | undefined {
  return getCorpusData().candidates.find((c) => c.id === slug);
}

export function getTopicBriefBySlug(slug: string): TopicBriefSeed | undefined {
  return getCorpusData().topicBriefs.find((b) => b.slug === slug);
}
