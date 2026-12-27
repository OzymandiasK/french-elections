import type { AppLocale } from "@/i18n/routing";

/**
 * Reader text of the home page, French and English.
 * French typography: \u202F before : ; ! ? and %, typographic apostrophes, no em dash.
 */

const N = "\u202F";

export interface HomeCopy {
  /** The title in two parts. The second part gets the ochre line. */
  titleSaid: string;
  titleTrue: string;
  /** Sub-headline with the counts from the data. */
  lede: (checked: number, candidates: number) => string;
  seriesLabel: string;
  /** "3 sur 12". */
  position: (index: number, total: number) => string;
  next: string;
  restart: string;
  /** Text for screen readers when a new statement shows. */
  announce: (index: number, total: number) => string;
  subjectsTitle: string;
  subjectCount: (count: number) => string;
  candidatesTitle: string;
  candidateCount: (count: number) => string;
  candidateLetter: (letter: string) => string;
  orderAlpha: string;
  orderMasked: string;
  otherWays: string;
  quiz: string;
  quizNote: string;
  compass: string;
  compassNote: string;
  method: string;
  methodLink: string;
}

const plural = (n: number, one: string, many: string) => `${n}${"\u00A0"}${n > 1 ? many : one}`;

export const HOME_COPY: Record<AppLocale, HomeCopy> = {
  fr: {
    titleSaid: "Ils l’ont dit.",
    titleTrue: `Est-ce vrai${N}?`,
    lede: (checked, candidates) =>
      `${plural(checked, "affirmation", "affirmations")} de ${candidates}${"\u00A0"}candidats, ` +
      "confrontées une à une aux preuves publiques.",
    seriesLabel: "Une affirmation de chaque candidat, tour à tour",
    position: (index, total) => `${index} sur ${total}`,
    next: "Une autre affirmation",
    restart: "Revenir à la première",
    announce: (index, total) => `Affirmation ${index} sur ${total}.`,
    subjectsTitle: "Par thème",
    subjectCount: (count) => plural(count, "vérifiée", "vérifiées"),
    candidatesTitle: "Par candidat",
    candidateCount: (count) => plural(count, "affirmation vérifiée", "affirmations vérifiées"),
    candidateLetter: (letter) => `Candidat ${letter}`,
    orderAlpha: "Ordre alphabétique",
    orderMasked: "Ordre des lettres",
    otherWays: "Autrement",
    quiz: "Le quiz",
    quizNote: `vos réponses, à l’aveugle, face aux positions des candidats`,
    compass: "La boussole",
    compassNote: "les candidats placés sur deux axes",
    method:
      "Chaque affirmation passe par deux lectures indépendantes et à l’aveugle, " +
      "avec la même échelle pour tous et toutes les sources ouvertes.",
    methodLink: "Lire la méthode",
  },
  en: {
    titleSaid: "They said it.",
    titleTrue: "Is it true?",
    lede: (checked, candidates) =>
      `${checked} statements by ${candidates} candidates, each one tested against public evidence.`,
    seriesLabel: "One statement from each candidate, in turn",
    position: (index, total) => `${index} of ${total}`,
    next: "Another statement",
    restart: "Back to the first",
    announce: (index, total) => `Statement ${index} of ${total}.`,
    subjectsTitle: "By subject",
    subjectCount: (count) => `${count} checked`,
    candidatesTitle: "By candidate",
    candidateCount: (count) => (count === 1 ? "1 statement checked" : `${count} statements checked`),
    candidateLetter: (letter) => `Candidate ${letter}`,
    orderAlpha: "Alphabetical order",
    orderMasked: "Order of the letters",
    otherWays: "Other ways in",
    quiz: "The quiz",
    quizNote: "your answers, blind, against the positions of the candidates",
    compass: "The compass",
    compassNote: "the candidates placed on two axes",
    method:
      "Each statement gets two independent blind readings, " +
      "with the same scale for all and every source open.",
    methodLink: "Read the method",
  },
};
