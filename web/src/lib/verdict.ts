import type { AppLocale } from "@/i18n/routing";
import type { ClaimType, ConsensusStrength, SupportTier } from "./schemas";

/**
 * The words of a verdict: one question, and the support tier sets one of five answers.
 * A verdict is about one statement. It is never about the honesty of a person.
 * This module holds text only: no data, no server import. Client components can use it.
 */

/**
 * - `scored`: the statement has a score, so the question has one of five answers.
 * - `open`: the evidence is not sufficient, so nobody can answer.
 * - `value`: the statement is a value choice, so the question does not exist.
 * - `pending`: the evaluation is not complete.
 */
export type VerdictKind = "scored" | "open" | "value" | "pending";

export interface VerdictInput {
  claimType: ClaimType;
  tier: SupportTier | null;
  consensus: ConsensusStrength | null;
}

export interface Verdict {
  kind: VerdictKind;
  /** The question. It is null for a value choice, because nobody can confirm it. */
  question: string | null;
  /** "Plutôt non". For the other kinds, the short text that replaces the answer. */
  answer: string;
  /** "Preuves solides". It is null when there is no evaluation. */
  evidence: string | null;
}

/**
 * One question for all types. It asks about the statement itself, not about the measure.
 * "Is it feasible?" would turn the answer around for a statement such as "this reform is
 * impossible without a new constitution".
 */
export const QUESTION: Record<AppLocale, string> = {
  fr: "Les preuves confirment-elles cette affirmation\u202F?",
  en: "Does the evidence confirm this statement?",
};

/** What kind of statement it is. The page shows this word near the subject. */
export const TYPE_WORDS: Record<AppLocale, Record<ClaimType, string>> = {
  fr: {
    empirical_fact: "Fait",
    causal_policy: "Effet d’une mesure",
    fiscal_legal_feasibility: "Faisabilité",
    normative_value: "Choix de valeur",
  },
  en: {
    empirical_fact: "Fact",
    causal_policy: "Effect of a measure",
    fiscal_legal_feasibility: "Feasibility",
    normative_value: "Value choice",
  },
};

export const ANSWERS: Record<AppLocale, Record<SupportTier, string>> = {
  fr: {
    contradicted: "Non",
    mostly_contradicted: "Plutôt non",
    mixed_nuanced: "En partie",
    mostly_supported: "Plutôt oui",
    supported: "Oui",
  },
  en: {
    contradicted: "No",
    mostly_contradicted: "Mostly no",
    mixed_nuanced: "In part",
    mostly_supported: "Mostly yes",
    supported: "Yes",
  },
};

export const EVIDENCE_WORDS: Record<AppLocale, Record<ConsensusStrength, string>> = {
  fr: {
    high: "Preuves solides",
    moderate: "Preuves partielles",
    contested: "Études divergentes",
    insufficient_data: "Preuves insuffisantes",
  },
  en: {
    high: "Strong evidence",
    moderate: "Partial evidence",
    contested: "Studies disagree",
    insufficient_data: "Not enough evidence",
  },
};

const OTHER: Record<AppLocale, Record<Exclude<VerdictKind, "scored">, string>> = {
  fr: {
    open: "On ne peut pas trancher",
    value: "Choix de valeur, ni vrai ni faux",
    pending: "Vérification en cours",
  },
  en: {
    open: "The evidence cannot settle it",
    value: "A value choice, neither true nor false",
    pending: "Check in progress",
  },
};

export function verdictKind(input: VerdictInput): VerdictKind {
  if (input.claimType === "normative_value") return "value";
  if (input.consensus === null) return "pending";
  if (input.tier === null || input.consensus === "insufficient_data") return "open";
  return "scored";
}

export function getVerdict(input: VerdictInput, locale: AppLocale): Verdict {
  const kind = verdictKind(input);
  const question = kind === "value" ? null : QUESTION[locale];
  return {
    kind,
    question,
    answer:
      kind === "scored" && input.tier !== null
        ? ANSWERS[locale][input.tier]
        : OTHER[locale][kind === "scored" ? "open" : kind],
    evidence:
      kind === "value" || input.consensus === null
        ? null
        : EVIDENCE_WORDS[locale][input.consensus],
  };
}

/**
 * A checked statement has a verdict or an open question. A value choice is restated, not
 * checked, and a pending statement is not checked yet. All counts use this function.
 */
export function isChecked(statement: { kind: VerdictKind }): boolean {
  return statement.kind === "scored" || statement.kind === "open";
}
