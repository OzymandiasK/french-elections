import type { AppLocale } from "@/i18n/routing";

/** Reader text of the statement display. French typography: \u202F before : ; ! ? and %. */
export interface StatementCopy {
  ownWords: string;
  programme: string;
  reportedBy: (outlet: string) => string;
  translated: string;
  letter: (letter: string) => string;
  /** Label above the neutral sentence. */
  checked: string;
  /** The same label for a value choice, because nobody checked it. */
  restated: string;
  readAll: string;
  readLess: string;
  demonstration: string;
  /** Link text for a value choice. */
  whyNoGrade: string;
  sources: (count: number) => string;
  valueLine: string;
  guessPrompt: string;
  guessYes: string;
  guessNo: string;
  guessUnsure: string;
  showAnswer: string;
  youThought: (guess: Guess) => string;
  scaleLow: string;
  scaleHigh: string;
  scaleResult: (score: string) => string;
  scaleReadings: (a: string, b: string) => string;
  scaleOneReading: (a: string) => string;
  scaleNoResult: string;
}

export type Guess = "yes" | "no" | "unsure";

export const STATEMENT_COPY: Record<AppLocale, StatementCopy> = {
  fr: {
    ownWords: "Ses mots",
    programme: "Texte de sa campagne ou de son parti",
    reportedBy: (outlet) => `Propos rapportés par ${outlet}`,
    translated: "Traduit du français",
    letter: (letter) => `Candidat ${letter}`,
    checked: "Ce que nous avons vérifié",
    restated: "En d’autres termes",
    readAll: "Lire tout le passage",
    readLess: "Revenir à l’extrait",
    demonstration: "Lire la démonstration",
    whyNoGrade: "Pourquoi nous ne notons pas",
    sources: (count) => (count === 1 ? "1 source" : `${count} sources`),
    valueLine: "Nous vérifions des faits. Nous ne notons pas les valeurs.",
    guessPrompt: "Et vous, qu’en pensez-vous\u202F?",
    guessYes: "Plutôt vrai",
    guessNo: "Plutôt faux",
    guessUnsure: "Je ne sais pas",
    showAnswer: "Voir la réponse",
    youThought: (guess) =>
      guess === "yes"
        ? "Vous pensiez\u202F: plutôt vrai."
        : guess === "no"
          ? "Vous pensiez\u202F: plutôt faux."
          : "Vous n’aviez pas d’avis.",
    scaleLow: "contredit",
    scaleHigh: "confirmé",
    scaleResult: (score) => `Résultat\u202F: ${score} sur 100.`,
    scaleReadings: (a, b) => `Les deux lectures\u202F: ${a} et ${b}.`,
    scaleOneReading: (a) => `Une seule lecture notée\u202F: ${a}.`,
    scaleNoResult: "Pas de résultat\u202F: les preuves ne suffisent pas.",
  },
  en: {
    ownWords: "In their words",
    programme: "Text of the campaign or party",
    reportedBy: (outlet) => `As reported by ${outlet}`,
    translated: "Translated from French",
    letter: (letter) => `Candidate ${letter}`,
    checked: "What we checked",
    restated: "In other words",
    readAll: "Read the whole passage",
    readLess: "Back to the excerpt",
    demonstration: "Read the full check",
    whyNoGrade: "Why we do not grade it",
    sources: (count) => (count === 1 ? "1 source" : `${count} sources`),
    valueLine: "We check facts. We do not grade values.",
    guessPrompt: "What do you think?",
    guessYes: "Probably true",
    guessNo: "Probably false",
    guessUnsure: "I don’t know",
    showAnswer: "Show the answer",
    youThought: (guess) =>
      guess === "yes"
        ? "You thought: probably true."
        : guess === "no"
          ? "You thought: probably false."
          : "You had no view.",
    scaleLow: "contradicted",
    scaleHigh: "confirmed",
    scaleResult: (score) => `Result: ${score} out of 100.`,
    scaleReadings: (a, b) => `The two readings: ${a} and ${b}.`,
    scaleOneReading: (a) => `Only one reading scored: ${a}.`,
    scaleNoResult: "No result: the evidence is not sufficient.",
  },
};
