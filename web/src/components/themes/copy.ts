"use client";

import { useLocale } from "next-intl";
import type { AppLocale } from "@/i18n/routing";
import { mineralSpectrum } from "@/lib/math";
import type {
  ConsensusStrength,
  EvidenceTier,
  LikertValue,
} from "@/lib/schemas";
import { formatNumber, NNBSP } from "@/lib/typography";

/**
 * Bilingual editorial copy for the Topics Index (`/[locale]/themes`) and
 * Evidence Brief Detail (`/[locale]/themes/[slug]`) views.
 *
 * Strictly adheres to Imprimerie nationale French micro-typography:
 * - Narrow no-break space (`\u202F`) before `: ; ! ? %` and inside `« … »`
 * - Accented capitals (`É È Ê À Ç Œ`)
 * - Proper typographic apostrophe (`’`) and minus sign (`−`)
 * - Zero internal specification IDs or meta-system leakage
 */

export interface ThemesCopy {
  // Index filter line (Bret Victor inline prose style)
  filterDomainPrefix: string;
  filterConsensusPrefix: string;
  consensusAll: string;
  consensusShort: Record<ConsensusStrength, string>;
  showingBriefs: (shown: number, total: number, citations: number) => string;
  resetFilters: string;
  emptyFilterHeading: string;
  emptyFilterBody: string;
  sourcesTierRange: (count: number, minTier: number, maxTier: number) => string;
  schoolsCount: (count: number) => string;
  stancesMappedCount: (count: number) => string;

  // Detail navigation & Mode Masqué
  maskInviteInline: string;
  unmaskInline: string;
  maskHelperShort: string;
  sectionNavLabel: string;
  navConsensus: string;
  navSpectrum: string;
  navClaims: string;
  navSchools: string;
  navBibliography: string;

  // Empirical Consensus Spectrum Plot
  spectrumKicker: string;
  spectrumHeading: string;
  spectrumSubheading: string;
  spectrumAriaLabel: (title: string) => string;
  lowBoundLabel: string;
  centralLabel: string;
  highBoundLabel: string;
  zeroBaselineLabel: string;
  plausibilityBandCaption: string;

  // Candidate stance overlay on the empirical plot
  candidatesRegisterHeading: string;
  candidatesClaimKicker: string;
  candidatesClaimScaleHint: string;
  candidatesAriaLabel: (statement: string) => string;
  propositionSwitchPrefix: string;
  propositionLabel: (index: number) => string;
  stanceAxisLeft: string;
  stanceAxisCenter: string;
  stanceAxisRight: string;
  stanceShortLabels: Record<string, string>;
  stanceFullLabels: Record<string, string>;
  unstatedCandidatesNote: (count: number) => string;
  clickPortraitHint: string;
  inspectingCandidateLabel: string;
  maskedSpecimenNote: string;
  openCandidateDossier: string;
  primarySourceLink: string;
  noCoreStancesYetTitle: string;
  noCoreStancesYetBody: string;
  linkedDeepenQuestionsLabel: string;
  spectrumReadingNote: string;

  // Linked Campaign Claims (Documentary Exhibits)
  claimsKicker: string;
  claimsHeading: string;
  claimsScopeDomainNote: (domainLabel: string, count: number) => string;
  claimsScopeLinkedNote: (count: number) => string;
  claimAuditPendingBadge: string;
  claimAuditPendingExplain: string;
  claimsEvaluatedSummary: (evaluated: number, total: number) => string;
  claimCitationsCount: (count: number) => string;
  claimSourceVerifyLink: string;
  claimMaskedAttribution: string;
  claimEvaluatedScore: (score: string) => string;

  // Schools of Thought Breakdown
  schoolsKicker: string;
  schoolsHeading: string;
  schoolsIntro: string;
  schoolOrdinal: (index: number) => string;
  schoolEstimateRangeLabel: string;
  schoolCitationsLabel: string;
  schoolHighlightAll: (count: number) => string;
  schoolClearHighlight: string;
  jumpToReferenceAria: (index: number, title: string) => string;

