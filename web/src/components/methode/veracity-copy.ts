import type { AppLocale } from "@/i18n/routing";
import type { ConsensusStrength, SupportTier } from "@/lib/schemas";
import { NNBSP, formatNumber, formatPercent } from "@/lib/typography";

/**
 * Bilingual copy for the "score uncertainty" section of /methode.
 * French follows the Imprimerie nationale rules: U+202F before : ; ! ? and %.
 * The copy has no candidate name. Names come from the component, and only in unmasked mode.
 */

export interface VeracityMethodParams {
  resamples: number;
  ciLevel: number;
  seed: number;
  pairsSeparable: number;
  pairsTotal: number;
  threshold: number;
  margin: number;
}

export function getVeracityMethodCopy(locale: AppLocale, p: VeracityMethodParams) {
  const level = formatPercent(p.ciLevel * 100, locale, 0);
  const resamples = formatNumber(p.resamples, locale, 0);
  const margin = formatNumber(p.margin, locale, 0);
  if (locale === "en") {
    return {
      kicker: "Score uncertainty",
      heading: "A veracity score is an estimate, not a ranking",
      lead: `Each score rests on a small number of scored claims. The site shows a ${level} interval, the number of scored claims and a coarse band. It never orders candidates by veracity.`,
      intervalTitle: "95% interval",
      intervalBody: `The interval comes from ${resamples} bootstrap resamples of the scored claims of one candidate, drawn with replacement (seed ${p.seed}). It applies to the score for all claims only. A filter on domain, source type or date shows no interval.`,
      separabilityTitle: "Separability of candidates",
      separabilityBody: `${p.pairsSeparable} of ${p.pairsTotal} pairs differ at 95%. Two candidates differ when the 95% interval of the difference of their scores excludes 0. For the other pairs, the data cannot give an order.`,
      fewClaimsTitle: "Few claims",
      fewClaimsBody: `A candidate with fewer than ${p.threshold} scored claims gets the mark “Few claims”. The interval is not reliable for this candidate.`,
      bandsTitle: "Bands and band edges",
      bandsBody: `The five bands are half-open: [0, 20), [20, 40), [40, 60), [60, 80) and [80, 100]. A score of 60.0 is “Mostly yes”. A score of 59.9 is “In part”. A score less than ${margin} point from an edge is marked, because a small change in the data can change its band.`,
      markedLabel: "Scores less than 1 point from a band edge",
      markedNone: "No score is less than 1 point from a band edge.",
      balancedTitle: "Balanced score",
      balancedBody:
        "The balanced score gives the same weight to each cell of domain and claim type that has at least one scored claim. It shows how much the headline score depends on the cells with many claims.",
      sensitivityTitle: "Sensitivity to the weights",
      sensitivityBody:
        "Each column recomputes every score with other weights for consensus strength. The number in brackets is the rank in that column. Ranks only test the stability of the scores. They are not a ranking of candidates. Rows are in alphabetical order.",
      swipeHint: "Swipe horizontally to view all columns →",
      candidateCol: "Candidate",
      rankWord: "rank",
      spearmanRow: "Spearman rank correlation with the base scheme",
      tableCaption: "Veracity score and rank by weighting scheme",
      weightsNote: "Weights: strong consensus / moderate / contested.",
    };
  }
  return {
    kicker: "Incertitude des scores",
    heading: "Un score de véracité est une estimation, pas un classement",
    lead: `Chaque score repose sur un petit nombre d’affirmations notées. Le site donne un intervalle à ${level}, le nombre d’affirmations notées et un niveau grossier. Il ne classe jamais les candidats par véracité.`,
    intervalTitle: `Intervalle à 95${NNBSP}%`,
    intervalBody: `L’intervalle vient de ${resamples} rééchantillonnages bootstrap des affirmations notées d’un candidat, tirées avec remise (graine ${p.seed}). Il vaut pour le score de toutes les affirmations seulement. Un filtre par domaine, type de source ou date n’affiche pas d’intervalle.`,
    separabilityTitle: "Séparabilité des candidats",
    separabilityBody: `${p.pairsSeparable} paires sur ${p.pairsTotal} se distinguent à 95${NNBSP}%. Deux candidats se distinguent quand l’intervalle à 95${NNBSP}% de la différence de leurs scores exclut 0. Pour les autres paires, les données ne permettent pas de les ordonner.`,
    fewClaimsTitle: "Peu d’affirmations",
    fewClaimsBody: `Un candidat avec moins de ${p.threshold} affirmations notées reçoit la mention «${NNBSP}Peu d’affirmations${NNBSP}». L’intervalle n’est pas fiable pour ce candidat.`,
    bandsTitle: "Niveaux et limites de niveau",
    bandsBody: `Les cinq niveaux sont semi-ouverts${NNBSP}: [0${NNBSP}; 20[, [20${NNBSP}; 40[, [40${NNBSP}; 60[, [60${NNBSP}; 80[ et [80${NNBSP}; 100]. Un score de 60,0 donne «${NNBSP}Plutôt oui${NNBSP}». Un score de 59,9 donne «${NNBSP}En partie${NNBSP}». Un score à moins de ${margin} point d’une limite est marqué, car une petite variation des données peut changer son niveau.`,
    markedLabel: "Scores à moins de 1 point d’une limite de niveau",
    markedNone: "Aucun score n’est à moins de 1 point d’une limite de niveau.",
    balancedTitle: "Score équilibré",
    balancedBody:
      "Le score équilibré donne le même poids à chaque case domaine × nature d’affirmation qui compte au moins une affirmation notée. Il montre dans quelle mesure le score principal dépend des cases les plus fournies.",
    sensitivityTitle: "Sensibilité aux pondérations",
    sensitivityBody:
      "Chaque colonne recalcule tous les scores avec d’autres poids pour la force du consensus. Le nombre entre parenthèses est le rang dans cette colonne. Les rangs servent seulement à tester la stabilité des scores. Ils ne forment pas un classement des candidats. Les lignes suivent l’ordre alphabétique.",
    swipeHint: "Faites défiler horizontalement pour voir toutes les colonnes →",
    candidateCol: "Candidat",
    rankWord: "rang",
    spearmanRow: "Corrélation de rang de Spearman avec le schéma de base",
    tableCaption: "Score de véracité et rang selon le schéma de pondération",
    weightsNote: `Poids${NNBSP}: consensus fort / modéré / débattu.`,
  };
}

