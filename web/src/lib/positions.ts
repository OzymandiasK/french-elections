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

/**
 * Why a position is "mixed" (value 0). The pipeline gives the reason code.
 * - `condition_refused`: support for a part of the demand, but a condition is refused.
 * - `both_sides`: support for one part and rejection of another part.
 * - `middle`: a position between the two sides.
 */
export type MixedReason = "condition_refused" | "both_sides" | "middle";

const MIXED_REASONS: Record<string, MixedReason> = {
  support_part_condition_refused: "condition_refused",
  mixed_equal: "both_sides",
  balance_only: "middle",
};

/** One question and the position of one candidate. Plain object, safe for client components. */
export interface PositionRow {
  itemId: string;
  domain: PolicyDomain;
  question: BilingualText;
  stance: LikertValue | null;
  /** Null when there is no published quote. */
  quote: PositionQuoteData | null;
  /** The quotes of the other side of a mixed position. Empty for the other positions. */
  otherQuotes: PositionQuoteData[];
  /** Only for a mixed position. It names nobody, so it stays in masked mode. */
  mixedReason: MixedReason | null;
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

const EvidenceQuoteSchema = z
  .object({
    text: z.string(),
    /** The same words with French spaces and guillemets (second quotes only). */
    display_text: z.string().optional(),
    date: z.string().nullable().optional(),
    date_estimated: z.boolean().optional(),
    url: z.string().nullable().optional(),
    archive_url: z.string().nullable().optional(),
    level: z.enum(["S1", "S2", "S3"]).nullable().optional(),
  })
  .passthrough();

const EvidenceCellSchema = z
  .object({
    candidate_id: z.string(),
    item_id: z.string(),
    value_reason: z.string().nullable().optional(),
    quote: EvidenceQuoteSchema.nullable(),
    quotes_other_side: z.array(EvidenceQuoteSchema).optional(),
  })
  .passthrough();

const EvidenceFileSchema = z
  .object({ cells: z.array(EvidenceCellSchema) })
  .passthrough();

type EvidenceCell = z.infer<typeof EvidenceCellSchema>;
type EvidenceQuote = z.infer<typeof EvidenceQuoteSchema>;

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

/** True for a sentence of the press around the words of the person. */
function isReported(level: QuoteLevel | null, text: string, lastName: string): boolean {
  return level === "S1" && lastName !== "" && isReportedText(text, lastName);
}

function otherQuote(quote: EvidenceQuote, lastName: string): PositionQuoteData {
  const text = (quote.display_text ?? quote.text).trim();
  const level = quote.level ?? null;
  return {
    text,
    level,
    reported: isReported(level, text, lastName),
    date: quote.date ?? null,
    dateEstimated: quote.date_estimated ?? false,
    url: quote.url ?? null,
    archiveUrl: quote.archive_url ?? null,
  };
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
          reported: isReported(level, text, lastName),
          date: cell?.quote?.date ?? null,
          dateEstimated:
            cell?.quote?.date_estimated ?? isDateEstimated(position?.rationale),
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
      otherQuotes:
        quote && stance === 0
          ? (cell?.quotes_other_side ?? []).map((q) => otherQuote(q, lastName))
          : [],
      mixedReason: stance === 0 ? (MIXED_REASONS[cell?.value_reason ?? ""] ?? null) : null,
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
