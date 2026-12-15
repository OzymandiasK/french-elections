/* ==========================================================================
 * France 2027 — Bas les masques (french-elections) · v2 Shared Editorial Data
 * Mineral-pigment spectrum, NYT-style on-canvas annotations, human journalistic
 * FR/EN copy (Imprimerie nationale micro-typography), and enriched candidate helper.
 * Attaches globally to window.FE_V2_DATA (works over both http:// and file://)
 * ========================================================================== */
(function (global) {
  "use strict";

  var NNBSP = "\u202F";

  // Calibrated desaturated fine-press left-to-right pigment scale (x in [-1, +1])
  var MINERAL_STOPS = [
    { pos: -1.0, rgb: [154, 52, 52] },   // #9A3434 bordeaux
    { pos: -0.45, rgb: [181, 103, 74] }, // #B5674A terracotta
    { pos: 0.0, rgb: [123, 114, 99] },   // #7B7263 warm ochre-slate
    { pos: 0.45, rgb: [61, 106, 115] },  // #3D6A73 muted slate-teal
    { pos: 1.0, rgb: [30, 75, 122] }     // #1E4B7A deep Prussian blue
  ];

  var INITIALS_MAP = {
    melenchon: "JLM",
    tondelier: "MT",
    glucksmann: "RG",
    roussel: "FR",
    attal: "GA",
    philippe: "ÉP",
    wauquiez: "LW",
    retailleau: "BR",
    lepen: "MLP",
    zemmour: "ÉZ",
    ruffin: "FR",
    villepin: "DV"
  };

  function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
  }

  function toHexByte(n) {
    var h = clamp(Math.round(n), 0, 255).toString(16);
    return h.length === 1 ? "0" + h : h;
  }

  function mineralSpectrum(x) {
    var val = clamp(Number(x) || 0, -1, 1);
    for (var i = 0; i < MINERAL_STOPS.length - 1; i++) {
      var a = MINERAL_STOPS[i];
      var b = MINERAL_STOPS[i + 1];
      if (val >= a.pos && val <= b.pos) {
        var span = b.pos - a.pos || 1;
        var t = (val - a.pos) / span;
        var r = a.rgb[0] + (b.rgb[0] - a.rgb[0]) * t;
        var g = a.rgb[1] + (b.rgb[1] - a.rgb[1]) * t;
        var bl = a.rgb[2] + (b.rgb[2] - a.rgb[2]) * t;
        return "#" + toHexByte(r) + toHexByte(g) + toHexByte(bl);
      }
    }
    var last = MINERAL_STOPS[MINERAL_STOPS.length - 1].rgb;
    return "#" + toHexByte(last[0]) + toHexByte(last[1]) + toHexByte(last[2]);
  }

  function formatVeracity(score, lang) {
    var s = Math.round(Number(score) || 0);
    return lang === "en" ? s + "%" : s + NNBSP + "%";
  }

  function formatPolling(pct, lang) {
    var n = Number(pct) || 0;
    var fixed = n.toFixed(1);
    if (lang === "en") {
      return fixed + "%";
    }
    return fixed.replace(".", ",") + NNBSP + "%";
  }

  function formatCoord(val, lang) {
    var n = Number(val) || 0;
    var abs = Math.abs(n).toFixed(2);
    var sign = n < -0.004 ? "\u2212" : n > 0.004 ? "+" : "";
    return sign + (lang === "en" ? abs : abs.replace(".", ","));
  }

  function deriveInitials(name) {
    var parts = String(name || "")
      .trim()
      .split(/[\s-]+/)
      .filter(Boolean);
    if (!parts.length) return "?";
    return parts
      .slice(0, 3)
      .map(function (p) {
        return p.charAt(0).toUpperCase();
      })
      .join("");
  }

  // Calm NYT-style direct on-canvas annotations for default 2027-Q1 all-domains view.
  // Coordinates (x, y) are in normalized compass space [-1, +1];
  // offsets (dx, dy) are screen-space pixel vectors (negative dy = upward).
  // Deliberately free of candidate/party names so they never leak identity in Mode Masqué.
  var ANNOTATIONS = {
    fr: [
      {
        id: "gauche-ecart",
        x: -0.55,
        y: 0.56,
        dx: 112,
        dy: -38,
        text: "Des gauches aux trajectoires distinctes",
        subtext: "Plus de 25 points d’écart de véracité selon les programmes et déclarations"
      },
      {
        id: "bloc-central",
        x: 0.29,
        y: 0.24,
        dx: 86,
        dy: -66,
        text: "Un bloc central très resserré",
        subtext: "Deux candidatures voisines au centre-droit, aux scores d’étayage élevés (72 à 80" + NNBSP + "%)"
      },
      {
        id: "pole-souverainiste",
        x: -0.14,
        y: -0.74,
        dx: -136,
        dy: -20,
        text: "Un pôle souverainiste singulier",
        subtext: "Position économique quasi médiane, fort ancrage traditionnel et 31,5" + NNBSP + "% d’intentions"
      }
    ],
    en: [
      {
        id: "gauche-ecart",
        x: -0.55,
        y: 0.56,
        dx: 112,
        dy: -38,
        text: "Divergent left-wing trajectories",
        subtext: "Over 25 points separate empirical veracity across platforms and speeches"
      },
      {
        id: "bloc-central",
        x: 0.29,
        y: 0.24,
        dx: 86,
        dy: -66,
        text: "A tightly clustered center-right",
        subtext: "Two neighboring platforms showing strong empirical support (72–80%)"
      },
      {
        id: "pole-souverainiste",
        x: -0.14,
        y: -0.74,
        dx: -136,
        dy: -20,
        text: "A distinct sovereignist pole",
        subtext: "Near-median economic stance, strong traditionalism, and 31.5% polling share"
      }
    ]
  };

  var COPY = {
    fr: {
      rubrique: "PRÉSIDENTIELLE 2027 · CARTOGRAPHIE & FAITS",
      headline:
        "Où se situent vraiment les candidats de 2027 — et que dit la science de leurs promesses" +
        NNBSP +
        "?",
      chapo:
        "Sur deux axes neutres, la taille de chaque portrait traduit les intentions de vote et son anneau l’orientation économique. Survolez un visage pour mesurer la véracité de ses affirmations, ou masquez les identités pour juger sans étiquette.",
      maskInvite: "Juger à l’aveugle",
      maskActiveNote:
        "Mode Masqué actif — visages, noms et partis sont voilés (Candidats A à L). Explorez librement les positions et les scores de véracité avant de lever le voile.",
      unmaskCta: "Bas les masques",
      colophonTitle: "Notes d’édition, méthode & crédits",
      colophonPollLaw:
        "Mention légale (loi du 19 juillet 1977)" +
        NNBSP +
        ": les données présentées dans cette édition de démonstration sont illustratives. En publication réelle, les intentions de vote agrègent exclusivement les enquêtes d’instituts agréés par la Commission des sondages, assorties de leurs dates de terrain, commanditaires, échantillons, marges d’erreur à 95" +
        NNBSP +
        "% et hypothèses de 1er tour.",
      colophonIllustrative:
        "Maquette éditoriale — positions politiques, scores de véracité pondérée et exemples d’affirmations sont fournis à titre illustratif afin de présenter le dispositif de lecture.",
      colophonMethod:
        "Chaque affirmation vérifiable est reformulée en proposition neutre puis évaluée à l’aveugle au regard de la littérature scientifique à comité de lecture et des institutions statistiques indépendantes (INSEE, Cour des comptes, Haut Conseil pour le Climat, OCDE). Le score agrégé est pondéré par la solidité du consensus scientifique (fort, modéré, débattu)" +
        NNBSP +
        "; les affirmations sans preuve suffisante sont comptées à part.",
      colophonCreditsLabel: "Portraits gravés d’après Wikimedia Commons",
      domainAll: "Tous les domaines",
      sourceAll: "Toutes les sources",
      typeAll: "Toutes les affirmations",
      archivedLabel: "Candidatures retirées ou sous 2" + NNBSP + "%",
      archivedShort: "Retirés (+2)",
      resetLabel: "Réinitialiser",
      veracityLabel: "Véracité pondérée",
      veracityShort: "Véracité",
      pollingLabel: "Intentions de vote",
      pollingShort: "Sondages",
      consensusLabel: "Consensus scientifique",
      claimLabel: "Exemple d’affirmation vérifiée",
      sourceLinkLabel: "Consulter la source primaire",
      axisTipHint: "Définition de l’axe",
      filtersLabel: "Affiner la vue",
      closeLabel: "Fermer",
      maskedParty: "Identité voilée",
      quoteLabel: "Citation source",
      neutralPropLabel: "Proposition neutre évaluée à l’aveugle",
      evidenceTierLabel: "Niveau de preuve",
      supportScoreLabel: "Étayage empirique",
      claimsUnit: "affirmations",
      sizeCue: "Taille = intentions de vote (√)",
      ringCue: "Anneau = orientation économique",
      timelineLabel: "Évolution de la campagne"
    },
    en: {
      rubrique: "FRANCE 2027 · COMPASS & EVIDENCE",
      headline:
        "Where France’s 2027 contenders really stand — and how their promises hold up to science",
      chapo:
        "Plotted on two neutral axes, each portrait scales with voting intentions while its ring traces economic orientation. Hover any figure to weigh empirical veracity, or mask identities to judge without party labels.",
      maskInvite: "Judge blind",
      maskActiveNote:
        "Masked Mode active — faces, names, and parties are veiled (Candidates A–L). Inspect positions and empirical veracity freely before revealing identities.",
      unmaskCta: "Masks Off",
      colophonTitle: "Editorial Notes, Methodology & Credits",
      colophonPollLaw:
        "Statutory notice (French Law of 19 July 1977): figures displayed in this demonstration edition are illustrative. In live publication, voting intentions aggregate exclusively Commission des sondages–certified pollsters alongside fieldwork dates, commissioners, sample sizes, 95% margins of error, and first-round hypotheses.",
      colophonIllustrative:
        "Editorial prototype — policy positions, weighted veracity scores, and sample claims are illustrative placeholders demonstrating the reading experience.",
      colophonMethod:
        "Every verifiable claim is restated as a neutral proposition and scored blind against peer-reviewed scientific literature and independent statistical institutions (INSEE, Cour des comptes, High Council on Climate, OECD). Aggregate veracity is weighted by scientific consensus strength (high, moderate, contested); claims with insufficient evidence are reported separately.",
      colophonCreditsLabel: "Engraved portraits adapted from Wikimedia Commons",
      domainAll: "All domains",
      sourceAll: "All sources",
      typeAll: "All claim types",
      archivedLabel: "Withdrawn or below 2%",
      archivedShort: "Archived (+2)",
      resetLabel: "Reset",
      veracityLabel: "Weighted veracity",
      veracityShort: "Veracity",
      pollingLabel: "Voting intention",
      pollingShort: "Polling",
      consensusLabel: "Scientific consensus",
      claimLabel: "Sample verified claim",
      sourceLinkLabel: "Read primary source",
      axisTipHint: "Axis definition",
      filtersLabel: "Refine view",
      closeLabel: "Close",
      maskedParty: "Identity veiled",
      quoteLabel: "Source quote",
      neutralPropLabel: "Neutral proposition scored blind",
      evidenceTierLabel: "Evidence tier",
      supportScoreLabel: "Empirical support",
      claimsUnit: "claims",
      sizeCue: "Size = voting intention (√)",
      ringCue: "Ring = economic orientation",
      timelineLabel: "Campaign evolution"
    }
  };

  function computeV2Candidates(state) {
    if (!global.FE_ENGINE || typeof global.FE_ENGINE.computeCandidates !== "function") {
      return [];
    }
    var lang = state && state.lang === "en" ? "en" : "fr";
    var masked = Boolean(state && state.masked);
    var baseList = global.FE_ENGINE.computeCandidates(state || {});

    return baseList.map(function (c) {
      var ring = mineralSpectrum(c.x);
      var rawInitials = INITIALS_MAP[c.id] || deriveInitials(c.name);
      var maskedLabel = (lang === "en" ? "Candidate " : "Candidat ") + c.maskedLetter;
      var enriched = {};
      for (var k in c) {
        if (Object.prototype.hasOwnProperty.call(c, k)) {
          enriched[k] = c[k];
        }
      }
      enriched.mineralRingColor = ring;
      enriched.initials = masked ? c.maskedLetter : rawInitials;
      enriched.displayName = masked ? maskedLabel : c.name;
      enriched.displayShortName = masked ? maskedLabel : c.shortName;
      enriched.displayParty = masked ? COPY[lang].maskedParty : c.party;
      enriched.formattedVeracity = formatVeracity(c.veracity, lang);
      enriched.formattedPolling = formatPolling(c.pollingPct, lang);
      enriched.formattedX = formatCoord(c.x, lang);
      enriched.formattedY = formatCoord(c.y, lang);
      return enriched;
    });
  }

  function getCopy(lang) {
    return lang === "en" ? COPY.en : COPY.fr;
  }

  global.FE_V2_DATA = {
    mineralSpectrum: mineralSpectrum,
    annotations: ANNOTATIONS,
    copy: COPY,
    computeV2Candidates: computeV2Candidates,
    formatVeracity: formatVeracity,
    formatPolling: formatPolling,
    formatCoord: formatCoord,
    getCopy: getCopy
  };
})(window);