/* ------------------------------------------------------------------ */
/* "Lire une réponse": the words of a verdict, the bands of the score  */
/* and the names in the open data, given one time on the method page.  */
/* ------------------------------------------------------------------ */

export interface VerdictReadingCopy {
  kicker: string;
  title: string;
  questionLabel: string;
  questionWhy: string;
  answersCaption: string;
  colAnswer: string;
  colBand: string;
  colData: string;
  colMeaning: string;
  /** From yes to no, in the order of ANSWER_ORDER. */
  bands: Record<SupportTier, { band: string; meaning: string }>;
  evidenceCaption: string;
  colEvidence: string;
  colWeight: string;
  evidence: Record<ConsensusStrength, { meaning: string }>;
  dataNote: string;
  notes: ReadonlyArray<{ title: string; body: string }>;
  whoTitle: string;
  whoIntro: string;
  whoDirect: string;
  whoProgramme: string;
  whoReported: string;
}

export const VERDICT_READING_COPY: Record<AppLocale, VerdictReadingCopy> = {
  fr: {
    kicker: "1 · Lire une réponse",
    title: "Une seule question, cinq réponses possibles",
    questionLabel: "La question posée à chaque affirmation vérifiable",
    questionWhy:
      "Elle porte sur l’affirmation elle-même, pas sur la mesure proposée. Demander «\u202Fest-ce faisable\u202F?\u202F» inverserait la réponse pour une phrase comme «\u202Fcette réforme est impossible sans changer la Constitution\u202F».",
    answersCaption: "La réponse vient d’un résultat de 0 à 100. Chaque tranche a un mot.",
    colAnswer: "Réponse",
    colBand: "Résultat sur 100",
    colData: "Dans les données ouvertes",
    colMeaning: "Ce que cela veut dire",
    bands: {
      supported: {
        band: "80 à 100",
        meaning: "Les données officielles ou les synthèses de recherche confirment l’affirmation.",
      },
      mostly_supported: {
        band: "60 à moins de 80",
        meaning: "L’ordre de grandeur est juste, avec une incertitude connue.",
      },
      mixed_nuanced: {
        band: "40 à moins de 60",
        meaning: "Une partie est exacte, une autre non, ou tout dépend des hypothèses.",
      },
      mostly_contradicted: {
        band: "20 à moins de 40",
        meaning: "La plupart des travaux concluent en sens contraire.",
      },
      contradicted: {
        band: "0 à moins de 20",
        meaning: "Les mesures ou le droit en vigueur contredisent l’affirmation.",
      },
    },
    evidenceCaption:
      "Sous la réponse, un second mot dit la solidité des preuves. Il fixe aussi le poids de l’affirmation dans les moyennes.",
    colEvidence: "Preuves",
    colWeight: "Poids",
    evidence: {
      high: {
        meaning: "Méta-analyses concordantes ou statistique publique directe (Insee, Eurostat, Cour des comptes).",
      },
      moderate: {
        meaning: "Plusieurs études relues par des pairs, ou des modèles publics avec une marge connue.",
      },
      contested: {
        meaning: "Des écoles de recherche reconnues ne sont pas d’accord. La page montre leurs arguments.",
      },
      insufficient_data: {
        meaning: "Pas assez de travaux vérifiables. Pas de résultat, et rien dans les moyennes.",
      },
    },
    dataNote:
      "Les fichiers téléchargeables gardent les noms techniques (champs support_tier et consensus_strength). Les bornes et les poids sont les mêmes que sur le site.",
    notes: [
      {
        title: "«\u202FOn ne peut pas trancher\u202F» n’est pas au milieu de l’échelle",
        body: "Quand les preuves ne suffisent pas, nous ne donnons pas de résultat. Placer l’affirmation au milieu ferait croire à une réponse «\u202FEn partie\u202F». Elle reste publiée avec ses sources, et ne compte dans aucune moyenne.",
      },
      {
        title: "Un «\u202FChoix de valeur\u202F» n’a pas de réponse",
        body: "«\u202FLa justice sociale doit passer avant la croissance\u202F» exprime une préférence. Aucune donnée ne peut la confirmer ou la contredire. Nous la reformulons en termes neutres, sans la noter, et elle n’entre dans aucun calcul.",
      },
      {
        title: "Une réponse porte sur une phrase, pas sur une personne",
        body: "Nous vérifions les affirmations une à une. Un «\u202FNon\u202F» dit que les preuves contredisent cette phrase. Il ne dit rien de l’honnêteté de la personne qui l’a dite. Nous ne classons pas les candidats.",
      },
    ],
    whoTitle: "Qui parle dans une citation",
    whoIntro: "Un mot au-dessus de chaque texte dit d’où il vient.",
    whoDirect: "les mots exacts du candidat, dits ou signés, entre guillemets.",
    whoProgramme: "un passage du programme, d’un tract ou d’un site, sans guillemets.",
    whoReported: "un média résume les propos. Nous nommons le média, sans guillemets.",
  },
  en: {
    kicker: "1 · Reading an answer",
    title: "One question, five possible answers",
    questionLabel: "The question asked of each checkable statement",
    questionWhy:
      "It is about the statement itself, not about the measure. Asking “is it feasible?” would turn the answer around for a sentence such as “this reform is impossible without a new constitution”.",
    answersCaption: "The answer comes from a result from 0 to 100. Each band has one word.",
    colAnswer: "Answer",
    colBand: "Result out of 100",
    colData: "In the open data",
    colMeaning: "What it means",
    bands: {
      supported: {
        band: "80 to 100",
        meaning: "Official data or research syntheses confirm the statement.",
      },
      mostly_supported: {
        band: "60 to under 80",
        meaning: "The order of magnitude is right, with a known uncertainty.",
      },
      mixed_nuanced: {
        band: "40 to under 60",
        meaning: "Part is right and part is not, or it all depends on the assumptions.",
      },
      mostly_contradicted: {
        band: "20 to under 40",
        meaning: "Most studies come to the opposite conclusion.",
      },
      contradicted: {
        band: "0 to under 20",
        meaning: "Measurements or the law in force contradict the statement.",
      },
    },
    evidenceCaption:
      "Under the answer, a second phrase gives the strength of the evidence. It also sets the weight of the statement in averages.",
    colEvidence: "Evidence",
    colWeight: "Weight",
    evidence: {
      high: {
        meaning: "Meta-analyses that agree, or direct official statistics (Insee, Eurostat, Cour des comptes).",
      },
      moderate: {
        meaning: "Several peer-reviewed studies, or public models with a known margin.",
      },
      contested: {
        meaning: "Recognised schools of research disagree. The page shows their arguments.",
      },
      insufficient_data: {
        meaning: "Not enough checkable research. No result, and nothing in the averages.",
      },
    },
    dataNote:
      "The download files keep the technical names (fields support_tier and consensus_strength). The bands and the weights are the same as on the site.",
    notes: [
      {
        title: "“The evidence cannot settle it” is not the middle of the scale",
        body: "When the evidence is not sufficient, we give no result. A place in the middle would suggest the answer “In part”. The statement stays published with its sources, and counts in no average.",
      },
      {
        title: "A “Value choice” has no answer",
        body: "“Social justice must come before growth” states a preference. No data can confirm or contradict it. We restate it in neutral words, we do not grade it, and it enters no calculation.",
      },
      {
        title: "An answer is about a sentence, not a person",
        body: "We check statements one by one. A “No” says that the evidence contradicts this sentence. It says nothing about the honesty of the person who said it. We do not rank the candidates.",
      },
    ],
    whoTitle: "Who speaks in a quote",
    whoIntro: "A label above each text says where it comes from.",
    whoDirect: "the exact words of the candidate, spoken or signed, in quotation marks.",
    whoProgramme: "a passage of the manifesto, a leaflet or a website, without quotation marks.",
    whoReported: "an outlet sums up what was said. We name the outlet, without quotation marks.",
  },
};
