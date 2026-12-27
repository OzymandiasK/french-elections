import type { AppLocale } from "@/i18n/routing";
import type {
  ConsensusStrength,
  EvidenceTier,
  LikertValue,
} from "@/lib/schemas";
import type { HydratedClaim } from "@/lib/data";

/**
 * Joined poll-wave observation for a specific candidate, carrying full statutory
 * Loi du 19 juillet 1977 metadata from `data/processed/polls.json`.
 */
export interface CandidatePollWave {
  pollId: string;
  pollster: string;
  commissioner: string;
  fieldworkStart: string;
  fieldworkEnd: string;
  publicationDate: string | null;
  sampleSize: number;
  samplingMethod: string;
  marginOfError: number;
  candidateMarginOfError: number | null;
  hypothesisLabel: string;
  testedHypothesis: string | null;
  isPrimaryHypothesis: boolean;
  certified: boolean;
  sourceUrl: string;
  archiveUrl: string | null;
  votingIntentionPct: number;
}

export interface PollingWindowMeta {
  asOfDate: string;
  windowDays: number;
  halfLifeDays: number;
}

/**
 * Alias retained for forward-compatible consumer imports; `HydratedClaim` now
 * carries `youtubeVideoId`, `youtubeTimestampSeconds`, and `revisions` directly.
 */
export type ExtendedHydratedClaim = HydratedClaim;

export interface YouTubeEmbedInfo {
  videoId: string;
  startSeconds: number | null;
  watchUrl: string;
}

const YOUTUBE_ID_RE = /^[A-Za-z0-9_-]{11}$/;

function parseYouTubeSeconds(raw: string | null): number | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (/^\d+$/.test(trimmed)) {
    const secs = Number.parseInt(trimmed, 10);
    return Number.isFinite(secs) && secs >= 0 ? secs : null;
  }
  // Support 1h2m3s / 4m12s / 95s forms
  const match = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/i.exec(trimmed);
  if (!match || (!match[1] && !match[2] && !match[3])) return null;
  const h = Number.parseInt(match[1] ?? "0", 10);
  const m = Number.parseInt(match[2] ?? "0", 10);
  const s = Number.parseInt(match[3] ?? "0", 10);
  return h * 3600 + m * 60 + s;
}

/**
 * Extract verified 11-character YouTube video ID & timestamp from explicit claim fields
 * or from `sourceUrl` (`youtube.com/watch`, `youtu.be/`, `youtube.com/embed/`,
 * `youtube-nocookie.com/embed/`).
 */
export function extractYouTubeInfo(
  sourceUrl: string,
  explicitVideoId?: string | null,
  explicitSeconds?: number | null,
): YouTubeEmbedInfo | null {
  if (explicitVideoId && YOUTUBE_ID_RE.test(explicitVideoId)) {
    const start =
      typeof explicitSeconds === "number" &&
      Number.isFinite(explicitSeconds) &&
      explicitSeconds >= 0
        ? Math.floor(explicitSeconds)
        : null;
    const watchUrl =
      start !== null
        ? `https://www.youtube.com/watch?v=${explicitVideoId}&t=${start}s`
        : `https://www.youtube.com/watch?v=${explicitVideoId}`;
    return { videoId: explicitVideoId, startSeconds: start, watchUrl };
  }

  try {
    const parsed = new URL(sourceUrl);
    const host = parsed.hostname.replace(/^www\./, "").toLowerCase();
    let videoId: string | null = null;

    if (host === "youtu.be") {
      const seg = parsed.pathname.split("/").filter(Boolean)[0] ?? "";
      if (YOUTUBE_ID_RE.test(seg)) videoId = seg;
    } else if (
      host === "youtube.com" ||
      host === "m.youtube.com" ||
      host === "youtube-nocookie.com"
    ) {
      const vParam = parsed.searchParams.get("v");
      if (vParam && YOUTUBE_ID_RE.test(vParam)) {
        videoId = vParam;
      } else {
        const parts = parsed.pathname.split("/").filter(Boolean);
        if (
          (parts[0] === "embed" || parts[0] === "live" || parts[0] === "shorts") &&
          parts[1] &&
          YOUTUBE_ID_RE.test(parts[1])
        ) {
          videoId = parts[1];
        }
      }
    }

    if (!videoId) return null;

    const startSeconds =
      parseYouTubeSeconds(parsed.searchParams.get("t")) ??
      parseYouTubeSeconds(parsed.searchParams.get("start"));
    const watchUrl =
      startSeconds !== null
        ? `https://www.youtube.com/watch?v=${videoId}&t=${startSeconds}s`
        : `https://www.youtube.com/watch?v=${videoId}`;

    return { videoId, startSeconds, watchUrl };
  } catch {
    return null;
  }
}

