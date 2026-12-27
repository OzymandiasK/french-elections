import type { AppLocale } from "@/i18n/routing";
import type { LikertValue } from "@/lib/schemas";

/**
 * Bilingual FR/EN copy strictly local to the Quiz section (`web/src/components/quiz/`).
 * French strings follow Imprimerie nationale micro-typography:
 * - narrow no-break space (`\u202F`) before `:`, `;`, `!`, `?`, `%`
 * - French guillemets (`«\u202F…\u202F»`) and curly apostrophes (`’`)
 * - accented capitals (`É`, `È`, `Ê`, `À`, `Ç`, `Œ`)
 * - French ordinals (`1er`, `1re`, `2e`, `3e`)
 */

const NNBSP = "\u202F";

export interface QuizCopy {
  introLead: string;
  introMethodology: string;
  introBlindPledge: string;
  introViewResultsCta: string;
  introHideResultsCta: string;
  browseResultsBannerSub: string;
  browseResultsLoading: string;
  browseHistogramsSub: string;
  browseHistogramsGatedNote: (current: string, threshold: string) => string;
  browseResultsCountBadge: (count: string) => string;
  browseStartQuizCta: string;
  introStep1Title: string;
  introStep1Body: string;
  introStep2Title: string;
  introStep2Body: string;
  introStep3Title: string;
  introStep3Body: string;
  keyboardLegendTitle: string;
  keyboardLegendBody: string;
  sharedBannerKicker: string;
  sharedBannerHeading: string;
  sharedBannerSub: string;
  sharedBannerCta: string;
  sharedBannerDismiss: string;
  sharedCoordsLabel: string;
  sharedTopMatchesLabel: string;
  coreTierTag: string;
  deepenTierTag: string;
  priorityActiveLabel: string;
  priorityIdleLabel: string;
  priorityShortHint: string;
  blindReminderLine: string;
  keyboardBarHint: string;
  nextShortcutHint: string;
  skipShortcutHint: string;
  priorityShortcutHint: string;
  answeredCount: (answered: number, skipped: number) => string;
  noAnswersHeading: string;
  noAnswersBody: string;
  resultsLeadKicker: string;
  resultsCoordsSectionTitle: string;
  axisEconomicLabel: string;
  axisCulturalLabel: string;
  axisEconomicLeft: string;
  axisEconomicRight: string;
  axisCulturalTop: string;
  axisCulturalBottom: string;
  youMarkerLabel: string;
  initialCoreMarkerLabel: string;
  refinedDeltaLabel: (dx: string, dy: string) => string;
  densityToggleOn: string;
  densityToggleOff: string;
  densityLayerLegend: (n: string) => string;
  densityThresholdTitle: (current: string, threshold: string) => string;
  densityThresholdBody: string;
  optInDisclaimerBadge: string;
  compassMicroKey: string;
  compassAriaLabel: string;
  deepenPanelKicker: string;
  deepenOpenCta: (remaining: number) => string;
  deepenStopCta: string;
  deepenProgress: (added: number, totalPool: number) => string;
  deepenSubNote: string;
  deepenCompleteNote: string;
  deepenVarianceHint: string;
  deepenLiveWatchHint: string;
  checkpointKicker: string;
  checkpointHeading: string;
  checkpointBody: string;
  checkpointAntiBiasNote: string;
  checkpointContinueCta: (remaining: number) => string;
  checkpointResultsCta: string;
  checkpointBackToCoreCta: string;
  deepenStopAndViewResultsCta: string;
  deepenReturnToResultsCta: string;
  deepenStopShortcutHint: string;
  deepenKeyboardBarHint: string;
  deepenQuestionProgress: (current: number, total: number) => string;
  deepenOptionalBadge: string;
  deepenResultsActionCta: (remaining: number) => string;
  deepenPostResultsNotice: string;
  matchesHeading: string;
  matchesSubhead: (codedCount: number) => string;
  matchesUnrankedHeading: string;
  matchesUnrankedBody: string;
  matchesUnrankedRow: (compared: number, answered: number) => string;
  matchesUnrankedTag: string;
  matchesNoRanked: string;
  matchesColCandidate: string;
  matchesColAgreement: string;
  matchesColVeracity: string;
  matchesColPolling: string;
  veracityPendingShort: string;
  pilotVeracityLabel: (count: number) => string;
  partialCoverageCaveat: (coded: number, total: number) => string;
  drawerToggleOpen: string;
  drawerToggleClose: string;
  drawerSummary: (
    identical: number,
    sameSide: number,
    partial: number,
    disagree: number,
  ) => string;
  drawerScale: string;
  drawerFilterAll: string;
  drawerFilterAgree: string;
  drawerFilterDisagree: string;
  drawerYourAnswer: string;
  drawerCandidateStance: string;
  drawerPriorityBadge: string;
  drawerSourceLink: string;
  drawerNoMatchesInFilter: string;
  drawerOpenDossier: string;
  alignmentAgree: string;
  alignmentPartial: string;
  alignmentDisagree: string;
  distributionsSectionKicker: string;
  distributionsSectionTitle: string;
  histogramsHeading: string;
  histogramsSub: string;
  histogramsFilterAll: string;
  histogramsShowAll: (total: number) => string;
  histogramsShowLess: string;
  histogramsYourPick: string;
  histogramsPriorityCount: (pct: string) => string;
  histogramsGatedNote: (current: string, threshold: string) => string;
  topMatchHeading: string;
  topMatchSub: string;
  topMatchGatedNote: (current: string, threshold: string) => string;
  topMatchYourLeader: string;
  topMatchShareLabel: (pct: string, count: string) => string;
  shareSectionKicker: string;
  shareSectionTitle: string;
  sharePrivacyPledge: string;
  shareMaskedNote: string;
  shareDownloadPng: string;
  shareDownloadingPng: string;
  shareCopyUrl: string;
  shareCopiedUrl: string;
  shareCanvasTitle: string;
  shareCanvasSubtitle: string;
  shareCanvasTop3Heading: string;
  shareCanvasFooter: string;
  shareCanvasMaskedTag: string;
  scienceSectionKicker: string;
  scienceAccordionPrompt: (count: number) => string;
  scienceAccordionIntro: string;
  scienceReadBriefCta: string;
  scienceCitationsCount: (count: number) => string;
  statsSyncSaving: string;
  statsSyncRecorded: string;
  statsSyncRefined: string;
  statsSyncOffline: string;
  likertShort: Record<string, string>;
  likertFull: Record<string, string>;
}

