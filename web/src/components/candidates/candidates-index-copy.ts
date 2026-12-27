import type { AppLocale } from "@/i18n/routing";
import type { SupportTier } from "@/lib/schemas";

/** The five answers, from "no" to "yes". The same order for each candidate. */
export const TIER_ORDER: readonly SupportTier[] = [
  "contradicted",
  "mostly_contradicted",
  "mixed_nuanced",
  "mostly_supported",
  "supported",
];

/** Texts of the /candidats index. The answer words come from lib/verdict.ts. */
export interface CandidatesIndexCopy {
  rubrique: string;
  headline: (count: number) => string;
  chapo: string;
  orderAlpha: string;
  orderMasked: string;
  compare: string;
  answersHeading: string;
  checked: (count: number) => string;
  answered: (count: number) => string;
  quoted: (count: number) => string;
  dossier: string;
  /** Lead words of each group of people outside the active list. */
  otherGroups: Record<"withdrawn" | "below_threshold" | "non_qualified", string>;
  answerCount: (answer: string, count: number) => string;
}

const plural = (count: number, one: string, many: string): string =>
  count === 1 ? one : many;

export const CANDIDATES_INDEX_COPY: Record<AppLocale, CandidatesIndexCopy> = {
  fr: {
    rubrique: "Présidentielle 2027 · Les candidats",
    headline: (count) => `Les ${count} candidats, et ce qu’ils ont dit`,
    chapo:
      "Pour chacun, les affirmations vérifiées et les réponses trouvées dans les études, le droit et les comptes publics. Nous ne vérifions pas tout ce qu’un candidat dit\u202F: ces nombres ne forment pas un classement.",
    orderAlpha: "Ordre alphabétique",
    orderMasked: "Ordre des lettres",
    compare: "Comparer deux candidats",
    answersHeading: "Les preuves confirment-elles\u202F?",
    checked: (n) =>
      `${n}\u00A0${plural(n, "affirmation vérifiée", "affirmations vérifiées")}`,
    answered: (n) => `dont ${n} avec une réponse`,
    quoted: (n) => `${n}\u00A0${plural(n, "position citée", "positions citées")}`,
    dossier: "Dossier",
    otherGroups: {
      withdrawn: "Candidatures retirées\u202F:",
      below_threshold: "Sous le seuil des sondages\u202F:",
      non_qualified: "Testés dans les sondages, sans candidature\u202F:",
    },
    answerCount: (answer, n) => `${answer}\u202F: ${n}`,
  },
  en: {
    rubrique: "France 2027 · The candidates",
    headline: (count) => `The ${count} candidates, and what they said`,
    chapo:
      "For each one, the checked statements and the answers found in studies, law and public accounts. We do not check everything a candidate says: these counts are not a ranking.",
    orderAlpha: "Alphabetical order",
    orderMasked: "Order of the letters",
    compare: "Compare two candidates",
    answersHeading: "Does the evidence confirm it?",
    checked: (n) => `${n} checked ${plural(n, "statement", "statements")}`,
    answered: (n) => `${n} with an answer`,
    quoted: (n) => `${n} quoted ${plural(n, "position", "positions")}`,
    dossier: "Dossier",
    otherGroups: {
      withdrawn: "Withdrawn:",
      below_threshold: "Below the poll threshold:",
      non_qualified: "Tested in polls, not running:",
    },
    answerCount: (answer, n) => `${answer}: ${n}`,
  },
};
