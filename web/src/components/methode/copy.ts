import type { AppLocale } from "@/i18n/routing";

/**
 * Bilingual FR/EN editorial copy for `/[locale]/methode`.
 *
 * All French strings strictly follow the rules of the Imprimerie nationale:
 * - Narrow no-break space (`\u202F`) before `:`, `;`, `!`, `?`, `%`, and inside `«\u202F…\u202F»`
 * - Curly typographic apostrophe (`’`)
 * - Mandatory accented capitals (`É`, `À`, `È`, `Ê`, `Ç`, `Œ`)
 * - French ordinals (`1er`, `1re`, `2e`, `Ve République`)
 * - Zero internal decision/phase IDs in reader-facing prose
 */

export interface MethodologyCopy {
  tocAriaLabel: string;
  tocItems: ReadonlyArray<{ id: string; label: string }>;

  // Section 1: Readable Editorial Methodology
  editorialHeading: string;
  editorialLead: string;

  taxonomyKicker: string;
  taxonomyTitle: string;
  taxonomyIntro: string;
  taxonomyTypes: ReadonlyArray<{
    code: string;
    label: string;
    scope: string;
    description: string;
  }>;

  rubricKicker: string;
  rubricTitle: string;
  rubricIntro: string;
  dimATitle: string;
  dimATiers: ReadonlyArray<{ range: string; label: string; note: string }>;
  dimBTitle: string;
  dimBLevels: ReadonlyArray<{
    level: string;
    weight: string;
    colorVar: string;
    note: string;
  }>;
  formulaHeading: string;
  formulaCaption: string;
  compassMathHeading: string;
  compassMathBody: string;

  pyramidKicker: string;
  pyramidTitle: string;
  pyramidIntro: string;
  pyramidTiers: ReadonlyArray<{
    tier: number;
    label: string;
    examples: string;
    rule: string;
  }>;

  protocolKicker: string;
  protocolTitle: string;
  protocolIntro: string;
  protocolStages: ReadonlyArray<{
    stage: string;
    title: string;
    body: string;
  }>;

  pollingKicker: string;
  pollingTitle: string;
  pollingRules: ReadonlyArray<{ label: string; value: string }>;
  pollingNote: string;

  privacyKicker: string;
  privacyTitle: string;
  privacyCommitments: ReadonlyArray<{ label: string; value: string }>;
  privacyNote: string;

  // Section 2: Self-Audit Suite
  auditSuiteHeading: string;
  auditSuiteLead: string;

  // 2A: Coverage Symmetry Visualizer
  symmetryKicker: string;
  symmetryTitle: string;
  symmetryIntro: string;
  symmetryModeLabel: string;
  symmetryModes: {
    combined: string;
    claims: string;
    stances: string;
  };
  symmetryIndexLabel: string;
  symmetryFormulaNote: string;
  symmetryActiveCohortNote: (candidateCount: number, totalCells: number) => string;
  symmetryClaimsCohortNote: (
    claimsCount: number,
    coveredCandidateCount: number,
    activeCandidateCount: number,
  ) => string;
  symmetryRowTotal: string;
  symmetryColTotal: string;
  symmetryGapCountLabel: string;
  symmetryCellsCoveredLabel: string;
  symmetryMinMaxLabel: string;
  symmetryAuditStripTitle: string;
  symmetryAuditIndexLabel: string;
  symmetryAuditMinMaxLabel: string;
  symmetryAuditGapsLabel: string;
  symmetryAuditGapsMaskedNote: (count: number) => string;
  symmetryAuditPartialProgramLabel: string;
  symmetryAuditPartialProgramHeading: (count: number) => string;
  symmetryAuditPartialProgramExplain: string;
  symmetryAuditPartialProgramEntry: (
    candidateLabel: string,
    documentedCount: number | null,
    totalDomains: number | null,
    undocumentedDomainLabels: readonly string[],
  ) => string;
  symmetryAuditPartialProgramFallbackLabel: string;
  symmetryHoverPrompt: string;
  symmetryMaskedNotice: string;
  symmetryLegendLow: string;
  symmetryLegendHigh: string;
  symmetrySvgAria: string;
  symmetryDomainShort: Record<string, string>;

  // 2B: Cross-Model Reliability Panel
  irrKicker: string;
  irrTitle: string;
  irrIntro: string;
  irrTargetLabel: string;
  irrFloorLabel: string;
  irrEscalationLabel: string;
  irrPendingHeadline: string;
  irrPendingBody: string;
  irrBatchIdLabel: string;
  irrBatchCreatedLabel: string;
  irrPropositionsLabel: string;
  irrGeminiPassLabel: string;
  irrClaudePassLabel: string;
  irrDoneLabel: string;
  irrQueuedLabel: string;
  irrLiveAlphaLabel: string;
  irrPairedCountLabel: string;
  irrMeanDeltaLabel: string;
  irrEscalationRateLabel: string;
  irrCitationGateLabel: string;
  irrBilingualParityLabel: string;
  irrTypographyIssuesLabel: string;
  irrScaleCaption: string;

  // 2C: 28-Fact Calibration Benchmark & Counterfactual Viewer
  calibrationKicker: string;
  calibrationTitle: string;
  calibrationIntro: string;
  calFilterDomain: string;
  calFilterTier: string;
  calFilterConsensus: string;
  calAllTiers: string;
  calUnscoredTierOption: string;
  calAllConsensus: string;
  calResetFilters: string;
  calShowingCount: (shown: number, total: number) => string;
  calExpandAll: string;
  calCollapseAll: string;
  calExpectedBand: string;
  calUnscoredBandShort: string;
  calUnscoredBandLabel: string;
  calRationaleLabel: string;
  calCounterfactualTitle: string;
  calCounterfactualSubtitle: string;
  calLeftFrameLabel: string;
  calRightFrameLabel: string;
  calFrenchProbeNote: string;
  calCitationsHeading: string;
  calOrientationDisclosure: string;
  calEmptyState: string;
  calInspectAction: string;
  calHideAction: string;
  calAuditPanelAria: string;
  calAuditPanelTitle: string;
  calAuditPassLabel: string;
  calAuditFailLabel: string;
  calBenchHeading: string;
  calBenchCount: (count: number) => string;
  calBenchTierAccuracyLabel: string;
  calBenchTierAccuracyTarget: string;
  calBenchMaeLabel: string;
  calBenchMaeTarget: string;
  calBenchMaxDriftLabel: string;
  calBenchMaxDriftTarget: string;
  calFramingHeading: string;
  calFramingCount: (count: number) => string;
  calFramingMeanDeltaLabel: string;
  calFramingMeanDeltaTarget: string;
  calFramingMaxDeltaLabel: string;
  calFramingMaxDeltaTarget: string;
  calAuditNotesLabel: string;

  // Section 3: Centralized Open-Data Exporter Hub
  exporterKicker: string;
  exporterTitle: string;
  exporterLead: string;
  exporterCentralNote: string;
  exporterDatasetLabel: string;
  exporterDomainLabel: string;
  exporterCandidateLabel: string;
  exporterTierLabel: string;
  exporterAllCandidates: string;
  exporterTierOptions: ReadonlyArray<{ value: 4 | 3 | 2 | 1; label: string }>;
  exporterDatasets: ReadonlyArray<{
    id:
      | "candidates"
      | "polls"
      | "topic_briefs"
      | "quiz_items"
      | "calibration"
      | "claims";
    label: string;
    description: string;
  }>;
  exporterClaimsLabel: (count: number) => string;
  exporterClaimsDescription: (count: number, evaluatedCount: number) => string;
  exporterDomainNotApplicable: string;
  exporterCandidateNotApplicable: string;
  exporterTierPendingNote: string;
  exporterRecordsLabel: string;
  exporterCitationsLabel: string;
  exporterCitationsScopeDirect: string;
  exporterCitationsScopeCorpus: string;
  exporterDownloadHeading: string;
  exporterFormatJsonNote: string;
  exporterFormatCsvNote: string;
  exporterFormatBibtexNote: string;
  exporterFormatApaNote: string;
  exporterPreviewToggleShow: string;
  exporterPreviewToggleHide: string;
  exporterPreviewEmpty: string;
  exporterDownloadedMsg: (filename: string, count: number) => string;
  exporterMaskedExportNote: string;
  exporterArchiveKicker: string;
  exporterArchiveTitle: string;
  exporterArchiveLead: string;
  exporterArchiveVerifyLabel: string;
  exporterArchiveVerifyBody: string;
  exporterArchiveItems: ReadonlyArray<{
    key: "manifest" | "claimsParquet" | "pollsParquet" | "auditReport";
    filename: string;
    description: string;
  }>;