const FR_COPY: QuizCopy = {
  introLead:
    `Répondez à quinze propositions équilibrées sans aucun nom de candidat ni étiquette partisane. À l’issue du socle, votre position bidimensionnelle et votre proximité pondérée avec chaque candidature s’affichent immédiatement, avec jusqu’à vingt-cinq questions complémentaires pour affiner la précision.`,
  introMethodology:
    `Les propositions sont formulées à polarité équilibrée (moitié orientées vers un pôle, moitié vers l’autre) pour neutraliser le biais d’acquiescement. Chaque question rapporte des points selon le sens et l’intensité des deux réponses, puis le classement en fait la moyenne pondérée\u202F: deux désaccords opposés ne s’annulent jamais.`,
  introBlindPledge:
    "Sans compte ni cookie. Quand vos résultats s’affichent, vos réponses, votre position et votre premier candidat sont envoyés à notre serveur, qui les ajoute à des compteurs. Le journal de Google garde 30 jours l’adresse IP, le navigateur et l’heure de l’envoi, pas les réponses.",
  introViewResultsCta: "Voir les résultats des répondants",
  introHideResultsCta: "Masquer les résultats des répondants",
  browseResultsBannerSub:
    "Totaux de l’ensemble des répondants du site (aucune réponse individuelle n’est consultable ici).",
  browseResultsLoading: "Chargement des totaux…",
  browseHistogramsSub:
    "Répartition agrégée des réponses sur les propositions du questionnaire (échantillon web volontaire).",
  browseHistogramsGatedNote: (current, threshold) =>
    `Les distributions agrégées du site s’affichent automatiquement dès ${threshold} participations complètes, notre seuil de confidentialité (${current} / ${threshold} enregistrées).`,
  browseResultsCountBadge: (count) => `${count} participations enregistrées`,
  browseStartQuizCta: "Répondre au questionnaire",
  introStep1Title: "1. Quinze propositions à l’aveugle",
  introStep1Body:
    "Ordre tiré aléatoirement, échelle en cinq points, option «\u202FSans opinion\u202F» séparée et pondération prioritaire (2×) sur les thèmes qui comptent le plus pour vous.",
  introStep2Title: "2. Affinage sans biais avant les résultats",
  introStep2Body:
    "À l’issue du socle, choisissez de découvrir vos résultats immédiatement ou de poursuivre jusqu’à vingt-cinq questions complémentaires, avant qu’aucun candidat ne s’affiche.",
  introStep3Title: "3. Boussole, véracité et détail vérifié",
  introStep3Body:
    "Visualisez votre point exact face aux candidatures, leur score de véracité empirique et le détail question par question de vos convergences et divergences.",
  keyboardLegendTitle: "Raccourcis clavier",
  keyboardLegendBody:
    `Touches 1 à 5 pour répondre · S pour passer · P pour doubler le poids (2×) · ← / → pour naviguer.`,
  sharedBannerKicker: "POSITION PARTAGÉE · LIEN SANS ÉTAT",
  sharedBannerHeading: "Une position de boussole a été partagée avec vous",
  sharedBannerSub:
    `Ce lien sans état contient uniquement des coordonnées arrondies et au plus trois pourcentages de proximité, sans aucune réponse individuelle. Répondez au questionnaire à l’aveugle pour situer vos propres convictions.`,
  sharedBannerCta: "Faire le questionnaire à mon tour",
  sharedBannerDismiss: "Masquer cet aperçu",
  sharedCoordsLabel: "Coordonnées partagées",
  sharedTopMatchesLabel: "Proximités partagées",
  coreTierTag: "Socle",
  deepenTierTag: "Approfondissement",
  priorityActiveLabel: "Prioritaire (2×) activé",
  priorityIdleLabel: "Marquer prioritaire (2×)",
  priorityShortHint: "Compte double dans votre position et vos proximités",
  blindReminderLine:
    "Questionnaire strictement aveugle\u202F: aucun candidat ni repère partisan n’est affiché pendant vos réponses.",
  keyboardBarHint: "1–5 répondre · S passer · P prioritaire · ←/→ naviguer",
  nextShortcutHint: "Suivante",
  skipShortcutHint: "S",
  priorityShortcutHint: "P",
  answeredCount: (answered, skipped) =>
    skipped > 0
      ? `${answered} réponses · ${skipped} sans opinion`
      : `${answered} réponses enregistrées`,
  noAnswersHeading: "Aucune prise de position enregistrée",
  noAnswersBody:
    "Vous avez passé l’ensemble des quinze propositions. Revenez sur au moins une proposition ou poursuivez avec une question complémentaire pour calculer votre position.",
  resultsLeadKicker: "RÉSULTATS · PROJECTION SUR LA BOUSSOLE 2027",
  resultsCoordsSectionTitle: "Votre emplacement sur la boussole",
  axisEconomicLabel: "Axe économique (X)",
  axisCulturalLabel: "Axe culturel (Y)",
  axisEconomicLeft: "Interventionnisme et redistribution",
  axisEconomicRight: "Économie de marché",
  axisCulturalTop: "Libéralisme culturel et autonomie",
  axisCulturalBottom: "Traditionalisme et autorité",
  youMarkerLabel: "Vous",
  initialCoreMarkerLabel: "Position socle (15 q.)",
  refinedDeltaLabel: (dx, dy) => `Ajustement d’affinage\u202F: ΔX ${dx} · ΔY ${dy}`,
  densityToggleOn: "Masquer la densité des répondants",
  densityToggleOff: "Afficher la densité des répondants",
  densityLayerLegend: (n) =>
    `Contours de densité (grille 20×20 · ${n} participations web volontaires)`,
  densityThresholdTitle: (current, threshold) =>
    `Couche de densité en attente de notre seuil de participations (${current} / ${threshold})`,
  densityThresholdBody:
    `Pour limiter le risque de ré-identification, la carte de densité ne s’affiche qu’à partir de 25 participations complètes. Ces données reflètent un échantillon web volontaire, non un sondage représentatif.`,
  optInDisclaimerBadge:
    "Échantillon web volontaire · non représentatif de l’électorat français",
  compassMicroKey:
    "Point bleu\u202F: votre position · Cercles\u202F: intentions de vote (√) · Anneaux\u202F: orientation économique",
  compassAriaLabel:
    "Votre position sur la boussole politique 2027 face aux candidatures actives",
  deepenPanelKicker: "AFFINAGE EN DIRECT · +1 À 25 QUESTIONS",
  deepenOpenCta: (remaining) =>
    `Affiner la précision (+1 à ${remaining} questions)`,
  deepenStopCta: "Arrêter l’affinage ici",
  deepenProgress: (added, totalPool) =>
    `+${added} question${added > 1 ? "s" : ""} complémentaire${added > 1 ? "s" : ""} sur ${totalPool}`,
  deepenSubNote:
    "Les questions complémentaires sont servies par pouvoir discriminant maximal entre candidatures. Chaque réponse ajuste instantanément votre position sur la carte ci-dessous.",
  deepenCompleteNote:
    "Vous avez répondu à l’ensemble des quarante propositions de l’instrument.",
  deepenVarianceHint: "Ordre adaptatif par variance des positions",
  deepenLiveWatchHint: "Arrêt libre à tout moment · mise à jour en direct",
  checkpointKicker: "ÉTAPE INTERMÉDIAIRE · AFFINAGE SANS BIAIS",
  checkpointHeading: "Vous avez répondu aux 15 questions socles.",
  checkpointBody:
    "Vous pouvez découvrir vos résultats immédiatement, ou poursuivre l’affinage sans biais (+1 à 25 questions à fort pouvoir discriminant, arrêt possible à tout moment).",
  checkpointAntiBiasNote:
    `Aucun candidat ni coordonnée n’est révélé tant que vous affinez${NNBSP}: vos réponses complémentaires restent protégées contre tout biais d’ancrage ou de confirmation. Ouvrir vos résultats envoie vos réponses, votre position et votre premier candidat à nos compteurs. Le journal de Google garde 30 jours l’adresse IP et l’heure de l’envoi.`,
  checkpointContinueCta: (remaining) =>
    `Poursuivre l’affinage (+1 à ${remaining} questions)`,
  checkpointResultsCta: "Voir mes résultats maintenant",
  checkpointBackToCoreCta: "Revoir mes réponses du socle",
  deepenStopAndViewResultsCta: "Arrêter l’affinage et voir mes résultats",
  deepenReturnToResultsCta: "Arrêter l’affinage et revenir aux résultats",
  deepenStopShortcutHint: "Échap",
  deepenKeyboardBarHint:
    "1–5 répondre · S passer · P prioritaire · ←/→ naviguer · Échap résultats",
  deepenQuestionProgress: (current, total) =>
    `Question ${current} sur ${total}`,
  deepenOptionalBadge: "Facultatif · arrêt libre à tout moment",
  deepenResultsActionCta: (remaining) =>
    `Affiner davantage (+1 à ${remaining} questions)`,
  deepenPostResultsNotice:
    "Affinage complémentaire depuis vos résultats\u202F: chaque nouvelle réponse ajuste votre position, puis part vers nos compteurs à votre retour aux résultats, sans double compte.",
  matchesHeading: "Proximité par candidat, véracité et sondages",
  matchesSubhead: (codedCount) =>
    `Moyenne pondérée sur au plus ${codedCount} propositions documentées\u202F: réponse identique 100\u202F%, même sens 75\u202F%, un seul avis neutre 25\u202F%, sens opposé 0\u202F%. Les priorités 2× comptent double, les «\u202FSans opinion\u202F» sont exclus.`,
  matchesUnrankedHeading: "Hors classement\u202F: positions trop peu documentées",
  matchesUnrankedBody:
    "Une candidature entre au classement si ses positions sont documentées sur au moins la moitié de vos réponses et la moitié du questionnaire. En dessous, le pourcentage reste indicatif.",
  matchesUnrankedRow: (compared, answered) =>
    `${compared} proposition${compared > 1 ? "s" : ""} comparée${compared > 1 ? "s" : ""} sur ${answered} réponse${answered > 1 ? "s" : ""}`,
  matchesUnrankedTag: "hors classement",
  matchesNoRanked:
    "Aucune candidature n’est assez documentée sur vos réponses pour entrer au classement.",
  matchesColCandidate: "Candidat",
  matchesColAgreement: "Accord",
  matchesColVeracity: "Véracité",
  matchesColPolling: "Sondages",
  veracityPendingShort: "Audit en cours",
  pilotVeracityLabel: (count) =>
    `Échantillon pilote · N${NNBSP}=${NNBSP}${count}`,
  partialCoverageCaveat: (coded, total) =>
    `Couverture partielle (${coded}/${total} propositions documentées)`,
  drawerToggleOpen: "Où vous convergez / divergez",
  drawerToggleClose: "Refermer le détail",
  drawerSummary: (identical, sameSide, partial, disagree) =>
    `${identical + sameSide} convergence${identical + sameSide > 1 ? "s" : ""} (${identical} identique${identical > 1 ? "s" : ""}, ${sameSide} de même sens) · ${partial} nuance${partial > 1 ? "s" : ""} · ${disagree} divergence${disagree > 1 ? "s" : ""}`,
  drawerScale:
    "Barème\u202F: identique 100\u202F%, même sens 75\u202F%, nuance (un seul avis neutre) 25\u202F%, divergence 0\u202F%. Le score est la moyenne de ces valeurs, les priorités 2× comptant double.",
  drawerFilterAll: "Toutes",
  drawerFilterAgree: "Convergences",
  drawerFilterDisagree: "Divergences",
  drawerYourAnswer: "Votre réponse",
  drawerCandidateStance: "Position documentée",
  drawerPriorityBadge: "Prioritaire 2×",
  drawerSourceLink: "Source primaire",
  drawerNoMatchesInFilter: "Aucune proposition dans cette catégorie.",
  drawerOpenDossier: "Ouvrir le dossier complet",
  alignmentAgree: "Convergence",
  alignmentPartial: "Nuance",
  alignmentDisagree: "Divergence",
  distributionsSectionKicker: "RÉPONSES AGRÉGÉES · ÉCHANTILLON WEB VOLONTAIRE",
  distributionsSectionTitle: "Comment répondent les autres participants\u202F?",
  histogramsHeading: "Distributions par question",
  histogramsSub:
    "Votre position figure en repère bleu face à la répartition agrégée des répondants volontaires.",
  histogramsFilterAll: "Tous les domaines",
  histogramsShowAll: (total) => `Afficher toutes les questions (${total})`,
  histogramsShowLess: "Réduire la liste",
  histogramsYourPick: "Vous",
  histogramsPriorityCount: (pct) => `Prioritaire 2×\u202F: ${pct}`,
  histogramsGatedNote: (current, threshold) =>
    `Distributions agrégées masquées sous notre seuil de ${threshold} participations (${current} / ${threshold} enregistrées). Votre propre réponse reste affichée à titre de repère.`,
  topMatchHeading: "Répartition du 1er rapprochement",
  topMatchSub:
    "Part de chaque candidature arrivant en tête des proximités au sein de l’échantillon web volontaire.",
  topMatchGatedNote: (current, threshold) =>
    `Ce graphique s’active automatiquement dès ${threshold} participations complètes (${current} / ${threshold} enregistrées). Il s’agit d’un échantillon web volontaire, distinct des sondages représentatifs.`,
  topMatchYourLeader: "Votre 1re proximité",
  topMatchShareLabel: (pct, count) => `${pct} (${count})`,
  shareSectionKicker: "PARTAGE SANS TRACEUR & CONTEXTE SCIENTIFIQUE",
  shareSectionTitle: "Exporter votre carte",
  sharePrivacyPledge:
    "L’image PNG (1\u202F200 × 630) et le lien contiennent votre position arrondie (X, Y) et au plus trois pourcentages de proximité, jamais vos réponses individuelles. Si une personne ouvre le lien, le journal de Google garde 30 jours son adresse IP et le contenu du lien.",
  shareMaskedNote:
    "Le Mode Masqué est actif\u202F: la carte exportée voile également les noms de candidats par leurs codes anonymes.",
  shareDownloadPng: "Télécharger la carte PNG",
  shareDownloadingPng: "Génération en cours…",
  shareCopyUrl: "Copier le lien de partage",
  shareCopiedUrl: "Lien copié",
  shareCanvasTitle: "Ma position sur la boussole 2027",
  shareCanvasSubtitle:
    "Questionnaire à l’aveugle · coordonnées quantifiées",
  shareCanvasTop3Heading: "TROIS PRINCIPALES PROXIMITÉS",
  shareCanvasFooter:
    "Carte générée dans le navigateur · sans le détail des réponses",
  shareCanvasMaskedTag: "Mode Masqué actif",
  scienceSectionKicker: "POUR ALLER PLUS LOIN · LITTÉRATURE ÉVALUÉE PAR LES PAIRS",
  scienceAccordionPrompt: (count) =>
    `Ce que dit la recherche scientifique sur ces thèmes (${count} repères)`,
  scienceAccordionIntro:
    "Présentation facultative, ouverte uniquement après vos réponses afin de préserver la neutralité du questionnaire. Chaque repère renvoie vers la synthèse scientifique complète et sa bibliographie vérifiée.",
  scienceReadBriefCta: "Lire la synthèse complète",
  scienceCitationsCount: (count) => `${count} sources vérifiées`,
  statsSyncSaving: "Envoi aux compteurs…",
  statsSyncRecorded: "Réponses ajoutées aux compteurs (sans cookie)",
  statsSyncRefined: "Position agrégée mise à jour sans double compte",
  statsSyncOffline: "Envoi non confirmé · résultat calculé sur votre appareil",
  likertShort: {
    "-1": "Pas du tout",
    "-0.5": "Plutôt non",
    "0": "Neutre",
    "0.5": "Plutôt oui",
    "1": "Tout à fait",
    skip: "Sans opinion",
  },
  likertFull: {
    "-1": "Pas du tout d’accord",
    "-0.5": "Plutôt pas d’accord",
    "0": "Neutre / Mitigé",
    "0.5": "Plutôt d’accord",
    "1": "Tout à fait d’accord",
    skip: "Sans opinion",
  },
};

