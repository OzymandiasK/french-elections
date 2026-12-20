import type { AppLocale } from "@/i18n/routing";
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
      bandsBody: `The five bands are half-open: [0, 20), [20, 40), [40, 60), [60, 80) and [80, 100]. A score of 60.0 is “Mostly Supported”. A score of 59.9 is “Mixed / Nuanced”. A score less than ${margin} point from an edge is marked, because a small change in the data can change its band.`,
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
    bandsBody: `Les cinq niveaux sont semi-ouverts${NNBSP}: [0${NNBSP}; 20[, [20${NNBSP}; 40[, [40${NNBSP}; 60[, [60${NNBSP}; 80[ et [80${NNBSP}; 100]. Un score de 60,0 est «${NNBSP}Plutôt étayé${NNBSP}». Un score de 59,9 est «${NNBSP}Mitigé / Nuancé${NNBSP}». Un score à moins de ${margin} point d’une limite est marqué, car une petite variation des données peut changer son niveau.`,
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
