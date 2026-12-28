import type { AppLocale } from "@/i18n/routing";
import type { LikertValue, PolicyDomain } from "@/lib/schemas";
import type { MixedReason, QuoteLevel } from "@/lib/positions";

/** Texts for the positions section and the dossier menu. French typography: \u202F before : ; ! ? %. */
export interface PositionsCopy {
  kicker: string;
  heading: (name: string) => string;
  scope: (positions: number, questions: number) => string;
  notGraded: string;
  groupCount: (questions: number, positions: number) => string;
  stance: Record<"-1" | "-0.5" | "0" | "0.5" | "1" | "none", string>;
  /** Why a position is mixed. One sentence under the word "Partagé". */
  mixedReason: Record<MixedReason, string>;
  level: Record<QuoteLevel, string>;
  /** Label of a press sentence that holds the words of the person. */
  reported: string;
  levelUnknown: string;
  dateEstimated: string;
  archive: string;
  readMore: string;
  readLess: string;
  underReview: string;
  missingLine: (count: number, total: number) => string;
  missingWhich: string;
  maskedQuote: string;
  questionLabel: string;
  domains: Record<PolicyDomain, string>;
  backToAll: string;
  navClaims: string;
  navPositions: string;
  navReferences: string;
  navPolls: string;
  navVotes: string;
  navBudget: string;
}

const FR: PositionsCopy = {
  kicker: "Positions",
  heading: (name) => `Ce que ${name} propose`,
  scope: (positions, questions) =>
    `${positions}\u00A0positions sur ${questions}\u00A0questions, chacune avec sa source.`,
  notGraded: "Une position n’est ni vraie ni fausse\u202F: nous ne la notons pas.",
  groupCount: (questions, positions) =>
    `${positions}\u00A0position${positions > 1 ? "s" : ""} sur ${questions}`,
  stance: {
    "1": "D’accord",
    "0.5": "Plutôt d’accord",
    "0": "Partagé",
    "-0.5": "Plutôt pas d’accord",
    "-1": "Pas d’accord",
    none: "Pas de position trouvée",
  },
  mixedReason: {
    condition_refused:
      "Soutient une partie de la proposition, mais refuse l’une de ses conditions.",
    both_sides: "Soutient une partie de la proposition et en rejette une autre.",
    middle: "Défend une position intermédiaire.",
  },
  level: {
    S1: "Ses mots",
    S2: "Site du candidat",
    S3: "Site de son parti",
  },
  reported: "Propos rapportés",
  levelUnknown: "Source",
  dateEstimated: "date estimée",
  archive: "archive",
  readMore: "Lire la suite",
  readLess: "Réduire",
  underReview: "Source en cours de vérification",
  missingLine: (count, total) =>
    `Pas de position trouvée sur ${count} question${count > 1 ? "s" : ""} sur ${total}.`,
  missingWhich: "Lesquelles\u202F?",
  maskedQuote: "Citation et source voilées à l’aveugle.",
  questionLabel: "Question",
  domains: {
    economy_tax: "Économie et fiscalité",
    budget_debt: "Budget et dette",
    energy_climate: "Énergie et climat",
    immigration: "Immigration",
    security_justice: "Sécurité et justice",
    education: "Éducation",
    health: "Santé",
    europe_foreign: "Europe et international",
  },
  backToAll: "Tous les candidats",
  navClaims: "Affirmations vérifiées",
  navPositions: "Positions",
  navReferences: "Repères",
  navPolls: "Sondages",
  navVotes: "Programme et votes",
  navBudget: "Bilan budgétaire",
};

const EN: PositionsCopy = {
  kicker: "Positions",
  heading: (name) => `What ${name} proposes`,
  scope: (positions, questions) =>
    `${positions} positions on ${questions} questions, each with its source.`,
  notGraded: "A position is neither true nor false: we do not grade it.",
  groupCount: (questions, positions) =>
    `${positions} position${positions === 1 ? "" : "s"} of ${questions}`,
  stance: {
    "1": "Agree",
    "0.5": "Somewhat agree",
    "0": "Mixed",
    "-0.5": "Somewhat disagree",
    "-1": "Disagree",
    none: "No position found",
  },
  mixedReason: {
    condition_refused: "Supports part of the proposal, but refuses one of its conditions.",
    both_sides: "Supports one part of the proposal and rejects another.",
    middle: "Takes a middle position.",
  },
  level: {
    S1: "In their words",
    S2: "Candidate’s website",
    S3: "Party website",
  },
  reported: "Reported words",
  levelUnknown: "Source",
  dateEstimated: "estimated date",
  archive: "archive",
  readMore: "Read on",
  readLess: "Show less",
  underReview: "Source under review",
  missingLine: (count, total) =>
    `No position found on ${count} question${count === 1 ? "" : "s"} of ${total}.`,
  missingWhich: "Which ones?",
  maskedQuote: "Quote and source hidden in blind mode.",
  questionLabel: "Question",
  domains: {
    economy_tax: "Economy and tax",
    budget_debt: "Budget and debt",
    energy_climate: "Energy and climate",
    immigration: "Immigration",
    security_justice: "Security and justice",
    education: "Education",
    health: "Health",
    europe_foreign: "Europe and the world",
  },
  backToAll: "All candidates",
  navClaims: "Checked statements",
  navPositions: "Positions",
  navReferences: "Key figures",
  navPolls: "Polls",
  navVotes: "Programme and votes",
  navBudget: "Budget check",
};

export function getPositionsCopy(locale: AppLocale): PositionsCopy {
  return locale === "en" ? EN : FR;
}

/** Returns the words of a position. The same five words as the quiz, plus "none". */
export function stanceWords(stance: LikertValue | null, locale: AppLocale): string {
  const words = getPositionsCopy(locale).stance;
  return stance === null ? words.none : words[String(stance) as keyof typeof words];
}

/** Returns the plain words for who wrote the quote. */
export function levelWords(
  level: QuoteLevel | null,
  locale: AppLocale,
  reported = false,
): string {
  const copy = getPositionsCopy(locale);
  if (reported) return copy.reported;
  return level === null ? copy.levelUnknown : copy.level[level];
}