  // Tier 1-3 Primary Bibliography
  bibliographyKicker: string;
  bibliographyHeading: string;
  bibliographyIntro: (count: number) => string;
  tierFilterPrefix: string;
  tierFilterAll: (count: number) => string;
  tierShort: (tier: EvidenceTier) => string;
  tierDescriptor: Record<EvidenceTier, string>;
  citedBySchoolsPrefix: string;
  baselineContextRefNote: string;
  excerptLabel: string;
  doiLabel: string;
  openSourceLink: string;
  archiveLinkLabel: string;
  orientationDisclosurePrefix: string;
  clearHighlightAction: string;
  highlightedRefStatus: (index: number) => string;

  // Verification provenance (humanized French / English)
  verificationLabel: Record<string, string>;

  // Adjacent brief navigation
  adjacentHeading: string;
  previousBrief: string;
  nextBrief: string;
  sameDomainBriefs: string;
}

const FR_COPY: ThemesCopy = {
  filterDomainPrefix: `Domaine${NNBSP}:`,
  filterConsensusPrefix: `Consensus${NNBSP}:`,
  consensusAll: "Tous",
  consensusShort: {
    high: "Fort",
    moderate: "Modéré",
    contested: "Débattu",
    insufficient_data: "Insuffisant",
  },
  showingBriefs: (shown, total, citations) =>
    shown === total
      ? `${total} dossiers · ${citations} sources vérifiées`
      : `${shown} sur ${total} dossiers · ${citations} sources`,
  resetFilters: "Réinitialiser",
  emptyFilterHeading: "Aucune synthèse ne correspond à ce croisement.",
  emptyFilterBody:
    "Élargissez le domaine ou le niveau de consensus pour retrouver l’ensemble des douze dossiers scientifiques.",
  sourcesTierRange: (count, minTier, maxTier) =>
    minTier === maxTier
      ? `${count} sources · Niveau ${minTier}`
      : `${count} sources · Niveaux ${minTier}–${maxTier}`,
  schoolsCount: (count) =>
    count > 1 ? `${count} courants empiriques` : `${count} courant empirique`,
  stancesMappedCount: (count) =>
    count > 1 ? `${count} positions codées` : `${count} position codée`,

  maskInviteInline: `«${NNBSP}Juger à l’aveugle${NNBSP}»`,
  unmaskInline: `«${NNBSP}Bas les masques${NNBSP}»`,
  maskHelperShort: "Voiler visages et étiquettes partisanes",
  sectionNavLabel: "Sommaire de la synthèse",
  navConsensus: "Consensus",
  navSpectrum: "Échelle empirique et candidats",
  navClaims: "Affirmations",
  navSchools: "Courants d’analyse",
  navBibliography: "Bibliographie",

  spectrumKicker: "ÉCHELLE EMPIRIQUE & POSITIONS DES CANDIDATS",
  spectrumHeading: "Fourchette scientifique et positionnement des candidatures",
  spectrumSubheading:
    "En haut, l’intervalle établi par la littérature vérifiée (niveaux 1 à 3). En dessous, la répartition des positions sourcées des candidats sur la proposition de référence associée à ce dossier.",
  spectrumAriaLabel: (title) =>
    `Graphique du consensus empirique et des positions de candidats pour ${title}`,
  lowBoundLabel: "Borne basse",
  centralLabel: "Estimation centrale",
  highBoundLabel: "Borne haute",
  zeroBaselineLabel: "Seuil 0",
  plausibilityBandCaption: "Zone de plausibilité empirique",

  candidatesRegisterHeading: "Positions documentées des candidats sur ce débat",
  candidatesClaimKicker: "PROPOSITION TESTÉE · POSITION DES CANDIDATS",
  candidatesClaimScaleHint:
    "De gauche (opposé à cette proposition) à droite (favorable à cette proposition). Cliquez sur un portrait pour lire la justification sourcée.",
  candidatesAriaLabel: (statement) =>
    `Positions documentées des candidats sur la proposition${NNBSP}: ${statement}`,
  propositionSwitchPrefix: `Proposition de référence${NNBSP}:`,
  propositionLabel: (index) => `Proposition ${index}`,
  stanceAxisLeft: "Tout à fait opposé",
  stanceAxisCenter: "Intermédiaire",
  stanceAxisRight: "Tout à fait favorable",
  stanceShortLabels: {
    "-1": "Opposé (−−)",
    "-0.5": "Plutôt opposé (−)",
    "0": "Intermédiaire (0)",
    "0.5": "Plutôt favorable (+)",
    "1": "Favorable (++)",
    unstated: "Non documenté",
  },
  stanceFullLabels: {
    "-1": "Tout à fait opposé",
    "-0.5": "Plutôt opposé",
    "0": "Position intermédiaire",
    "0.5": "Plutôt favorable",
    "1": "Tout à fait favorable",
    unstated: "Position non documentée",
  },
  unstatedCandidatesNote: (count) =>
    count > 1
      ? `${count} candidatures sans position documentée sur cette proposition.`
      : `${count} candidature sans position documentée sur cette proposition.`,
  clickPortraitHint:
    "Survolez ou sélectionnez un portrait pour lire la position documentée.",
  inspectingCandidateLabel: "Position examinée",
  maskedSpecimenNote:
    "Mode Masqué actif\u202F: le nom, le parti, la justification nominative et les liens partisans sont voilés pour juger la position sans étiquette.",
  openCandidateDossier: "Ouvrir le dossier complet",
  primarySourceLink: "Source primaire",
  noCoreStancesYetTitle:
    "Codage nominatif en cours sur ce volet thématique",
  noCoreStancesYetBody:
    "Ce dossier correspond aux propositions d’approfondissement de la boussole. Les positions individuelles des candidats y seront rattachées dès achèvement du codage sourcé.",
  linkedDeepenQuestionsLabel: "Propositions d’approfondissement rattachées",
  spectrumReadingNote:
    "Les deux registres sont alignés visuellement pour confronter l’état des connaissances et les clivages programmatiques, sans jamais attribuer de valeur chiffrée artificielle à un candidat.",

  claimsKicker: "PIÈCES AU DOSSIER · AFFIRMATIONS EXTRAITES",
  claimsHeading: "Affirmations de campagne suivies dans ce domaine",
  claimsScopeDomainNote: (domainLabel, count) =>
    `${count} affirmations sourcées extraites dans le domaine «${NNBSP}${domainLabel}${NNBSP}».`,
  claimsScopeLinkedNote: (count) =>
    `${count} affirmations directement rattachées à cette synthèse.`,
  claimAuditPendingBadge: "Arbitrage croisé à l’aveugle en cours",
  claimAuditPendingExplain:
    "Aucun score n’est affiché avant réconciliation indépendante entre modèles.",
  claimsEvaluatedSummary: (evaluated, total) =>
    evaluated === total
      ? `${evaluated} sur ${total} évaluées à l’aveugle (double arbitrage indépendant).`
      : `${evaluated} sur ${total} évaluées à l’aveugle (les restantes en cours d’arbitrage).`,
  claimCitationsCount: (count) =>
    count === 1 ? "1 source vérifiée" : `${count} sources vérifiées`,
  claimSourceVerifyLink: "Consulter la source",
  claimMaskedAttribution:
    "Citation verbatim et média source masqués en Mode Masqué (seule la proposition neutre est exposée).",
  claimEvaluatedScore: (score) => `Étayage empirique${NNBSP}: ${score}`,

  schoolsKicker: "ÉTAT DES DÉBATS SCIENTIFIQUES",
  schoolsHeading: "Courants empiriques et hypothèses sous-jacentes",
  schoolsIntro:
    "Lorsque la recherche présente une dispersion, chaque école est exposée avec ses hypothèses fondatrices et ses références clés. Cliquez sur un renvoi bibliographique pour surligner la source correspondante ci-dessous.",
  schoolOrdinal: (index) => `COURANT 0${index}`,
  schoolEstimateRangeLabel: "Fourchette propre au courant",
  schoolCitationsLabel: "Références clés",
  schoolHighlightAll: (count) =>
    `Surligner les ${count} sources dans la bibliographie`,
  schoolClearHighlight: "Effacer le surlignage",
  jumpToReferenceAria: (index, title) =>
    `Aller à la référence ${index}${NNBSP}: ${title}`,

  bibliographyKicker: "APPAREIL CRITIQUE · SOURCES PRIMAIRES",
  bibliographyHeading: "Bibliographie vérifiée (niveaux 1 à 3)",
  bibliographyIntro: (count) =>
    `${count} références contrôlées par DOI (Crossref, OpenAlex), archives ouvertes HAL ou institutions statistiques officielles.`,
  tierFilterPrefix: `Filtrer par niveau${NNBSP}:`,
  tierFilterAll: (count) => `Toutes (${count})`,
  tierShort: (tier) => `Niveau ${tier}`,
  tierDescriptor: {
    1: "Méta-analyse ou synthèse de référence",
    2: "Revue à comité de lecture ou statistique publique",
    3: "Document de travail ou rapport international",
    4: "Étude de think tank (orientation précisée)",
  },
  citedBySchoolsPrefix: `Mobilisé par${NNBSP}:`,
  baselineContextRefNote:
    "Référence statistique de cadrage du consensus général.",
  excerptLabel: "Extrait clé",
  doiLabel: `DOI${NNBSP}:`,
  openSourceLink: "Accéder à l’étude",
  archiveLinkLabel: "Archive pérenne",
  orientationDisclosurePrefix: `Orientation déclarée${NNBSP}:`,
  clearHighlightAction: "Retirer le repère",
  highlightedRefStatus: (index) => `Référence [${index}] mise en évidence`,

  verificationLabel: {
    crossref_api: "DOI vérifié (Crossref)",
    openalex_api: "DOI vérifié (OpenAlex)",
    hal_api_and_http_200: "Notice vérifiée (HAL)",
    http_200_live_check: "Accès direct vérifié",
  },

  adjacentHeading: "Poursuivre la lecture",
  previousBrief: "Synthèse précédente",
  nextBrief: "Synthèse suivante",
  sameDomainBriefs: "Dans le même domaine",
};