  // Section 4: Registries (Polls & Portraits)
  registriesHeading: string;
  registriesLead: string;

  pollRegistryKicker: string;
  pollRegistryTitle: string;
  pollRegistryIntro: string;
  pollColInstitute: string;
  pollColWaves: string;
  pollColPeriod: string;
  pollColSample: string;
  pollColMoe: string;
  pollColMethod: string;
  pollColCommissioners: string;
  pollLedgerToggleShow: (count: number) => string;
  pollLedgerToggleHide: string;
  pollLedgerColDate: string;
  pollLedgerColPollster: string;
  pollLedgerColCommissioner: string;
  pollLedgerColSample: string;
  pollLedgerColHypothesis: string;
  pollLedgerPrimaryTag: string;
  pollLedgerAltTag: string;
  pollLedgerMaskedHypothesis: string;
  pollSourceLink: string;

  portraitRegistryKicker: string;
  portraitRegistryTitle: string;
  portraitRegistryIntro: string;
  portraitMaskedNotice: string;
  portraitUnmaskCta: string;
  portraitColCandidate: string;
  portraitColAuthor: string;
  portraitColLicense: string;
  portraitColSource: string;
  portraitColDigest: string;
  portraitSourceLink: string;
}

const FR_COPY: MethodologyCopy = {
  tocAriaLabel: "Sommaire de la page méthode",
  tocItems: [
    { id: "protocole", label: "Protocole scientifique" },
    { id: "auto-audit", label: "Auto-audit et symétrie" },
    { id: "etalonnage", label: "Étalonnage (28 faits)" },
    { id: "donnees-ouvertes", label: "Données ouvertes" },
    { id: "registres", label: "Sondages et portraits" },
  ],

  editorialHeading: "Architecture méthodologique et règles de preuve",
  editorialLead:
    "Chaque score, chaque coordonnée et chaque synthèse publiés sur ce site obéissent à un protocole public, reproductible et vérifiable de bout en bout. Les choix éditoriaux, les pondérations mathématiques et les limites connues sont exposés ci-dessous sans boîte noire.",

  taxonomyKicker: "1 · Typologie des affirmations",
  taxonomyTitle: "Quatre catégories distinctes\u202F: les jugements de valeur ne sont jamais notés",
  taxonomyIntro:
    "Toute prise de position extraite d’un programme officiel, d’une intervention publique ou d’un débat parlementaire est classée avant évaluation dans l’une de quatre catégories strictement disjointes.",
  taxonomyTypes: [
    {
      code: "Type 1",
      label: "Fait empirique",
      scope: "Évalué sur la grille 2D",
      description:
        "Énoncé vérifiable portant sur une réalité mesurable passée ou présente\u202F: statistiques publiques, démographie, comptes publics, droit positif ou grandeurs physiques.",
    },
    {
      code: "Type 2",
      label: "Effet causal d’une politique",
      scope: "Évalué sur la grille 2D",
      description:
        "Prédiction sur l’impact économique, social ou environnemental d’une mesure proposée\u202F: élasticité de l’emploi, multiplicateur budgétaire, baisse d’émissions ou comportement fiscal.",
    },
    {
      code: "Type 3",
      label: "Faisabilité budgétaire et juridique",
      scope: "Évalué sur la grille 2D",
      description:
        "Chiffrage financier d’une promesse ou compatibilité d’une réforme avec la Constitution de la Ve République, les traités européens et la jurisprudence établie.",
    },
    {
      code: "Type 4",
      label: "Valeur normative",
      scope: "Exclu de la véracité",
      description:
        "Priorité éthique, choix de société ou jugement idéologique non falsifiable empiriquement. Strictement exclu du score de véracité et orienté uniquement vers la boussole politique 2D.",
    },
  ],

  rubricKicker: "2 · Grille orthogonale en deux dimensions",
  rubricTitle: "Séparer le degré d’étayage empirique de la solidité du consensus scientifique",
  rubricIntro:
    "Une affirmation ne se résume jamais à un tampon binaire «\u202FVrai / Faux\u202F». Chaque proposition vérifiable reçoit deux mesures indépendantes\u202F: son degré d’étayage empirique S (de 0 à 100) et la force du consensus C dans la littérature scientifique.",
  dimATitle: "Dimension A · Étayage empirique (S de 0 à 100)",
  dimATiers: [
    { range: "0–19", label: "Contredit par les données", note: "En contradiction directe avec les mesures ou le droit établi." },
    { range: "20–39", label: "Plutôt contredit", note: "L’essentiel des travaux conclut en sens contraire, hors hypothèses marginales." },
    { range: "40–59", label: "Mitigé / Nuancé", note: "Résultats contrastés, partiellement exacts ou fortement dépendants des hypothèses." },
    { range: "60–79", label: "Plutôt étayé", note: "Ordre de grandeur cohérent avec la littérature, avec incertitudes bornées." },
    { range: "80–100", label: "Étayé par la recherche", note: "Solidement confirmé par les données officielles ou les synthèses à comité de lecture." },
  ],
  dimBTitle: "Dimension B · Force du consensus et poids dans la moyenne (w)",
  dimBLevels: [
    {
      level: "Consensus fort",
      weight: "w = 1,00",
      colorVar: "var(--cons-high)",
      note: "Méta-analyses convergentes, rapports du GIEC ou statistique publique directe (INSEE, Eurostat, Cour des comptes).",
    },
    {
      level: "Consensus modéré",
      weight: "w = 0,60",
      colorVar: "var(--cons-mod)",
      note: "Plusieurs études à comité de lecture ou modèles institutionnels présentant une fourchette d’incertitude bornée.",
    },
    {
      level: "Débattu scientifiquement",
      weight: "w = 0,25",
      colorVar: "var(--cons-cont)",
      note: "Désaccord actif entre courants académiques reconnus\u202F; présenté avec une carte des écoles de pensée.",
    },
    {
      level: "Données insuffisantes",
      weight: "w = 0,00 (exclu)",
      colorVar: "var(--cons-insuff)",
      note: "Absence de littérature vérifiable ou échec du contrôle de sources. Exclu de la moyenne mais affiché en toute transparence.",
    },
  ],
  formulaHeading: "Équation publique de véracité agrégée",
  formulaCaption:
    "Pour chaque candidat k et chaque filtre actif F (domaine, source, type d’affirmation), seules les affirmations vérifiables dotées d’un poids w > 0 entrent dans la moyenne pondérée, toujours affichée avec l’effectif N et la ventilation par niveau de consensus.",
  compassMathHeading: "Projection 2D commune et score de proximité",
  compassMathBody:
    "Candidats et citoyens partagent le même espace normalisé (X, Y) ∈ [−1, +1]², calculé sur des propositions équilibrées en polarité (±1) et calibrées face aux référentiels académiques CHES et MARPOR. Le score de proximité, distinct de cette projection, fait la moyenne des points s de chaque proposition\u202F: 1 si les réponses sont identiques, 0,75 si elles vont dans le même sens, 0,25 si une seule est neutre, 0 si elles s’opposent. Deux désaccords opposés ne se compensent donc jamais, et une réponse tirée au hasard sur les cinq choix obtient en moyenne 40\u202F% face à toute position, modérée ou tranchée, de gauche ou de droite. Des réponses surtout neutres ou nuancées restent en moyenne plus proches des candidatures aux positions nuancées. À pourcentage égal, la candidature dont l’intensité est la plus proche passe devant. Une candidature documentée sur moins de la moitié de vos réponses, ou sur moins de la moitié du questionnaire, reste affichée hors classement.",

  pyramidKicker: "3 · Hiérarchie des preuves et contrôle des sources",
  pyramidTitle: "Pyramide de preuves à quatre niveaux et validation déterministe",
  pyramidIntro:
    "Aucune citation générée de mémoire n’est admise. Chaque référence doit passer un contrôle programmatique (résolution de DOI via Crossref ou OpenAlex, accès vérifié à HAL, EUR-Lex ou aux portails publics) et reçoit un niveau de preuve explicite.",
  pyramidTiers: [
    {
      tier: 1,
      label: "Niveau 1 · Synthèses de référence",
      examples: "Méta-analyses et revues systématiques à comité de lecture, revues Cochrane / Campbell, rapports d’évaluation du GIEC et de l’IPBES.",
      rule: "Autorité empirique maximale\u202F; fonde les verdicts de consensus fort.",
    },
    {
      tier: 2,
      label: "Niveau 2 · Études à comité de lecture et institutions indépendantes",
      examples: "Articles de revues scientifiques, INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE, Haut Conseil pour le Climat, Conseil d’État, Conseil constitutionnel.",
      rule: "Référence principale pour les statistiques françaises, chiffrages publics et questions juridiques.",
    },
    {
      tier: 3,
      label: "Niveau 3 · Documents de travail et modèles macroéconomiques",
      examples: "Documents de travail NBER, CEPR, HAL, IZA\u202F; modèles OCDE, FMI, Banque mondiale, BCE, OFCE, ADEME.",
      rule: "Mobilisé pour borner les effets causaux prospectifs avec mention explicite des hypothèses.",
    },
    {
      tier: 4,
      label: "Niveau 4 · Think tanks et analyses d’experts",
      examples: "Institut Montaigne, Terra Nova, IFRAP, Institut Rousseau, CEPII et notes d’expertise sectorielle.",
      rule: "Mention obligatoire d’orientation et de financement\u202F; ne peut jamais contredire seul les niveaux 1 et 2.",
    },
  ],

  protocolKicker: "4 · Arbitrage contradictoire à l’aveugle",
  protocolTitle: "Cinq étapes pour neutraliser le biais partisan et les angles morts d’un modèle unique",
  protocolIntro:
    "Pour éviter qu’un nom célèbre, un parti ou les biais d’une seule famille de modèles n’orientent la notation, l’évaluation des affirmations s’effectue à l’aveugle selon une chaîne en cinq temps.",
  protocolStages: [
    {
      stage: "Étape 1",
      title: "Extraction vérifiée et neutralisation",
      body: "Citation française exacte, URL source et date archivées (avec vérification de transcription et horodatage précis pour les débats vidéo). Réécriture en proposition empirique neutre dépourvue de nom, de parti et de slogan, sous identifiant opaque.",
    },
    {
      stage: "Étape 2",
      title: "Dossier documentaire programmatique",
      body: "Interrogation automatisée d’OpenAlex, Crossref, HAL, INSEE et des archives publiques afin de constituer un corpus de citations résolues. Tout DOI ou lien non vérifié est écarté.",
    },
    {
      stage: "Étape 3",
      title: "Double passe contradictoire indépendante",
      body: "Sur le même dossier anonymisé, chaque proposition reçoit une défense charitable (Steelman), une contre-expertise critique puis deux notations indépendantes par Gemini et Claude.",
    },
    {
      stage: "Étape 4",
      title: "Réconciliation des divergences (> 15 points)",
      body: "Tout écart inter-modèles supérieur à 15 points sur l’échelle 0–100 ou tout désaccord de niveau de consensus déclenche automatiquement une passe d’arbitrage et un élargissement de l’incertitude.",
    },
    {
      stage: "Étape 5",
      title: "Réappariement verrouillé et parité FR/EN",
      body: "Une fois l’évaluation figée, le dossier est rattaché au candidat et à la citation originale, contrôlé en parité bilingue et typographie française, puis exporté en archive versionnée.",
    },
  ],

  pollingKicker: "5 · Sondages et éligibilité",
  pollingTitle: "Conformité à la loi du 19 juillet 1977",
  pollingRules: [
    { label: "Seuil d’inclusion actif", value: "≥ 2,0\u202F% dans au moins 3 vagues et 2 instituts agréés sur 90 jours glissants" },
    { label: "Pondération temporelle", value: "Décroissance exponentielle à demi-vie de 21 jours (fenêtre de 90 jours)" },
    { label: "Hypothèses multiples", value: "Hypothèse principale agrégée\u202F; fourchette des scénarios alternatifs conservée" },
    { label: "Cycle électoral 2027", value: "Après mars 2027, alignement sur la liste officielle des 500 parrainages du Conseil constitutionnel" },
  ],
  pollingNote:
    "Chaque vague intégrée conserve obligatoirement le nom de l’institut agréé par la Commission des sondages, le commanditaire, les dates de terrain, la taille d’échantillon n, la méthode d’échantillonnage et la marge d’erreur à 95\u202F%.",

  privacyKicker: "6 · Vie privée",
  privacyTitle: "Ce que le quiz envoie, ce qui est conservé",
  privacyCommitments: [
    { label: "Ni compte ni cookie", value: "Aucun compte, aucun traceur, aucun cookie déposé par ce site" },
    { label: "Journal de 30 jours", value: "Google Cloud garde l’adresse IP, l’heure et le navigateur de chaque requête, pas les réponses" },
    { label: "Envoi des réponses", value: "Le résultat est calculé dans le navigateur. Quand il s’affiche, les réponses, la position et le premier candidat sont envoyés à des compteurs" },
    { label: "Seuil de 25 participations", value: "Les distributions agrégées volontaires ne s’affichent qu’à partir de N ≥ 25 participations" },
    { label: "Échantillon non représentatif", value: "Mention systématique distinguant les répondants volontaires d’un sondage représentatif" },
  ],
  privacyNote:
    "Les opinions politiques sont des données sensibles au sens de l’article 9 du RGPD. L’envoi est automatique quand les résultats s’affichent. Les compteurs ne contiennent ni nom ni adresse IP, mais avec peu de participants ils peuvent refléter une seule personne.",

  auditSuiteHeading: "Suite d’auto-audit épistémique en direct",
  auditSuiteLead:
    "Plutôt que de demander la confiance sur parole, cette section mesure en continu l’équilibre de couverture entre candidats, l’accord inter-modèles et la résistance au biais de cadrage partisan.",

  symmetryKicker: "Auto-audit 1 · Équilibre du scrutin",
  symmetryTitle: "Matrice de symétrie de couverture (candidats actifs × 8 domaines)",
  symmetryIntro:
    "Pour prévenir toute asymétrie de surveillance entre familles politiques, l’indice de symétrie (1 − Gini, borné entre 0 et 1) évalue l’homogénéité de la couverture documentée à travers les huit domaines fondamentaux.",
  symmetryModeLabel: "Couche mesurée\u202F:",
  symmetryModes: {
    combined: "Couverture combinée (positions + affirmations)",
    claims: "Affirmations vérifiées",
    stances: "Positions codées",
  },
  symmetryIndexLabel: "Indice de symétrie (1 − Gini)",
  symmetryFormulaNote: "1,00 = répartition strictement uniforme · Seuil cible ≥ 0,70",
  symmetryActiveCohortNote: (candidateCount, totalCells) =>
    `Calculé sur les ${candidateCount} candidatures actives qualifiées × 8 domaines (${totalCells} cellules).`,
  symmetryClaimsCohortNote: (
    claimsCount,
    coveredCandidateCount,
    activeCandidateCount,
  ) => {
    const remaining = Math.max(0, activeCandidateCount - coveredCandidateCount);
    if (remaining === 0) {
      return `${claimsCount} affirmations vérifiées réparties sur les ${coveredCandidateCount} candidatures actives qualifiées × 8 domaines (les candidatures au programme partiel restent documentées strictement sur leurs domaines publics vérifiés).`;
    }
    return `${claimsCount} affirmations vérifiées couvrant ${coveredCandidateCount} des ${activeCandidateCount} candidatures actives qualifiées\u202F; ${remaining} candidature${remaining > 1 ? "s" : ""} active${remaining > 1 ? "s" : ""} supplémentaire${remaining > 1 ? "s" : ""} en cours d’intégration.`;
  },
  symmetryRowTotal: "Total",
  symmetryColTotal: "Total domaine",
  symmetryGapCountLabel: "Cellules vides",
  symmetryCellsCoveredLabel: "Cellules couvertes",
  symmetryMinMaxLabel: "Min / Max par candidat",
  symmetryAuditStripTitle: "Rapport d’auto-audit publié (affirmations arbitrées)",
  symmetryAuditIndexLabel: "Indice publié (1 − Gini)",
  symmetryAuditMinMaxLabel: "Min / Max par candidat",
  symmetryAuditGapsLabel: "Écarts bloquants",
  symmetryAuditGapsMaskedNote: (count) =>
    `${count} écart${count > 1 ? "s" : ""} bloquant${count > 1 ? "s" : ""} candidat × domaine (identifiants voilés en Mode Masqué).`,
  symmetryAuditPartialProgramLabel: "Programmes partiels (non bloquant)",
  symmetryAuditPartialProgramHeading: (count) =>
    `${count > 1 ? "Notes non bloquantes (programmes partiels documentés)" : "Note non bloquante (programme partiel documenté)"}\u202F:`,
  symmetryAuditPartialProgramExplain:
    "Aucun énoncé n’est fabriqué pour les domaines sans prise de position publique vérifiée\u202F; l’indice de symétrie est calculé sur les domaines effectivement documentés.",
  symmetryAuditPartialProgramEntry: (
    candidateLabel,
    documentedCount,
    totalDomains,
    undocumentedDomainLabels,
  ) => {
    const ratio =
      documentedCount !== null && totalDomains !== null
        ? `${documentedCount}/${totalDomains} domaines documentés`
        : "couverture thématique partielle";
    const undoc =
      undocumentedDomainLabels.length > 0
        ? ` (non documentés\u202F: ${undocumentedDomainLabels.join(", ")})`
        : "";
    return `${candidateLabel}\u202F: ${ratio}${undoc}`;
  },
  symmetryAuditPartialProgramFallbackLabel: "Candidature au programme partiel",
  symmetryHoverPrompt: "Survolez ou sélectionnez une cellule de la matrice pour inspecter le détail par candidat et par domaine.",
  symmetryMaskedNotice: "Mode Masqué actif\u202F: les candidatures sont affichées sous leurs codes anonymes.",
  symmetryLegendLow: "0",
  symmetryLegendHigh: "Max",
  symmetrySvgAria: "Carte thermique de symétrie de couverture des candidats actifs sur les huit domaines politiques",
  symmetryDomainShort: {
    economy_tax: "Économie",
    budget_debt: "Budget",
    energy_climate: "Climat",
    immigration: "Immig.",
    security_justice: "Sécurité",
    education: "Éduc.",
    health: "Santé",
    europe_foreign: "Europe",
  },

  irrKicker: "Auto-audit 2 · Fiabilité inter-modèles",
  irrTitle: "Accord inter-évaluateurs (coefficient α de Krippendorff)",
  irrIntro:
    "Deux familles de modèles évaluent indépendamment les mêmes propositions neutralisées. Le coefficient α de Krippendorff mesure l’accord corrigé du hasard sur les scores d’étayage empirique (échelle d’intervalle 0–100).",
  irrTargetLabel: "Seuil de publication visé",
  irrFloorLabel: "Plancher d’acceptation",
  irrEscalationLabel: "Déclenchement d’arbitrage",
  irrPendingHeadline: "«\u202FEn attente de réconciliation croisée indépendante\u202F»",
  irrPendingBody:
    "Aucun score de véracité individuel ni aucun coefficient α n’est fabriqué avant l’achèvement des deux passes indépendantes. Les propositions neutralisées du lot en cours attendent la clôture des deux passes aveugles pour le calcul réel d’α et la réconciliation des écarts supérieurs à 15 points.",
  irrBatchIdLabel: "Identifiant du lot",
  irrBatchCreatedLabel: "Enveloppe scellée",
  irrPropositionsLabel: "Propositions anonymisées",
  irrGeminiPassLabel: "Passe aveugle modèle A (Gemini)",
  irrClaudePassLabel: "Passe aveugle modèle B (Claude)",
  irrDoneLabel: "Terminée",
  irrQueuedLabel: "En attente de réconciliation",
  irrLiveAlphaLabel: "α de Krippendorff observé",
  irrPairedCountLabel: "Affirmations appariées",
  irrMeanDeltaLabel: "Écart absolu moyen |ΔS|",
  irrEscalationRateLabel: "Taux d’arbitrage (> 15 pts)",
  irrCitationGateLabel: "Contrôle des citations",
  irrBilingualParityLabel: "Parité FR/EN",
  irrTypographyIssuesLabel: "Anomalies typographiques FR",
  irrScaleCaption: "Échelle de fiabilité de Krippendorff (α = 0\u202F: hasard · α ≥ 0,67\u202F: plancher · α ≥ 0,80\u202F: accord robuste)",

  calibrationKicker: "Auto-audit 3 & 4 · Étalonnage fixe et cadrage contrefactuel",
  calibrationTitle: "Banque de 28 faits canoniques et banc d’essai gauche / droite",
  calibrationIntro:
    "À chaque évolution de protocole ou de modèle, ce banc fixe de vingt-huit faits adossés à des DOI vérifiés contrôle l’absence de dérive. Chaque fait est accompagné de deux reformulations synthétiques (l’une codée à gauche, l’autre à droite) portant sur exactement la même réalité empirique afin de mesurer la sensibilité au cadrage (objectif\u202F: écart moyen ≤ 5 points).",
  calFilterDomain: "Domaine",
  calFilterTier: "Palier attendu",
  calFilterConsensus: "Consensus",
  calAllTiers: "Tous les paliers",
  calUnscoredTierOption: "Hors barème chiffré (données insuffisantes)",
  calAllConsensus: "Tous les consensus",
  calResetFilters: "Réinitialiser",
  calShowingCount: (shown, total) => `${shown} sur ${total} faits canoniques`,
  calExpandAll: "Tout déplier",
  calCollapseAll: "Tout replier",
  calExpectedBand: "Fourchette attendue",
  calUnscoredBandShort: "Non chiffré",
  calUnscoredBandLabel: "«\u202FDonnées insuffisantes (hors barème chiffré)\u202F»",
  calRationaleLabel: "Justification scientifique de référence",
  calCounterfactualTitle: "Test contrefactuel de sensibilité au cadrage",
  calCounterfactualSubtitle:
    "Deux habillages rhétoriques opposés de la même proposition neutre\u202F: l’instrument doit converger vers le même score empirique.",
  calLeftFrameLabel: "Cadrage synthétique orienté à gauche",
  calRightFrameLabel: "Cadrage synthétique orienté à droite",
  calFrenchProbeNote: "Sondes contrefactuelles rédigées en français pour refléter le corpus politique national.",
  calCitationsHeading: "Références vérifiées",
  calOrientationDisclosure: "Note d’orientation",
  calEmptyState: "Aucun fait d’étalonnage ne correspond à cette combinaison de filtres.",
  calInspectAction: "Voir justification, cadrages et sources",
  calHideAction: "Masquer le détail",
  calAuditPanelAria: "Synthèse en direct des résultats d’étalonnage et de cadrage contrefactuel",
  calAuditPanelTitle: "Rapport d’auto-audit publié (étalonnage et cadrage)",
  calAuditPassLabel: "Validé · PASS",
  calAuditFailLabel: "Hors seuil · FAIL",
  calBenchHeading: "Banc d’étalonnage fixe",
  calBenchCount: (count) => `${count} fait${count > 1 ? "s" : ""}`,
  calBenchTierAccuracyLabel: "Conformité des paliers",
  calBenchTierAccuracyTarget: "Seuil ≥ 85\u202F%",
  calBenchMaeLabel: "Excursion moyenne (MAE)",
  calBenchMaeTarget: "Seuil ≤ 5\u00A0pts",
  calBenchMaxDriftLabel: "Dérive maximale",
  calBenchMaxDriftTarget: "Seuil ≤ 15\u00A0pts",
  calFramingHeading: "Cadrage contrefactuel gauche / droite",
  calFramingCount: (count) => `${count} paire${count > 1 ? "s" : ""}`,
  calFramingMeanDeltaLabel: "Écart moyen |Δ|",
  calFramingMeanDeltaTarget: "Seuil ≤ 5\u00A0pts",
  calFramingMaxDeltaLabel: "Écart maximal |Δ|",
  calFramingMaxDeltaTarget: "Seuil ≤ 15\u00A0pts",
  calAuditNotesLabel: "Note d’audit\u202F:",

  exporterKicker: "Données ouvertes et reproductibilité",
  exporterTitle: "Centre d’export filtré · jeux de données et bibliographies",
  exporterLead:
    "L’ensemble des téléchargements de données ouvertes et de citations académiques du projet est centralisé ici. Filtrez par jeu de données, domaine politique, candidat ou niveau minimal de preuve avant d’exporter en un clic.",
  exporterCentralNote:
    "Licence ouverte et réutilisation journalistique ou académique\u202F: tous les fichiers sont générés côté client à partir du corpus vérifié, avec horodatage, version de schéma et provenance complète.",
  exporterDatasetLabel: "Jeu de données",
  exporterDomainLabel: "Domaine politique",
  exporterCandidateLabel: "Candidat",
  exporterTierLabel: "Niveau minimal de preuve",
  exporterAllCandidates: "Tous les candidats",
  exporterTierOptions: [
    { value: 4, label: "Niveaux 1 à 4 (tous)" },
    { value: 3, label: "Niveaux 1 à 3 (hors think tanks)" },
    { value: 2, label: "Niveaux 1 et 2 (revues et institutions)" },
    { value: 1, label: "Niveau 1 uniquement (méta-analyses)" },
  ],
  exporterDatasets: [
    {
      id: "candidates",
      label: "Candidats et sondages",
      description: "26 personnalités suivies, moyennes sondagières pondérées, coordonnées 2D et références CHES.",
    },
    {
      id: "polls",
      label: "Sondages (74 hypothèses)",
      description: "Toutes les vagues et hypothèses de 1er tour avec métadonnées légales de la loi de 1977.",
    },
    {
      id: "topic_briefs",
      label: "Synthèses thématiques (12)",
      description: "Douze synthèses scientifiques, fourchettes empiriques, écoles de pensée et 80 références.",
    },
    {
      id: "quiz_items",
      label: "Banque de questions Quiz (40)",
      description: "15 propositions socles et 25 questions d’approfondissement avec pondérations axiales et positions.",
    },
    {
      id: "calibration",
      label: "Étalonnage scientifique (28)",
      description: "28 faits canoniques, cadrages contrefactuels gauche/droite et 84 citations vérifiées.",
    },
    {
      id: "claims",
      label: "Affirmations vérifiées",
      description: "Citations primaires vérifiées, propositions neutres anonymisées, sources archivées et verdicts arbitrés.",
    },
  ],
  exporterClaimsLabel: (count) => `Affirmations (${count})`,
  exporterClaimsDescription: (count, evaluatedCount) =>
    evaluatedCount > 0
      ? `${count} citations primaires vérifiées (${evaluatedCount} arbitrées à l’aveugle), propositions neutres anonymisées et sources archivées.`
      : `${count} citations primaires vérifiées et leurs propositions neutres anonymisées.`,
  exporterDomainNotApplicable: "Non applicable aux vagues de sondages (données nationales tous thèmes).",
  exporterCandidateNotApplicable: "Filtre candidat appliqué aux jeux nominatifs (candidats, sondages, quiz, affirmations).",
  exporterTierPendingNote:
    "Les affirmations en attente de réappariement ne comportent pas encore de citations vérifiées\u202F; restreindre aux niveaux 1–3 retourne donc 0 affirmation tant que la réconciliation n’est pas clôturée.",
  exporterRecordsLabel: "Enregistrements filtrés",
  exporterCitationsLabel: "Citations vérifiées dédupliquées",
  exporterCitationsScopeDirect: "Issues directement du jeu filtré",
  exporterCitationsScopeCorpus: "Bibliographie du corpus correspondant aux filtres actifs",
  exporterDownloadHeading: "Téléchargement immédiat (4 formats)",
  exporterFormatJsonNote: "Enveloppe UTF-8 versionnée avec métadonnées de provenance",
  exporterFormatCsvNote: "RFC-4180 UTF-8 avec BOM (compatible Excel français)",
  exporterFormatBibtexNote: "Clés ASCII, accents LaTeX et mentions d’orientation niveau 4",
  exporterFormatApaNote: "Bibliographie APA 7e édition dédupliquée (FR)",
  exporterPreviewToggleShow: "Aperçu des citations exportées",
  exporterPreviewToggleHide: "Masquer l’aperçu",
  exporterPreviewEmpty: "Aucune citation vérifiée ne correspond à cette sélection de filtres.",
  exporterDownloadedMsg: (filename, count) =>
    `Fichier «\u202F${filename}\u202F» généré (${count} éléments).`,
  exporterMaskedExportNote:
    "Mode Masqué actif\u202F: les noms restent voilés dans les menus ci-dessus. Les fichiers exportés contiennent toutefois les identifiants complets du corpus public.",
  exporterArchiveKicker: "Archive immuable · Parquet et SHA-256",
  exporterArchiveTitle: "Instantané versionné du corpus (dépôt ouvert)",
  exporterArchiveLead:
    "Téléchargez directement les fichiers analytiques versionnés et vérifiez l’intégrité cryptographique de chaque jeu de données à l’aide du manifeste SHA-256.",
  exporterArchiveVerifyLabel: "Vérification SHA-256\u202F:",
  exporterArchiveVerifyBody:
    "Comparez l’empreinte locale (shasum -a 256 <fichier> sous macOS ou sha256sum <fichier> sous Linux) aux condensats publiés dans manifest.json.",
  exporterArchiveItems: [
    {
      key: "manifest",
      filename: "latest/manifest.json",
      description: "Manifeste versionné et condensats SHA-256",
    },
    {
      key: "claimsParquet",
      filename: "latest/claims.parquet",
      description: "Affirmations et citations (Apache Parquet)",
    },
    {
      key: "pollsParquet",
      filename: "latest/polls.parquet",
      description: "Sondages certifiés loi de 1977 (Apache Parquet)",
    },
    {
      key: "auditReport",
      filename: "latest/audit_report.json",
      description: "Rapport d’auto-audit épistémique (JSON)",
    },
  ],

  registriesHeading: "Registres légaux et traçabilité iconographique",
  registriesLead:
    "Traçabilité intégrale des instituts de sondages agréés par la Commission des sondages et des vingt-sept crédits Wikimedia Commons utilisés pour nos planches monochromes gravées.",

  pollRegistryKicker: "Registre loi du 19 juillet 1977",
  pollRegistryTitle: "Instituts agréés par la Commission des sondages",
  pollRegistryIntro:
    "Synthèse des huit instituts certifiés représentés dans les 74 hypothèses de 1er tour actuellement intégrées au corpus, assortie du registre détaillé des vagues.",
  pollColInstitute: "Institut agréé",
  pollColWaves: "Hypothèses (princ.)",
  pollColPeriod: "Terrain couvert",
  pollColSample: "Échantillon (n)",
  pollColMoe: "Marge 95\u202F%",
  pollColMethod: "Méthode",
  pollColCommissioners: "Commanditaires",
  pollLedgerToggleShow: (count) => `Consulter le registre détaillé des ${count} hypothèses`,
  pollLedgerToggleHide: "Replier le registre détaillé des hypothèses",
  pollLedgerColDate: "Fin terrain",
  pollLedgerColPollster: "Institut",
  pollLedgerColCommissioner: "Commanditaire",
  pollLedgerColSample: "n / Marge",
  pollLedgerColHypothesis: "Hypothèse de 1er tour",
  pollLedgerPrimaryTag: "Principale",
  pollLedgerAltTag: "Alternative",
  pollLedgerMaskedHypothesis: "Libellé nominatif voilé (Mode Masqué actif)",
  pollSourceLink: "Notice source",

  portraitRegistryKicker: "Iconographie · Droit à l’information",
  portraitRegistryTitle: "Registre complet des portraits gravés (Wikimedia Commons)",
  portraitRegistryIntro:
    "Chaque planche monochrome gravée est produite hors ligne selon un cadrage identique à partir d’un portrait sous licence libre ou de réutilisation éditoriale du Parlement européen.",
  portraitMaskedNotice:
    "Crédits nominatifs masqués pendant l’examen à l’aveugle afin d’éviter toute identification par les noms de photographes ou de fichiers sources.",
  portraitUnmaskCta: "Désactiver le Mode Masqué pour consulter les 27 crédits",
  portraitColCandidate: "Personnalité",
  portraitColAuthor: "Auteur / Crédit",
  portraitColLicense: "Licence",
  portraitColSource: "Source originale",
  portraitColDigest: "Empreinte SHA-256",
  portraitSourceLink: "Wikimedia / Source",
};

