import fs from "node:fs";
import path from "node:path";
import { cache } from "react";
import { z } from "zod";
import { getCorpusData, type HydratedClaim } from "./data";
import {
  NON_EMPTY_STR,
  type BilingualText,
  type ClaimSourceType,
  type ClaimType,
  type ConsensusStrength,
  type PolicyDomain,
  type SupportTier,
} from "./schemas";
import { verdictKind, type VerdictKind } from "./verdict";

/**
 * Server-side view of the claims for display (home, /verifications, candidate pages).
 * It joins `processed/claims.json` with `processed/claim_display.json` (display text only).
 * It changes no claim and no score.
 */

/** Who speaks in the stored quote. Only `direct` gets quotation marks. */
export const QuoteKindSchema = z.enum(["direct", "programme", "reported"]);
export type QuoteKind = z.infer<typeof QuoteKindSchema>;

export const ClaimDisplaySchema = z
  .object({
    id: NON_EMPTY_STR,
    quote_kind: QuoteKindSchema,
    /** Exact part of `verbatim_quote_fr`: the words that the check tests. */
    focus_fr: NON_EMPTY_STR.nullable(),
    /** Exact part of `verbatim_quote_en`. */
    focus_en: NON_EMPTY_STR.nullable(),
    /** One sentence from the synthesis. Null when the claim has no evaluation. */
    note: z.object({ fr: NON_EMPTY_STR, en: NON_EMPTY_STR }).strict().nullable(),
  })
  .strict();
export type ClaimDisplay = z.infer<typeof ClaimDisplaySchema>;

export const ClaimDisplayFileSchema = z
  .object({
    schema_version: NON_EMPTY_STR,
    generated_at: NON_EMPTY_STR,
    claims_sha256: z.string().regex(/^[0-9a-f]{64}$/),
    method: NON_EMPTY_STR,
    records: z.array(ClaimDisplaySchema),
  })
  .strict();

/** Who made the statement. In masked mode, show only `letter` and `sealUrl`. */
export interface StatementSpeaker {
  id: string;
  name: string;
  shortName: string;
  party: string;
  letter: string;
  portraitUrl: string;
  sealUrl: string;
  ringColor: string;
  ringColorDark: string;
}

/** One statement, ready for display. It is a plain object, safe for client components. */
export interface StatementView {
  id: string;
  /** Address of the statement. It never contains the name of a person or a party. */
  slug: string;
  speaker: StatementSpeaker;
  domain: PolicyDomain;
  claimType: ClaimType;
  sourceType: ClaimSourceType;
  date: string;
  sourceUrl: string;
  sourceOutlet: string | null;
  quoteKind: QuoteKind;
  quote: BilingualText;
  focus: { fr: string | null; en: string | null };
  /** Neutral sentence that the check tests. It names nobody, so masked mode uses it. */
  proposition: BilingualText;
  note: BilingualText | null;
  kind: VerdictKind;
  tier: SupportTier | null;
  consensus: ConsensusStrength | null;
  /** 0 = contradicted, 100 = supported. Null when the statement has no score. */
  score: number | null;
  /** The two blind readings, lowest first. Empty when no reading has a score. */
  readings: number[];
  /** True when the two readings differed and an arbiter decided. */
  arbitrated: boolean;
  citationCount: number;
}

const DISPLAY_PATH = path.resolve(
  process.cwd(),
  "..",
  "data",
  "processed",
  "claim_display.json",
);

const loadDisplay = cache((): Map<string, ClaimDisplay> => {
  // Without this file the pages would lose the notes and say nothing. Stop instead.
  if (!fs.existsSync(DISPLAY_PATH)) throw new Error(`Missing data file: ${DISPLAY_PATH}`);
  const file = ClaimDisplayFileSchema.parse(
    JSON.parse(fs.readFileSync(DISPLAY_PATH, "utf-8")),
  );
  return new Map(file.records.map((record) => [record.id, record]));
});

const STOP_WORDS = new Set(
  (
    "a afin ainsi au aux avec c ce ces cet cette d dans de des du elle en entre est et il ils l la le les " +
    "leur leurs n ne on ou par pas plus pour qu que qui s sa sans se ses si son sont sous sur un une vers y"
  ).split(" "),
);

/** Build the address from the neutral sentence and the blind id. It is stable and blind-safe. */
export function statementSlug(propositionFr: string, blindId: string): string {
  const words = propositionFr
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/œ/g, "oe")
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length > 1 && !STOP_WORDS.has(word) && word !== "france");
  return [...words.slice(0, 5), blindId.slice(0, 8)].join("-");
}

