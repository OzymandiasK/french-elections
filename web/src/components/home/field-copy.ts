import type { AppLocale } from "@/i18n/routing";
import type { SideKey } from "./evidence-field-layout";

/** Texts of the evidence field, French and English. */

const N = "\u202F";

function frCount(n: number, one: string, many: string): string {
  return `${n} ${n > 1 ? many : one}`;
}

export interface FieldCopy {
  kicker: string;
  title: (scored: number, yes: number, no: number, filtered: boolean) => string;
  scope: (from: string, to: string) => string;
  show: string;
  allSubjects: string;
  subjectLabel: string;
  seeList: string;
  axisLeft: string;
  axisRight: string;
  side: Record<SideKey, { title: string; note: string }>;
  readMore: string;
  candidate: (letter: string) => string;
  fieldLabel: (scored: number) => string;
  markLabel: (proposition: string, answer: string, evidence: string | null) => string;
  zoneCount: (n: number) => string;
}

export const FIELD_COPY: Record<AppLocale, FieldCopy> = {
  fr: {
    kicker: "Toutes les vérifications",
    title: (scored, yes, no, filtered) =>
      scored === 0
        ? "Aucune affirmation notée sur ce sujet pour l’instant."
        : `Sur ${frCount(scored, "affirmation notée", "affirmations notées")}${filtered ? " sur ce sujet" : ""}, ` +
          `${yes} ${yes > 1 ? "sont confirmées ou plutôt confirmées" : "est confirmée ou plutôt confirmée"}, ` +
          `${no} ${no > 1 ? "contredites ou plutôt contredites" : "contredite ou plutôt contredite"}.`,
    scope: (from, to) =>
      `Chaque trait est une affirmation, prononcée ou publiée entre le ${from} et le ${to}. ` +
      `Ces affirmations ne forment pas un échantillon pris au hasard dans tout ce que dit un candidat${N}: ` +
      "ce graphique ne classe personne.",
    show: "Afficher",
    allSubjects: "tous les sujets",
    subjectLabel: "Choisir un sujet",
    seeList: "Voir la liste",
    axisLeft: "Contredit par les preuves",
    axisRight: "Confirmé par les preuves",
    side: {
      open: { title: "On ne peut pas trancher", note: "Les preuves manquent. Ce n’est pas un démenti." },
      value: { title: "Choix de valeur", note: "Une préférence, ni vraie ni fausse." },
      pending: { title: "Vérification en cours", note: "La note n’est pas encore publiée." },
    },
    readMore: "Lire la démonstration",
    candidate: (letter) => `Candidat ${letter}`,
    fieldLabel: (scored) =>
      `Graphique${N}: ${scored} affirmations placées de «${N}contredit${N}» à «${N}confirmé${N}» par les preuves, ` +
      "en trois rangées selon la solidité des preuves. Flèches pour parcourir.",
    markLabel: (proposition, answer, evidence) =>
      `${proposition} ${answer}.${evidence ? ` ${evidence}.` : ""}`,
    zoneCount: (n) => String(n),
  },
  en: {
    kicker: "Every check",
    title: (scored, yes, no, filtered) =>
      scored === 0
        ? "No rated statement on this subject yet."
        : `Of ${scored} rated ${scored > 1 ? "statements" : "statement"}${filtered ? " on this subject" : ""}, ` +
          `${yes} ${yes === 1 ? "is" : "are"} confirmed or mostly confirmed, ` +
          `${no} contradicted or mostly contradicted.`,
    scope: (from, to) =>
      `Each line is one statement, made or published between ${from} and ${to}. ` +
      "These statements are not a random sample of all that a candidate says: this chart ranks nobody.",
    show: "Show",
    allSubjects: "all subjects",
    subjectLabel: "Choose a subject",
    seeList: "See the list",
    axisLeft: "Contradicted by the evidence",
    axisRight: "Confirmed by the evidence",
    side: {
      open: { title: "Cannot be settled", note: "The evidence is missing. That is not a denial." },
      value: { title: "Value choice", note: "A preference, neither true nor false." },
      pending: { title: "Check in progress", note: "The rating is not published yet." },
    },
    readMore: "Read the reasoning",
    candidate: (letter) => `Candidate ${letter}`,
    fieldLabel: (scored) =>
      `Chart: ${scored} statements placed from “contradicted” to “confirmed” by the evidence, ` +
      "in three rows by strength of evidence. Use the arrow keys.",
    markLabel: (proposition, answer, evidence) =>
      `${proposition} ${answer}.${evidence ? ` ${evidence}.` : ""}`,
    zoneCount: (n) => String(n),
  },
};

/** Curly apostrophe for display. The data keeps straight ones in some sentences. */
export function curl(text: string): string {
  return text.replace(/'/g, "\u2019");
}