const EN_COPY: ThemesCopy = {
  filterDomainPrefix: "Domain:",
  filterConsensusPrefix: "Consensus:",
  consensusAll: "All",
  consensusShort: {
    high: "High",
    moderate: "Moderate",
    contested: "Contested",
    insufficient_data: "Insufficient",
  },
  showingBriefs: (shown, total, citations) =>
    shown === total
      ? `${total} briefs · ${citations} verified sources`
      : `${shown} of ${total} briefs · ${citations} sources`,
  resetFilters: "Reset",
  emptyFilterHeading: "No evidence brief matches this combination.",
  emptyFilterBody:
    "Widen the policy domain or consensus strength filter to browse all twelve flagship scientific briefs.",
  sourcesTierRange: (count, minTier, maxTier) =>
    minTier === maxTier
      ? `${count} sources · Tier ${minTier}`
      : `${count} sources · Tiers ${minTier}–${maxTier}`,
  schoolsCount: (count) =>
    count > 1 ? `${count} empirical schools` : `${count} empirical school`,
  stancesMappedCount: (count) =>
    count > 1 ? `${count} coded stances` : `${count} coded stance`,

  maskInviteInline: "“Judge blind”",
  unmaskInline: "“Masks off”",
  maskHelperShort: "Veil faces and partisan cues",
  sectionNavLabel: "Brief contents",
  navConsensus: "Consensus",
  navSpectrum: "Empirical scale & contenders",
  navClaims: "Claims",
  navSchools: "Schools of thought",
  navBibliography: "Bibliography",

  spectrumKicker: "EMPIRICAL SCALE & CONTENDER POSITIONS",
  spectrumHeading: "Scientific consensus range and candidate stances",
  spectrumSubheading:
    "Above, the empirical range established by verified Tier 1–3 research. Below, how active contenders line up on the benchmark policy proposition tied to this brief.",
  spectrumAriaLabel: (title) =>
    `Empirical consensus range and candidate stances chart for ${title}`,
  lowBoundLabel: "Lower bound",
  centralLabel: "Central estimate",
  highBoundLabel: "Upper bound",
  zeroBaselineLabel: "Zero line",
  plausibilityBandCaption: "Empirical plausibility band",

  candidatesRegisterHeading: "Documented contender positions on this debate",
  candidatesClaimKicker: "BENCHMARK CLAIM · CANDIDATE POSITIONS",
  candidatesClaimScaleHint:
    "From left (opposed to this claim) to right (in favor of this claim). Click any portrait to read the sourced rationale.",
  candidatesAriaLabel: (statement) =>
    `Documented candidate positions on the claim: ${statement}`,
  propositionSwitchPrefix: "Benchmark proposition:",
  propositionLabel: (index) => `Proposition ${index}`,
  stanceAxisLeft: "Strongly opposed",
  stanceAxisCenter: "Intermediate",
  stanceAxisRight: "Strongly supportive",
  stanceShortLabels: {
    "-1": "Opposed (−−)",
    "-0.5": "Somewhat opposed (−)",
    "0": "Intermediate (0)",
    "0.5": "Somewhat supportive (+)",
    "1": "Supportive (++)",
    unstated: "Unstated",
  },
  stanceFullLabels: {
    "-1": "Strongly opposed",
    "-0.5": "Somewhat opposed",
    "0": "Intermediate stance",
    "0.5": "Somewhat supportive",
    "1": "Strongly supportive",
    unstated: "No documented stance",
  },
  unstatedCandidatesNote: (count) =>
    count > 1
      ? `${count} contenders have no documented stance on this proposition.`
      : `${count} contender has no documented stance on this proposition.`,
  clickPortraitHint:
    "Hover or select any portrait to inspect the documented stance.",
  inspectingCandidateLabel: "Inspected position",
  maskedSpecimenNote:
    "Masked Mode active: candidate name, party, named rationale, and partisan URLs are veiled so you can weigh the stance without labels.",
  openCandidateDossier: "Open full dossier",
  primarySourceLink: "Primary source",
  noCoreStancesYetTitle: "Candidate stance coding in progress for this brief",
  noCoreStancesYetBody:
    "This brief links to deepen-pool compass propositions. Individual contender positions will plot here once primary-source stance coding is complete.",
  linkedDeepenQuestionsLabel: "Linked deepen-pool propositions",
  spectrumReadingNote:
    "Both registers share one visual frame so readers can compare scientific consensus with programmatic divergence without fabricating numeric claims for contenders.",

  claimsKicker: "DOCUMENTARY EXHIBITS · EXTRACTED CLAIMS",
  claimsHeading: "Tracked campaign claims in this domain",
  claimsScopeDomainNote: (domainLabel, count) =>
    `${count} primary-source claims extracted within the “${domainLabel}” domain.`,
  claimsScopeLinkedNote: (count) =>
    `${count} campaign claims directly mapped to this brief.`,
  claimAuditPendingBadge: "Blinded cross-model audit in progress",
  claimAuditPendingExplain:
    "No empirical score publishes prior to independent cross-model reconciliation.",
  claimsEvaluatedSummary: (evaluated, total) =>
    evaluated === total
      ? `${evaluated} of ${total} evaluated blind (independent cross-check).`
      : `${evaluated} of ${total} evaluated blind (remaining items under cross-model review).`,
  claimCitationsCount: (count) =>
    count === 1 ? "1 verified source" : `${count} verified sources`,
  claimSourceVerifyLink: "Inspect primary source",
  claimMaskedAttribution:
    "Verbatim quote and media outlet veiled in Masked Mode (only the candidate-blind neutral proposition is shown).",
  claimEvaluatedScore: (score) => `Empirical support: ${score}`,

  schoolsKicker: "STATE OF SCIENTIFIC DEBATE",
  schoolsHeading: "Empirical schools of thought & core assumptions",
  schoolsIntro:
    "Where researchers diverge, each school is presented with its core assumptions and landmark citations. Select any citation link to highlight the matching entry in the bibliography below.",
  schoolOrdinal: (index) => `SCHOOL 0${index}`,
  schoolEstimateRangeLabel: "School estimate range",
  schoolCitationsLabel: "Key citations",
  schoolHighlightAll: (count) =>
    `Highlight all ${count} sources in bibliography`,
  schoolClearHighlight: "Clear highlight",
  jumpToReferenceAria: (index, title) => `Jump to reference ${index}: ${title}`,

  bibliographyKicker: "CRITICAL APPARATUS · PRIMARY SOURCES",
  bibliographyHeading: "Verified bibliography (Tiers 1–3)",
  bibliographyIntro: (count) =>
    `${count} references verified via DOI registries (Crossref, OpenAlex), HAL open archives, or official statistical agencies.`,
  tierFilterPrefix: "Filter by tier:",
  tierFilterAll: (count) => `All (${count})`,
  tierShort: (tier) => `Tier ${tier}`,
  tierDescriptor: {
    1: "Meta-analysis or landmark synthesis",
    2: "Peer-reviewed journal or official statistics",
    3: "Working paper or international agency report",
    4: "Think-tank study (orientation disclosed)",
  },
  citedBySchoolsPrefix: "Cited by:",
  baselineContextRefNote:
    "Baseline statistical reference supporting the consensus overview.",
  excerptLabel: "Key excerpt",
  doiLabel: "DOI:",
  openSourceLink: "Open study",
  archiveLinkLabel: "Permanent archive",
  orientationDisclosurePrefix: "Orientation disclosure:",
  clearHighlightAction: "Clear focus",
  highlightedRefStatus: (index) => `Reference [${index}] highlighted`,

  verificationLabel: {
    crossref_api: "DOI verified (Crossref)",
    openalex_api: "DOI verified (OpenAlex)",
    hal_api_and_http_200: "Record verified (HAL)",
    http_200_live_check: "Live URL verified",
  },

  adjacentHeading: "Continue reading",
  previousBrief: "Previous brief",
  nextBrief: "Next brief",
  sameDomainBriefs: "In the same domain",
};