const EN_COPY: QuizCopy = {
  introLead:
    "Answer fifteen balanced propositions presented completely blind, with zero candidate names and zero party cues. Your 2D compass placement and weighted agreement with every contender unlock immediately, with up to twenty-five optional precision questions.",
  introMethodology:
    "Propositions are polarity-balanced (half oriented toward each pole) to neutralize acquiescence bias. Each question earns points for the direction and intensity of both answers, and the ranking is their weighted average, so opposing views never cancel each other out.",
  introBlindPledge:
    "No account, no cookies. When your results open, your answers, your position and your closest candidate are sent to our server, which adds them to counters. Google’s log keeps the IP address, browser and time of that request for 30 days, not the answers.",
  introViewResultsCta: "View respondent results",
  introHideResultsCta: "Hide respondent results",
  browseResultsBannerSub:
    "Site-wide totals across all respondents (individual answers cannot be viewed here).",
  browseResultsLoading: "Loading totals…",
  browseHistogramsSub:
    "Aggregate response distribution across the questionnaire’s propositions (opt-in web sample).",
  browseHistogramsGatedNote: (current, threshold) =>
    `Site-wide aggregate histograms unlock automatically once ${threshold} full completions are recorded, our privacy threshold (${current} / ${threshold} recorded).`,
  browseResultsCountBadge: (count) => `${count} completions recorded`,
  browseStartQuizCta: "Take the questionnaire",
  introStep1Title: "1. Fifteen candidate-blind items",
  introStep1Body:
    "Randomized order, clean 5-point scale, separate “No opinion / Skip” option, and optional double weight (2×) on issues that matter most to you.",
  introStep2Title: "2. Unbiased precision before results",
  introStep2Body:
    "Once the core is complete, choose to view your results right away or answer up to twenty-five high-discrimination items, before any candidate name is shown.",
  introStep3Title: "3. Live compass, veracity & item audit",
  introStep3Body:
    "See your exact coordinates beside active contenders, their empirical veracity score, and an item-by-item breakdown of where you agree or diverge.",
  keyboardLegendTitle: "Keyboard shortcuts",
  keyboardLegendBody:
    "Keys 1–5 to answer · S to skip · P to toggle priority (2×) · ← / → to navigate.",
  sharedBannerKicker: "SHARED PLACEMENT · STATELESS LINK",
  sharedBannerHeading: "A compass placement was shared with you",
  sharedBannerSub:
    "This stateless URL carries only quantized coordinates and at most three match percentages, with zero individual answers. Take the blind questionnaire to locate your own views.",
  sharedBannerCta: "Take the questionnaire myself",
  sharedBannerDismiss: "Dismiss preview",
  sharedCoordsLabel: "Shared coordinates",
  sharedTopMatchesLabel: "Shared top matches",
  coreTierTag: "Core",
  deepenTierTag: "Deepen precision",
  priorityActiveLabel: "Priority (2×) active",
  priorityIdleLabel: "Mark priority (2×)",
  priorityShortHint: "Counts twice in your coordinates and candidate match",
  blindReminderLine:
    "Strictly candidate-blind: no contender names or partisan cues appear while you answer.",
  keyboardBarHint: "1–5 answer · S skip · P priority · ←/→ navigate",
  nextShortcutHint: "Next",
  skipShortcutHint: "S",
  priorityShortcutHint: "P",
  answeredCount: (answered, skipped) =>
    skipped > 0
      ? `${answered} answered · ${skipped} skipped`
      : `${answered} answered`,
  noAnswersHeading: "No stances recorded yet",
  noAnswersBody:
    "You skipped all fifteen propositions. Step back to answer at least one item, or add a precision question to compute your placement.",
  resultsLeadKicker: "RESULTS · 2027 POLITICAL COMPASS PROJECTION",
  resultsCoordsSectionTitle: "Your placement on the compass",
  axisEconomicLabel: "Economic axis (X)",
  axisCulturalLabel: "Cultural axis (Y)",
  axisEconomicLeft: "State intervention & redistribution",
  axisEconomicRight: "Free market & deregulation",
  axisCulturalTop: "Cultural liberalism & autonomy",
  axisCulturalBottom: "Cultural traditionalism & authority",
  youMarkerLabel: "You",
  initialCoreMarkerLabel: "Core-15 baseline",
  refinedDeltaLabel: (dx, dy) => `Precision shift: ΔX ${dx} · ΔY ${dy}`,
  densityToggleOn: "Hide respondent density",
  densityToggleOff: "Show respondent density",
  densityLayerLegend: (n) =>
    `Density contours (20×20 grid · ${n} opt-in web completions)`,
  densityThresholdTitle: (current, threshold) =>
    `Density overlay awaiting our completion threshold (${current} / ${threshold})`,
  densityThresholdBody:
    "To limit the risk of re-identification, the respondent density layer activates only once 25 full completions are collected. Respondent stats represent an opt-in web sample, not a representative poll.",
  optInDisclaimerBadge: "Opt-in web sample · not a representative French poll",
  compassMicroKey:
    "Blue marker: your placement · Circles: voting intention (√) · Rings: economic orientation",
  compassAriaLabel:
    "Your placement on the 2027 political compass alongside active contenders",
  deepenPanelKicker: "LIVE PRECISION STREAM · +1 TO 25 ITEMS",
  deepenOpenCta: (remaining) =>
    `Deepen precision (+1 to ${remaining} questions)`,
  deepenStopCta: "Stop refining here",
  deepenProgress: (added, totalPool) =>
    `+${added} extra question${added > 1 ? "s" : ""} of ${totalPool}`,
  deepenSubNote:
    "Additional items are served by maximum stance discrimination across contenders. Each answer updates your compass marker live below.",
  deepenCompleteNote:
    "You have completed all forty propositions in the instrument.",
  deepenVarianceHint: "Adaptive order by stance variance",
  deepenLiveWatchHint: "Stop at any time · live coordinate refinement",
  checkpointKicker: "CHECKPOINT · UNBIASED PRECISION",
  checkpointHeading: "You have completed the 15 core propositions.",
  checkpointBody:
    "You can view your results right away, or continue deepening without bias (+1 to 25 high-discrimination questions; stop at any moment).",
  checkpointAntiBiasNote:
    "No candidate names or coordinates are shown while you refine, protecting your additional answers from anchoring and confirmation bias. Opening your results sends your answers, your position and your closest candidate to our counters. Google’s log keeps the IP address and time of that request for 30 days.",
  checkpointContinueCta: (remaining) =>
    `Continue deepening (+1 to ${remaining} questions)`,
  checkpointResultsCta: "View my results now",
  checkpointBackToCoreCta: "Review my core answers",
  deepenStopAndViewResultsCta: "Stop deepening and view my results",
  deepenReturnToResultsCta: "Stop deepening and return to results",
  deepenStopShortcutHint: "Esc",
  deepenKeyboardBarHint:
    "1–5 answer · S skip · P priority · ←/→ navigate · Esc results",
  deepenQuestionProgress: (current, total) =>
    `Question ${current} of ${total}`,
  deepenOptionalBadge: "Optional · stop at any time",
  deepenResultsActionCta: (remaining) =>
    `Deepen further (+1 to ${remaining} questions)`,
  deepenPostResultsNotice:
    "Continuing from your results: each new answer refines your placement, then goes to our counters when you return to the results, without double-counting.",
  matchesHeading: "Candidate alignment, veracity & polling",
  matchesSubhead: (codedCount) =>
    `Weighted average across up to ${codedCount} documented propositions: identical answer 100%, same side 75%, only one side neutral 25%, opposite side 0%. 2× priorities count double and skipped items are excluded.`,
  matchesUnrankedHeading: "Not ranked: too few documented positions",
  matchesUnrankedBody:
    "A contender is ranked when documented positions cover at least half of your answers and half of the questionnaire. Below that, the percentage is indicative only.",
  matchesUnrankedRow: (compared, answered) =>
    `${compared} proposition${compared === 1 ? "" : "s"} compared out of ${answered} answer${answered === 1 ? "" : "s"}`,
  matchesUnrankedTag: "not ranked",
  matchesNoRanked:
    "No contender has enough documented positions on your answers to be ranked.",
  matchesColCandidate: "Candidate",
  matchesColAgreement: "Match",
  matchesColVeracity: "Veracity",
  matchesColPolling: "Polling",
  veracityPendingShort: "Audit pending",
  pilotVeracityLabel: (count) => `Pilot sample · N = ${count}`,
  partialCoverageCaveat: (coded, total) =>
    `Partial coverage (${coded}/${total} documented positions)`,
  drawerToggleOpen: "Where you agree / disagree",
  drawerToggleClose: "Hide item breakdown",
  drawerSummary: (identical, sameSide, partial, disagree) =>
    `${identical + sameSide} agree (${identical} identical, ${sameSide} same side) · ${partial} partial · ${disagree} diverge`,
  drawerScale:
    "Scale: identical 100%, same side 75%, partial (only one side neutral) 25%, diverge 0%. The score is the average of these values, with 2× priorities counted twice.",
  drawerFilterAll: "All",
  drawerFilterAgree: "Agreements",
  drawerFilterDisagree: "Divergences",
  drawerYourAnswer: "Your answer",
  drawerCandidateStance: "Documented stance",
  drawerPriorityBadge: "Priority 2×",
  drawerSourceLink: "Primary source",
  drawerNoMatchesInFilter: "No propositions in this category.",
  drawerOpenDossier: "Open full dossier",
  alignmentAgree: "Agree",
  alignmentPartial: "Partial",
  alignmentDisagree: "Diverge",
  distributionsSectionKicker: "AGGREGATE ANSWERS · OPT-IN WEB SAMPLE",
  distributionsSectionTitle: "How other respondents answered",
  histogramsHeading: "Per-question histograms",
  histogramsSub:
    "Your own pick appears in blue alongside the aggregate opt-in respondent distribution.",
  histogramsFilterAll: "All domains",
  histogramsShowAll: (total) => `Show all questions (${total})`,
  histogramsShowLess: "Show fewer",
  histogramsYourPick: "You",
  histogramsPriorityCount: (pct) => `Priority 2×: ${pct}`,
  histogramsGatedNote: (current, threshold) =>
    `Aggregate histograms remain hidden below our threshold of ${threshold} completions (${current} / ${threshold} recorded). Your own answer is shown for reference.`,
  topMatchHeading: "Top-match distribution",
  topMatchSub:
    "Share of opt-in web respondents for whom each contender ranked first in weighted agreement.",
  topMatchGatedNote: (current, threshold) =>
    `This chart activates automatically once ${threshold} full completions are reached (${current} / ${threshold} recorded). Reflects an opt-in web sample, not a representative poll.`,
  topMatchYourLeader: "Your #1 match",
  topMatchShareLabel: (pct, count) => `${pct} (${count})`,
  shareSectionKicker: "TRACKER-FREE SHARING & SCIENTIFIC CONTEXT",
  shareSectionTitle: "Export your card",
  sharePrivacyPledge:
    "The PNG card (1,200 × 630) and the link contain your rounded position (X, Y) and at most three match percentages, never your individual answers. If someone opens the link, Google’s log keeps their IP address and the content of the link for 30 days.",
  shareMaskedNote:
    "Masked Mode is active: the exported card also veils candidate names behind anonymous blind codes.",
  shareDownloadPng: "Download PNG card",
  shareDownloadingPng: "Generating…",
  shareCopyUrl: "Copy share link",
  shareCopiedUrl: "Link copied",
  shareCanvasTitle: "My placement on the 2027 compass",
  shareCanvasSubtitle: "Blind questionnaire · quantized coordinates",
  shareCanvasTop3Heading: "TOP THREE CANDIDATE MATCHES",
  shareCanvasFooter:
    "Card made in the browser · does not show individual answers",
  shareCanvasMaskedTag: "Masked Mode active",
  scienceSectionKicker: "FURTHER READING · PEER-REVIEWED LITERATURE",
  scienceAccordionPrompt: (count) =>
    `What scientific research says about these topics (${count} notes)`,
  scienceAccordionIntro:
    "Optional reference shown strictly after completion to keep the quiz un-nudged. Each item links directly to the full empirical evidence brief and verified bibliography.",
  scienceReadBriefCta: "Read full evidence brief",
  scienceCitationsCount: (count) => `${count} verified citations`,
  statsSyncSaving: "Sending to the counters…",
  statsSyncRecorded: "Answers added to the counters (no cookies)",
  statsSyncRefined: "Aggregate updated atomically without double-counting",
  statsSyncOffline: "Sending not confirmed · result computed on your device",
  likertShort: {
    "-1": "Strongly no",
    "-0.5": "Mostly no",
    "0": "Neutral",
    "0.5": "Mostly yes",
    "1": "Strongly yes",
    skip: "No opinion",
  },
  likertFull: {
    "-1": "Strongly disagree",
    "-0.5": "Somewhat disagree",
    "0": "Neutral / Mixed",
    "0.5": "Somewhat agree",
    "1": "Strongly agree",
    skip: "No opinion",
  },
};

export function getQuizCopy(locale: AppLocale): QuizCopy {
  return locale === "en" ? EN_COPY : FR_COPY;
}

export function formatLikertLabel(
  value: LikertValue | null | undefined,
  locale: AppLocale,
  compact = false,
): string {
  const copy = getQuizCopy(locale);
  const key = value === null || value === undefined ? "skip" : String(value);
  return compact
    ? (copy.likertShort[key] ?? copy.likertShort.skip ?? "")
    : (copy.likertFull[key] ?? copy.likertFull.skip ?? "");
}

export function toLikertBucketKey(
  value: LikertValue | null | undefined,
): "-1" | "-0.5" | "0" | "0.5" | "1" | "skip" {
  if (value === -1) return "-1";
  if (value === -0.5) return "-0.5";
  if (value === 0) return "0";
  if (value === 0.5) return "0.5";
  if (value === 1) return "1";
  return "skip";
}
