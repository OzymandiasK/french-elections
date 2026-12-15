/* ==========================================================================
 * France 2027 — Bas les masques (french-elections)
 * Phase-0 Shared Computation, Spectrum & Anti-Overlap Engine
 * Attaches globally to window.FE_ENGINE (works over http:// and file://)
 * ========================================================================== */
(function (global) {
  "use strict";

  var CONSENSUS_WEIGHTS = {
    high: 1.0,
    moderate: 0.6,
    contested: 0.25,
    insufficient: 0.0
  };

  var SPECTRUM_STOPS = {
    light: [
      { pos: -1.0, rgb: [197, 48, 79] },   // #C5304F deep crimson
      { pos: -0.5, rgb: [222, 100, 86] },  // #DE6456 terracotta rose
      { pos: 0.0, rgb: [206, 150, 52] },   // #CE9634 editorial ochre
      { pos: 0.35, rgb: [68, 145, 156] },  // #44919C mineral teal
      { pos: 0.7, rgb: [43, 108, 176] },   // #2B6CB0 editorial cobalt
      { pos: 1.0, rgb: [30, 58, 138] }     // #1E3A8A deep navy
    ],
    dark: [
      { pos: -1.0, rgb: [244, 63, 94] },   // #F43F5E luminous rose
      { pos: -0.5, rgb: [249, 115, 82] },  // #F97352 luminous coral
      { pos: 0.0, rgb: [245, 185, 66] },   // #F5B942 luminous amber
      { pos: 0.35, rgb: [45, 212, 191] },  // #2DD4BF luminous teal
      { pos: 0.7, rgb: [56, 189, 248] },   // #38BDF8 luminous sky
      { pos: 1.0, rgb: [99, 102, 241] }    // #6366F1 luminous indigo
    ]
  };

  function clamp(val, min, max) {
    return Math.max(min, Math.min(max, val));
  }

  function round1(val) {
    return Math.round(val * 10) / 10;
  }

  function round3(val) {
    return Math.round(val * 1000) / 1000;
  }

  function toHexByte(n) {
    var h = clamp(Math.round(n), 0, 255).toString(16);
    return h.length === 1 ? "0" + h : h;
  }

  function readPersistedLang() {
    try {
      var params = new URLSearchParams(global.location ? global.location.search : "");
      var qLang = params.get("lang");
      if (qLang === "fr" || qLang === "en") return qLang;
    } catch (_) {}
    try {
      var stored = global.sessionStorage && global.sessionStorage.getItem("fe_lang");
      if (stored === "fr" || stored === "en") return stored;
    } catch (_) {}
    return "fr";
  }

  function defaultState() {
    return {
      lang: readPersistedLang(),
      domain: "all",
      source: "all",
      claimType: "all",
      timelineIndex: 4,
      showArchived: false,
      masked: false
    };
  }

  function getSupportTier(score) {
    var s = clamp(Math.round(Number(score) || 0), 0, 100);
    if (s <= 19) {
      return {
        level: 1,
        key: "contradicted",
        labelFr: "Contredit par les données",
        labelEn: "Contradicted"
      };
    }
    if (s <= 39) {
      return {
        level: 2,
        key: "mostly_contradicted",
        labelFr: "Plutôt contredit",
        labelEn: "Mostly Contradicted"
      };
    }
    if (s <= 59) {
      return {
        level: 3,
        key: "mixed_nuanced",
        labelFr: "Mitigé / Nuancé",
        labelEn: "Mixed / Nuanced"
      };
    }
    if (s <= 79) {
      return {
        level: 4,
        key: "mostly_supported",
        labelFr: "Plutôt étayé",
        labelEn: "Mostly Supported"
      };
    }
    return {
      level: 5,
      key: "supported",
      labelFr: "Étayé par la recherche",
      labelEn: "Supported"
    };
  }

  function computeSpectrumColor(x, mode) {
    var palette = mode === "dark" ? SPECTRUM_STOPS.dark : SPECTRUM_STOPS.light;
    var val = clamp(Number(x) || 0, -1, 1);

    for (var i = 0; i < palette.length - 1; i++) {
      var a = palette[i];
      var b = palette[i + 1];
      if (val >= a.pos && val <= b.pos) {
        var span = b.pos - a.pos || 1;
        var ratio = (val - a.pos) / span;
        var r = a.rgb[0] + (b.rgb[0] - a.rgb[0]) * ratio;
        var g = a.rgb[1] + (b.rgb[1] - a.rgb[1]) * ratio;
        var bl = a.rgb[2] + (b.rgb[2] - a.rgb[2]) * ratio;
        return "#" + toHexByte(r) + toHexByte(g) + toHexByte(bl);
      }
    }
    var last = palette[palette.length - 1].rgb;
    return "#" + toHexByte(last[0]) + toHexByte(last[1]) + toHexByte(last[2]);
  }

  function computeRadius(pollingPct, minR, maxR) {
    var loR = typeof minR === "number" ? minR : 19;
    var hiR = typeof maxR === "number" ? maxR : 42;
    var p = clamp(Number(pollingPct) || 0, 0, 45);
    var minAnchor = Math.sqrt(1.5);
    var maxAnchor = Math.sqrt(35);
    var norm = clamp((Math.sqrt(Math.max(1.5, p)) - minAnchor) / (maxAnchor - minAnchor), 0, 1);
    return round1(loR + norm * (hiR - loR));
  }

  function scaleConsensusBreakdown(base, ratio) {
    if (Math.abs(ratio - 1) < 0.001) {
      return {
        high: base.high,
        moderate: base.moderate,
        contested: base.contested,
        insufficient: base.insufficient
      };
    }

    var high = Math.max(1, Math.round(base.high * ratio));
    var moderate = Math.max(1, Math.round(base.moderate * ratio));
    var contested = Math.max(0, Math.round(base.contested * ratio));
    var insufficient = Math.max(0, Math.round(base.insufficient * ratio));

    if (high + moderate + contested < 2) {
      high = 1;
      moderate = 1;
    }

    return {
      high: high,
      moderate: moderate,
      contested: contested,
      insufficient: insufficient
    };
  }

  function computeConsensusWeightedVeracity(breakdown, targetScore) {
    // Tier-specific support means calibrated around the slice target score
    // Exact consensus-weighted formula per docs/methodology.md §2.3:
    // high = 1.00, moderate = 0.60, contested = 0.25, insufficient = 0.00 (excluded)
    var base = clamp(targetScore, 14, 95);
    var sHigh = clamp(base + 2.5, 5, 98);
    var sModerate = clamp(base - 2.0, 5, 96);
    var sContested = clamp(base * 0.8 + 9.0, 12, 88);

    var wHigh = breakdown.high * CONSENSUS_WEIGHTS.high;
    var wModerate = breakdown.moderate * CONSENSUS_WEIGHTS.moderate;
    var wContested = breakdown.contested * CONSENSUS_WEIGHTS.contested;
    var totalWeight = wHigh + wModerate + wContested;

    if (totalWeight <= 0) {
      return Math.round(base);
    }

    var weighted = (wHigh * sHigh + wModerate * sModerate + wContested * sContested) / totalWeight;
    return clamp(Math.round(weighted), 0, 100);
  }

  function computeCandidates(state) {
    var data = global.FE_DATA;
    if (!data || !Array.isArray(data.candidates)) return [];

    var def = defaultState();
    var s = {
      lang: (state && state.lang) || def.lang,
      domain: (state && state.domain) || def.domain,
      source: (state && state.source) || def.source,
      claimType: (state && state.claimType) || def.claimType,
      timelineIndex:
        state && typeof state.timelineIndex === "number"
          ? clamp(Math.round(state.timelineIndex), 0, Math.max(0, (data.timelines || []).length - 1))
          : def.timelineIndex,
      showArchived: Boolean(state && state.showArchived),
      masked: Boolean(state && state.masked)
    };

    var results = [];
    for (var i = 0; i < data.candidates.length; i++) {
      var c = data.candidates[i];
      var tlList = c.timelineData || [];
      var tl = tlList[clamp(s.timelineIndex, 0, Math.max(0, tlList.length - 1))] || {
        x: c.baseX,
        y: c.baseY,
        pollingPct: c.basePolling,
        status: c.status,
        claimMultiplier: 1.0
      };

      var status = tl.status || c.status || "active";
      var isArchived = status !== "active";

      if (!s.showArchived && isArchived) {
        continue;
      }

      var dMod = (c.domainModifiers && c.domainModifiers[s.domain]) || {
        dx: 0,
        dy: 0,
        veracityDelta: 0,
        nRatio: 1.0
      };
      var sMod = (c.sourceModifiers && c.sourceModifiers[s.source]) || {
        veracityDelta: 0,
        nRatio: 1.0
      };
      var ctMod = (c.claimTypeModifiers && c.claimTypeModifiers[s.claimType]) || {
        veracityDelta: 0,
        nRatio: 1.0
      };

      var x = round3(clamp((typeof tl.x === "number" ? tl.x : c.baseX) + (dMod.dx || 0), -0.94, 0.94));
      var y = round3(clamp((typeof tl.y === "number" ? tl.y : c.baseY) + (dMod.dy || 0), -0.94, 0.94));
      var pollingPct = round1(typeof tl.pollingPct === "number" ? tl.pollingPct : c.basePolling);

      var ratio = clamp(
        (tl.claimMultiplier || 1.0) * (dMod.nRatio || 1.0) * (sMod.nRatio || 1.0) * (ctMod.nRatio || 1.0),
        0.16,
        1.15
      );
      var breakdown = scaleConsensusBreakdown(c.consensusBreakdown, ratio);
      var scoredClaimCount = breakdown.high + breakdown.moderate + breakdown.contested;
      var claimCount = scoredClaimCount + breakdown.insufficient;

      // Subtle deterministic wave variation across campaign timeline (0 at default latest index 4)
      var waveOffset = (s.timelineIndex - 4) * (i % 2 === 0 ? 1 : -1) * 0.75;
      var targetVeracity =
        c.baseVeracity +
        (dMod.veracityDelta || 0) +
        (sMod.veracityDelta || 0) +
        (ctMod.veracityDelta || 0) +
        waveOffset;

      var veracity = computeConsensusWeightedVeracity(breakdown, targetVeracity);
      var supportTier = getSupportTier(veracity);
      var ringColor = computeSpectrumColor(x, "light");
      var ringColorDark = computeSpectrumColor(x, "dark");

      results.push({
        id: c.id,
        maskedCode: c.maskedCode,
        maskedLetter: c.maskedLetter,
        name: c.name,
        shortName: c.shortName,
        party: c.party,
        partyShort: c.partyShort,
        pollNoteFr: c.pollNoteFr,
        pollNoteEn: c.pollNoteEn,
        sampleClaim: c.sampleClaim,
        baseX: c.baseX,
        baseY: c.baseY,
        basePolling: c.basePolling,
        baseVeracity: c.baseVeracity,
        baseClaimCount: c.baseClaimCount,
        x: x,
        y: y,
        pollingPct: pollingPct,
        status: status,
        isArchived: isArchived,
        veracity: veracity,
        veracityPct: veracity,
        claimCount: claimCount,
        scoredClaimCount: scoredClaimCount,
        consensusBreakdown: breakdown,
        supportTier: supportTier,
        ringColor: ringColor,
        ringColorDark: ringColorDark,
        displayName: s.masked
          ? s.lang === "en"
            ? "Candidate " + c.maskedLetter
            : c.maskedCode
          : c.name,
        displayShortName: s.masked
          ? s.lang === "en"
            ? "Candidate " + c.maskedLetter
            : c.maskedCode
          : c.shortName,
        displayParty: s.masked
          ? s.lang === "en"
            ? "Party concealed (Masked Mode)"
            : "Parti masqué (Mode Masqué)"
          : c.party
      });
    }

    return results;
  }

  function normalizeBounds(bounds) {
    if (!bounds) {
      return { minX: 0, maxX: 800, minY: 0, maxY: 600 };
    }
    var minX =
      typeof bounds.minX === "number"
        ? bounds.minX
        : typeof bounds.left === "number"
        ? bounds.left
        : typeof bounds.x === "number"
        ? bounds.x
        : 0;
    var minY =
      typeof bounds.minY === "number"
        ? bounds.minY
        : typeof bounds.top === "number"
        ? bounds.top
        : typeof bounds.y === "number"
        ? bounds.y
        : 0;
    var maxX =
      typeof bounds.maxX === "number"
        ? bounds.maxX
        : typeof bounds.right === "number"
        ? bounds.right
        : typeof bounds.width === "number"
        ? minX + bounds.width
        : 800;
    var maxY =
      typeof bounds.maxY === "number"
        ? bounds.maxY
        : typeof bounds.bottom === "number"
        ? bounds.bottom
        : typeof bounds.height === "number"
        ? minY + bounds.height
        : 600;

    return { minX: minX, maxX: maxX, minY: minY, maxY: maxY };
  }

  function resolveCollisions(nodes, bounds, padding) {
    if (!Array.isArray(nodes) || nodes.length === 0) return [];
    var pad = typeof padding === "number" ? padding : 6;
    var b = normalizeBounds(bounds);

    var items = nodes.map(function (n, idx) {
      var ax = typeof n.anchorX === "number" ? n.anchorX : Number(n.x) || 0;
      var ay = typeof n.anchorY === "number" ? n.anchorY : Number(n.y) || 0;
      var r = Math.max(4, Number(n.r) || 20);
      return {
        id: n.id,
        index: idx,
        x: clamp(ax, b.minX + r, b.maxX - r),
        y: clamp(ay, b.minY + r, b.maxY - r),
        anchorX: ax,
        anchorY: ay,
        r: r
      };
    });

    var nLen = items.length;
    var totalIters = 95;
    var tetheredIters = 70;

    for (var iter = 0; iter < totalIters; iter++) {
      // 1. Pairwise overlap separation (deterministic)
      for (var i = 0; i < nLen; i++) {
        for (var j = i + 1; j < nLen; j++) {
          var a = items[i];
          var c = items[j];
          var dx = c.x - a.x;
          var dy = c.y - a.y;
          var dist = Math.sqrt(dx * dx + dy * dy);
          var minDist = a.r + c.r + pad;

          if (dist < minDist) {
            var ux, uy;
            if (dist < 0.0001) {
              var angle = (i * 2.399963 + j * 1.17) % (Math.PI * 2);
              ux = Math.cos(angle);
              uy = Math.sin(angle);
            } else {
              ux = dx / dist;
              uy = dy / dist;
            }
            var overlap = (minDist - dist) * 0.52;
            a.x -= ux * overlap;
            a.y -= uy * overlap;
            c.x += ux * overlap;
            c.y += uy * overlap;
          }
        }
      }

      // 2. Gentle tether back toward exact anchor during tethered phase
      if (iter < tetheredIters) {
        var tetherStrength = 0.055 * (1 - iter / tetheredIters) + 0.015;
        for (var k = 0; k < nLen; k++) {
          var node = items[k];
          node.x += (node.anchorX - node.x) * tetherStrength;
          node.y += (node.anchorY - node.y) * tetherStrength;
        }
      }

      // 3. Clamp inside plot bounds
      for (var m = 0; m < nLen; m++) {
        var it = items[m];
        var loX = b.minX + it.r;
        var hiX = b.maxX - it.r;
        var loY = b.minY + it.r;
        var hiY = b.maxY - it.r;
        if (loX <= hiX) {
          it.x = clamp(it.x, loX, hiX);
        } else {
          it.x = (b.minX + b.maxX) * 0.5;
        }
        if (loY <= hiY) {
          it.y = clamp(it.y, loY, hiY);
        } else {
          it.y = (b.minY + b.maxY) * 0.5;
        }
      }
    }

    return items.map(function (it) {
      var dist = Math.sqrt(
        (it.x - it.anchorX) * (it.x - it.anchorX) +
          (it.y - it.anchorY) * (it.y - it.anchorY)
      );
      return {
        id: it.id,
        x: round1(it.x),
        y: round1(it.y),
        anchorX: round1(it.anchorX),
        anchorY: round1(it.anchorY),
        r: it.r,
        displaced: dist > 2.5,
        dist: round1(dist)
      };
    });
  }

  function t(key, lang) {
    var data = global.FE_DATA;
    var l = lang === "en" ? "en" : "fr";
    if (data && data.ui) {
      if (data.ui[l] && typeof data.ui[l][key] === "string") {
        return data.ui[l][key];
      }
      if (data.ui.fr && typeof data.ui.fr[key] === "string") {
        return data.ui.fr[key];
      }
    }
    return key;
  }

  global.FE_ENGINE = {
    defaultState: defaultState,
    computeCandidates: computeCandidates,
    computeRadius: computeRadius,
    computeSpectrumColor: computeSpectrumColor,
    resolveCollisions: resolveCollisions,
    getSupportTier: getSupportTier,
    t: t
  };
})(window);
