import fs from "node:fs";
import path from "node:path";
import { cache } from "react";
import { z } from "zod";
import { getCorpusData } from "./data";
import { hasPublishedQuote, isEvidenceUnderReview, isReportedText } from "./evidence";
import {
  CORE_DOMAINS,
  type BilingualText,
  type LikertValue,
  type PolicyDomain,
} from "./schemas";

/**
 * Server view of the candidate positions on the 40 public questions.
 * It joins `quizItems[].candidate_positions` (value, quote, source, rationale)
 * with `data/seeds/stance_evidence.json` (quote level and date).
 * A position is not graded: this module holds no verdict.
 */

/**
 * Who wrote the quote.
 * - `S1`: the exact words of the person.
 * - `S2`: the site or the signed programme of the candidate.
 * - `S3`: the site of the party that the person leads.
 */
export type QuoteLevel = "S1" | "S2" | "S3";

export interface PositionQuoteData {
  /** Exact text, as the source publishes it. */
  text: string;
  level: QuoteLevel | null;
  /** True when an S1 text is a sentence of the press around the words of the person. */
  reported: boolean;
  /** ISO date (YYYY-MM-DD), or null. */
  date: string | null;
  /** True when the source gives no date and the team estimated it. */
  dateEstimated: boolean;
  url: string | null;
  archiveUrl: string | null;
}

/** One question and the position of one candidate. Plain object, safe for client components. */
export interface PositionRow {
  itemId: string;
  domain: PolicyDomain;
  question: BilingualText;
  stance: LikertValue | null;
  /** Null when there is no published quote. */
  quote: PositionQuoteData | null;
  /** A coded position with no published quote. */
  underReview: boolean;
  rationale: BilingualText | null;
}

export interface PositionGroup {
  domain: PolicyDomain;
  rows: PositionRow[];
}

export interface CandidatePositions {
  candidateId: string;
  questionCount: number;
  /** Questions with a position (stance is not null). */
  positionCount: number;
  /** Positions with a published quote. */
  quotedCount: number;
  groups: PositionGroup[];
}

const EvidenceCellSchema = z
  .object({
    candidate_id: z.string(),
    item_id: z.string(),
    quote: z
      .object({
        text: z.string(),
        date: z.string().nullable().optional(),
        url: z.string().nullable().optional(),
        archive_url: z.string().nullable().optional(),
        level: z.enum(["S1", "S2", "S3"]).nullable().optional(),
      })
      .passthrough()
      .nullable(),
  })
  .passthrough();

const EvidenceFileSchema = z
  .object({ cells: z.array(EvidenceCellSchema) })
  .passthrough();

type EvidenceCell = z.infer<typeof EvidenceCellSchema>;

const EVIDENCE_PATH = path.resolve(
  process.cwd(),
  "..",
  "data",
  "seeds",
  "stance_evidence.json",
);

/** Reads the evidence file once. A missing file gives an empty map. */
const getEvidenceCells = cache((): Map<string, EvidenceCell> => {
  if (!fs.existsSync(EVIDENCE_PATH)) return new Map();
  const raw: unknown = JSON.parse(fs.readFileSync(EVIDENCE_PATH, "utf8"));
  const file = EvidenceFileSchema.parse(raw);
  return new Map(file.cells.map((c) => [`${c.candidate_id}|${c.item_id}`, c]));
});

/** The pipeline writes "date estimée" in the rationale when the source has no date. */
function isDateEstimated(rationale: BilingualText | null | undefined): boolean {
  return /date estim/i.test(rationale?.fr ?? "");
}

/** Returns the positions of one candidate, grouped by subject in the site order. */
export function getPositions(candidateId: string): CandidatePositions {
  const corpus = getCorpusData();
  const evidence = getEvidenceCells();
  const name = corpus.candidates.find((c) => c.id === candidateId)?.name ?? "";
  const lastName = name.split(" ").at(-1) ?? "";

  const rows: PositionRow[] = corpus.quizItems.map((item) => {
    const position =
      item.candidate_positions.find((p) => p.candidate_id === candidateId) ?? null;
    const cell = evidence.get(`${candidateId}|${item.id}`);
    const stance = position?.stance ?? null;
    const published = stance !== null && hasPublishedQuote(position);
    const text = (position?.verbatim_quote_fr ?? "").trim();
    const level = cell?.quote?.level ?? null;
    const quote: PositionQuoteData | null = published
      ? {
          text,
          level,
          reported: level === "S1" && lastName !== "" && isReportedText(text, lastName),
          date: cell?.quote?.date ?? null,
          dateEstimated: isDateEstimated(position?.rationale),
          url: position?.source_urls[0] ?? cell?.quote?.url ?? null,
          archiveUrl: cell?.quote?.archive_url ?? null,
        }
      : null;
    return {
      itemId: item.id,
      domain: item.domain,
      question: item.statement,
      stance,
      quote,
      underReview: isEvidenceUnderReview(position),
      rationale: position?.rationale ?? null,
    };
  });

  const groups = CORE_DOMAINS.map((domain) => ({
    domain,
    rows: rows.filter((r) => r.domain === domain),
  })).filter((g) => g.rows.length > 0);

  return {
    candidateId,
    questionCount: rows.length,
    positionCount: rows.filter((r) => r.stance !== null).length,
    quotedCount: rows.filter((r) => r.quote !== null).length,
    groups,
  };
}
