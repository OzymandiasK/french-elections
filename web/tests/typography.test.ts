import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import { DEFAULT_SITE_NAME } from "@/lib/seo";
import {
  EN_DASH,
  NNBSP,
  formatNumber,
  neutralizeAiModelNames,
  scrubCrossModelBrand,
  stripEmDashes,
} from "@/lib/typography";

describe("typography.ts editorial display normalizers", () => {
  it("formatNumber uses en dash instead of em dash for non-finite values", () => {
    assert.equal(formatNumber(Number.NaN, "fr"), EN_DASH);
    assert.equal(formatNumber(Number.POSITIVE_INFINITY, "en"), EN_DASH);
  });

  it("DEFAULT_SITE_NAME uses middle dot separator with zero em dashes", () => {
    assert.equal(DEFAULT_SITE_NAME, "France 2027 · Bas les masques");
    assert.ok(!DEFAULT_SITE_NAME.includes("\u2014"));
  });

  it("stripEmDashes normalizes brand titles, standalone placeholders, and polling labels", () => {
    assert.equal(stripEmDashes("—", "fr"), EN_DASH);
    assert.equal(
      stripEmDashes("France 2027 — Bas les masques", "fr"),
      "France 2027 · Bas les masques",
    );
    assert.equal(
      stripEmDashes("Hypothèse 1 — Avec Teddy Riner (14 candidats)", "fr"),
      `Hypothèse 1${NNBSP}: Avec Teddy Riner (14 candidats)`,
    );
    assert.equal(
      stripEmDashes("Configuration 2 — Offre resserrée", "en"),
      "Configuration 2: Offre resserrée",
    );
  });

  it("stripEmDashes rewrites paired FR and EN prose clauses without breaking grammar", () => {
    const frInput =
      "Si le premier volet — l’absence d’effet direct sur le nombre de médecins — est cohérent avec la DREES.";
    const frOut = stripEmDashes(frInput, "fr");
    assert.ok(!frOut.includes("\u2014"));
    assert.equal(
      frOut,
      "Si le premier volet, l’absence d’effet direct sur le nombre de médecins, est cohérent avec la DREES.",
    );

    const enInput =
      "Glucksmann opposes an austerity cap—preferring an Ecological Republic mandate—and backs green investment.";
    const enOut = stripEmDashes(enInput, "en");
    assert.ok(!enOut.includes("\u2014"));
    assert.equal(
      enOut,
      "Glucksmann opposes an austerity cap, preferring an Ecological Republic mandate, and backs green investment.",
    );
  });

  it("stripEmDashes normalizes institutional/bibliographic labels cleanly", () => {
    assert.equal(
      stripEmDashes("LCP — Assemblée nationale", "fr"),
      "LCP · Assemblée nationale",
    );
    assert.equal(
      stripEmDashes("Institut des politiques publiques (IPP — Note n° 92, HAL)", "fr"),
      "Institut des politiques publiques (IPP · Note n° 92, HAL)",
    );
    assert.equal(
      stripEmDashes("Eurostat — Statistical Office of the European Union", "en"),
      "Eurostat · Statistical Office of the European Union",
    );
  });

  it("neutralizeAiModelNames replaces AI model names in FR and EN while preserving human proper names", () => {
    const frNote =
      "Le juge Gemini (84,0) a surpondéré le chiffre, mais le juge Claude (48,0) a relevé le rapport de Claude Malhuret et de Jean-Claude Juncker (passe Gemini à 72,0 vs passe Claude à null).";
    const frOut = neutralizeAiModelNames(frNote, "fr");
    assert.ok(!/\bGemini\b/i.test(frOut));
    assert.ok(!/le juge Claude/i.test(frOut));
    assert.ok(!/passe Claude/i.test(frOut));
    assert.ok(frOut.includes("L’évaluateur A (84,0)"));
    assert.ok(frOut.includes("l’évaluateur B (48,0)"));
    assert.ok(frOut.includes("Claude Malhuret"), "must preserve Claude Malhuret");
    assert.ok(frOut.includes("Jean-Claude Juncker"), "must preserve Jean-Claude Juncker");

    const enNote =
      "Diagnosis shows Gemini (84.0) relied on headline figures without seeing Claude’s 2026 data. Claude (48.0) noted Senator Claude Malhuret and Jean-Claude Juncker. Audited via Gemini × Claude.";
    const enOut = neutralizeAiModelNames(enNote, "en");
    assert.ok(!/\bGemini\b/i.test(enOut));
    assert.ok(!/Claude’s/.test(enOut));
    assert.ok(!/Claude \(48\.0\)/.test(enOut));
    assert.ok(enOut.includes("evaluator A (84.0)"));
    assert.ok(enOut.includes("evaluator B’s 2026 data"));
    assert.ok(enOut.includes("Evaluator B (48.0)"));
    assert.ok(enOut.includes("independent cross-check"));
    assert.ok(enOut.includes("Claude Malhuret"), "must preserve Claude Malhuret");
    assert.ok(enOut.includes("Jean-Claude Juncker"), "must preserve Jean-Claude Juncker");
  });

  it("scrubCrossModelBrand removes Gemini × Claude shorthand while allowing clean prose mentions on /methode", () => {
    const frAudit =
      "biais signé (Gemini − Claude) = +0,66 pts ; Étalonnage v2 combiné Gemini × Claude (28 items)";
    const frOut = scrubCrossModelBrand(frAudit, "fr");
    assert.ok(!/gemini\s*[×x]\s*claude/i.test(frOut));
    assert.ok(frOut.includes("biais signé (Gemini − Claude)"));
    assert.ok(frOut.includes("combiné en double arbitrage indépendant"));

    const enAudit =
      "signed bias (Gemini - Claude)=+0.66 pts; Combined Gemini x Claude Calibration v2 (n=28)";
    const enOut = scrubCrossModelBrand(enAudit, "en");
    assert.ok(!/gemini\s*[×x]\s*claude/i.test(enOut));
    assert.ok(enOut.includes("signed bias (Gemini - Claude)"));
    assert.ok(enOut.includes("Combined Independent Cross-Check Calibration v2"));
  });
});