export function formatSecondsTimestamp(seconds: number): string {
  const safe = Math.max(0, Math.floor(seconds));
  const hrs = Math.floor(safe / 3600);
  const mins = Math.floor((safe % 3600) / 60);
  const secs = safe % 60;
  const pad = (n: number) => String(n).padStart(2, "0");
  return hrs > 0 ? `${hrs}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`;
}

export function formatHostLabel(url: string): string {
  try {
    const parsed = new URL(url);
    return parsed.hostname.replace(/^www\./, "");
  } catch {
    return url.replace(/^https?:\/\//, "").split("/")[0] ?? url;
  }
}

export function senatProfileUrl(senatId: string): string {
  return `https://www.senat.fr/senateur/${encodeURIComponent(senatId)}.html`;
}

export function europarlProfileUrl(mepId: string, locale: AppLocale): string {
  return `https://www.europarl.europa.eu/meps/${locale}/${encodeURIComponent(mepId)}`;
}

export function wikidataUrl(qid: string): string {
  return `https://www.wikidata.org/wiki/${encodeURIComponent(qid)}`;
}

export function formatParliamentaryStatus(
  status: string | null,
  chamber: "an" | "senat" | "ep",
  locale: AppLocale,
): string {
  if (!status) {
    return locale === "fr" ? "Aucun mandat recensé" : "No recorded seat";
  }
  const frMap: Record<string, string> = {
    sitting_17th_legislature: "Député en exercice (17e législature)",
    former_deputy: "Ancien député",
    former_or_ministerial_leave: "Ancien député ou congé ministériel",
    sitting_senator: "Sénateur en exercice",
    former_senator: "Ancien sénateur",
    sitting_mep: "Député européen en exercice",
    former_mep: "Ancien député européen",
  };
  const enMap: Record<string, string> = {
    sitting_17th_legislature: "Sitting MP (17th Legislature)",
    former_deputy: "Former MP",
    former_or_ministerial_leave: "Former MP / ministerial leave",
    sitting_senator: "Sitting Senator",
    former_senator: "Former Senator",
    sitting_mep: "Sitting MEP",
    former_mep: "Former MEP",
  };
  const table = locale === "fr" ? frMap : enMap;
  if (table[status]) return table[status];

  if (chamber === "an") return locale === "fr" ? "Mandat à l’Assemblée" : "National Assembly seat";
  if (chamber === "senat") return locale === "fr" ? "Mandat au Sénat" : "Senate seat";
  return locale === "fr" ? "Mandat au Parlement européen" : "European Parliament seat";
}

export function stanceShortLabel(
  stance: LikertValue | null,
  locale: AppLocale,
): string {
  if (stance === 1) return locale === "fr" ? "Tout à fait favorable" : "Strongly for";
  if (stance === 0.5) return locale === "fr" ? "Plutôt favorable" : "Lean for";
  if (stance === 0) return locale === "fr" ? "Intermédiaire" : "Mixed / neutral";
  if (stance === -0.5) return locale === "fr" ? "Plutôt opposé" : "Lean against";
  if (stance === -1) return locale === "fr" ? "Tout à fait opposé" : "Strongly against";
  return locale === "fr" ? "Non précisé" : "Unstated";
}

export function consensusWeightLabel(
  strength: ConsensusStrength,
  locale: AppLocale,
): string {
  if (locale === "fr") {
    switch (strength) {
      case "high":
        return "Consensus fort (poids 1,00)";
      case "moderate":
        return "Consensus modéré (poids 0,60)";
      case "contested":
        return "Débattu scientifiquement (poids 0,25)";
      case "insufficient_data":
        return "Données insuffisantes (exclu)";
    }
  }
  switch (strength) {
    case "high":
      return "High consensus (weight 1.00)";
    case "moderate":
      return "Moderate consensus (weight 0.60)";
    case "contested":
      return "Scientifically contested (weight 0.25)";
    case "insufficient_data":
      return "Insufficient data (excluded)";
  }
}

export function tierDescription(tier: EvidenceTier, locale: AppLocale): string {
  if (locale === "fr") {
    switch (tier) {
      case 1:
        return "Niveau 1\u202F: méta-analyse ou synthèse de référence";
      case 2:
        return "Niveau 2\u202F: étude à comité de lecture ou institution publique";
      case 3:
        return "Niveau 3\u202F: document de travail académique ou modèle institutionnel";
      case 4:
        return "Niveau 4\u202F: think tank ou analyse d’experts";
    }
  }
  switch (tier) {
    case 1:
      return "Tier 1: Meta-analysis or flagship synthesis";
    case 2:
      return "Tier 2: Peer-reviewed study or independent public body";
    case 3:
      return "Tier 3: Academic working paper or institutional model";
    case 4:
      return "Tier 4: Think tank or expert commentary";
  }
}

export const CANDIDATE_COPY = {
  fr: {
    // Module navigation & Header
    jumpToLabel: "Sommaire du dossier",
    navAudit: "Repères",
    navPolls: "Sondages",
    navClaims: "Affirmations",
    navParliament: "Programme et votes",
    navFiscal: "Bilan budgétaire",
    maskQuickCta: "Juger à l’aveugle",
    unmaskQuickCta: "«\u202FBas les masques\u202F»",
    maskedHeaderNote:
      "Identité voilée\u202F: examinez les sondages, positions et affirmations sans étiquette avant de lever le voile.",
    portraitCreditPrefix: "Planche gravée d’après",
    hypothesisRangeLabel: "Fourchette d’hypothèses 1er tour",
    pollingLawShortNote:
      "Loi du 19 juillet 1977\u202F: agrégation des seuls instituts agréés par la Commission des sondages.",
    halfLifeNote: "demi-vie 21 j · fenêtre 90 j",
    axisXShort: "Économie (X)",
    axisYShort: "Culturel (Y)",
    axisXLeft: "Intervention",
    axisXRight: "Marché",
    axisYBottom: "Autorité",
    axisYTop: "Autonomie",
    chesRefLabel: "Repère CHES 2024",
    chesDeltaLabel: "Écart euclidien",
    chesUnavailable: "Aucun repère partisan direct dans la vague CHES 2024.",
    chesMaskedNote: "Référence partisane CHES voilée en Mode Masqué.",
    partialCoverageDossierDetail:
      "la position sur la boussole repose sur un nombre limité de prises de position publiques vérifiées et pourra évoluer à mesure que le programme se précise.",
    veracityScoredCount: "affirmations évaluées",
    veracityNormativeExcluded: "valeurs normatives hors score",
    veracityPilotNote:
      "score indicatif sous le seuil de 8 affirmations évaluées\u202F; l’intervalle n’est pas fiable.",
    veracityPendingDetail:
      "Aucune note n’est affichée avant la fin de l’arbitrage croisé indépendant à l’aveugle.",
    veracityExtractedSingular: "affirmation primaire extraite",
    veracityExtractedPlural: "affirmations primaires extraites",
    veracityNoClaimsYet: "Aucune affirmation extraite dans ce premier lot.",
    veracityRubricLine:
      "Barème 2D prêt\u202F: consensus fort (1,00) · modéré (0,60) · débattu (0,25) · insuffisant exclu.",
    veracityByTypeTitle: "Détail par nature d’affirmation",
    consensusBreakdownTitle: "Répartition par force du consensus",

    // Module 2: Polling Trend Chart
    pollsKicker: "TRAJECTOIRE SONDAGIÈRE",
    pollsHeading: "Évolution des intentions de vote dans les vagues agréées",
    pollsSubtitle:
      "La courbe lissée synthétise la tendance des hypothèses principales publiées par les instituts agréés par la Commission des sondages. Survolez ou sélectionnez une vague pour lire ses mentions légales complètes.",
    pollsFilterPrefix: "Afficher\u202F:",
    pollsFilterAllHypotheses: "Toutes les hypothèses",
    pollsFilterPrimaryOnly: "Hypothèses principales",
    pollsAltOnlyNote: "Hypothèses alternatives uniquement",
    pollsWindowAll: "Toute la période",
    pollsWindow90d: "90 derniers jours",
    pollsSmoothedLegend: "Courbe lissée",
    pollsDispersionLegend: "Dispersion entre instituts",
    pollsPrimaryLegend: "Hypothèse principale",
    pollsAltLegend: "Hypothèse alternative",
    pollsWeightedRef: "Moyenne pondérée",
    pollsEmpty: "Aucune vague sondagière certifiée n’est disponible pour cette sélection.",
    pollsHoverPrompt:
      "Survolez ou cliquez sur un point du graphique pour afficher le détail légal de la vague (commanditaire, terrain, échantillon, marge d’erreur).",
    pollsTooltipPrimary: "Hypothèse principale",
    pollsTooltipAlt: "Hypothèse alternative",
    pollsTooltipMaskedHyp: "Libellé d’hypothèse voilé en Mode Masqué",
    pollsTooltipCommissioner: "Commanditaire",
    pollsTooltipFieldwork: "Terrain",
    pollsTooltipSample: "Échantillon",
    pollsTooltipMethod: "Méthode",
    pollsTooltipMoe: "Marge d’erreur (95\u202F%)",
    pollsTooltipSource: "Notice et source",
    pollsLedgerScopePrimary: "Registre des vagues · hypothèses principales",
    pollsLedgerScopeAll: "Registre des vagues · toutes les hypothèses",
    pollsLedgerToggleShow: "Afficher toutes les vagues",
    pollsLedgerToggleHide: "Réduire le tableau",
    pollsLedgerCols: {
      institute: "Institut",
      fieldwork: "Fin de terrain",
      sample: "Échantillon",
      moe: "Marge",
      type: "Hypothèse",
      score: "Intention",
    },
    pollsLawFootnote:
      "Mentions légales (loi n°\u00A077-808 du 19 juillet 1977)\u202F: les intentions de vote ne constituent pas une prévision électorale mais une photographie datée, assortie d’une marge d’erreur à 95\u202F% propre à chaque taille d’échantillon. La courbe lissée (noyau temporel) atténue les effets d’institut et converge vers la moyenne pondérée en tête de dossier (demi-vie de 21 jours sur 90 jours glissants).",
    pollsChartAria: "Graphique chronologique des intentions de vote certifiées",

    // Module 3: Claim Explorer (2-Layer)
    claimsKicker: "EXPLORATEUR D’AFFIRMATIONS",
    claimsHeading: "Audit documentaire des déclarations et engagements",
    claimsIntroEvaluated:
      "Chaque affirmation vérifiable s’ouvre en deux niveaux\u202F: lecture synthétique d’abord, puis pièce documentaire complète (citation textuelle, défense charitable, contre-expertise, écoles de pensée et sources primaires vérifiées).",
    claimsIntroPending:
      "Les affirmations extraites de sources primaires sont exposées en toute transparence avant l’issue de la réconciliation croisée à l’aveugle. Cliquez sur chaque affirmation pour examiner sa pièce documentaire.",
    claimsFilterPrefix: "Filtrer\u202F:",
    claimsCountLabel: "{shown} sur {total}",
    claimsReset: "Réinitialiser",
    claimsEmptyFiltered: "Aucune affirmation ne correspond à ces critères.",
    claimsEmptyCorpus:
      "Aucune affirmation n’a encore été extraite pour cette personnalité dans le lot en cours.",
    claimExpand: "Examiner la pièce",
    claimCollapse: "Refermer",
    claimPendingBadge: "Arbitrage à l’aveugle en cours",
    claimVerbatimHeading: "Citation textuelle vérifiée",
    claimVerbatimOriginalFr: "Original français",
    claimVerbatimMasked:
      "Citation textuelle, média d’origine et lien source sont voilés en Mode Masqué afin d’éviter tout indice partisan.",
    claimNeutralHeading: "Proposition neutre soumise à l’audit",
    claimBlindToken: "Jeton d’évaluation",
    claimPrimarySource: "Source primaire",
    claimArchiveSnapshot: "Archive horodatée",
    claimArchiveLocalCopy: "copie locale",
    claimCitationQuoteLabel: "Citation exacte de la source",
    claimCitationExcerptLabel: "Résumé de la source",
    claimCitationExcerptNote:
      "Résumé rédigé par l’équipe, parfois une paraphrase\u202F: il ne remplace pas la citation exacte.",
    claimCitationMasked:
      "Citation exacte et résumé de la source sont voilés en Mode Masqué.",
    claimCitationPublishedOn: "publié le",
    claimSteelmanHeading: "Défense charitable (Steelman)",
    claimCounterHeading: "Contre-expertise critique",
    claimSynthesisHeading: "Synthèse empirique",
    claimSchoolsHeading: "Écoles de pensée et hypothèses",
    claimAssumptions: "Hypothèses",
    claimEmpiricalOrder: "Ordre de grandeur",
    claimRevisionsHeading: "Historique des révisions",
    claimCitationsHeading: "Références vérifiées (niveaux 1 à 4)",
    claimTier4Disclosure: "Orientation déclarée",
    claimCrossModelLabel: "Contrôle croisé indépendant",
    claimCrossModelEscalated: "Réconciliation déclenchée (écart > 15 pts)",
    claimPendingBreakdownTitle: "Dossier scientifique en attente de verrouillage",
    claimPendingBreakdownBody:
      "Cette proposition neutre est placée en file d’arbitrage contradictoire à l’aveugle (défense charitable, contre-expertise, cartographie des écoles de pensée et contrôle des références de niveaux 1 à 4). Aucune note provisoire n’est publiée avant validation croisée.",
    claimSeeProtocol: "Lire le protocole d’audit",
    claimStanceSupporting: "Étaye",
    claimStanceContradicting: "Contredit",
    claimStanceContextual: "Contexte",

    // YouTube zero-cookie facade
    ytKicker: "Extrait vidéo vérifié · Sans cookie",
    ytTimestampLabel: "Repère temporel",
    ytPrivacyNote:
      "Aucun traceur ni cookie YouTube n’est chargé avant votre clic (lecteur youtube-nocookie.com).",
    ytLoadCta: "Charger l’extrait vidéo",
    ytOpenDirect: "Ouvrir sur YouTube à ce moment",

    // Module 4: Stated Program vs. Parliamentary/EU Voting Record
    parlKicker: "PROGRAMME ET ACTES",
    parlHeading: "Programme déclaré face au bilan parlementaire et européen",
    parlTabMatrix: "Programme déclaré vs. Bilan parlementaire",
    parlTabStances: "15 propositions socles",
    parlRegistriesHeading: "Identifiants et registres institutionnels vérifiés",
    parlMaskedNotice:
      "Les identifiants parlementaires, liens vers les assemblées et justifications nominatives sont voilés en Mode Masqué.",
    parlAssemblee: "Assemblée nationale",
    parlSenat: "Sénat",
    parlEuroparl: "Parlement européen",
    parlWikidata: "Identifiant Wikidata",
    parlOfficialParty: "Site du mouvement",
    parlOfficialProgram: "Programme / Campagne 2027",
    parlOpenScrutins: "Consulter la fiche parlementaire",
    parlOpenApi: "Données ouvertes PE",
    parlNoMandateTitle: "Aucun mandat parlementaire national ou européen recensé",
    parlNoMandateBody:
      "Cette personnalité n’a pas siégé à l’Assemblée nationale, au Sénat ou au Parlement européen. La comparaison s’appuie donc sur ses engagements déclarés, ses mandats exécutifs ou locaux et ses prises de position publiques.",
    parlMatrixColDomain: "Domaine",
    parlMatrixColStated: "Position déclarée (programme et déclarations)",
    parlMatrixColRecord: "Actes parlementaires et européens",
    parlRecordClaimTag: "Pièce parlementaire suivie",
    parlRecordLinkedChambers:
      "Mandat vérifié\u202F: les scrutins nominatifs par domaine sont en cours d’appariement automatisé avec les jeux de données ouverts des assemblées.",
    parlRecordNoMandateCell:
      "Sans mandat parlementaire national ou européen (pas de scrutin nominatif à rapprocher).",
    parlRecordCheckLinks: "Registres directs",
    parlStancesAllDomains: "Tous les domaines",
    parlStancesSources: "Sources primaires",
    parlStancesLinkedBrief: "Synthèse scientifique",
    parlStancesEmpty:
      "Le codage détaillé sur les quinze propositions socles est en cours pour cette personnalité.",

    // Module 5: Macro & Fiscal Reality Check Summary
    fiscalKicker: "CADRAGE MACROÉCONOMIQUE ET BUDGÉTAIRE",
    fiscalHeading: "Épreuve de réalité budgétaire et financière",
    fiscalSubtitle:
      "Mise en regard des engagements fiscaux, sociaux et énergétiques du candidat avec les fourchettes établies par la Cour des comptes, le COR, l’IPP, l’INSEE, RTE et la littérature économique.",
    fiscalCandidateCol: "Position et affirmations du candidat",
    fiscalRealityCol: "Fourchette empirique et consensus institutionnel",
    fiscalNoStance: "Position non encore précisée sur cet axe dans le jeu de référence.",
    fiscalCentralEst: "Estimation centrale",
    fiscalRangeLabel: "Fourchette",
    fiscalReadBrief: "Lire la synthèse complète",
    fiscalTrackedClaimsTitle: "Affirmations budgétaires et fiscales suivies",
    fiscalNoClaims:
      "Aucune affirmation spécifiquement budgétaire ou fiscale n’est encore indexée pour cette personnalité dans le lot initial.",

    // Comparator (/comparer)
    compKicker: "COMPARATEUR · FACE-À-FACE",
    compAddThird: "+ Ajouter un 3e candidat",
    compRemoveThird: "Retirer",
    compPresetsLabel: "Configurations clés\u202F:",
    compMaskedPresetsNote:
      "Raccourcis nominatifs masqués pendant l’examen à l’aveugle.",
    compAgreementHeading: "Convergence pondérée et distance sur la boussole",
    compAgreementSub:
      "Moyenne sur les propositions documentées chez les deux candidats, avec le même barème que le questionnaire\u202F: position identique 100\u202F%, même sens 75\u202F%, une seule position neutre 25\u202F%, sens opposé 0\u202F%.",
    compSharedItems: "{count} propositions communes",
    compIndicativeTag: "indicatif, moins de la moitié des propositions",
    compAgreeSplit: "{agree} accords · {partial} nuances · {disagree} oppositions",
    compDistance2D: "Distance 2D",
    compMiniCompassTitle: "Positionnement relatif sur la boussole 2027",
    compMiniCompassNote:
      "Les points pâles situent les autres candidatures actives qualifiées pour conserver le contexte d’ensemble.",
    compMiniCompassPartialLegend:
      "Anneau externe pointillé\u202F: couverture partielle (< 50\u202F% des positions documentées).",
    compPartialCoveragePrefix: "Couverture partielle\u202F:",
    compPartialCoverageDetail:
      "l’accord et la distance 2D ne portent que sur les propositions documentées en commun.",
    compMiniCompassAria:
      "Mini-boussole bidimensionnelle comparant les candidats sélectionnés",
    compTableParliament: "Mandats parlementaires",
    compTableWaves: "{waves} vagues (90 j)",
    compMatrixFilterPrefix: "Filtrer\u202F:",
    compDivergencesOnly: "Voir uniquement les divergences",
    compMatrixCount: "{shown} sur {total} propositions",
    compMatrixEmptyDivergences:
      "Les candidats sélectionnés adoptent la même position codée sur toutes les propositions de ce domaine.",
    compExpandRationale: "Justifications",
    compHideRationale: "Masquer",
    compSourcesLabel: "Sources",
    compUnstated: "Non précisé",
    compDivergenceTag: "Divergence",
    compConvergenceTag: "Convergence",
    compShareUrlHint: "Lien synchronisé automatiquement dans la barre d’adresse.",
    compMaskedRationaleNote:
      "Justifications nominatives et URL de campagne voilées en Mode Masqué.",
    compMaskedQuote: "Citation et source voilées en Mode Masqué.",
    compQuoteExpand: "Lire la citation entière",
    compQuoteCollapse: "Réduire la citation",
    compSelectCandidateAria: "Choisir le candidat {index}",
  },
  en: {
    jumpToLabel: "Dossier sections",
    navAudit: "Overview",
    navPolls: "Polling",
    navClaims: "Claims",
    navParliament: "Program & votes",
    navFiscal: "Fiscal check",
    maskQuickCta: "Judge blind",
    unmaskQuickCta: "“Masks off”",
    maskedHeaderNote:
      "Identity veiled: inspect polling, policy stances, and claims without party cues before lifting the veil.",
    portraitCreditPrefix: "Engraved plate adapted from",
    hypothesisRangeLabel: "First-round hypothesis range",
    pollingLawShortNote:
      "French Law of 19 July 1977: aggregates exclusively Commission des sondages–certified institutes.",
    halfLifeNote: "21d half-life · 90d window",
    axisXShort: "Economic (X)",
    axisYShort: "Cultural (Y)",
    axisXLeft: "Intervention",
    axisXRight: "Market",
    axisYBottom: "Authority",
    axisYTop: "Autonomy",
    chesRefLabel: "CHES 2024 benchmark",
    chesDeltaLabel: "Euclidean delta",
    chesUnavailable: "No direct party match in the CHES 2024 wave.",
    chesMaskedNote: "Party-level CHES benchmark veiled in Masked Mode.",
    partialCoverageDossierDetail:
      "compass placement rests on a limited set of verified public stances and may shift as fuller manifesto positions are documented.",
    veracityScoredCount: "evaluated claims",
    veracityNormativeExcluded: "normative values excluded",
    veracityPilotNote:
      "indicative score below the 8-claim reliability threshold; the interval is not reliable.",
    veracityPendingDetail:
      "No score displays prior to independent blinded cross-model reconciliation.",
    veracityExtractedSingular: "primary claim extracted",
    veracityExtractedPlural: "primary claims extracted",
    veracityNoClaimsYet: "No claims extracted in the initial batch yet.",
    veracityRubricLine:
      "2D rubric ready: high consensus (1.00) · moderate (0.60) · contested (0.25) · insufficient excluded.",
    veracityByTypeTitle: "Breakdown by claim type",
    consensusBreakdownTitle: "Breakdown by consensus strength",

    // Module 2: Polling Trend Chart
    pollsKicker: "POLLING TRAJECTORY",
    pollsHeading: "Voting intention across certified polling waves",
    pollsSubtitle:
      "The smoothed trend curve synthesizes primary first-round hypotheses from Commission des sondages–certified institutes. Hover or select any wave to inspect full statutory disclosures.",
    pollsFilterPrefix: "Show:",
    pollsFilterAllHypotheses: "All hypotheses",
    pollsFilterPrimaryOnly: "Primary hypotheses",
    pollsAltOnlyNote: "Alternative hypotheses only",
    pollsWindowAll: "Full period",
    pollsWindow90d: "Last 90 days",
    pollsSmoothedLegend: "Smoothed trend",
    pollsDispersionLegend: "Pollster spread",
    pollsPrimaryLegend: "Primary hypothesis",
    pollsAltLegend: "Alternative hypothesis",
    pollsWeightedRef: "Weighted mean",
    pollsEmpty: "No certified polling waves match this selection.",
    pollsHoverPrompt:
      "Hover or click any point on the chart to inspect full statutory wave metadata (commissioner, fieldwork dates, sample size, margin of error).",
    pollsTooltipPrimary: "Primary hypothesis",
    pollsTooltipAlt: "Alternative hypothesis",
    pollsTooltipMaskedHyp: "Hypothesis label veiled in Masked Mode",
    pollsTooltipCommissioner: "Commissioner",
    pollsTooltipFieldwork: "Fieldwork",
    pollsTooltipSample: "Sample size",
    pollsTooltipMethod: "Method",
    pollsTooltipMoe: "95% margin of error",
    pollsTooltipSource: "Notice & source",
    pollsLedgerScopePrimary: "Wave ledger · primary hypotheses",
    pollsLedgerScopeAll: "Wave ledger · all hypotheses",
    pollsLedgerToggleShow: "Show all waves",
    pollsLedgerToggleHide: "Collapse wave table",
    pollsLedgerCols: {
      institute: "Pollster",
      fieldwork: "Fieldwork end",
      sample: "Sample",
      moe: "MoE",
      type: "Scenario",
      score: "Intention",
    },
    pollsLawFootnote:
      "Statutory notice (French Law No. 77-808 of 19 July 1977): voting intentions reflect dated survey snapshots rather than forecasts, each subject to a 95% sampling margin of error. The smoothed trend line (time-domain kernel) dampens house effects and aligns with the headline recency-weighted average (21-day half-life over a rolling 90-day window).",
    pollsChartAria: "Chronological chart of certified voting intention waves",

    // Module 3: Claim Explorer (2-Layer)
    claimsKicker: "CLAIM EXPLORER",
    claimsHeading: "Documentary audit of statements and manifesto commitments",
    claimsIntroEvaluated:
      "Every verifiable statement opens in two layers: an at-a-glance editorial summary first, expanding into the full documentary file (verbatim quote, steelman, counter-evidence, schools of thought, and verified citations).",
    claimsIntroPending:
      "Primary-source claims extracted for this contender are published transparently ahead of blinded cross-model reconciliation. Select any claim to inspect its documentary exhibit.",
    claimsFilterPrefix: "Filter:",
    claimsCountLabel: "{shown} of {total}",
    claimsReset: "Reset",
    claimsEmptyFiltered: "No claims match the active filters.",
    claimsEmptyCorpus:
      "No primary claims have been extracted for this figure in the current batch yet.",
    claimExpand: "Inspect exhibit",
    claimCollapse: "Collapse",
    claimPendingBadge: "Blinded audit in progress",
    claimVerbatimHeading: "Verified verbatim quote",
    claimVerbatimOriginalFr: "Original French",
    claimVerbatimMasked:
      "Verbatim quote, outlet name, and primary URL are veiled in Masked Mode to prevent partisan cues.",
    claimNeutralHeading: "Neutral proposition submitted for blind audit",
    claimBlindToken: "Audit token",
    claimPrimarySource: "Primary source",
    claimArchiveSnapshot: "Archived snapshot",
    claimArchiveLocalCopy: "local copy",
    claimCitationQuoteLabel: "Exact quote from the source",
    claimCitationExcerptLabel: "Source summary",
    claimCitationExcerptNote:
      "A summary written by the team. It can be a paraphrase and does not replace the exact quote.",
    claimCitationMasked:
      "The exact quote and the source summary are veiled in Masked Mode.",
    claimCitationPublishedOn: "published on",
    claimSteelmanHeading: "Charitable case (Steelman)",
    claimCounterHeading: "Critical counter-evidence",
    claimSynthesisHeading: "Empirical synthesis",
    claimSchoolsHeading: "Schools of thought & assumptions",
    claimAssumptions: "Core assumptions",
    claimEmpiricalOrder: "Empirical range",
    claimRevisionsHeading: "Revision history",
    claimCitationsHeading: "Verified citations (Tiers 1–4)",
    claimTier4Disclosure: "Orientation disclosure",
    claimCrossModelLabel: "Independent cross-model check",
    claimCrossModelEscalated: "Reconciliation triggered (delta > 15 pts)",
    claimPendingBreakdownTitle: "Scientific breakdown pending lock",
    claimPendingBreakdownBody:
      "This neutral proposition is queued for blinded adversarial review (Steelman, Counter-Evidence, Schools of Thought, and Tier 1–4 source verification). No preliminary verdict is displayed prior to cross-model reconciliation.",
    claimSeeProtocol: "Read audit protocol",
    claimStanceSupporting: "Supporting",
    claimStanceContradicting: "Contradicting",
    claimStanceContextual: "Contextual",

    // YouTube zero-cookie facade
    ytKicker: "Verified video excerpt · Zero-cookie",
    ytTimestampLabel: "Timestamp",
    ytPrivacyNote:
      "Zero YouTube cookies or requests load until you click (served via youtube-nocookie.com).",
    ytLoadCta: "Load video excerpt",
    ytOpenDirect: "Open on YouTube at timestamp",

    // Module 4: Stated Program vs. Parliamentary/EU Voting Record
    parlKicker: "PROGRAM & RECORD",
    parlHeading: "Stated program vs. parliamentary and European voting record",
    parlTabMatrix: "Stated program vs. Voting record",
    parlTabStances: "15 core propositions",
    parlRegistriesHeading: "Verified parliamentary & institutional profiles",
    parlMaskedNotice:
      "Parliamentary identifiers, chamber links, and candidate-identifying rationales are veiled in Masked Mode.",
    parlAssemblee: "National Assembly",
    parlSenat: "Senate",
    parlEuroparl: "European Parliament",
    parlWikidata: "Wikidata identifier",
    parlOfficialParty: "Official party portal",
    parlOfficialProgram: "2027 Program / Campaign",
    parlOpenScrutins: "Open official chamber profile",
    parlOpenApi: "EP open data",
    parlNoMandateTitle: "No national or European parliamentary seat on record",
    parlNoMandateBody:
      "This figure has not held a seat in the French National Assembly, Senate, or European Parliament. Consistency review therefore draws on stated manifestos, local or executive mandates, and public statements.",
    parlMatrixColDomain: "Policy domain",
    parlMatrixColStated: "Stated position (manifesto & statements)",
    parlMatrixColRecord: "Parliamentary & EU voting record",
    parlRecordClaimTag: "Tracked parliamentary exhibit",
    parlRecordLinkedChambers:
      "Verified mandate: automated domain-level roll-call vote matching against official chamber open data is in progress.",
    parlRecordNoMandateCell:
      "No national or EU parliamentary seat (no roll-call record to cross-check).",
    parlRecordCheckLinks: "Official registries",
    parlStancesAllDomains: "All domains",
    parlStancesSources: "Primary sources",
    parlStancesLinkedBrief: "Evidence brief",
    parlStancesEmpty:
      "Detailed stance coding across the fifteen benchmark propositions is still in progress for this figure.",

    // Module 5: Macro & Fiscal Reality Check Summary
    fiscalKicker: "MACRO & FISCAL REALITY CHECK",
    fiscalHeading: "Fiscal, budgetary, and macroeconomic reality check",
    fiscalSubtitle:
      "Juxtaposing the candidate’s fiscal, pension, taxation, and energy commitments against empirical ranges from Cour des comptes, COR, IPP, INSEE, RTE, and peer-reviewed economics.",
    fiscalCandidateCol: "Candidate stance & fiscal claims",
    fiscalRealityCol: "Empirical range & institutional consensus",
    fiscalNoStance: "No documented benchmark stance on this topic yet.",
    fiscalCentralEst: "Central estimate",
    fiscalRangeLabel: "Range",
    fiscalReadBrief: "Read full evidence brief",
    fiscalTrackedClaimsTitle: "Tracked fiscal & budgetary claims",
    fiscalNoClaims:
      "No fiscal or budgetary claims have been indexed for this figure in the initial batch yet.",

    // Comparator (/comparer)
    compKicker: "COMPARATOR · HEAD-TO-HEAD",
    compAddThird: "+ Add 3rd candidate",
    compRemoveThird: "Remove",
    compPresetsLabel: "Key matchups:",
    compMaskedPresetsNote: "Named presets are hidden while Masked Mode is active.",
    compAgreementHeading: "Weighted policy agreement & compass distance",
    compAgreementSub:
      "Average across the propositions documented for both contenders, on the same scale as the quiz: identical stance 100%, same side 75%, only one side neutral 25%, opposite side 0%.",
    compSharedItems: "{count} shared items",
    compIndicativeTag: "indicative, under half of the propositions",
    compAgreeSplit: "{agree} agree · {partial} mixed · {disagree} oppose",
    compDistance2D: "2D distance",
    compMiniCompassTitle: "Relative placement on the 2027 compass",
    compMiniCompassNote:
      "Faint background markers preserve the full field of active qualifying contenders.",
    compMiniCompassPartialLegend:
      "Dashed outer ring: partial coverage (< 50% of documented positions).",
    compPartialCoveragePrefix: "Partial coverage:",
    compPartialCoverageDetail:
      "agreement and 2D compass distance reflect only propositions documented in common.",
    compMiniCompassAria:
      "Miniature two-dimensional political compass comparing selected contenders",
    compTableParliament: "Parliamentary record",
    compTableWaves: "{waves} waves (90d)",
    compMatrixFilterPrefix: "Filter:",
    compDivergencesOnly: "Show divergences only",
    compMatrixCount: "{shown} of {total} propositions",
    compMatrixEmptyDivergences:
      "The selected candidates share identical coded stances across all propositions in this domain.",
    compExpandRationale: "Rationales",
    compHideRationale: "Hide",
    compSourcesLabel: "Sources",
    compUnstated: "Unstated",
    compDivergenceTag: "Divergence",
    compConvergenceTag: "Aligned",
    compShareUrlHint: "Selection syncs automatically in the address bar.",
    compMaskedRationaleNote:
      "Candidate-identifying rationales and campaign URLs are veiled in Masked Mode.",
    compMaskedQuote: "Quote and source veiled in Masked Mode.",
    compQuoteExpand: "Read the full quote",
    compQuoteCollapse: "Collapse the quote",
    compSelectCandidateAria: "Select candidate {index}",
  },
} as const;

export function getCandidateCopy(locale: AppLocale) {
  return locale === "en" ? CANDIDATE_COPY.en : CANDIDATE_COPY.fr;
}