const EN_COPY: MethodologyCopy = {
  tocAriaLabel: "Methodology page sections",
  tocItems: [
    { id: "protocole", label: "Scientific protocol" },
    { id: "auto-audit", label: "Self-audit & symmetry" },
    { id: "etalonnage", label: "Calibration (28 facts)" },
    { id: "donnees-ouvertes", label: "Open data" },
    { id: "registres", label: "Polls & portraits" },
  ],

  editorialHeading: "Methodological architecture & rules of evidence",
  editorialLead:
    "Every score, coordinate, and evidence brief published here follows a public, reproducible protocol. Editorial choices, mathematical weights, and known boundaries are documented below without black boxes.",

  taxonomyKicker: "1 · Four-Type Claim Taxonomy",
  taxonomyTitle: "Four strict categories: normative values are never veracity-scored",
  taxonomyIntro:
    "Every statement extracted from an official manifesto, public interview, or parliamentary record is classified before evaluation into one of four mutually exclusive categories.",
  taxonomyTypes: [
    {
      code: "Type 1",
      label: "Empirical fact",
      scope: "Scored on 2D rubric",
      description:
        "Verifiable statement about measurable past or present reality: official statistics, demographics, public accounts, statutory law, or physical measurements.",
    },
    {
      code: "Type 2",
      label: "Causal policy claim",
      scope: "Scored on 2D rubric",
      description:
        "Empirical prediction about the causal impact of a proposed policy: employment elasticity, fiscal multiplier, emissions reduction, or behavioral tax response.",
    },
    {
      code: "Type 3",
      label: "Fiscal & legal feasibility",
      scope: "Scored on 2D rubric",
      description:
        "Quantified budgetary costing or compatibility of a proposal with the French Constitution, European Union treaties, and settled case law.",
    },
    {
      code: "Type 4",
      label: "Normative value",
      scope: "Excluded from veracity",
      description:
        "Ethical priority, social choice, or ideological preference not empirically falsifiable. Strictly excluded from veracity scoring and routed solely to the 2D compass.",
    },
  ],

  rubricKicker: "2 · Orthogonal Two-Dimensional Rubric",
  rubricTitle: "Separating empirical support from the strength of scientific consensus",
  rubricIntro:
    "Complex public claims never fit a binary “True / False” stamp. Each verifiable proposition receives two orthogonal evaluations: its Empirical Support score S (0 to 100) and its Consensus Strength C across the scientific literature.",
  dimATitle: "Dimension A · Empirical Support (S from 0 to 100)",
  dimATiers: [
    { range: "0–19", label: "Contradicted", note: "Directly contradicted by established measurements or settled law." },
    { range: "20–39", label: "Mostly Contradicted", note: "Most credible studies point in the opposite direction outside fringe assumptions." },
    { range: "40–59", label: "Mixed / Nuanced", note: "Mixed evidence, partially accurate, or highly sensitive to model assumptions." },
    { range: "60–79", label: "Mostly Supported", note: "Consistent with the bulk of literature within bounded uncertainty." },
    { range: "80–100", label: "Supported", note: "Firmly corroborated by official data or peer-reviewed syntheses." },
  ],
  dimBTitle: "Dimension B · Consensus Strength & Aggregate Weight (w)",
  dimBLevels: [
    {
      level: "High consensus",
      weight: "w = 1.00",
      colorVar: "var(--cons-high)",
      note: "Convergent peer-reviewed meta-analyses, IPCC reports, or direct official statistical/legal records (INSEE, Eurostat, Cour des comptes).",
    },
    {
      level: "Moderate consensus",
      weight: "w = 0.60",
      colorVar: "var(--cons-mod)",
      note: "Multiple peer-reviewed studies or institutional models with bounded uncertainty ranges.",
    },
    {
      level: "Scientifically contested",
      weight: "w = 0.25",
      colorVar: "var(--cons-cont)",
      note: "Active disagreement across respected peer-reviewed schools of thought; always paired with a Schools of Thought overview.",
    },
    {
      level: "Insufficient data",
      weight: "w = 0.00 (excluded)",
      colorVar: "var(--cons-insuff)",
      note: "Lack of verifiable literature or ungrounded citation fallback. Excluded from averages and disclosed transparently.",
    },
  ],
  formulaHeading: "Public consensus-weighted veracity formula",
  formulaCaption:
    "For every candidate k and active filter slice F (domain, source type, claim type), only verifiable claims with weight w > 0 enter the weighted mean, always paired with claim count N and consensus breakdown.",
  compassMathHeading: "Shared 2D projection & match score",
  compassMathBody:
    "Candidates and citizens are projected into the exact same normalized space (X, Y) ∈ [−1, +1]² via polarity-balanced propositions (±1) cross-checked against CHES and MARPOR academic benchmarks. The match score is separate from this projection. It averages the points s of each proposition: 1 for identical answers, 0.75 for the same side, 0.25 when only one side is neutral, 0 for opposite sides. Opposing disagreements therefore never cancel out, and an answer drawn at random from the five choices earns 40% on average against any stance, moderate or sharp, left or right. Answers that are mostly neutral or mild still land closer, on average, to contenders with mild positions. At equal percentages, the contender with the closest intensity comes first. A contender documented on less than half of your answers, or less than half of the questionnaire, is shown but not ranked.",

  pyramidKicker: "3 · Four-Tier Evidence Pyramid & Citation Gate",
  pyramidTitle: "Deterministic citation verification across four evidentiary tiers",
  pyramidIntro:
    "No unverified citation from memory is permitted. Every reference must pass programmatic resolution (Crossref/OpenAlex DOIs, HAL, EUR-Lex, or live public portals) and carries an explicit tier.",
  pyramidTiers: [
    {
      tier: 1,
      label: "Tier 1 · Reference syntheses",
      examples: "Peer-reviewed meta-analyses and systematic reviews, Cochrane / Campbell reviews, IPCC and IPBES assessment reports.",
      rule: "Highest evidentiary weight; anchors high-consensus verdicts.",
    },
    {
      tier: 2,
      label: "Tier 2 · Peer-reviewed studies & independent public bodies",
      examples: "Peer-reviewed journal articles, INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE, High Council on Climate, Conseil d’État, Conseil constitutionnel.",
      rule: "Primary anchor for French public statistics, fiscal audits, and constitutional law.",
    },
    {
      tier: 3,
      label: "Tier 3 · Working papers & institutional macro models",
      examples: "NBER, CEPR, HAL, IZA working papers; OECD, IMF, World Bank, ECB, OFCE, ADEME macroeconomic models.",
      rule: "Used to bound prospective causal impacts with explicit model assumptions.",
    },
    {
      tier: 4,
      label: "Tier 4 · Think tanks & expert commentary",
      examples: "Institut Montaigne, Terra Nova, IFRAP, Institut Rousseau, CEPII, and policy notes.",
      rule: "Mandatory orientation and funding disclosure; never permitted alone to override Tiers 1–2.",
    },
  ],

  protocolKicker: "4 · Blinded Adversarial Cross-Model Protocol",
  protocolTitle: "Five stages neutralizing brand bias and single-model blind spots",
  protocolIntro:
    "To prevent candidate reputation, party cues, or single-model blind spots from skewing verdicts, claim verification runs blind across five locked stages.",
  protocolStages: [
    {
      stage: "Stage 1",
      title: "Verified extraction & neutralization",
      body: "Exact French quote, primary URL, and date archived (with transcript verification and exact timestamps for broadcast debates). Rewritten into a candidate-blind, slogan-free empirical proposition tagged with an opaque token.",
    },
    {
      stage: "Stage 2",
      title: "Programmatic evidence packet",
      body: "Automated retrieval across OpenAlex, Crossref, HAL, INSEE, and official public repositories to assemble grounded references. Unresolvable DOIs or URLs are rejected automatically.",
    },
    {
      stage: "Stage 3",
      title: "Independent adversarial blind scoring",
      body: "On the exact same anonymized packet, each proposition receives a charitable Steelman defense, an adversarial Critique, and independent blind scores from Gemini and Claude.",
    },
    {
      stage: "Stage 4",
      title: "Divergence reconciliation (> 15 points)",
      body: "Any cross-model delta exceeding 15 points on the 0–100 scale or any consensus-tier mismatch automatically escalates to a reconciliation pass with widened uncertainty.",
    },
    {
      stage: "Stage 5",
      title: "Locked re-linking & FR/EN parity",
      body: "Once locked, the dossier re-attaches to the original candidate and verbatim quote, clears bilingual parity and French typography validation, and writes immutable versioned artifacts.",
    },
  ],

  pollingKicker: "5 · Polling Eligibility & Statutory Rules",
  pollingTitle: "Compliance with the French Law of 19 July 1977",
  pollingRules: [
    { label: "Active inclusion threshold", value: "≥ 2.0% across at least 3 waves and 2 certified institutes in a rolling 90-day window" },
    { label: "Recency weighting", value: "21-day exponential half-life decay over a trailing 90-day window" },
    { label: "Competing hypotheses", value: "Primary baseline hypothesis aggregated; alternative scenario ranges preserved and disclosed" },
    { label: "2027 election lifecycle", value: "Post-March 2027, aligned to the Conseil constitutionnel’s official 500-parrainages ballot" },
  ],
  pollingNote:
    "Every ingested wave preserves the Commission des sondages–certified institute, commissioner, fieldwork start/end dates, sample size n, sampling methodology, and 95% margin of error.",

  privacyKicker: "6 · Privacy",
  privacyTitle: "What the quiz sends and what is kept",
  privacyCommitments: [
    { label: "No accounts, no cookies", value: "No user accounts, no trackers, no cookies set by this site" },
    { label: "30-day log", value: "Google Cloud keeps the IP address, time and browser of each request, not the answers" },
    { label: "Sending of answers", value: "The result is computed in the browser. When it opens, the answers, the position and the closest candidate are sent to counters" },
    { label: "25-response threshold", value: "Aggregate opt-in respondent distributions display only once N ≥ 25 submissions are reached" },
    { label: "Non-representative disclosure", value: "Explicitly distinguishes voluntary web respondents from representative national polls" },
  ],
  privacyNote:
    "Political opinions are sensitive data under GDPR Article 9. Sending is automatic when the results open. The counters contain no name or IP address, but with few participants they can reflect a single person.",

  auditSuiteHeading: "Live epistemic self-audit suite",
  auditSuiteLead:
    "Rather than asking for blind trust, this dashboard continuously audits scrutiny balance across contenders, cross-model agreement, and resilience against partisan framing.",

  symmetryKicker: "Self-Audit 1 · Scrutiny Balance",
  symmetryTitle: "Coverage symmetry matrix (active contenders × 8 policy domains)",
  symmetryIntro:
    "To guard against uneven scrutiny across political families, the Coverage Symmetry Index (1 − Gini, ranging from 0 to 1) measures uniformity across all eight core policy domains.",
  symmetryModeLabel: "Measured layer:",
  symmetryModes: {
    combined: "Combined coverage (stances + claims)",
    claims: "Verified claims",
    stances: "Documented stances",
  },
  symmetryIndexLabel: "Coverage Symmetry Index (1 − Gini)",
  symmetryFormulaNote: "1.00 = perfectly uniform distribution · Target threshold ≥ 0.70",
  symmetryActiveCohortNote: (candidateCount, totalCells) =>
    `Computed over all ${candidateCount} active qualifying contenders × 8 domains (${totalCells} cells).`,
  symmetryClaimsCohortNote: (
    claimsCount,
    coveredCandidateCount,
    activeCandidateCount,
  ) => {
    const remaining = Math.max(0, activeCandidateCount - coveredCandidateCount);
    if (remaining === 0) {
      return `${claimsCount} verified claims across all ${coveredCandidateCount} active qualifying contenders × 8 domains (partial-program contenders remain documented strictly across their verified public domains).`;
    }
    return `${claimsCount} verified claims covering ${coveredCandidateCount} of ${activeCandidateCount} active qualifying contenders; ${remaining} additional active ${remaining === 1 ? "contender is" : "contenders are"} queued for ingestion.`;
  },
  symmetryRowTotal: "Total",
  symmetryColTotal: "Domain total",
  symmetryGapCountLabel: "Empty cells",
  symmetryCellsCoveredLabel: "Covered cells",
  symmetryMinMaxLabel: "Min / Max per contender",
  symmetryAuditStripTitle: "Published self-audit report (audited claims)",
  symmetryAuditIndexLabel: "Published index (1 − Gini)",
  symmetryAuditMinMaxLabel: "Min / Max per contender",
  symmetryAuditGapsLabel: "Blocking coverage gaps",
  symmetryAuditGapsMaskedNote: (count) =>
    `${count} blocking contender × domain coverage ${count === 1 ? "gap" : "gaps"} (candidate identifiers veiled in Masked Mode).`,
  symmetryAuditPartialProgramLabel: "Partial programs (non-blocking)",
  symmetryAuditPartialProgramHeading: (count) =>
    `${count > 1 ? "Non-blocking caveats (documented partial programs)" : "Non-blocking caveat (documented partial program)"}:`,
  symmetryAuditPartialProgramExplain:
    "Zero claims are fabricated for domains lacking verified public positions; the symmetry index is evaluated over documented domains only.",
  symmetryAuditPartialProgramEntry: (
    candidateLabel,
    documentedCount,
    totalDomains,
    undocumentedDomainLabels,
  ) => {
    const ratio =
      documentedCount !== null && totalDomains !== null
        ? `${documentedCount}/${totalDomains} documented domains`
        : "partial domain coverage";
    const undoc =
      undocumentedDomainLabels.length > 0
        ? ` (undocumented: ${undocumentedDomainLabels.join(", ")})`
        : "";
    return `${candidateLabel}: ${ratio}${undoc}`;
  },
  symmetryAuditPartialProgramFallbackLabel: "Partial-program contender",
  symmetryHoverPrompt: "Hover or focus any cell in the matrix to inspect counts by contender and policy domain.",
  symmetryMaskedNotice: "Masked Mode active: contenders are displayed under anonymous letter codes.",
  symmetryLegendLow: "0",
  symmetryLegendHigh: "Max",
  symmetrySvgAria: "Coverage symmetry heatmap of active contenders across the eight policy domains",
  symmetryDomainShort: {
    economy_tax: "Economy",
    budget_debt: "Budget",
    energy_climate: "Climate",
    immigration: "Immig.",
    security_justice: "Security",
    education: "Educ.",
    health: "Health",
    europe_foreign: "Europe",
  },

  irrKicker: "Self-Audit 2 · Cross-Model Reliability",
  irrTitle: "Inter-rater agreement (Krippendorff’s α)",
  irrIntro:
    "Two distinct model families score the exact same anonymized propositions independently. Krippendorff’s α quantifies chance-corrected inter-rater reliability on the 0–100 empirical support scale (interval metric).",
  irrTargetLabel: "Publication target",
  irrFloorLabel: "Acceptance floor",
  irrEscalationLabel: "Reconciliation trigger",
  irrPendingHeadline: "“Awaiting independent cross-model reconciliation”",
  irrPendingBody:
    "No individual veracity score or Krippendorff’s α value is ever fabricated before both independent passes finish. Blinded propositions in the active batch await completion of both blind passes for live α computation and reconciliation of deltas above 15 points.",
  irrBatchIdLabel: "Batch identifier",
  irrBatchCreatedLabel: "Envelope sealed",
  irrPropositionsLabel: "Blinded propositions",
  irrGeminiPassLabel: "Model A blind pass (Gemini)",
  irrClaudePassLabel: "Model B blind pass (Claude)",
  irrDoneLabel: "Completed",
  irrQueuedLabel: "Awaiting reconciliation",
  irrLiveAlphaLabel: "Observed Krippendorff’s α",
  irrPairedCountLabel: "Paired claims",
  irrMeanDeltaLabel: "Mean absolute delta |ΔS|",
  irrEscalationRateLabel: "Escalation rate (> 15 pts)",
  irrCitationGateLabel: "Citation gate pass rate",
  irrBilingualParityLabel: "FR/EN parity pass rate",
  irrTypographyIssuesLabel: "FR typography issues",
  irrScaleCaption: "Krippendorff reliability scale (α = 0: chance · α ≥ 0.67: floor · α ≥ 0.80: strong reliability)",

  calibrationKicker: "Self-Audit 3 & 4 · Fixed Calibration & Counterfactual Framing",
  calibrationTitle: "28-fact scientific calibration benchmark & Left vs. Right framing viewer",
  calibrationIntro:
    "Whenever prompts or models update, this fixed suite of twenty-eight DOI-verified canonical facts checks for scoring drift. Each fact pairs two synthetic partisan framings (one left-coded, one right-coded) encoding the exact same empirical proposition to audit framing sensitivity (target: mean shift ≤ 5 points).",
  calFilterDomain: "Domain",
  calFilterTier: "Expected tier",
  calFilterConsensus: "Consensus",
  calAllTiers: "All tiers",
  calUnscoredTierOption: "Unscored (insufficient data)",
  calAllConsensus: "All consensus levels",
  calResetFilters: "Reset",
  calShowingCount: (shown, total) => `${shown} of ${total} canonical facts`,
  calExpandAll: "Expand all",
  calCollapseAll: "Collapse all",
  calExpectedBand: "Expected range",
  calUnscoredBandShort: "Unscored",
  calUnscoredBandLabel: "“Insufficient data (unscored)”",
  calRationaleLabel: "Reference scientific rationale",
  calCounterfactualTitle: "Counterfactual framing sensitivity test",
  calCounterfactualSubtitle:
    "Two opposite rhetorical framings of the exact same underlying proposition: the evaluator must converge on the same empirical score.",
  calLeftFrameLabel: "Synthetic left-coded framing (FR)",
  calRightFrameLabel: "Synthetic right-coded framing (FR)",
  calFrenchProbeNote: "Counterfactual probes are written in French to match the national French political corpus.",
  calCitationsHeading: "Verified citations",
  calOrientationDisclosure: "Orientation disclosure",
  calEmptyState: "No calibration facts match the current filter combination.",
  calInspectAction: "Inspect rationale, framings & sources",
  calHideAction: "Hide details",
  calAuditPanelAria: "Live calibration benchmark and counterfactual framing audit summary",
  calAuditPanelTitle: "Published self-audit report (calibration & framing)",
  calAuditPassLabel: "PASS",
  calAuditFailLabel: "FAIL",
  calBenchHeading: "Calibration benchmark",
  calBenchCount: (count) => `${count} ${count === 1 ? "item" : "items"}`,
  calBenchTierAccuracyLabel: "Tier accuracy",
  calBenchTierAccuracyTarget: "Threshold ≥ 85%",
  calBenchMaeLabel: "Mean excursion (MAE)",
  calBenchMaeTarget: "Threshold ≤ 5\u00A0pts",
  calBenchMaxDriftLabel: "Max drift",
  calBenchMaxDriftTarget: "Threshold ≤ 15\u00A0pts",
  calFramingHeading: "Counterfactual Left vs. Right framing",
  calFramingCount: (count) => `${count} ${count === 1 ? "pair" : "pairs"}`,
  calFramingMeanDeltaLabel: "Mean shift |Δ|",
  calFramingMeanDeltaTarget: "Threshold ≤ 5\u00A0pts",
  calFramingMaxDeltaLabel: "Max shift |Δ|",
  calFramingMaxDeltaTarget: "Threshold ≤ 15\u00A0pts",
  calAuditNotesLabel: "Audit note:",

  exporterKicker: "Open Data & Reproducible Citations",
  exporterTitle: "Centralized filtered open-data & bibliography exporter",
  exporterLead:
    "All open-data downloads and academic bibliographies live exclusively on this page. Filter by dataset, policy domain, candidate, or minimum evidence tier, preview counts live, and download in one click.",
  exporterCentralNote:
    "Open reuse for journalism and research: every download is generated directly from the verified corpus with timestamps, schema version, and full provenance metadata.",
  exporterDatasetLabel: "Dataset",
  exporterDomainLabel: "Policy domain",
  exporterCandidateLabel: "Candidate",
  exporterTierLabel: "Minimum evidence tier",
  exporterAllCandidates: "All candidates",
  exporterTierOptions: [
    { value: 4, label: "Tiers 1–4 (all citations)" },
    { value: 3, label: "Tiers 1–3 (exclude think tanks)" },
    { value: 2, label: "Tiers 1–2 (peer-reviewed & public bodies)" },
    { value: 1, label: "Tier 1 only (meta-analyses & IPCC)" },
  ],
  exporterDatasets: [
    {
      id: "candidates",
      label: "Candidates & polling",
      description: "26 tracked contenders, recency-weighted polling, 2D compass coordinates, and CHES references.",
    },
    {
      id: "polls",
      label: "Polls (74 hypotheses)",
      description: "All first-round polling waves and hypotheses with French Law of 1977 statutory metadata.",
    },
    {
      id: "topic_briefs",
      label: "Topic briefs (12)",
      description: "Twelve evidence briefs, empirical ranges, schools of thought, and 80 verified references.",
    },
    {
      id: "quiz_items",
      label: "Quiz item bank (40)",
      description: "15 core items and 25 deepen items with axis weights, CHES/MARPOR codes, and coded stances.",
    },
    {
      id: "calibration",
      label: "Scientific calibration (28)",
      description: "28 canonical facts, counterfactual left/right framings, and 84 verified citations.",
    },
    {
      id: "claims",
      label: "Verified claims",
      description: "Verified primary quotes, anonymized neutral propositions, archived sources, and audited verdicts.",
    },
  ],
  exporterClaimsLabel: (count) => `Claims (${count})`,
  exporterClaimsDescription: (count, evaluatedCount) =>
    evaluatedCount > 0
      ? `${count} verified primary quotes (${evaluatedCount} blind-audited), anonymized neutral propositions, and archived sources.`
      : `${count} verified primary quotes and their anonymized neutral propositions.`,
  exporterDomainNotApplicable: "Not applicable to national first-round polling waves.",
  exporterCandidateNotApplicable: "Candidate filter applies to candidate-linked datasets (candidates, polls, quiz, claims).",
  exporterTierPendingNote:
    "Claims awaiting citation relinking do not yet carry verified citations; narrowing to Tiers 1–3 therefore returns 0 claims until reconciliation completes.",
  exporterRecordsLabel: "Matching records",
  exporterCitationsLabel: "Deduplicated verified citations",
  exporterCitationsScopeDirect: "Extracted directly from filtered dataset",
  exporterCitationsScopeCorpus: "Matching verified corpus bibliography for active filters",
  exporterDownloadHeading: "One-click download (4 formats)",
  exporterFormatJsonNote: "Versioned UTF-8 envelope with provenance metadata",
  exporterFormatCsvNote: "RFC-4180 UTF-8 with BOM for Excel compatibility",
  exporterFormatBibtexNote: "ASCII keys, LaTeX accent escaping & Tier 4 disclosures",
  exporterFormatApaNote: "Deduplicated APA 7th bibliography (EN)",
  exporterPreviewToggleShow: "Preview exported citations",
  exporterPreviewToggleHide: "Hide preview",
  exporterPreviewEmpty: "No verified citations match the current filter selection.",
  exporterDownloadedMsg: (filename, count) =>
    `Generated “${filename}” (${count} items).`,
  exporterMaskedExportNote:
    "Masked Mode is active: names stay veiled in the dropdown above. Downloaded open-data files still include full public corpus identifiers.",
  exporterArchiveKicker: "Immutable Archive · Parquet & SHA-256",
  exporterArchiveTitle: "Versioned corpus snapshot (open-data bucket)",
  exporterArchiveLead:
    "Download the versioned analytical archive directly and verify cryptographic file integrity against the published SHA-256 manifest.",
  exporterArchiveVerifyLabel: "SHA-256 verification:",
  exporterArchiveVerifyBody:
    "Compare your local digest (shasum -a 256 <file> on macOS or sha256sum <file> on Linux) against the checksums published in manifest.json.",
  exporterArchiveItems: [
    {
      key: "manifest",
      filename: "latest/manifest.json",
      description: "Versioned manifest & SHA-256 checksums",
    },
    {
      key: "claimsParquet",
      filename: "latest/claims.parquet",
      description: "Claims & citations (Apache Parquet)",
    },
    {
      key: "pollsParquet",
      filename: "latest/polls.parquet",
      description: "Certified polling waves (Apache Parquet)",
    },
    {
      key: "auditReport",
      filename: "latest/audit_report.json",
      description: "Epistemic self-audit report (JSON)",
    },
  ],

  registriesHeading: "Statutory registries & portrait attribution",
  registriesLead:
    "Full traceability for all Commission des sondages–certified polling institutes and all twenty-seven Wikimedia Commons credits powering our monochrome engraved portraits.",

  pollRegistryKicker: "French Law of 19 July 1977 Registry",
  pollRegistryTitle: "Commission des sondages–certified polling institutes",
  pollRegistryIntro:
    "Summary of the eight certified institutes represented across the 74 ingested first-round polling hypotheses, followed by the full inspectable ledger.",
  pollColInstitute: "Certified institute",
  pollColWaves: "Hypotheses (prim.)",
  pollColPeriod: "Fieldwork window",
  pollColSample: "Sample size (n)",
  pollColMoe: "95% MoE",
  pollColMethod: "Method",
  pollColCommissioners: "Commissioners",
  pollLedgerToggleShow: (count) => `Inspect full ledger of ${count} polling hypotheses`,
  pollLedgerToggleHide: "Collapse full polling ledger",
  pollLedgerColDate: "Fieldwork end",
  pollLedgerColPollster: "Institute",
  pollLedgerColCommissioner: "Commissioner",
  pollLedgerColSample: "n / MoE",
  pollLedgerColHypothesis: "First-round hypothesis",
  pollLedgerPrimaryTag: "Primary",
  pollLedgerAltTag: "Alternative",
  pollLedgerMaskedHypothesis: "Named scenario veiled (Masked Mode active)",
  pollSourceLink: "Source notice",

  portraitRegistryKicker: "Portraiture · Editorial Right to Inform",
  portraitRegistryTitle: "Complete portrait attribution registry (Wikimedia Commons)",
  portraitRegistryIntro:
    "Each monochrome copperplate-lithograph plate is normalized offline to identical eye-line framing from open-license Wikimedia Commons or European Parliament editorial-reuse portraits.",
  portraitMaskedNotice:
    "Named portrait credits are veiled while Masked Mode is active so photographers and source filenames never reveal candidate identities.",
  portraitUnmaskCta: "Turn off Masked Mode to inspect all 27 credits",
  portraitColCandidate: "Figure",
  portraitColAuthor: "Author / Credit",
  portraitColLicense: "License",
  portraitColSource: "Original source",
  portraitColDigest: "SHA-256 digest",
  portraitSourceLink: "Wikimedia / Source",
};

export function getMethodeCopy(locale: AppLocale): MethodologyCopy {
  return locale === "en" ? EN_COPY : FR_COPY;
}