function toStatement(
  claim: HydratedClaim,
  speaker: StatementSpeaker,
  display: ClaimDisplay | undefined,
): StatementView {
  const evaluation = claim.evaluation;
  const cross = evaluation?.cross_model_scores ?? null;
  const tier = evaluation?.support_tier ?? null;
  const consensus = evaluation?.consensus_strength ?? null;
  return {
    id: claim.id,
    slug: statementSlug(claim.neutralProposition.fr, claim.blindId ?? claim.id),
    speaker,
    domain: claim.domain,
    claimType: claim.claimType,
    sourceType: claim.sourceType,
    date: claim.statementDate,
    sourceUrl: claim.sourceUrl,
    sourceOutlet: claim.sourceOutlet,
    // Without a display record, the page must not present the text as the exact words.
    quoteKind: display?.quote_kind ?? "reported",
    quote: { fr: claim.verbatimQuoteFr, en: claim.verbatimQuoteEn },
    focus: { fr: display?.focus_fr ?? null, en: display?.focus_en ?? null },
    proposition: claim.neutralProposition,
    note: display?.note ?? null,
    kind: verdictKind({ claimType: claim.claimType, tier, consensus }),
    tier,
    consensus,
    score: evaluation?.empirical_support_score ?? null,
    readings: [cross?.gemini_score ?? null, cross?.claude_score ?? null]
      .filter((value): value is number => value !== null)
      .sort((a, b) => a - b),
    arbitrated: cross?.reconciliation_triggered ?? false,
    citationCount: claim.citations.length,
  };
}

/** All statements, newest first. The order does not use the score or the candidate. */
export const getStatements = cache((): StatementView[] => {
  const corpus = getCorpusData();
  const display = loadDisplay();
  const speakers = new Map<string, StatementSpeaker>(
    corpus.candidates.map((c) => [
      c.id,
      {
        id: c.id,
        name: c.name,
        shortName: c.shortName,
        party: c.party,
        letter: c.maskedLetter,
        portraitUrl: c.portraitPlateUrl,
        sealUrl: c.blindSealUrl,
        ringColor: c.ringColor,
        ringColorDark: c.ringColorDark,
      },
    ]),
  );
  return corpus.claims
    .flatMap((claim) => {
      const speaker = speakers.get(claim.candidateId);
      return speaker ? [toStatement(claim, speaker, display.get(claim.id))] : [];
    })
    .sort((a, b) => b.date.localeCompare(a.date) || a.slug.localeCompare(b.slug));
});

/** Find a statement by its address, or by the claim id (old links). */
export function getStatement(slugOrId: string): StatementView | undefined {
  return getStatements().find((s) => s.slug === slugOrId || s.id === slugOrId);
}

/** The full claim of a statement: synthesis, defence, counter-evidence, citations. */
export function getClaimOfStatement(statement: StatementView): HydratedClaim | undefined {
  return getCorpusData().claims.find((c) => c.id === statement.id);
}

/** Small seeded generator (mulberry32). The same seed gives the same order in each run. */
function seededRandom(seed: string): () => number {
  let state = 2166136261;
  for (const char of seed) {
    state = Math.imul(state ^ char.charCodeAt(0), 16777619);
  }
  return () => {
    state = (state + 0x6d2b79f5) | 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function shuffled<T>(items: readonly T[], random: () => number): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i -= 1) {
    const j = Math.floor(random() * (i + 1));
    [out[i], out[j]] = [out[j] as T, out[i] as T];
  }
  return out;
}

/**
 * The series of statements on the home page for one day (`YYYY-MM-DD`, UTC).
 *
 * Rules, the same for each candidate:
 * 1. One scored statement for each candidate that has one. The order is drawn by date.
 * 2. Two statements in a row never have the same subject when another choice exists.
 * 3. The three sides (no, in part, yes) are taken in turn when the candidate has them.
 * 4. Only statements with a display note and a quote of 320 characters or less.
 */
export function homeSeries(day: string): StatementView[] {
  const random = seededRandom(`home-${day}`);
  const side = (s: StatementView): number =>
    s.tier === "mixed_nuanced" ? 1 : s.tier === "supported" || s.tier === "mostly_supported" ? 2 : 0;
  const usable = getStatements().filter(
    (s) => s.kind === "scored" && s.note !== null && s.quote.fr.length <= 320,
  );
  const ids = shuffled([...new Set(usable.map((s) => s.speaker.id))].sort(), random);
  const firstSide = Math.floor(random() * 3);
  const series: StatementView[] = [];
  ids.forEach((id, index) => {
    const pool = shuffled(
      usable.filter((s) => s.speaker.id === id).sort((a, b) => a.id.localeCompare(b.id)),
      random,
    );
    const last = series.at(-1)?.domain;
    const wanted = (firstSide + index) % 3;
    const fresh = pool.filter((s) => s.domain !== last);
    const from = fresh.length > 0 ? fresh : pool;
    const pick = from.find((s) => side(s) === wanted) ?? from[0];
    if (pick) series.push(pick);
  });
  return series;
}
