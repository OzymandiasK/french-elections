/* ==========================================================================
 * France 2027 — Bas les masques (french-elections)
 * Phase-0 Shared Illustrative Dataset & Bilingual UI Dictionary
 * Attaches globally to window.FE_DATA (works over both http:// and file://)
 * ========================================================================== */
(function (global) {
  "use strict";

  var FE_DATA = {
    meta: {
      brandFr: "France 2027 — Bas les masques",
      brandEn: "France 2027 — Masks Off",
      taglineFr: "Boussole politique & vérification scientifique aveugle",
      taglineEn: "Political Compass & Blinded Scientific Fact-Checking",
      version: "0.2.0-phase0",
      isIllustrative: true,
      illustrativeBadgeFr: "Prototype Phase 0 · Données illustratives",
      illustrativeBadgeEn: "Phase 0 Prototype · Illustrative Data",
      pollLawNoticeFr:
        "Données illustratives (Phase 0). En Phase 1, les intentions de vote agrégeront exclusivement des enquêtes d'instituts agréés par la Commission des sondages (loi du 19 juillet 1977 : institut, commanditaire, dates de terrain, échantillon n, marge d'erreur à 95 % et hypothèses de 1er tour).",
      pollLawNoticeEn:
        "Illustrative prototype data (Phase 0). In Phase 1, voting intentions will ingest exclusively Commission des sondages–certified pollsters (French Law of 19 July 1977: pollster, commissioner, fieldwork dates, sample size n, 95% margin of error, and first-round hypotheses)."
    },

    axes: {
      x: {
        minLabelFr: "Interventionnisme & redistribution",
        maxLabelFr: "Économie de marché & dérégulation",
        minLabelEn: "State Intervention & Redistribution",
        maxLabelEn: "Free Market & Deregulation",
        titleFr: "Axe économique (X)",
        titleEn: "Economic Inclination (X)",
        defFr:
          "Continuum normalisé de −1,0 (rôle fort de l'État, fiscalité progressive, services publics étendus, régulation des marchés) à +1,0 (allocation marchande, baisse des prélèvements obligatoires, dérégulation et initiative privée). Étalonné sur le référentiel partagé et croisé avec CHES / MARPOR.",
        defEn:
          "Normalized continuum from −1.0 (strong state role, progressive taxation, expanded public services, market regulation) to +1.0 (market allocation, lower mandatory levies, deregulation, and private enterprise). Calibrated on the shared rubric and cross-validated against CHES / MARPOR."
      },
      y: {
        minLabelFr: "Traditionalisme & autorité",
        maxLabelFr: "Libéralisme culturel & autonomie",
        minLabelEn: "Cultural Traditionalism & Authority",
        maxLabelEn: "Cultural Liberalism & Autonomy",
        titleFr: "Axe culturel GAL–TAN (Y)",
        titleEn: "Cultural Liberalism GAL–TAN (Y)",
        defFr:
          "Continuum normalisé de −1,0 (traditionalisme culturel, autorité régalienne, souverainisme identitaire, ordre public renforcé) à +1,0 (libéralisme culturel, autonomie individuelle, pluralisme sociétal et ouverture internationale). Les quadrants ne portent aucune étiquette idéologique.",
        defEn:
          "Normalized continuum from −1.0 (cultural traditionalism, state authority, identity sovereignty, stricter public order) to +1.0 (cultural liberalism, individual autonomy, social pluralism, and international openness). Quadrants carry no loaded ideological labels."
      }
    },

    domains: [
      { id: "all", labelFr: "Tous les domaines", labelEn: "All Domains" },
      { id: "economy_tax", labelFr: "Économie & Fiscalité", labelEn: "Economy & Tax" },
      { id: "budget_debt", labelFr: "Budget & Dette", labelEn: "Budget & Debt" },
      { id: "energy_climate", labelFr: "Énergie & Climat", labelEn: "Energy & Climate" },
      { id: "immigration", labelFr: "Immigration", labelEn: "Immigration" },
      { id: "security_justice", labelFr: "Sécurité & Justice", labelEn: "Security & Justice" },
      { id: "education", labelFr: "Éducation", labelEn: "Education" },
      { id: "health", labelFr: "Santé", labelEn: "Health" },
      { id: "europe_foreign", labelFr: "Europe & International", labelEn: "Europe & Foreign Policy" }
    ],

    sources: [
      { id: "all", labelFr: "Toutes les sources", labelEn: "All Sources" },
      { id: "official_program", labelFr: "Programme officiel", labelEn: "Official Program" },
      { id: "public_statement", labelFr: "Déclarations & TV/YouTube", labelEn: "Public & TV/YouTube" }
    ],

    claimTypes: [
      { id: "all", labelFr: "Tous les types", labelEn: "All Claim Types" },
      { id: "empirical_fact", labelFr: "Faits empiriques", labelEn: "Empirical Facts" },
      { id: "causal_policy", labelFr: "Effets causaux", labelEn: "Causal & Policy" },
      { id: "fiscal_legal_feasibility", labelFr: "Faisabilité fiscale/légale", labelEn: "Fiscal & Legal" }
    ],

    timelines: [
      { id: "2026-Q1", labelFr: "T1 2026 — Pré-campagne", labelEn: "2026 Q1 — Pre-campaign", dateLabel: "Mar 2026" },
      { id: "2026-Q2", labelFr: "T2 2026 — Premières plateformes", labelEn: "2026 Q2 — Early Platforms", dateLabel: "Jun 2026" },
      { id: "2026-Q3", labelFr: "T3 2026 — Rentrée politique", labelEn: "2026 Q3 — Autumn Kickoff", dateLabel: "Sep 2026" },
      { id: "2026-Q4", labelFr: "T4 2026 — Projets chiffrés", labelEn: "2026 Q4 — Costed Programs", dateLabel: "Dec 2026" },
      { id: "2027-Q1", labelFr: "T1 2027 — Campagne officielle", labelEn: "2027 Q1 — Official Campaign", dateLabel: "Mar 2027" }
    ],

    candidates: [
      {
        id: "melenchon",
        maskedCode: "Candidat A",
        maskedLetter: "A",
        name: "Jean-Luc Mélenchon",
        shortName: "J.-L. Mélenchon",
        party: "La France insoumise",
        partyShort: "LFI",
        status: "active",
        baseX: -0.76,
        baseY: 0.36,
        basePolling: 13.4,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Ipsos, Elabe · n ≈ 1 500 · ±2,1 pts · hypothèse gauche plurielle).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Ipsos, Elabe · n ≈ 1,500 · ±2.1 pts · multi-left hypothesis).",
        timelineData: [
          { x: -0.78, y: 0.34, pollingPct: 14.1, status: "active", claimMultiplier: 0.52 },
          { x: -0.77, y: 0.35, pollingPct: 13.8, status: "active", claimMultiplier: 0.68 },
          { x: -0.77, y: 0.37, pollingPct: 13.1, status: "active", claimMultiplier: 0.79 },
          { x: -0.76, y: 0.36, pollingPct: 13.6, status: "active", claimMultiplier: 0.91 },
          { x: -0.76, y: 0.36, pollingPct: 13.4, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.06, dy: 0.02, veracityDelta: -4, nRatio: 0.31 },
          budget_debt: { dx: -0.05, dy: 0.0, veracityDelta: -7, nRatio: 0.28 },
          energy_climate: { dx: -0.04, dy: 0.09, veracityDelta: 6, nRatio: 0.25 },
          immigration: { dx: 0.02, dy: 0.14, veracityDelta: 9, nRatio: 0.22 },
          security_justice: { dx: 0.0, dy: 0.11, veracityDelta: 3, nRatio: 0.21 },
          education: { dx: -0.03, dy: 0.05, veracityDelta: 8, nRatio: 0.23 },
          health: { dx: -0.05, dy: 0.03, veracityDelta: 7, nRatio: 0.24 },
          europe_foreign: { dx: -0.07, dy: -0.14, veracityDelta: -6, nRatio: 0.26 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 5, nRatio: 0.58 },
          public_statement: { veracityDelta: -6, nRatio: 0.42 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 7, nRatio: 0.38 },
          causal_policy: { veracityDelta: -3, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -9, nRatio: 0.28 }
        },
        baseVeracity: 52,
        baseClaimCount: 32,
        consensusBreakdown: { high: 10, moderate: 11, contested: 8, insufficient: 3 },
        sampleClaim: {
          domain: "budget_debt",
          source: "public_statement",
          claimType: "fiscal_legal_feasibility",
          quoteFr:
            "« Le rétablissement d'un ISF climatique et d'un impôt plancher de 2 % sur les patrimoines supérieurs à 100 millions d'euros rapporterait immédiatement plus de 30 milliards d'euros par an. »",
          quoteEn:
            "\"Reinstating a climate wealth tax and a 2% minimum tax on net wealth above €100M would immediately generate over €30 billion per year.\"",
          neutralPropFr:
            "L'instauration conjointe d'un impôt plancher de 2 % sur les patrimoines nets > 100 M€ et d'un ISF climatique générerait dès la première année plus de 30 Md€ de recettes fiscales nettes en France.",
          neutralPropEn:
            "Jointly enacting a 2% minimum tax on net wealth above €100M and a climate wealth tax would yield over €30B in net annual French tax revenue in year one.",
          supportScore: 44,
          consensus: "contested",
          tier: 2,
          citationLabel: "IPP / CAE & Zucman (2024–2025) — Estimations d'assiette et élasticités comportementales (15–25 Md€ avant effets d'exil fiscal)",
          citationUrl: "https://www.ipp.eu/",
          isYoutube: true,
          timestampLabel: "24:18"
        }
      },

      {
        id: "tondelier",
        maskedCode: "Candidat B",
        maskedLetter: "B",
        name: "Marine Tondelier",
        shortName: "M. Tondelier",
        party: "Les Écologistes",
        partyShort: "EELV",
        status: "active",
        baseX: -0.46,
        baseY: 0.72,
        basePolling: 5.2,
        pollNoteFr: "Moy. pondérée illustrative (Ipsos, Cluster17, Elabe · n ≈ 1 200 · ±1,4 pt · hypothèse candidature écologiste).",
        pollNoteEn: "Illustrative recency-weighted avg (Ipsos, Cluster17, Elabe · n ≈ 1,200 · ±1.4 pts · standalone Green hypothesis).",
        timelineData: [
          { x: -0.49, y: 0.71, pollingPct: 4.6, status: "active", claimMultiplier: 0.5 },
          { x: -0.48, y: 0.73, pollingPct: 4.9, status: "active", claimMultiplier: 0.65 },
          { x: -0.47, y: 0.73, pollingPct: 5.4, status: "active", claimMultiplier: 0.78 },
          { x: -0.46, y: 0.72, pollingPct: 5.1, status: "active", claimMultiplier: 0.9 },
          { x: -0.46, y: 0.72, pollingPct: 5.2, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.05, dy: 0.02, veracityDelta: -3, nRatio: 0.25 },
          budget_debt: { dx: -0.02, dy: 0.0, veracityDelta: -6, nRatio: 0.22 },
          energy_climate: { dx: -0.06, dy: 0.1, veracityDelta: 5, nRatio: 0.34 },
          immigration: { dx: 0.01, dy: 0.09, veracityDelta: 7, nRatio: 0.2 },
          security_justice: { dx: 0.02, dy: 0.08, veracityDelta: 2, nRatio: 0.19 },
          education: { dx: -0.03, dy: 0.05, veracityDelta: 6, nRatio: 0.22 },
          health: { dx: -0.04, dy: 0.06, veracityDelta: 8, nRatio: 0.25 },
          europe_foreign: { dx: 0.05, dy: 0.07, veracityDelta: 4, nRatio: 0.23 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.62 },
          public_statement: { veracityDelta: -5, nRatio: 0.38 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 8, nRatio: 0.4 },
          causal_policy: { veracityDelta: -2, nRatio: 0.35 },
          fiscal_legal_feasibility: { veracityDelta: -7, nRatio: 0.25 }
        },
        baseVeracity: 68,
        baseClaimCount: 28,
        consensusBreakdown: { high: 12, moderate: 9, contested: 5, insufficient: 2 },
        sampleClaim: {
          domain: "energy_climate",
          source: "official_program",
          claimType: "causal_policy",
          quoteFr:
            "« La rénovation thermique globale des passoires énergétiques permet de réduire durablement la facture de chauffage et les émissions résidentielles, à condition d'accompagner les ménages sur des gestes complets plutôt que par petits travaux isolés. »",
          quoteEn:
            "\"Deep whole-home thermal retrofits sustainably reduce heating bills and residential emissions, provided households are supported on comprehensive renovations rather than isolated single-step fixes.\"",
          neutralPropFr:
            "Les rénovations énergétiques globales génèrent des baisses de consommation et d'émissions nettement supérieures aux rénovations par monogestes isolés, malgré un effet rebond partiel.",
          neutralPropEn:
            "Comprehensive deep thermal retrofits deliver substantially greater energy and emissions reductions than isolated single-measure upgrades, even accounting for partial rebound effects.",
          supportScore: 81,
          consensus: "high",
          tier: 2,
          citationLabel: "Haut Conseil pour le Climat & Cour des comptes — Évaluation MaPrimeRénov' et performance réelle",
          citationUrl: "https://www.hautconseilclimat.fr/",
          isYoutube: false,
          timestampLabel: null
        }
      },

      {
        id: "glucksmann",
        maskedCode: "Candidat C",
        maskedLetter: "C",
        name: "Raphaël Glucksmann",
        shortName: "R. Glucksmann",
        party: "Place publique",
        partyShort: "PP",
        status: "active",
        baseX: -0.34,
        baseY: 0.62,
        basePolling: 11.2,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Ipsos, Odoxa · n ≈ 1 500 · ±1,9 pt · hypothèse gauche sociale-démocrate).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Ipsos, Odoxa · n ≈ 1,500 · ±1.9 pts · social-democratic hypothesis).",
        timelineData: [
          { x: -0.31, y: 0.64, pollingPct: 10.4, status: "active", claimMultiplier: 0.54 },
          { x: -0.32, y: 0.63, pollingPct: 10.9, status: "active", claimMultiplier: 0.67 },
          { x: -0.33, y: 0.63, pollingPct: 11.5, status: "active", claimMultiplier: 0.8 },
          { x: -0.34, y: 0.62, pollingPct: 11.0, status: "active", claimMultiplier: 0.92 },
          { x: -0.34, y: 0.62, pollingPct: 11.2, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.04, dy: 0.0, veracityDelta: 2, nRatio: 0.27 },
          budget_debt: { dx: 0.05, dy: -0.02, veracityDelta: -3, nRatio: 0.24 },
          energy_climate: { dx: -0.05, dy: 0.06, veracityDelta: 4, nRatio: 0.25 },
          immigration: { dx: 0.02, dy: 0.05, veracityDelta: 3, nRatio: 0.21 },
          security_justice: { dx: 0.04, dy: -0.08, veracityDelta: -2, nRatio: 0.2 },
          education: { dx: -0.03, dy: 0.04, veracityDelta: 6, nRatio: 0.22 },
          health: { dx: -0.03, dy: 0.03, veracityDelta: 5, nRatio: 0.21 },
          europe_foreign: { dx: 0.06, dy: 0.14, veracityDelta: 7, nRatio: 0.31 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.6 },
          public_statement: { veracityDelta: -4, nRatio: 0.4 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 5, nRatio: 0.39 },
          causal_policy: { veracityDelta: 0, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -5, nRatio: 0.27 }
        },
        baseVeracity: 77,
        baseClaimCount: 30,
        consensusBreakdown: { high: 14, moderate: 10, contested: 4, insufficient: 2 },
        sampleClaim: {
          domain: "europe_foreign",
          source: "official_program",
          claimType: "empirical_fact",
          quoteFr:
            "« Aujourd'hui, près de 80 % des achats d'équipements militaires réalisés par les États membres de l'Union européenne depuis 2022 ont été passés auprès de fournisseurs extérieurs à l'UE. »",
          quoteEn:
            "\"Today, nearly 80% of defense equipment procurement by European Union member states since 2022 has gone to suppliers outside the EU.\"",
          neutralPropFr:
            "Entre 2022 et 2024, environ 78 % à 80 % des acquisitions d'équipements de défense des États membres de l'UE ont été attribuées à des industriels non européens.",
          neutralPropEn:
            "Between 2022 and 2024, roughly 78% to 80% of EU member states' defense procurement contracts went to non-EU suppliers.",
          supportScore: 86,
          consensus: "high",
          tier: 2,
          citationLabel: "IRIS / Commission européenne (Rapport Draghi 2024) — 78 % d'achats hors UE (63 % États-Unis)",
          citationUrl: "https://commission.europa.eu/",
          isYoutube: false,
          timestampLabel: null
        }
      },

      {
        id: "roussel",
        maskedCode: "Candidat D",
        maskedLetter: "D",
        name: "Fabien Roussel",
        shortName: "F. Roussel",
        party: "Parti communiste français",
        partyShort: "PCF",
        status: "active",
        baseX: -0.66,
        baseY: -0.22,
        basePolling: 3.4,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, OpinionWay, Cluster17 · n ≈ 1 100 · ±1,2 pt · seuil ≥ 2 % atteint).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, OpinionWay, Cluster17 · n ≈ 1,100 · ±1.2 pts · meets ≥ 2% rule).",
        timelineData: [
          { x: -0.68, y: -0.19, pollingPct: 3.8, status: "active", claimMultiplier: 0.48 },
          { x: -0.67, y: -0.2, pollingPct: 3.6, status: "active", claimMultiplier: 0.62 },
          { x: -0.67, y: -0.21, pollingPct: 3.5, status: "active", claimMultiplier: 0.76 },
          { x: -0.66, y: -0.22, pollingPct: 3.3, status: "active", claimMultiplier: 0.88 },
          { x: -0.66, y: -0.22, pollingPct: 3.4, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.07, dy: 0.0, veracityDelta: -3, nRatio: 0.29 },
          budget_debt: { dx: -0.06, dy: -0.02, veracityDelta: -7, nRatio: 0.25 },
          energy_climate: { dx: 0.04, dy: -0.06, veracityDelta: 9, nRatio: 0.28 },
          immigration: { dx: 0.02, dy: -0.08, veracityDelta: 1, nRatio: 0.2 },
          security_justice: { dx: 0.03, dy: -0.1, veracityDelta: -2, nRatio: 0.22 },
          education: { dx: -0.04, dy: 0.04, veracityDelta: 7, nRatio: 0.23 },
          health: { dx: -0.05, dy: 0.03, veracityDelta: 6, nRatio: 0.24 },
          europe_foreign: { dx: -0.05, dy: -0.09, veracityDelta: -4, nRatio: 0.21 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.56 },
          public_statement: { veracityDelta: -5, nRatio: 0.44 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 7, nRatio: 0.37 },
          causal_policy: { veracityDelta: -2, nRatio: 0.35 },
          fiscal_legal_feasibility: { veracityDelta: -7, nRatio: 0.28 }
        },
        baseVeracity: 62,
        baseClaimCount: 26,
        consensusBreakdown: { high: 10, moderate: 9, contested: 5, insufficient: 2 },
        sampleClaim: {
          domain: "energy_climate",
          source: "public_statement",
          claimType: "empirical_fact",
          quoteFr:
            "« Le mix électrique français, fondé sur le nucléaire et l'hydraulique, émet en moyenne moins de 60 grammes de CO₂ par kilowattheure, soit cinq à six fois moins que nos grands voisins européens. »",
          quoteEn:
            "\"France's electricity mix, based on nuclear and hydro, averages under 60 grams of CO₂ per kilowatt-hour — five to six times less than our major European neighbors.\"",
          neutralPropFr:
            "L'intensité carbone moyenne de la production électrique française est inférieure à 60 g CO₂eq/kWh, nettement plus faible que la moyenne allemande ou italienne.",
          neutralPropEn:
            "France's average electricity carbon intensity is below 60 g CO₂eq/kWh, substantially lower than the German or Italian grids.",
          supportScore: 89,
          consensus: "high",
          tier: 2,
          citationLabel: "RTE (Bilan électrique) & ADEME Base Empreinte — ~32 à 55 g CO₂eq/kWh en France vs ~320–380 g en Allemagne",
          citationUrl: "https://www.rte-france.com/",
          isYoutube: true,
          timestampLabel: "09:44"
        }
      },

      {
        id: "attal",
        maskedCode: "Candidat E",
        maskedLetter: "E",
        name: "Gabriel Attal",
        shortName: "G. Attal",
        party: "Renaissance",
        partyShort: "RE",
        status: "active",
        baseX: 0.25,
        baseY: 0.28,
        basePolling: 10.6,
        pollNoteFr: "Moy. pondérée illustrative (Elabe, Ipsos, IFOP · n ≈ 1 500 · ±1,9 pt · hypothèse bloc central divisé).",
        pollNoteEn: "Illustrative recency-weighted avg (Elabe, Ipsos, IFOP · n ≈ 1,500 · ±1.9 pts · split-center hypothesis).",
        timelineData: [
          { x: 0.22, y: 0.31, pollingPct: 11.4, status: "active", claimMultiplier: 0.55 },
          { x: 0.23, y: 0.3, pollingPct: 11.1, status: "active", claimMultiplier: 0.69 },
          { x: 0.24, y: 0.29, pollingPct: 10.2, status: "active", claimMultiplier: 0.8 },
          { x: 0.25, y: 0.28, pollingPct: 10.8, status: "active", claimMultiplier: 0.91 },
          { x: 0.25, y: 0.28, pollingPct: 10.6, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.08, dy: 0.0, veracityDelta: 3, nRatio: 0.28 },
          budget_debt: { dx: 0.06, dy: -0.02, veracityDelta: -5, nRatio: 0.27 },
          energy_climate: { dx: 0.02, dy: 0.04, veracityDelta: 4, nRatio: 0.22 },
          immigration: { dx: 0.04, dy: -0.14, veracityDelta: -3, nRatio: 0.22 },
          security_justice: { dx: 0.04, dy: -0.16, veracityDelta: -4, nRatio: 0.24 },
          education: { dx: 0.02, dy: -0.09, veracityDelta: 2, nRatio: 0.3 },
          health: { dx: 0.03, dy: 0.03, veracityDelta: 5, nRatio: 0.21 },
          europe_foreign: { dx: 0.05, dy: 0.14, veracityDelta: 7, nRatio: 0.25 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.61 },
          public_statement: { veracityDelta: -5, nRatio: 0.39 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 6, nRatio: 0.38 },
          causal_policy: { veracityDelta: -2, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -5, nRatio: 0.28 }
        },
        baseVeracity: 72,
        baseClaimCount: 31,
        consensusBreakdown: { high: 13, moderate: 11, contested: 5, insufficient: 2 },
        sampleClaim: {
          domain: "education",
          source: "public_statement",
          claimType: "causal_policy",
          quoteFr:
            "« Généraliser les groupes de niveau au collège dès la 6e et la 5e fait progresser mécaniquement les élèves en difficulté sans pénaliser le reste de la classe. »",
          quoteEn:
            "\"Rolling out ability-grouped tracks in lower secondary school automatically improves struggling students' outcomes without penalizing the rest of the class.\"",
          neutralPropFr:
            "Le regroupement permanent par niveau scolaire au collège améliore de façon démontrée la progression des élèves les plus faibles sans creuser les inégalités scolaires.",
          neutralPropEn:
            "Permanent ability grouping in lower secondary school demonstrably lifts outcomes for struggling students without widening achievement gaps.",
          supportScore: 36,
          consensus: "high",
          tier: 1,
          citationLabel: "CNESCO & Méta-analyses OCDE / EEF — Effet neutre à négatif pour les élèves faibles en groupes fixes ; efficacité réservée aux petits groupes temporaires ciblés",
          citationUrl: "https://www.oecd.org/",
          isYoutube: true,
          timestampLabel: "18:05"
        }
      },

      {
        id: "philippe",
        maskedCode: "Candidat F",
        maskedLetter: "F",
        name: "Édouard Philippe",
        shortName: "É. Philippe",
        party: "Horizons",
        partyShort: "HOR",
        status: "active",
        baseX: 0.32,
        baseY: 0.21,
        basePolling: 18.4,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Ipsos, Elabe, Odoxa · n ≈ 1 500 · ±2,4 pts · scénario principal).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Ipsos, Elabe, Odoxa · n ≈ 1,500 · ±2.4 pts · baseline scenario).",
        timelineData: [
          { x: 0.31, y: 0.24, pollingPct: 19.6, status: "active", claimMultiplier: 0.56 },
          { x: 0.31, y: 0.23, pollingPct: 19.1, status: "active", claimMultiplier: 0.7 },
          { x: 0.32, y: 0.22, pollingPct: 18.8, status: "active", claimMultiplier: 0.81 },
          { x: 0.32, y: 0.21, pollingPct: 18.2, status: "active", claimMultiplier: 0.92 },
          { x: 0.32, y: 0.21, pollingPct: 18.4, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.08, dy: 0.0, veracityDelta: 2, nRatio: 0.3 },
          budget_debt: { dx: 0.1, dy: -0.02, veracityDelta: 5, nRatio: 0.32 },
          energy_climate: { dx: 0.03, dy: 0.01, veracityDelta: 3, nRatio: 0.22 },
          immigration: { dx: 0.04, dy: -0.14, veracityDelta: -3, nRatio: 0.23 },
          security_justice: { dx: 0.05, dy: -0.13, veracityDelta: -2, nRatio: 0.23 },
          education: { dx: 0.02, dy: 0.02, veracityDelta: 3, nRatio: 0.21 },
          health: { dx: 0.04, dy: 0.01, veracityDelta: 1, nRatio: 0.22 },
          europe_foreign: { dx: 0.06, dy: 0.12, veracityDelta: 5, nRatio: 0.26 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 3, nRatio: 0.64 },
          public_statement: { veracityDelta: -4, nRatio: 0.36 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 4, nRatio: 0.41 },
          causal_policy: { veracityDelta: -1, nRatio: 0.32 },
          fiscal_legal_feasibility: { veracityDelta: -2, nRatio: 0.27 }
        },
        baseVeracity: 80,
        baseClaimCount: 33,
        consensusBreakdown: { high: 16, moderate: 11, contested: 4, insufficient: 2 },
        sampleClaim: {
          domain: "budget_debt",
          source: "official_program",
          claimType: "empirical_fact",
          quoteFr:
            "« La charge d'intérêts de la dette publique française dépassera 65 milliards d'euros par an d'ici 2027, devenant l'un des tout premiers postes budgétaires de l'État. »",
          quoteEn:
            "\"Interest payments on France's public debt will exceed €65 billion per year by 2027, becoming one of the state's single largest budget items.\"",
          neutralPropFr:
            "Selon les projections officielles, la charge annuelle d'intérêts de la dette publique française dépassera 65 Md€ à l'horizon 2027.",
          neutralPropEn:
            "Under official fiscal projections, annual interest service on France's public debt will surpass €65B by 2027.",
          supportScore: 88,
          consensus: "high",
          tier: 2,
          citationLabel: "Cour des comptes & Haut Conseil des finances publiques (HCFP) — Trajectoire charge de la dette 2025–2027 (~66–72 Md€)",
          citationUrl: "https://www.ccomptes.fr/",
          isYoutube: false,
          timestampLabel: null
        }
      },

      {
        id: "wauquiez",
        maskedCode: "Candidat G",
        maskedLetter: "G",
        name: "Laurent Wauquiez",
        shortName: "L. Wauquiez",
        party: "Les Républicains",
        partyShort: "LR",
        status: "active",
        baseX: 0.54,
        baseY: -0.5,
        basePolling: 6.0,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, OpinionWay, Elabe · n ≈ 1 300 · ±1,5 pt · hypothèse droite LR).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, OpinionWay, Elabe · n ≈ 1,300 · ±1.5 pts · LR right hypothesis).",
        timelineData: [
          { x: 0.56, y: -0.47, pollingPct: 6.8, status: "active", claimMultiplier: 0.51 },
          { x: 0.55, y: -0.48, pollingPct: 6.5, status: "active", claimMultiplier: 0.66 },
          { x: 0.55, y: -0.49, pollingPct: 6.2, status: "active", claimMultiplier: 0.78 },
          { x: 0.54, y: -0.5, pollingPct: 5.9, status: "active", claimMultiplier: 0.9 },
          { x: 0.54, y: -0.5, pollingPct: 6.0, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.08, dy: 0.02, veracityDelta: 4, nRatio: 0.28 },
          budget_debt: { dx: 0.09, dy: 0.0, veracityDelta: 3, nRatio: 0.27 },
          energy_climate: { dx: 0.04, dy: -0.05, veracityDelta: -4, nRatio: 0.21 },
          immigration: { dx: 0.02, dy: -0.14, veracityDelta: -7, nRatio: 0.28 },
          security_justice: { dx: 0.03, dy: -0.12, veracityDelta: -5, nRatio: 0.26 },
          education: { dx: 0.04, dy: -0.06, veracityDelta: 5, nRatio: 0.21 },
          health: { dx: 0.05, dy: 0.0, veracityDelta: 4, nRatio: 0.2 },
          europe_foreign: { dx: 0.04, dy: -0.04, veracityDelta: 2, nRatio: 0.22 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 5, nRatio: 0.57 },
          public_statement: { veracityDelta: -6, nRatio: 0.43 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 5, nRatio: 0.36 },
          causal_policy: { veracityDelta: -3, nRatio: 0.35 },
          fiscal_legal_feasibility: { veracityDelta: -4, nRatio: 0.29 }
        },
        baseVeracity: 63,
        baseClaimCount: 28,
        consensusBreakdown: { high: 11, moderate: 9, contested: 6, insufficient: 2 },
        sampleClaim: {
          domain: "budget_debt",
          source: "official_program",
          claimType: "fiscal_legal_feasibility",
          quoteFr:
            "« La suppression des agences publiques redondantes et le non-remplacement d'un fonctionnaire sur deux permettraient d'économiser 25 milliards d'euros sur le quinquennat. »",
          quoteEn:
            "\"Eliminating redundant public agencies and not replacing one in two retiring civil servants would save €25 billion over a five-year term.\"",
          neutralPropFr:
            "La fusion d'opérateurs de l'État et le non-remplacement d'un départ en retraite sur deux dans la fonction publique d'État dégageraient 25 Md€ d'économies nettes cumulées en cinq ans.",
          neutralPropEn:
            "Consolidating state agencies and replacing only one in two retiring civil servants would yield €25B in cumulative net savings over five years.",
          supportScore: 54,
          consensus: "moderate",
          tier: 2,
          citationLabel: "Cour des comptes & Inspection générale des finances — Économies réalistes estimées à 10–16 Md€ nets après coûts de transition et besoins régaliens",
          citationUrl: "https://www.ccomptes.fr/",
          isYoutube: false,
          timestampLabel: null
        }
      },

      {
        id: "retailleau",
        maskedCode: "Candidat H",
        maskedLetter: "H",
        name: "Bruno Retailleau",
        shortName: "B. Retailleau",
        party: "Les Républicains",
        partyShort: "LR",
        status: "active",
        baseX: 0.61,
        baseY: -0.57,
        basePolling: 8.5,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Ipsos, Elabe, Harris · n ≈ 1 500 · ±1,7 pt · scénario droite conservatrice).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Ipsos, Elabe, Harris · n ≈ 1,500 · ±1.7 pts · conservative-right scenario).",
        timelineData: [
          { x: 0.59, y: -0.54, pollingPct: 6.9, status: "active", claimMultiplier: 0.52 },
          { x: 0.6, y: -0.55, pollingPct: 7.4, status: "active", claimMultiplier: 0.67 },
          { x: 0.6, y: -0.56, pollingPct: 8.1, status: "active", claimMultiplier: 0.79 },
          { x: 0.61, y: -0.57, pollingPct: 8.4, status: "active", claimMultiplier: 0.91 },
          { x: 0.61, y: -0.57, pollingPct: 8.5, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.08, dy: 0.03, veracityDelta: 6, nRatio: 0.27 },
          budget_debt: { dx: 0.1, dy: 0.01, veracityDelta: 7, nRatio: 0.28 },
          energy_climate: { dx: 0.04, dy: -0.04, veracityDelta: 2, nRatio: 0.2 },
          immigration: { dx: 0.02, dy: -0.14, veracityDelta: -6, nRatio: 0.31 },
          security_justice: { dx: 0.02, dy: -0.13, veracityDelta: -5, nRatio: 0.3 },
          education: { dx: 0.03, dy: -0.08, veracityDelta: 4, nRatio: 0.2 },
          health: { dx: 0.04, dy: -0.02, veracityDelta: 3, nRatio: 0.19 },
          europe_foreign: { dx: 0.03, dy: -0.06, veracityDelta: 1, nRatio: 0.22 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.59 },
          public_statement: { veracityDelta: -5, nRatio: 0.41 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 6, nRatio: 0.39 },
          causal_policy: { veracityDelta: -3, nRatio: 0.33 },
          fiscal_legal_feasibility: { veracityDelta: -4, nRatio: 0.28 }
        },
        baseVeracity: 73,
        baseClaimCount: 29,
        consensusBreakdown: { high: 13, moderate: 10, contested: 4, insufficient: 2 },
        sampleClaim: {
          domain: "security_justice",
          source: "public_statement",
          claimType: "empirical_fact",
          quoteFr:
            "« Le taux de surpopulation carcérale dans les maisons d'arrêt françaises dépasse désormais 150 %, avec plus de 78 000 détenus pour environ 62 000 places opérationnelles. »",
          quoteEn:
            "\"Overcrowding in French remand prisons now exceeds 150%, with over 78,000 inmates for roughly 62,000 operational places.\"",
          neutralPropFr:
            "La densité carcérale moyenne dans les maisons d'arrêt françaises dépasse 150 %, avec plus de 78 000 personnes écrouées pour environ 62 000 places opérationnelles.",
          neutralPropEn:
            "Average occupancy in French remand prisons exceeds 150%, with over 78,000 detainees for roughly 62,000 operational beds.",
          supportScore: 91,
          consensus: "high",
          tier: 2,
          citationLabel: "Ministère de la Justice (Statistiques mensuelles population écrouée) & Contrôleur général des lieux de privation de liberté",
          citationUrl: "https://www.justice.gouv.fr/",
          isYoutube: true,
          timestampLabel: "11:27"
        }
      },

      {
        id: "lepen",
        maskedCode: "Candidat I",
        maskedLetter: "I",
        name: "Marine Le Pen",
        shortName: "M. Le Pen",
        party: "Rassemblement national",
        partyShort: "RN",
        status: "active",
        baseX: -0.14,
        baseY: -0.74,
        basePolling: 31.5,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Ipsos, Elabe, OpinionWay · n ≈ 1 500 · ±2,6 pts · inclut note d'hypothèse alternative J. Bardella).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Ipsos, Elabe, OpinionWay · n ≈ 1,500 · ±2.6 pts · notes alternative J. Bardella hypothesis).",
        timelineData: [
          { x: -0.16, y: -0.76, pollingPct: 33.2, status: "active", claimMultiplier: 0.56 },
          { x: -0.15, y: -0.75, pollingPct: 32.6, status: "active", claimMultiplier: 0.69 },
          { x: -0.15, y: -0.75, pollingPct: 32.0, status: "active", claimMultiplier: 0.81 },
          { x: -0.14, y: -0.74, pollingPct: 31.8, status: "active", claimMultiplier: 0.92 },
          { x: -0.14, y: -0.74, pollingPct: 31.5, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.08, dy: 0.04, veracityDelta: -4, nRatio: 0.29 },
          budget_debt: { dx: -0.04, dy: 0.02, veracityDelta: -9, nRatio: 0.28 },
          energy_climate: { dx: 0.08, dy: -0.04, veracityDelta: -6, nRatio: 0.23 },
          immigration: { dx: 0.04, dy: -0.12, veracityDelta: -5, nRatio: 0.34 },
          security_justice: { dx: 0.05, dy: -0.1, veracityDelta: 4, nRatio: 0.29 },
          education: { dx: 0.02, dy: -0.08, veracityDelta: 6, nRatio: 0.2 },
          health: { dx: -0.06, dy: 0.02, veracityDelta: 7, nRatio: 0.21 },
          europe_foreign: { dx: -0.03, dy: -0.11, veracityDelta: -8, nRatio: 0.27 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 5, nRatio: 0.56 },
          public_statement: { veracityDelta: -6, nRatio: 0.44 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 8, nRatio: 0.37 },
          causal_policy: { veracityDelta: -4, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -10, nRatio: 0.29 }
        },
        baseVeracity: 50,
        baseClaimCount: 34,
        consensusBreakdown: { high: 12, moderate: 11, contested: 8, insufficient: 3 },
        sampleClaim: {
          domain: "immigration",
          source: "public_statement",
          claimType: "causal_policy",
          quoteFr:
            "« Réserver les prestations sociales non contributives aux seuls citoyens français permettrait de dégager immédiatement 16 milliards d'euros d'économies annuelles. »",
          quoteEn:
            "\"Restricting non-contributory social benefits exclusively to French citizens would immediately yield €16 billion in annual budget savings.\"",
          neutralPropFr:
            "La restriction des prestations sociales non contributives aux seuls ressortissants français générerait immédiatement 16 Md€ d'économies budgétaires annuelles.",
          neutralPropEn:
            "Restricting non-contributory social benefits solely to French nationals would immediately save €16B per year in public spending.",
          supportScore: 28,
          consensus: "high",
          tier: 2,
          citationLabel: "DREES, CEPII & Institut Montaigne — Coût réel des prestations non contributives aux étrangers hors UE estimé à ~3–4,5 Md€ (obstacles constitutionnels en sus)",
          citationUrl: "https://drees.solidarites-sante.gouv.fr/",
          isYoutube: true,
          timestampLabel: "31:12"
        }
      },

      {
        id: "zemmour",
        maskedCode: "Candidat J",
        maskedLetter: "J",
        name: "Éric Zemmour",
        shortName: "É. Zemmour",
        party: "Reconquête!",
        partyShort: "REC",
        status: "active",
        baseX: 0.66,
        baseY: -0.82,
        basePolling: 4.5,
        pollNoteFr: "Moy. pondérée illustrative (IFOP, Cluster17, OpinionWay · n ≈ 1 200 · ±1,3 pt · seuil ≥ 2 % atteint).",
        pollNoteEn: "Illustrative recency-weighted avg (IFOP, Cluster17, OpinionWay · n ≈ 1,200 · ±1.3 pts · meets ≥ 2% rule).",
        timelineData: [
          { x: 0.68, y: -0.84, pollingPct: 5.1, status: "active", claimMultiplier: 0.49 },
          { x: 0.67, y: -0.83, pollingPct: 4.8, status: "active", claimMultiplier: 0.63 },
          { x: 0.67, y: -0.83, pollingPct: 4.7, status: "active", claimMultiplier: 0.75 },
          { x: 0.66, y: -0.82, pollingPct: 4.4, status: "active", claimMultiplier: 0.89 },
          { x: 0.66, y: -0.82, pollingPct: 4.5, status: "active", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.1, dy: 0.06, veracityDelta: 9, nRatio: 0.25 },
          budget_debt: { dx: 0.08, dy: 0.04, veracityDelta: 6, nRatio: 0.24 },
          energy_climate: { dx: 0.05, dy: -0.02, veracityDelta: -7, nRatio: 0.21 },
          immigration: { dx: 0.0, dy: -0.08, veracityDelta: -8, nRatio: 0.35 },
          security_justice: { dx: 0.02, dy: -0.06, veracityDelta: -4, nRatio: 0.29 },
          education: { dx: 0.03, dy: -0.05, veracityDelta: 5, nRatio: 0.22 },
          health: { dx: 0.06, dy: 0.02, veracityDelta: 4, nRatio: 0.18 },
          europe_foreign: { dx: 0.04, dy: -0.07, veracityDelta: -5, nRatio: 0.23 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 6, nRatio: 0.52 },
          public_statement: { veracityDelta: -6, nRatio: 0.48 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 4, nRatio: 0.38 },
          causal_policy: { veracityDelta: -4, nRatio: 0.35 },
          fiscal_legal_feasibility: { veracityDelta: -6, nRatio: 0.27 }
        },
        baseVeracity: 42,
        baseClaimCount: 27,
        consensusBreakdown: { high: 11, moderate: 8, contested: 6, insufficient: 2 },
        sampleClaim: {
          domain: "immigration",
          source: "public_statement",
          claimType: "empirical_fact",
          quoteFr:
            "« L'immigration représente un coût budgétaire net massif de plusieurs dizaines de milliards d'euros chaque année pour les finances publiques françaises. »",
          quoteEn:
            "\"Immigration represents a massive net fiscal cost of tens of billions of euros every year for French public finances.\"",
          neutralPropFr:
            "La contribution budgétaire nette annuelle de l'immigration aux finances publiques françaises se traduit par un déficit net de plusieurs dizaines de milliards d'euros.",
          neutralPropEn:
            "The annual net fiscal impact of immigration on French public finances is a net deficit of tens of billions of euros.",
          supportScore: 22,
          consensus: "moderate",
          tier: 2,
          citationLabel: "OCDE (International Migration Outlook) & CEPII / Chojnicki et al. — Effet fiscal net proche de zéro (−0,5 % à +0,2 % du PIB selon la conjoncture et la méthode)",
          citationUrl: "https://www.cepii.fr/",
          isYoutube: true,
          timestampLabel: "42:09"
        }
      },

      {
        id: "ruffin",
        maskedCode: "Candidat K",
        maskedLetter: "K",
        name: "François Ruffin",
        shortName: "F. Ruffin",
        party: "Debout!",
        partyShort: "DEB",
        status: "below_threshold",
        baseX: -0.68,
        baseY: 0.29,
        basePolling: 1.8,
        pollNoteFr: "Archivé (< 2 % sur fenêtre glissante 90 j · dernier agrégat illustratif IFOP / Cluster17 · n ≈ 1 100).",
        pollNoteEn: "Archived (< 2% over rolling 90-day window · latest illustrative IFOP / Cluster17 aggregate · n ≈ 1,100).",
        timelineData: [
          { x: -0.7, y: 0.27, pollingPct: 2.9, status: "active", claimMultiplier: 0.54 },
          { x: -0.69, y: 0.28, pollingPct: 2.4, status: "active", claimMultiplier: 0.68 },
          { x: -0.69, y: 0.28, pollingPct: 1.9, status: "below_threshold", claimMultiplier: 0.8 },
          { x: -0.68, y: 0.29, pollingPct: 1.7, status: "below_threshold", claimMultiplier: 0.91 },
          { x: -0.68, y: 0.29, pollingPct: 1.8, status: "below_threshold", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: -0.06, dy: -0.02, veracityDelta: 3, nRatio: 0.32 },
          budget_debt: { dx: -0.04, dy: 0.0, veracityDelta: -4, nRatio: 0.23 },
          energy_climate: { dx: -0.03, dy: 0.06, veracityDelta: 5, nRatio: 0.24 },
          immigration: { dx: 0.02, dy: -0.04, veracityDelta: 2, nRatio: 0.19 },
          security_justice: { dx: 0.01, dy: -0.03, veracityDelta: 1, nRatio: 0.19 },
          education: { dx: -0.04, dy: 0.04, veracityDelta: 7, nRatio: 0.23 },
          health: { dx: -0.05, dy: 0.04, veracityDelta: 8, nRatio: 0.27 },
          europe_foreign: { dx: -0.06, dy: -0.08, veracityDelta: -5, nRatio: 0.22 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 4, nRatio: 0.55 },
          public_statement: { veracityDelta: -4, nRatio: 0.45 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 7, nRatio: 0.4 },
          causal_policy: { veracityDelta: -2, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -6, nRatio: 0.26 }
        },
        baseVeracity: 65,
        baseClaimCount: 25,
        consensusBreakdown: { high: 10, moderate: 9, contested: 4, insufficient: 2 },
        sampleClaim: {
          domain: "economy_tax",
          source: "official_program",
          claimType: "empirical_fact",
          quoteFr:
            "« En France, la part de l'industrie manufacturière dans le PIB est passée d'environ 16 % en 2000 à près de 10 % aujourd'hui, bien en deçà de la moyenne de la zone euro. »",
          quoteEn:
            "\"In France, manufacturing's share of GDP fell from around 16% in 2000 to nearly 10% today, well below the eurozone average.\"",
          neutralPropFr:
            "La part de la valeur ajoutée manufacturière dans le PIB français a reculé d'environ 15–16 % en 2000 à environ 10–11 % au milieu des années 2020, sous la moyenne de la zone euro.",
          neutralPropEn:
            "Manufacturing value added as a share of French GDP declined from ~15–16% in 2000 to ~10–11% in the mid-2020s, below the eurozone average.",
          supportScore: 87,
          consensus: "high",
          tier: 2,
          citationLabel: "INSEE (Comptes nationaux) & Eurostat — Part de l'industrie manufacturière dans la valeur ajoutée brute (~10,3 % FR vs ~15,8 % zone euro)",
          citationUrl: "https://www.insee.fr/",
          isYoutube: false,
          timestampLabel: null
        }
      },

      {
        id: "villepin",
        maskedCode: "Candidat L",
        maskedLetter: "L",
        name: "Dominique de Villepin",
        shortName: "D. de Villepin",
        party: "La France humaniste",
        partyShort: "LFH",
        status: "withdrawn",
        baseX: 0.06,
        baseY: 0.16,
        basePolling: 2.2,
        pollNoteFr: "Retiré (T4 2026) · dernier agrégat illustratif avant retrait (Ipsos, Elabe · n ≈ 1 200 · ±1,1 pt).",
        pollNoteEn: "Withdrawn (2026 Q4) · last illustrative aggregate prior to withdrawal (Ipsos, Elabe · n ≈ 1,200 · ±1.1 pts).",
        timelineData: [
          { x: 0.08, y: 0.14, pollingPct: 2.8, status: "active", claimMultiplier: 0.58 },
          { x: 0.07, y: 0.15, pollingPct: 3.1, status: "active", claimMultiplier: 0.74 },
          { x: 0.06, y: 0.16, pollingPct: 2.6, status: "active", claimMultiplier: 0.88 },
          { x: 0.06, y: 0.16, pollingPct: 2.2, status: "withdrawn", claimMultiplier: 0.96 },
          { x: 0.06, y: 0.16, pollingPct: 2.2, status: "withdrawn", claimMultiplier: 1.0 }
        ],
        domainModifiers: {
          all: { dx: 0, dy: 0, veracityDelta: 0, nRatio: 1.0 },
          economy_tax: { dx: 0.03, dy: 0.0, veracityDelta: 2, nRatio: 0.24 },
          budget_debt: { dx: 0.06, dy: -0.02, veracityDelta: 4, nRatio: 0.24 },
          energy_climate: { dx: -0.02, dy: 0.04, veracityDelta: 3, nRatio: 0.2 },
          immigration: { dx: 0.02, dy: -0.05, veracityDelta: 1, nRatio: 0.22 },
          security_justice: { dx: 0.03, dy: -0.07, veracityDelta: 0, nRatio: 0.21 },
          education: { dx: -0.01, dy: 0.03, veracityDelta: 4, nRatio: 0.2 },
          health: { dx: -0.02, dy: 0.02, veracityDelta: 3, nRatio: 0.19 },
          europe_foreign: { dx: -0.04, dy: 0.08, veracityDelta: 6, nRatio: 0.34 }
        },
        sourceModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          official_program: { veracityDelta: 3, nRatio: 0.54 },
          public_statement: { veracityDelta: -3, nRatio: 0.46 }
        },
        claimTypeModifiers: {
          all: { veracityDelta: 0, nRatio: 1.0 },
          empirical_fact: { veracityDelta: 5, nRatio: 0.42 },
          causal_policy: { veracityDelta: -1, nRatio: 0.34 },
          fiscal_legal_feasibility: { veracityDelta: -4, nRatio: 0.24 }
        },
        baseVeracity: 74,
        baseClaimCount: 24,
        consensusBreakdown: { high: 11, moderate: 8, contested: 3, insufficient: 2 },
        sampleClaim: {
          domain: "europe_foreign",
          source: "public_statement",
          claimType: "empirical_fact",
          quoteFr:
            "« La part des pays du G7 dans le PIB mondial en parité de pouvoir d'achat est passée de plus de 45 % au début des années 1990 à moins de 30 % aujourd'hui. »",
          quoteEn:
            "\"The G7's share of global GDP in purchasing-power-parity terms has fallen from over 45% in the early 1990s to under 30% today.\"",
          neutralPropFr:
            "La part du G7 dans le PIB mondial mesuré en parité de pouvoir d'achat a reculé d'environ 45 % en 1992 à environ 29 % au milieu des années 2020.",
          neutralPropEn:
            "The G7's share of world GDP measured in PPP terms declined from roughly 45% in 1992 to roughly 29% in the mid-2020s.",
          supportScore: 90,
          consensus: "high",
          tier: 3,
          citationLabel: "FMI (World Economic Outlook Database) — Part du G7 dans le PIB mondial (PPA) : ~45,6 % (1992) → ~29,3 % (2025)",
          citationUrl: "https://www.imf.org/",
          isYoutube: true,
          timestampLabel: "15:51"
        }
      }
    ],

    ui: {
      fr: {
        brand: "France 2027 — Bas les masques",
        subtitle: "Boussole politique & vérification scientifique aveugle",
        mission:
          "Évaluer la validité empirique des programmes et déclarations présidentielles face à la littérature scientifique évaluée par les pairs et aux institutions statistiques indépendantes — sans biais partisan.",
        illustrativeBadge: "Prototype Phase 0 · Données illustratives",
        illustrativeShort: "Données illustratives (Phase 0)",
        pollLawNotice:
          "Données illustratives (Phase 0). En Phase 1, les intentions de vote proviendront uniquement d'instituts agréés par la Commission des sondages (loi du 19 juillet 1977).",
        howToRead: "Survoler un portrait · Cliquer pour inspecter un exemple de vérification",
        modeMasque: "Mode Masqué",
        modeMasqueOn: "Mode Masqué actif",
        modeMasqueOff: "Mode Masqué inactif",
        basLesMasques: "Bas les masques !",
        maskAction: "Activer le Mode Masqué",
        unmaskAction: "Bas les masques !",
        maskedBannerTitle: "Protocole d'inspection aveugle actif",
        maskedBannerDesc:
          "Portraits, noms et partis sont masqués (Candidat A–L). Évaluez les scores de véracité et les positions scientifiques sans biais d'étiquette, puis révélez les identités.",
        maskedIdentity: "Identité masquée",
        maskedParty: "Parti masqué (Mode Masqué)",
        blindProtocolActive: "PROTOCOLE AVEUGLE ACTIF",
        filtersTitle: "Filtres d'analyse",
        domainLabel: "Domaine",
        sourceLabel: "Source",
        claimTypeLabel: "Type d'affirmation",
        timelineLabel: "Chronologie",
        showArchivedLabel: "Afficher archivés / retirés",
        resetFilters: "Réinitialiser",
        candidatesShown: "candidats affichés",
        activeCandidates: "Actifs",
        archivedCandidates: "Archivés",
        hoverHint: "Survolez un portrait pour lire la véracité et les sondages",
        clickHint: "Cliquer pour inspecter un exemple d'affirmation",
        axisInfoHint: "Cliquer ou survoler pour la définition méthodologique",
        exactCoordLabel: "Coordonnée exacte",
        nudgeHint: "Point d'ancrage = coordonnée exacte (anti-chevauchement)",
        coordinatesLabel: "Coordonnées",
        legendTitle: "Clé de lecture",
        legendSize: "Taille = intention de vote (échelle √)",
        legendRing: "Anneau = axe économique (gauche → droite)",
        legendArchived: "Pointillé = retiré ou sous le seuil 2 %",
        legendAnchor: "Point + trait = ancrage exact d'un groupe proche",
        veracityLabel: "Véracité pondérée",
        veracityShort: "Véracité",
        pollingLabel: "Intention de vote",
        pollingShort: "Sondages",
        claimsCountLabel: "Affirmations vérifiées",
        claimsUnit: "affirmations",
        supportTierLabel: "Niveau d'étayage",
        consensusLabel: "Consensus scientifique",
        consensusHigh: "Fort",
        consensusModerate: "Modéré",
        consensusContested: "Débattu",
        consensusInsufficient: "Insuff.",
        statusActive: "Actif",
        statusBelowThreshold: "Sous le seuil (< 2 %)",
        statusWithdrawn: "Retiré",
        pollHypothesisLabel: "Note sondages (loi 1977)",
        inspectClaimCta: "Inspecter un exemple d'affirmation →",
        sampleClaimTitle: "Exemple de fiche scientifique (Aperçu Phase 0)",
        verbatimQuoteLabel: "Citation source",
        neutralPropositionLabel: "Proposition neutre (évaluée à l'aveugle)",
        evidenceTierLabel: "Niveau de preuve",
        supportScoreLabel: "Soutien empirique",
        sourceLabelShort: "Origine",
        citationLabel: "Référence scientifique / institutionnelle",
        youtubeTimestampLabel: "Extrait TV / YouTube vérifié",
        closeLabel: "Fermer",
        maskedQuoteNotice: "Identité du candidat masquée pendant l'examen aveugle.",
        galleryLabel: "Galerie Phase 0",
        langFr: "FR",
        langEn: "EN",
        tierPrefix: "Niveau",
        noQuadrantNote: "Aucun quadrant n'est étiqueté idéologiquement (D21)."
      },
      en: {
        brand: "France 2027 — Masks Off",
        subtitle: "Political Compass & Blinded Scientific Fact-Checking",
        mission:
          "Evaluate the empirical validity of presidential platforms and public claims against peer-reviewed scientific literature and independent statistical institutions — minimizing partisan framing.",
        illustrativeBadge: "Phase 0 Prototype · Illustrative Data",
        illustrativeShort: "Illustrative Data (Phase 0)",
        pollLawNotice:
          "Illustrative prototype data (Phase 0). In Phase 1, voting intentions will ingest exclusively Commission des sondages–certified pollsters (French Law of 19 July 1977).",
        howToRead: "Hover a portrait · Click to inspect a sample verification",
        modeMasque: "Masked Mode",
        modeMasqueOn: "Masked Mode Active",
        modeMasqueOff: "Masked Mode Off",
        basLesMasques: "Masks Off!",
        maskAction: "Enable Masked Mode",
        unmaskAction: "Masks Off!",
        maskedBannerTitle: "Blind Scientific Inspection Active",
        maskedBannerDesc:
          "Portraits, names, and parties are concealed (Candidate A–L). Inspect veracity scores and policy coordinates without label bias, then unmask all candidates.",
        maskedIdentity: "Masked Identity",
        maskedParty: "Party concealed (Masked Mode)",
        blindProtocolActive: "BLIND PROTOCOL ACTIVE",
        filtersTitle: "Analytical Lenses",
        domainLabel: "Policy Domain",
        sourceLabel: "Claim Source",
        claimTypeLabel: "Claim Type",
        timelineLabel: "Campaign Wave",
        showArchivedLabel: "Show archived / withdrawn",
        resetFilters: "Reset",
        candidatesShown: "candidates shown",
        activeCandidates: "Active",
        archivedCandidates: "Archived",
        hoverHint: "Hover any portrait to inspect veracity and polling",
        clickHint: "Click to inspect a sample verified claim",
        axisInfoHint: "Hover or click for methodological definition",
        exactCoordLabel: "Exact coordinate",
        nudgeHint: "Anchor dot = exact coordinate (collision offset)",
        coordinatesLabel: "Coordinates",
        legendTitle: "How to Read",
        legendSize: "Size = voting intention (√ scale)",
        legendRing: "Ring = economic axis (left → right)",
        legendArchived: "Dashed = withdrawn or < 2% threshold",
        legendAnchor: "Dot + tether = exact anchor for close clusters",
        veracityLabel: "Weighted Veracity",
        veracityShort: "Veracity",
        pollingLabel: "Polling Average",
        pollingShort: "Polling",
        claimsCountLabel: "Verified Claims",
        claimsUnit: "claims",
        supportTierLabel: "Empirical Support",
        consensusLabel: "Scientific Consensus",
        consensusHigh: "High",
        consensusModerate: "Mod.",
        consensusContested: "Contested",
        consensusInsufficient: "Insuff.",
        statusActive: "Active",
        statusBelowThreshold: "Below Threshold (< 2%)",
        statusWithdrawn: "Withdrawn",
        pollHypothesisLabel: "Polling note (1977 Law)",
        inspectClaimCta: "Inspect sample claim dossier →",
        sampleClaimTitle: "Sample Scientific Claim (Phase 0 Preview)",
        verbatimQuoteLabel: "Source Quote",
        neutralPropositionLabel: "Neutral Proposition (Evaluated Blind)",
        evidenceTierLabel: "Evidence Tier",
        supportScoreLabel: "Empirical Support",
        sourceLabelShort: "Source",
        citationLabel: "Scientific / Institutional Citation",
        youtubeTimestampLabel: "Verified TV / YouTube Clip",
        closeLabel: "Close",
        maskedQuoteNotice: "Candidate identity concealed during blind inspection.",
        galleryLabel: "Phase 0 Gallery",
        langFr: "FR",
        langEn: "EN",
        tierPrefix: "Tier",
        noQuadrantNote: "No loaded ideological quadrant labels (D21)."
      }
    }
  };

  global.FE_DATA = FE_DATA;
})(window);
