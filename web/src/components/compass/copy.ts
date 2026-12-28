import type { AppLocale } from "@/i18n/routing";
import type {
  CandidateStatus,
  ClaimSourceType,
  ClaimType,
  ConsensusStrength,
  EvidenceTier,
  PolicyDomain,
  SupportTier,
} from "@/lib/schemas";

/**
 * Bilingual FR/EN copy catalog for the Production Home 2D Political Compass
 * (Edition I · L’Enquête). Enforces strict Imprimerie nationale French
 * micro-typography: U+202F narrow no-break spaces before `: ; ! ? %`,
 * French guillemets `«\u202F…\u202F»`, typographic apostrophes `’`,
 * and mandatory accented capitals (`É È À Ç`).
 */

const NNBSP = "\u202F";

export type SourceFilterKey = "all" | "official_program" | "public_statement";
export type ClaimTypeFilterKey =
  | "all"
  | "empirical_fact"
  | "causal_policy"
  | "fiscal_legal_feasibility";
export type AxisPoleKey = "xLeft" | "xRight" | "yTop" | "yBottom";
export type PopoverKind = "domain" | "source" | "claimType" | "timeline";

export interface EditorialAnnotationSpec {
  id: string;
  anchorDataX: number;
  anchorDataY: number;
  labelX: number;
  labelY: number;
  textAnchor: "start" | "end";
  maxChars: number;
  title: string;
  subtext: string;
}

export interface CompassCopy {
  lensPrefix: string;
  lensNavAriaLabel: string;
  resetLabel: string;
  archivedToggle: (count: number) => string;
  popoverTitles: Record<PopoverKind, string>;
  sourceOptions: ReadonlyArray<{ id: SourceFilterKey; label: string }>;
  claimTypeOptions: ReadonlyArray<{ id: ClaimTypeFilterKey; label: string }>;
  timelineLabel: string;
  timelineAriaLabel: string;
  wavesShort: (waves: number) => string;
  wavesInWindow: (waves: number, institutes: number) => string;
  snapshotWaveTag: (windowWaves: number, cumulativeWaves: number) => string;
  untestedInWindow: string;
  untestedShort: string;
  microKey: string;
  partialCoverageLegend: string;
  quizCta: string;
  compareCta: string;
  axisDetails: Record<
    AxisPoleKey,
    { pole: string; axisTitle: string; body: string }
  >;
  annotations: readonly EditorialAnnotationSpec[];
  tooltip: {
    veracityLabel: string;
    pollingLabel: string;
    claimsCount: (count: number) => string;
    auditPending: string;
    extractedPending: (count: number) => string;
    noClaimsInFilter: string;
    outsideBatchZero: string;
    consensusHeading: string;
    consensusHigh: string;
    consensusMod: string;
    consensusCont: string;
    consensusInsuff: string;
    inspectCta: string;
    indicativeRefBadge: string;
    partialCoverage: (coded: number, total: number) => string;
    pilotVeracitySample: (count: number) => string;
    singleAxisNoteX: string;
    singleAxisNoteY: string;
  };
  sheet: {
    kicker: string;
    closeAria: string;
    pollingHeading: string;
    pollingSub: (waves: number, institutes: number, windowDays: number) => string;
    altRange: (min: string, max: string) => string;
    maskedPollNote: string;
    coordsHeading: string;
    coordsIndicativeNote: string;
    coordsPartialCoverageNote: (coded: number, total: number) => string;
    domainActiveNote: (domainLabel: string) => string;
    veracityHeading: string;
    consensusHeading: string;
    activeFiltersLabel: string;
    clearFiltersCta: string;
    exhibitsHeading: string;
    exhibitsCount: (shown: number, total: number) => string;
    noMatchingExhibits: string;
    noExtractedExhibits: string;
    verbatimLabel: string;
    neutralPropLabel: string;
    maskedQuoteNotice: string;
    sourceLinkLabel: string;
    archiveLinkLabel: string;
    auditInProgressExhibit: string;
    empiricalSupportLabel: string;
    consensusStrengthLabel: string;
    synthesisLabel: string;
    steelmanLabel: string;
    counterEvidenceLabel: string;
    crossModelLabel: string;
    reconciliationEscalatedBadge: string;
    reconciliationNotesLabel: string;
    schoolsHeading: string;
    schoolAssumptionsLabel: string;
    schoolEstimateLabel: string;
    showAnalysisCta: string;
    hideAnalysisCta: string;
    citationsHeading: string;
    tierLabels: Record<EvidenceTier, string>;
    tier4DisclosurePrefix: string;
    fullDossierCta: string;
    maskedDossierNotice: string;
    maskWhisperOff: string;
    youtube: {
      kicker: string;
      playLabel: string;
      timestampPrefix: string;
      privacyNotice: string;
      openExternal: string;
    };
  };
  statusBadge: Record<CandidateStatus, string>;
  sourceTypeLabels: Record<ClaimSourceType, string>;
  claimTypeLabels: Record<ClaimType, string>;
  supportTierLabels: Record<SupportTier, string>;
  consensusLabels: Record<ConsensusStrength, string>;
  domainShort: Record<PolicyDomain | "all", string>;
  directory: {
    archivedIncludedNote: string;
    claimsMeta: (count: number) => string;
    indicativeCoordTag: string;
    partialCoverageShort: (coded: number, total: number) => string;
  };
}