describe("getCorpusData() hydrated editorial copy invariants", () => {
  function collectStrings(value: unknown, path = "", skipKeys = new Set<string>()): Array<[string, string]> {
    if (typeof value === "string") return [[path, value]];
    if (Array.isArray(value)) {
      return value.flatMap((item, idx) => collectStrings(item, `${path}[${idx}]`, skipKeys));
    }
    if (value !== null && typeof value === "object") {
      return Object.entries(value as Record<string, unknown>).flatMap(([k, v]) =>
        skipKeys.has(k) ? [] : collectStrings(v, path ? `${path}.${k}` : k, skipKeys),
      );
    }
    return [];
  }

  it("emits zero literal em dashes across the entire hydrated corpus", () => {
    const corpus = getCorpusData();
    const strings = collectStrings(corpus);
    const emDashHits = strings.filter(([, s]) => s.includes("\u2014"));
    assert.equal(
      emDashHits.length,
      0,
      `Found hydrated em dashes: ${emDashHits.slice(0, 5).map(([p, s]) => `${p}: ${s}`).join(" | ")}`,
    );
  });

  // Human names that contain "Claude" and appear in the corpus. Every other "Claude"
  // (any case, not after a hyphen as in "Jean-Claude") counts as a model name.
  const HUMAN_CLAUDE_NAMES = /Claude[ \u00A0\u202F]+(Raynal|Thélot|Evin|Malhuret)\b/gu;
  function hasAiModelName(text: string): boolean {
    const rest = text.replace(HUMAN_CLAUDE_NAMES, "");
    return /\bgemini\b/i.test(rest) || /(?<![-\p{L}])claude\b/iu.test(rest);
  }

  it("neutralizes AI-model names in hydrated claim syntheses and reconciliation notes while preserving human names", () => {
    const corpus = getCorpusData();
    for (const claim of corpus.claims) {
      if (!claim.evaluation) continue;
      for (const lang of ["fr", "en"] as const) {
        const syn = claim.evaluation.synthesis[lang];
        assert.ok(
          !hasAiModelName(syn),
          `AI model leak in ${claim.id}.evaluation.synthesis.${lang}: ${syn}`,
        );
        const rn = claim.evaluation.cross_model_scores?.reconciliation_notes?.[lang];
        if (rn) {
          assert.ok(
            !hasAiModelName(rn),
            `AI model leak in ${claim.id}.reconciliation_notes.${lang}: ${rn}`,
          );
        }
      }
    }

    // Verify human proper name in parliamentary consistency is preserved intact
    const allParlStrings = collectStrings(
      corpus.candidates.map((c) => c.parliamentaryConsistency),
    );
    assert.ok(
      allParlStrings.some(([, s]) => s.includes("Jean-Claude Juncker")),
      "Expected human name Jean-Claude Juncker to remain intact in parliamentary consistency",
    );
  });

  it("scrubs Gemini × Claude / Gemini x Claude from hydrated auditReport.notes", () => {
    const corpus = getCorpusData();
    if (corpus.auditReport?.notes) {
      for (const lang of ["fr", "en"] as const) {
        const note = corpus.auditReport.notes[lang];
        assert.ok(
          !/gemini\s*[×x]\s*claude/i.test(note),
          `Cross-model slogan leak in auditReport.notes.${lang}: ${note}`,
        );
      }
    }
  });
});