export function getThemesCopy(locale: AppLocale): ThemesCopy {
  return locale === "en" ? EN_COPY : FR_COPY;
}

export function useThemesCopy(): ThemesCopy {
  const locale = useLocale() as AppLocale;
  return getThemesCopy(locale);
}

/**
 * Determine clean decimal precision (0, 1, or 2) from a brief's empirical bounds
 * so values like `-0.02`, `0.35`, or `51.5` never lose scientific precision.
 */
export function getEmpiricalDecimals(
  low: number,
  central: number,
  high: number,
): number {
  const vals = [low, central, high];
  const hasHundredths = vals.some(
    (v) => Math.abs(Math.round(v * 100) % 10) !== 0,
  );
  if (hasHundredths) return 2;
  const hasTenths = vals.some((v) => Math.abs(Math.round(v * 10) % 10) !== 0);
  if (hasTenths) return 1;
  return 0;
}

/**
 * Format an empirical value with exact localized micro-typography, signing
 * positive values explicitly when the range straddles zero (`low < 0 < high`).
 */
export function formatEmpiricalValue(
  value: number,
  locale: AppLocale,
  range: { low: number; central_estimate: number; high: number },
  overrideDecimals?: number,
): string {
  const decimals =
    overrideDecimals ??
    getEmpiricalDecimals(range.low, range.central_estimate, range.high);
  const straddlesZero = range.low < 0 && range.high > 0;
  return formatNumber(value, locale, decimals, { signed: straddlesZero });
}