const COMPASS_COPY: Record<AppLocale, CompassCopy> = {
  fr: {
    lensPrefix: `Afficher${NNBSP}:`,
    lensNavAriaLabel: "Filtres de lecture de la boussole",
    resetLabel: "Réinitialiser",
    archivedToggle: (count) => `Retirés et hors seuil (+${count})`,
    popoverTitles: {
      domain: "Domaine politique",
      source: "Origine des déclarations",
      claimType: "Nature des affirmations",
      timeline: "Vague de campagne",
    },
    sourceOptions: [
      { id: "all", label: "Toutes les sources" },
      { id: "official_program", label: "Programme officiel" },
      { id: "public_statement", label: "Déclarations et TV/YouTube" },
    ],
    claimTypeOptions: [
      { id: "all", label: "Toutes les affirmations" },
      { id: "empirical_fact", label: "Faits empiriques" },
      { id: "causal_policy", label: "Effets causaux" },
      { id: "fiscal_legal_feasibility", label: "Faisabilité fiscale et juridique" },
    ],
    timelineLabel: "Campagne",
    timelineAriaLabel: "Chronologie des vagues de sondages",
    wavesShort: (waves) =>
      waves === 1 ? "1 vague" : `${waves} vagues`,
    wavesInWindow: (waves, institutes) =>
      `${waves === 1 ? "1 vague" : `${waves} vagues`} · ${
        institutes === 1 ? "1 institut" : `${institutes} instituts`
      }`,
    snapshotWaveTag: (windowWaves, cumulativeWaves) =>
      `${windowWaves} ${windowWaves === 1 ? "vague" : "vagues"} (90 j) · ${cumulativeWaves} cumulées`,
    untestedInWindow: "Non testé dans cette fenêtre de 90 jours",
    untestedShort: "Non testé",
    microKey: `Cercle${NNBSP}: intentions de vote (√) · Anneau${NNBSP}: axe économique · Point${NNBSP}: coordonnée exacte`,
    partialCoverageLegend: `Anneau externe pointillé${NNBSP}: couverture partielle (< 50${NNBSP}% des positions documentées)`,
    quizCta: "Situer vos convictions sur cette boussole →",
    compareCta: "Ouvrir le comparateur face-à-face →",
    axisDetails: {
      xLeft: {
        pole: "Interventionnisme et redistribution",
        axisTitle: "Axe économique (X) · Pôle −1",
        body: "Rôle étendu de l’État dans l’économie, fiscalité progressive, services publics renforcés et régulation active des marchés. Étalonné sur les 40 propositions de la boussole (15 socles et 25 d’approfondissement) et confronté aux repères CHES et MARPOR.",
      },
      xRight: {
        pole: "Économie de marché et dérégulation",
        axisTitle: "Axe économique (X) · Pôle +1",
        body: "Réduction des prélèvements obligatoires, libre entreprise, allègement réglementaire et maîtrise de la dépense publique. Étalonné sur le même référentiel partagé que le quiz citoyen.",
      },
      yTop: {
        pole: "Libéralisme culturel et autonomie",
        axisTitle: "Axe culturel GAL–TAN (Y) · Pôle +1",
        body: "Priorité aux libertés individuelles, au pluralisme sociétal, à la coopération européenne et à la transition écologique. Les quadrants ne portent aucune étiquette partisane.",
      },
      yBottom: {
        pole: "Traditionalisme et autorité",
        axisTitle: "Axe culturel GAL–TAN (Y) · Pôle −1",
        body: "Priorité à l’ordre régalien, à la souveraineté nationale, au contrôle strict des frontières et aux repères traditionnels. Les quadrants restent dépourvus d’étiquette idéologique.",
      },
    },
    annotations: [
      {
        id: "left-economic-gap",
        anchorDataX: -0.77,
        anchorDataY: 0.66,
        labelX: 286,
        labelY: 214,
        textAnchor: "start",
        maxChars: 34,
        title: "Des gauches économiquement écartées",
        subtext: "Proches sur l’axe culturel, distinctes sur le rôle de l’État",
      },
      {
        id: "sovereignist-pole",
        anchorDataX: -0.02,
        anchorDataY: -0.82,
        labelX: 548,
        labelY: 360,
        textAnchor: "end",
        maxChars: 33,
        title: "Pôle souverainiste au bas de l’axe culturel",
        subtext: "Position médiane sur l’économie, ancrage régalien marqué",
      },
      {
        id: "market-right-cluster",
        anchorDataX: 0.54,
        anchorDataY: -0.39,
        labelX: 822,
        labelY: 336,
        textAnchor: "end",
        maxChars: 30,
        title: "Concentration libérale à droite",
        subtext: "Cinq candidatures regroupées vers l’économie de marché",
      },
    ],
    tooltip: {
      veracityLabel: "Véracité pondérée",
      pollingLabel: "Sondages",
      claimsCount: (n) => (n === 1 ? "1 affirmation" : `${n} affirmations`),
      auditPending: "Évaluation à l’aveugle en cours",
      extractedPending: (n) =>
        n === 1
          ? "1 affirmation extraite en arbitrage"
          : `${n} affirmations extraites en arbitrage`,
      noClaimsInFilter: "Aucune affirmation dans ce filtre",
      outsideBatchZero: "Extraction en cours pour ce profil",
      consensusHeading: "Consensus scientifique",
      consensusHigh: "Fort",
      consensusMod: "Modéré",
      consensusCont: "Débattu",
      consensusInsuff: "Insuff.",
      inspectCta: "Lire le dossier →",
      indicativeRefBadge: "Repère indicatif",
      partialCoverage: (coded, total) =>
        `Couverture partielle (${coded}/${total} propositions documentées)`,
      pilotVeracitySample: (count) =>
        `Échantillon pilote · N${NNBSP}=${NNBSP}${count}`,
      singleAxisNoteX: "Axe X recalculé pour ce domaine",
      singleAxisNoteY: "Axe Y recalculé pour ce domaine",
    },
    sheet: {
      kicker: "Pièce au dossier · Vérification",
      closeAria: "Fermer le dossier",
      pollingHeading: "Agrégation sondagière",
      pollingSub: (waves, institutes, windowDays) =>
        `Moyenne pondérée par récence sur ${
          waves === 1 ? "1 vague" : `${waves} vagues`
        } (${institutes === 1 ? "1 institut agréé" : `${institutes} instituts agréés`}, fenêtre de ${windowDays} jours).`,
      altRange: (min, max) => `Hypothèses alternatives${NNBSP}: de ${min} à ${max}.`,
      maskedPollNote:
        "Note d’hypothèses sondagières volontairement voilée en Mode Masqué afin de préserver l’anonymat politique.",
      coordsHeading: "Positionnement et calibrage",
      coordsIndicativeNote:
        "Position indicative (repère de famille politique / CHES)\u202F: le codage complet sur les 40 propositions de la boussole porte prioritairement sur les candidatures actives qualifiées.",
      coordsPartialCoverageNote: (coded, total) =>
        `Couverture partielle (${coded}/${total} propositions documentées)${NNBSP}: la position sur la boussole repose sur un nombre limité de prises de position publiques vérifiées et pourra évoluer à mesure que le programme se précise.`,
      domainActiveNote: (domainLabel) =>
        `Coordonnées actualisées pour le domaine «${NNBSP}${domainLabel}${NNBSP}».`,
      veracityHeading: "Véracité pondérée",
      consensusHeading: "Répartition par force du consensus",
      activeFiltersLabel: `Filtres actifs${NNBSP}:`,
      clearFiltersCta: "Tout afficher",
      exhibitsHeading: "Pièces et affirmations suivies",
      exhibitsCount: (shown, total) =>
        shown === total
          ? `${total} ${total <= 1 ? "pièce" : "pièces"}`
          : `${shown} sur ${total}`,
      noMatchingExhibits:
        "Aucune affirmation de ce candidat ne correspond à la combinaison de filtres sélectionnée.",
      noExtractedExhibits:
        "Évaluation à l’aveugle en cours\u202F: les déclarations de cette candidature rejoindront le prochain lot d’extraction symétrique.",
      verbatimLabel: "Extrait sourcé",
      neutralPropLabel: "Proposition neutre évaluée à l’aveugle",
      maskedQuoteNotice:
        "Citation verbatim et source directe volontairement voilées en Mode Masqué afin de préserver l’anonymat.",
      sourceLinkLabel: "Source primaire",
      archiveLinkLabel: "Archive",
      auditInProgressExhibit:
        "Évaluation croisée à l’aveugle en cours (arbitrage contradictoire indépendant)\u202F: aucun score affiché avant réconciliation.",
      empiricalSupportLabel: "Soutien empirique",
      consensusStrengthLabel: "Consensus",
      synthesisLabel: "Synthèse scientifique",
      steelmanLabel: "Meilleur argument (Steelman)",
      counterEvidenceLabel: "Contre-éléments empiriques",
      crossModelLabel: "Arbitrage croisé",
      reconciliationEscalatedBadge: "Réconciliation escaladée (> 15 pts)",
      reconciliationNotesLabel: "Note de réconciliation",
      schoolsHeading: "Courants empiriques (écoles de pensée)",
      schoolAssumptionsLabel: "Hypothèses clés",
      schoolEstimateLabel: "Ordre de grandeur",
      showAnalysisCta: "Déplier l’analyse contradictoire",
      hideAnalysisCta: "Replier l’analyse",
      citationsHeading: "Références vérifiées",
      tierLabels: {
        1: "Niveau 1 · Méta-analyse ou revue systématique",
        2: "Niveau 2 · Institution statistique publique ou étude évaluée",
        3: "Niveau 3 · Base internationale ou rapport de référence",
        4: "Niveau 4 · Étude de think tank (orientation précisée)",
      },
      tier4DisclosurePrefix: `Orientation déclarée${NNBSP}:`,
      fullDossierCta: "Consulter le dossier complet",
      maskedDossierNotice:
        "Levez les masques pour accéder à la fiche complète et aux registres parlementaires nominatifs.",
      maskWhisperOff: "Révéler les portraits, les noms et les familles politiques.",
      youtube: {
        kicker: "Extrait vidéo · Chargé à votre clic",
        playLabel: "Charger l’extrait vidéo",
        timestampPrefix: "Repère",
        privacyNotice:
          "Chargement à la demande via youtube-nocookie.com\u202F: aucune requête tierce avant votre clic.",
        openExternal: "Ouvrir sur YouTube ↗",
      },
    },
    statusBadge: {
      active: "Actif",
      below_threshold: `Sous le seuil (< 2${NNBSP}%)`,
      withdrawn: "Candidat retiré",
      non_qualified: `Hors seuil (< 2${NNBSP}%)`,
    },
    sourceTypeLabels: {
      official_program: "Programme officiel",
      public_statement: "Déclaration publique",
      party_platform: "Plateforme partisane",
      parliamentary_record: "Registre parlementaire",
    },
    claimTypeLabels: {
      empirical_fact: "Fait empirique",
      causal_policy: "Effet causal",
      fiscal_legal_feasibility: "Faisabilité fiscale et juridique",
      normative_value: "Valeur normative",
    },
    supportTierLabels: {
      contradicted: "Contredit par les données",
      mostly_contradicted: "Plutôt contredit",
      mixed_nuanced: "Mitigé / Nuancé",
      mostly_supported: "Plutôt étayé",
      supported: "Étayé par la recherche",
    },
    consensusLabels: {
      high: "Consensus fort",
      moderate: "Consensus modéré",
      contested: "Débattu scientifiquement",
      insufficient_data: "Données insuffisantes",
    },
    domainShort: {
      all: "Tous les domaines",
      economy_tax: "Économie et fiscalité",
      budget_debt: "Budget et dette",
      energy_climate: "Énergie et climat",
      immigration: "Immigration",
      security_justice: "Sécurité et justice",
      education: "Éducation",
      health: "Santé",
      europe_foreign: "Europe et international",
    },
    directory: {
      archivedIncludedNote:
        "Inclut les candidatures retirées et les profils sous le seuil de 2\u202F% (anneaux pointillés).",
      claimsMeta: (n) =>
        n === 0
          ? "Lot en cours"
          : n === 1
            ? "1 affirmation suivie"
            : `${n} affirmations suivies`,
      indicativeCoordTag: "Repère indicatif",
      partialCoverageShort: (coded, total) =>
        `Couverture partielle (${coded}/${total})`,
    },
  },
  en: {
    lensPrefix: "Showing:",
    lensNavAriaLabel: "Compass reading lenses",
    resetLabel: "Reset",
    archivedToggle: (count) => `Withdrawn & < 2% (+${count})`,
    popoverTitles: {
      domain: "Policy domain",
      source: "Claim source",
      claimType: "Claim type",
      timeline: "Campaign wave",
    },
    sourceOptions: [
      { id: "all", label: "All sources" },
      { id: "official_program", label: "Official program" },
      { id: "public_statement", label: "Public & TV/YouTube" },
    ],
    claimTypeOptions: [
      { id: "all", label: "All claims" },
      { id: "empirical_fact", label: "Empirical facts" },
      { id: "causal_policy", label: "Causal & policy" },
      { id: "fiscal_legal_feasibility", label: "Fiscal & legal" },
    ],
    timelineLabel: "Campaign",
    timelineAriaLabel: "Polling waves campaign timeline",
    wavesShort: (waves) => (waves === 1 ? "1 wave" : `${waves} waves`),
    wavesInWindow: (waves, institutes) =>
      `${waves === 1 ? "1 wave" : `${waves} waves`} · ${
        institutes === 1 ? "1 institute" : `${institutes} institutes`
      }`,
    snapshotWaveTag: (windowWaves, cumulativeWaves) =>
      `${windowWaves} ${windowWaves === 1 ? "wave" : "waves"} (90d) · ${cumulativeWaves} cumulative`,
    untestedInWindow: "Not polled within this 90-day window",
    untestedShort: "Not polled",
    microKey:
      "Circle: voting intention (√) · Ring: economic axis · Pin: exact coordinate",
    partialCoverageLegend:
      "Dashed outer ring: partial coverage (< 50% of documented positions)",
    quizCta: "Place your own views on this compass →",
    compareCta: "Open head-to-head comparator →",
    axisDetails: {
      xLeft: {
        pole: "State intervention & redistribution",
        axisTitle: "Economic Axis (X) · −1 Pole",
        body: "Expanded public role in the economy, progressive taxation, stronger public services, and active market regulation. Calibrated across all 40 compass propositions (15 core and 25 precision items) and cross-checked against CHES and MARPOR.",
      },
      xRight: {
        pole: "Free market & deregulation",
        axisTitle: "Economic Axis (X) · +1 Pole",
        body: "Lower mandatory levies, private enterprise, regulatory easing, and tighter public spending restraint. Projected in the exact same latent space as the citizen compass quiz.",
      },
      yTop: {
        pole: "Cultural liberalism & autonomy",
        axisTitle: "Cultural Axis GAL–TAN (Y) · +1 Pole",
        body: "Priority to individual liberties, social pluralism, European integration, and ecological transition. Quadrants carry no partisan labels.",
      },
      yBottom: {
        pole: "Cultural traditionalism & authority",
        axisTitle: "Cultural Axis GAL–TAN (Y) · −1 Pole",
        body: "Priority to law-and-order authority, national sovereignty, strict border control, and traditional norms. Quadrants remain strictly free of loaded ideological labels.",
      },
    },
    annotations: [
      {
        id: "left-economic-gap",
        anchorDataX: -0.77,
        anchorDataY: 0.66,
        labelX: 286,
        labelY: 214,
        textAnchor: "start",
        maxChars: 34,
        title: "An economically split left",
        subtext: "Close on cultural autonomy, apart on state intervention",
      },
      {
        id: "sovereignist-pole",
        anchorDataX: -0.02,
        anchorDataY: -0.82,
        labelX: 548,
        labelY: 360,
        textAnchor: "end",
        maxChars: 32,
        title: "Sovereignist pole on the cultural axis",
        subtext: "Near-median on economics, anchored at traditional authority",
      },
      {
        id: "market-right-cluster",
        anchorDataX: 0.54,
        anchorDataY: -0.39,
        labelX: 822,
        labelY: 336,
        textAnchor: "end",
        maxChars: 30,
        title: "Crowded pro-market right",
        subtext: "Five contenders clustered toward market liberalisation",
      },
    ],
    tooltip: {
      veracityLabel: "Weighted veracity",
      pollingLabel: "Polling",
      claimsCount: (n) => (n === 1 ? "1 claim" : `${n} claims`),
      auditPending: "Blinded audit in progress",
      extractedPending: (n) =>
        n === 1 ? "1 extracted claim under audit" : `${n} extracted claims under audit`,
      noClaimsInFilter: "No claims match this filter",
      outsideBatchZero: "Extraction queued for this profile",
      consensusHeading: "Scientific consensus",
      consensusHigh: "High",
      consensusMod: "Mod.",
      consensusCont: "Debated",
      consensusInsuff: "Insuff.",
      inspectCta: "Open claim sheet →",
      indicativeRefBadge: "Indicative reference",
      partialCoverage: (coded, total) =>
        `Partial coverage (${coded}/${total} documented positions)`,
      pilotVeracitySample: (count) => `Pilot sample · N = ${count}`,
      singleAxisNoteX: "X axis recalculated for this domain",
      singleAxisNoteY: "Y axis recalculated for this domain",
    },
    sheet: {
      kicker: "Case exhibit · Verification",
      closeAria: "Close claim sheet",
      pollingHeading: "Polling aggregation",
      pollingSub: (waves, institutes, windowDays) =>
        `Recency-weighted mean across ${waves === 1 ? "1 wave" : `${waves} waves`} (${
          institutes === 1 ? "1 certified institute" : `${institutes} certified institutes`
        }, ${windowDays}-day window).`,
      altRange: (min, max) => `Alternative hypotheses: ${min} to ${max}.`,
      maskedPollNote:
        "Polling hypothesis notes are veiled in Masked Mode to preserve political anonymity.",
      coordsHeading: "Positioning & calibration",
      coordsIndicativeNote:
        "Indicative party-family / CHES reference: full 40-proposition coding prioritizes active qualifying contenders.",
      coordsPartialCoverageNote: (coded, total) =>
        `Partial coverage (${coded}/${total} documented positions): compass placement rests on a limited set of verified public stances and may shift as fuller manifesto positions are documented.`,
      domainActiveNote: (domainLabel) =>
        `Coordinates recalculated for “${domainLabel}”.`,
      veracityHeading: "Weighted veracity",
      consensusHeading: "Breakdown by consensus strength",
      activeFiltersLabel: "Active lenses:",
      clearFiltersCta: "Show all",
      exhibitsHeading: "Tracked documentary exhibits",
      exhibitsCount: (shown, total) =>
        shown === total
          ? `${total} ${total === 1 ? "exhibit" : "exhibits"}`
          : `${shown} of ${total}`,
      noMatchingExhibits:
        "No tracked claims for this contender match the active lens combination.",
      noExtractedExhibits:
        "Blinded audit in progress: statements for this contender are queued for the next symmetric extraction batch.",
      verbatimLabel: "Verified statement",
      neutralPropLabel: "Neutral proposition evaluated blind",
      maskedQuoteNotice:
        "Verbatim quote and direct primary source are intentionally veiled in Masked Mode to preserve anonymity.",
      sourceLinkLabel: "Primary source",
      archiveLinkLabel: "Archive",
      auditInProgressExhibit:
        "Independent cross-model blind audit in progress: no score is displayed prior to reconciliation.",
      empiricalSupportLabel: "Empirical support",
      consensusStrengthLabel: "Consensus",
      synthesisLabel: "Scientific synthesis",
      steelmanLabel: "Strongest case (Steelman)",
      counterEvidenceLabel: "Empirical counter-evidence",
      crossModelLabel: "Cross-model audit",
      reconciliationEscalatedBadge: "Escalated reconciliation (> 15 pts)",
      reconciliationNotesLabel: "Reconciliation note",
      schoolsHeading: "Empirical schools of thought",
      schoolAssumptionsLabel: "Core assumptions",
      schoolEstimateLabel: "Empirical estimate",
      showAnalysisCta: "Expand adversarial analysis",
      hideAnalysisCta: "Collapse analysis",
      citationsHeading: "Verified references",
      tierLabels: {
        1: "Tier 1 · Meta-analysis or systematic review",
        2: "Tier 2 · Public statistical body or peer-reviewed study",
        3: "Tier 3 · International database or reference report",
        4: "Tier 4 · Think-tank study (orientation disclosed)",
      },
      tier4DisclosurePrefix: "Disclosed orientation:",
      fullDossierCta: "Read full candidate dossier",
      maskedDossierNotice:
        "Lift the masks to inspect the named candidate dossier and parliamentary voting records.",
      maskWhisperOff: "Reveal portraits, names, and political affiliations.",
      youtube: {
        kicker: "Video excerpt · Loads on your click",
        playLabel: "Load video excerpt",
        timestampPrefix: "Timestamp",
        privacyNotice:
          "Loads on demand from youtube-nocookie.com: zero third-party requests prior to your click.",
        openExternal: "Open on YouTube ↗",
      },
    },
    statusBadge: {
      active: "Active",
      below_threshold: "Below 2% threshold",
      withdrawn: "Withdrawn",
      non_qualified: "Below 2% threshold",
    },
    sourceTypeLabels: {
      official_program: "Official program",
      public_statement: "Public statement",
      party_platform: "Party platform",
      parliamentary_record: "Parliamentary record",
    },
    claimTypeLabels: {
      empirical_fact: "Empirical fact",
      causal_policy: "Causal policy",
      fiscal_legal_feasibility: "Fiscal & legal feasibility",
      normative_value: "Normative value",
    },
    supportTierLabels: {
      contradicted: "Contradicted",
      mostly_contradicted: "Mostly Contradicted",
      mixed_nuanced: "Mixed / Nuanced",
      mostly_supported: "Mostly Supported",
      supported: "Supported",
    },
    consensusLabels: {
      high: "High consensus",
      moderate: "Moderate consensus",
      contested: "Scientifically contested",
      insufficient_data: "Insufficient data",
    },
    domainShort: {
      all: "All domains",
      economy_tax: "Economy & tax",
      budget_debt: "Budget & debt",
      energy_climate: "Energy & climate",
      immigration: "Immigration",
      security_justice: "Security & justice",
      education: "Education",
      health: "Healthcare",
      europe_foreign: "Europe & foreign policy",
    },
    directory: {
      archivedIncludedNote:
        "Includes withdrawn and below-2% contenders (dashed rings).",
      claimsMeta: (n) =>
        n === 0
          ? "Batch queued"
          : n === 1
            ? "1 tracked claim"
            : `${n} tracked claims`,
      indicativeCoordTag: "Indicative ref.",
      partialCoverageShort: (coded, total) =>
        `Partial coverage (${coded}/${total})`,
    },
  },
};

export function getCompassCopy(locale: AppLocale): CompassCopy {
  return locale === "en" ? COMPASS_COPY.en : COMPASS_COPY.fr;
}