/**
 * Compact scholarly citation label for inline school-of-thought links, e.g.
 * `"Bozio et al. (2025)"` or `"COR (2026)"`.
 */
export function formatShortCitationLabel(
  authors: readonly string[],
  venue: string,
  year: number | null | undefined,
  locale: AppLocale,
): string {
  const firstAuthor = authors[0]?.trim() ?? venue;
  let lead = firstAuthor;

  // Abbreviate common institutional author strings cleanly per active locale
  if (/Conseil d’orientation des retraites/i.test(firstAuthor)) {
    lead = "COR";
  } else if (/Intergovernmental Panel on Climate Change/i.test(firstAuthor)) {
    lead = locale === "fr" ? "GIEC" : "IPCC";
  } else if (/Haut Conseil pour le climat/i.test(firstAuthor)) {
    lead = "HCC";
  } else if (/European Commission/i.test(firstAuthor)) {
    lead = locale === "fr" ? "Comm. UE" : "EU Comm.";
  } else if (/^OECD$/i.test(firstAuthor)) {
    lead = locale === "fr" ? "OCDE" : "OECD";
  } else if (authors.length > 2) {
    const parts = firstAuthor.split(/\s+/);
    const surname = parts[parts.length - 1] ?? firstAuthor;
    lead = `${surname} et al.`;
  } else if (authors.length === 2) {
    const p1 = firstAuthor.split(/\s+/);
    const p2 = (authors[1] ?? "").trim().split(/\s+/);
    const s1 = p1[p1.length - 1] ?? firstAuthor;
    const s2 = p2[p2.length - 1] ?? "";
    lead = s2 ? `${s1} & ${s2}` : s1;
  } else if (firstAuthor.split(/\s+/).length >= 2 && firstAuthor.length > 14) {
    // Individual single author (e.g. "Philipp Heimberger" -> "Heimberger")
    const isAgency =
      /^(OECD|OCDE|INSEE|Eurostat|RTE|DREES|OFCE|FMI|IMF|CEPII|IPP|DEPP)/i.test(
        firstAuthor,
      );
    if (!isAgency) {
      const parts = firstAuthor.split(/\s+/);
      lead = parts[parts.length - 1] ?? firstAuthor;
    }
  }

  return year ? `${lead} (${year})` : lead;
}

/**
 * Map a consensus strength token to its desaturated mineral-ink CSS variable.
 */
export function getConsensusColor(strength: ConsensusStrength): string {
  switch (strength) {
    case "high":
      return "var(--cons-high)";
    case "moderate":
      return "var(--cons-mod)";
    case "contested":
      return "var(--cons-cont)";
    case "insufficient_data":
    default:
      return "var(--cons-insuff)";
  }
}

/**
 * Map an Evidence Tier (1–4) to its restrained editorial hairline accent.
 */
export function getTierColor(tier: EvidenceTier): string {
  switch (tier) {
    case 1:
      return "var(--cons-high)";
    case 2:
      return "var(--cons-mod)";
    case 3:
      return "var(--ochre)";
    case 4:
    default:
      return "var(--ink-muted)";
  }
}

/**
 * Resolves the calibrated Édition Nuit ring color for a brief candidate summary.
 * Uses an explicit `ringColorDark` when provided, or projects a light-mode
 * mineral spectrum hex onto the dark `mineralSpectrum` ramp so medallions and
 * portraits retain crisp luminance on `#12161B` grounds.
 */
export function resolveDarkRingColor(
  lightHex: string,
  explicitDarkHex?: string,
): string {
  if (explicitDarkHex) return explicitDarkHex;
  const parsed = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(
    lightHex.trim(),
  );
  if (!parsed) return lightHex;
  const r = Number.parseInt(parsed[1]!, 16);
  const g = Number.parseInt(parsed[2]!, 16);
  const b = Number.parseInt(parsed[3]!, 16);

  let bestX = 0;
  let bestDist = Number.POSITIVE_INFINITY;
  for (let i = -50; i <= 50; i += 1) {
    const x = i / 50;
    const candidateHex = mineralSpectrum(x, "light");
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(candidateHex);
    if (!m) continue;
    const dr = r - Number.parseInt(m[1]!, 16);
    const dg = g - Number.parseInt(m[2]!, 16);
    const db = b - Number.parseInt(m[3]!, 16);
    const dist = dr * dr + dg * dg + db * db;
    if (dist < bestDist) {
      bestDist = dist;
      bestX = x;
    }
  }
  if (bestDist > 225) {
    return "var(--masked-ring)";
  }
  return mineralSpectrum(bestX, "dark");
}

/**
 * Convert a Likert stance value to its canonical string lookup key.
 */
export function stanceToKey(stance: LikertValue | null): string {
  if (stance === null) return "unstated";
  return String(stance);
}
