import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MIN_RELIABLE_VERACITY_CLAIMS, isPilotVeracitySample } from "@/lib/coverage";
import { getCorpusData } from "@/lib/data";
import { computeVeracityScore } from "@/lib/math";
import { NNBSP } from "@/lib/typography";
import {
  SUPPORT_TIER_LABELS,
  buildSensitivityRows,
  formatBandSpan,
  formatClaimScorePercent,
  formatFewClaimsMark,
  formatIntervalLabel,
  intervalAppliesToScore,
  round2,
} from "@/lib/veracity-uncertainty";
import {
  BalancedScoreLine,
  VeracityUncertainty,
} from "@/components/veracity/VeracityUncertainty";

const WEB_ROOT = path.resolve(process.cwd());
const DATA_ROOT = path.resolve(WEB_ROOT, "..", "data");

function listSourceFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...listSourceFiles(full));
    else if (/\.(ts|tsx)$/.test(entry.name)) out.push(full);
  }
  return out;
}

describe("veracity uncertainty: interval label and bands", () => {
  it("formats the 95 % interval in French with U+202F before % and before the colon", () => {
    assert.equal(formatIntervalLabel(48.91, 70.25, "fr"), `IC 95${NNBSP}%${NNBSP}: 49\u201370`);
  });

  it("formats the 95 % interval in English", () => {
    assert.equal(formatIntervalLabel(48.91, 70.25, "en"), "95% CI: 49\u201370");
  });

  it("says that the interval touches several bands, and says nothing for one band", () => {
    const fr = formatBandSpan(["mixed_nuanced", "mostly_supported"], "fr");
    const en = formatBandSpan(["mixed_nuanced", "mostly_supported"], "en");
    assert.ok(fr?.includes(`«${NNBSP}Mitigé / Nuancé${NNBSP}»`));
    assert.ok(fr?.includes(`«${NNBSP}Plutôt étayé${NNBSP}»`));
    assert.ok(en?.includes("between “Mixed / Nuanced” and “Mostly Supported”"));
    assert.equal(formatBandSpan(["mixed_nuanced"], "fr"), null);
    assert.equal(formatBandSpan([], "en"), null);
  });

  it("uses the first and the last band when the interval touches three bands", () => {
    const en = formatBandSpan(
      ["mostly_contradicted", "mixed_nuanced", "mostly_supported"],
      "en",
    );
    assert.ok(en?.includes("“Mostly Contradicted” and “Mostly Supported”"));
  });

  it("shows a claim score with one decimal only when it is not an integer", () => {
    assert.equal(formatClaimScorePercent(40, "fr"), `40${NNBSP}%`);
    assert.equal(formatClaimScorePercent(39.5, "fr"), `39,5${NNBSP}%`);
    assert.equal(formatClaimScorePercent(39.5, "en"), "39.5%");
    assert.equal(formatClaimScorePercent(60, "en"), "60%");
  });

  it("keeps tier labels equal to the messages files", () => {
    for (const locale of ["fr", "en"] as const) {
      const messages = JSON.parse(
        fs.readFileSync(path.join(WEB_ROOT, "messages", `${locale}.json`), "utf-8"),
      ) as { supportTiers: Record<string, string> };
      assert.deepEqual(SUPPORT_TIER_LABELS[locale], messages.supportTiers);
    }
  });
});

describe("veracity uncertainty: few claims mark", () => {
  it("formats one mark in FR and EN with the claim count", () => {
    assert.equal(formatFewClaimsMark(4, "fr"), "Peu d’affirmations (4)");
    assert.equal(formatFewClaimsMark(4, "en"), "Few claims (4)");
  });

  it("uses one threshold (8) in the file and in coverage.ts", () => {
    const corpus = getCorpusData();
    assert.equal(
      corpus.veracitySummary.method.few_claims_threshold,
      MIN_RELIABLE_VERACITY_CLAIMS,
    );
    for (const cand of corpus.candidates) {
      const u = cand.veracityUncertainty;
      if (!u) {
        assert.equal(cand.veracity.scored_claim_count, 0, cand.id);
        continue;
      }
      assert.equal(
        u.fewClaims,
        isPilotVeracitySample(cand.veracity.scored_claim_count),
        `few_claims mismatch for ${cand.id}`,
      );
    }
    const riner = corpus.candidates.find((c) => c.id === "riner");
    assert.ok(riner?.veracityUncertainty?.fewClaims);
  });

  it("renders the few-claims note and the interval for a few-claims candidate", () => {
    const corpus = getCorpusData();
    const riner = corpus.candidates.find((c) => c.id === "riner");
    assert.ok(riner?.veracityUncertainty);
    const html = renderToStaticMarkup(
      createElement(VeracityUncertainty, {
        uncertainty: riner.veracityUncertainty,
        veracity: riner.veracity,
        locale: "fr",
        variant: "full",
      }),
    );
    assert.ok(html.includes("veracity-few-claims-note"));
    assert.ok(html.includes("n’est pas fiable"));
    assert.ok(html.includes("veracity-interval-label"));
  });

  it("shows no interval when a lens filter changes the score, and says so", () => {
    const corpus = getCorpusData();
    const glucksmann = corpus.candidates.find((c) => c.id === "glucksmann");
    assert.ok(glucksmann?.veracityUncertainty);
    const filtered = {
      ...glucksmann.veracity,
      weighted_score: 51.2,
      scored_claim_count: 5,
    };
    const html = renderToStaticMarkup(
      createElement(VeracityUncertainty, {
        uncertainty: glucksmann.veracityUncertainty,
        veracity: filtered,
        locale: "en",
        variant: "compact",
      }),
    );
    assert.ok(!html.includes("veracity-interval-label"));
    assert.ok(html.includes("Interval for all claims only."));
    assert.equal(
      intervalAppliesToScore(glucksmann.veracityUncertainty, 51.2, 5),
      false,
    );
    assert.equal(
      intervalAppliesToScore(
        glucksmann.veracityUncertainty,
        glucksmann.veracity.weighted_score,
        glucksmann.veracity.scored_claim_count,
      ),
      true,
    );
  });
});

describe("veracity uncertainty: no ranking", () => {
  it("never sorts a list by veracity score in source files", () => {
    const offenders: string[] = [];
    for (const file of listSourceFiles(path.join(WEB_ROOT, "src"))) {
      const text = fs.readFileSync(file, "utf-8");
      const re = /\.(?:sort|toSorted)\(/g;
      let match: RegExpExecArray | null;
      while ((match = re.exec(text)) !== null) {
        const window = text.slice(match.index, match.index + 260);
        if (/weighted_score|weightedScore|balanced_score|balancedScore|ciLow|ciHigh/.test(window)) {
          offenders.push(`${path.relative(WEB_ROOT, file)}@${match.index}`);
        }
      }
    }
    assert.deepEqual(offenders, []);
  });

  it("keeps the poll order in the hydrated candidate list", () => {
    const corpus = getCorpusData();
    const pollingFile = JSON.parse(
      fs.readFileSync(path.join(DATA_ROOT, "processed", "candidates_polling.json"), "utf-8"),
    ) as { candidates: { candidate_id: string }[] };
    assert.deepEqual(
      corpus.candidates.map((c) => c.id),
      pollingFile.candidates.map((c) => c.candidate_id),
    );
  });

  it("builds sensitivity rows in alphabetical order, not by score", () => {
    const corpus = getCorpusData();
    const ids = corpus.veracitySummary.candidates.map((c) => c.candidate_id);
    const rows = buildSensitivityRows(ids, corpus.candidates, false, "fr");
    const sortedIds = [...ids].sort((a, b) => a.localeCompare(b, "fr"));
    assert.deepEqual(rows.map((r) => r.id), sortedIds);
  });
});

describe("veracity uncertainty: Mode Masqué", () => {
  it("masked sensitivity rows hold no name, id or party", () => {
    const corpus = getCorpusData();
    const ids = corpus.veracitySummary.candidates.map((c) => c.candidate_id);
    for (const locale of ["fr", "en"] as const) {
      const rows = buildSensitivityRows(ids, corpus.candidates, true, locale);
      assert.equal(rows.length, ids.length);
      for (const row of rows) {
        assert.match(row.label, /^Candidat(e)? [A-Z]$/);
        const cand = corpus.candidates.find((c) => c.id === row.id);
        assert.ok(cand);
        assert.ok(!row.label.toLowerCase().includes(cand.shortName.toLowerCase()));
        assert.ok(!row.label.toLowerCase().includes(cand.id.toLowerCase()));
      }
    }
  });

  it("new uncertainty blocks render with no candidate name, id or party", () => {
    const corpus = getCorpusData();
    for (const cand of corpus.candidates) {
      for (const locale of ["fr", "en"] as const) {
        const html = [
          renderToStaticMarkup(
            createElement(VeracityUncertainty, {
              uncertainty: cand.veracityUncertainty,
              veracity: cand.veracity,
              locale,
              variant: "full",
            }),
          ),
          renderToStaticMarkup(
            createElement(BalancedScoreLine, {
              uncertainty: cand.veracityUncertainty,
              locale,
            }),
          ),
        ]
          .join(" ")
          .toLowerCase();
        assert.ok(!html.includes(cand.name.toLowerCase()), `name leak ${cand.id}`);
        assert.ok(!html.includes(cand.id.toLowerCase()), `id leak ${cand.id}`);
        assert.ok(!html.includes(cand.party.toLowerCase()), `party leak ${cand.id}`);
      }
    }
  });

  it("the method section reads the masked flag, and the claim list shows only neutral rows", () => {
    const method = fs.readFileSync(
      path.join(WEB_ROOT, "src/components/methode/VeracityMethodSection.tsx"),
      "utf-8",
    );
    assert.ok(method.includes("useModeMasque"));
    assert.ok(method.includes("masked"));
    const explorer = fs.readFileSync(
      path.join(WEB_ROOT, "src/components/candidates/ClaimExplorer.tsx"),
      "utf-8",
    );
    // The list shows StatementRow, which prints the neutral sentence, and links by slug.
    assert.ok(explorer.includes("<StatementRow"));
    assert.ok(explorer.includes("/verifications/${s.slug}"));
    assert.ok(!explorer.includes("verbatimQuote"));
  });
});

describe("veracity uncertainty: data file parity", () => {
  it("math.ts gives the same weighted score (2 decimals) as the file for every candidate", () => {
    const corpus = getCorpusData();
    const inFile = new Set(corpus.veracitySummary.candidates.map((c) => c.candidate_id));
    for (const cand of corpus.candidates) {
      if (!inFile.has(cand.id)) {
        assert.equal(cand.veracity.scored_claim_count, 0, `${cand.id} has claims but is not in the file`);
        assert.equal(cand.veracityUncertainty, null);
      }
    }
    for (const entry of corpus.veracitySummary.candidates) {
      const cand = corpus.candidates.find((c) => c.id === entry.candidate_id);
      assert.ok(cand, `candidate ${entry.candidate_id} missing in corpus`);
      const fromMath = cand.veracity.weighted_score;
      if (entry.weighted_score === null) {
        assert.ok(fromMath == null, `expected null score for ${entry.candidate_id}`);
      } else {
        assert.ok(fromMath != null);
        assert.equal(round2(fromMath), round2(entry.weighted_score), entry.candidate_id);
      }
      assert.equal(cand.veracity.scored_claim_count, entry.scored_claim_count);
      assert.equal(cand.veracity.support_tier ?? null, entry.support_tier);
    }
    assert.equal(typeof computeVeracityScore, "function");
  });

  it("the interval contains the score and the tiers cover the interval", () => {
    const corpus = getCorpusData();
    for (const entry of corpus.veracitySummary.candidates) {
      if (entry.weighted_score === null) continue;
      assert.ok(entry.ci_low !== null && entry.ci_high !== null);
      assert.ok(entry.ci_low <= entry.weighted_score + 1e-9, entry.candidate_id);
      assert.ok(entry.ci_high >= entry.weighted_score - 1e-9, entry.candidate_id);
      assert.ok(entry.ci_tiers.length >= 1);
      assert.ok(entry.support_tier && entry.ci_tiers.includes(entry.support_tier));
    }
  });

  it("the summary file matches the claims file it was built from", () => {
    const claimsBytes = fs.readFileSync(path.join(DATA_ROOT, "processed", "claims.json"));
    const hash = crypto.createHash("sha256").update(claimsBytes).digest("hex");
    assert.equal(getCorpusData().veracitySummary.claims_sha256, hash);
  });

  it("separability and sensitivity show every candidate", () => {
    const summary = getCorpusData().veracitySummary;
    const n = summary.candidates.length;
    assert.equal(summary.separability.pairs_total, (n * (n - 1)) / 2);
    assert.ok(summary.separability.pairs_separable <= summary.separability.pairs_total);
    for (const scheme of summary.sensitivity.schemes) {
      assert.equal(Object.keys(scheme.scores).length, n, scheme.id);
    }
  });

  it("public text in the summary file has no em dash", () => {
    const text = JSON.stringify(getCorpusData().veracitySummary);
    assert.ok(!text.includes("\u2014"));
  });
});

describe("veracity uncertainty: citations", () => {
  it("accepts the new optional citation fields", async () => {
    const { CitationSchema } = await import("@/lib/schemas");
    const parsed = CitationSchema.parse({
      id: "c1",
      title: "Rapport",
      venue_or_institution: "INSEE",
      tier: 1,
      url: "https://example.org/a",
      verified_at: "2026-12-01",
      archive_sha256: "a".repeat(64),
      archive_local_path: "data/archive/a.html",
      verbatim_quote: "Phrase exacte.",
      published_on: "2026-11-30",
    });
    assert.equal(parsed.verbatim_quote, "Phrase exacte.");
    assert.equal(parsed.archive_local_path, "data/archive/a.html");
  });

  it("the claim list leaves the citations to the page of the statement", () => {
    // The candidate page shows one row for each statement. The citations, with their
    // "source summary" label, are on /verifications/[slug] only.
    const explorer = fs.readFileSync(
      path.join(WEB_ROOT, "src/components/candidates/ClaimExplorer.tsx"),
      "utf-8",
    );
    assert.ok(!explorer.includes("citations"));
    assert.ok(!explorer.includes("excerpt"));
  });
});

describe("schema parity with the pipeline (v0.3.3 review)", () => {
  it("accepts the interval of the v0.3.3 bundle candidate records", async () => {
    const { CandidateVeracitySummarySchema } = await import("@/lib/schemas");
    const file = path.resolve(process.cwd(), "..", "data", "exports", "v0.3.3", "candidates.json");
    const records = JSON.parse(fs.readFileSync(file, "utf-8")).records as Array<{
      veracity_summary: unknown;
    }>;
    assert.equal(records.length, 12);
    for (const record of records) {
      const summary = CandidateVeracitySummarySchema.parse(record.veracity_summary);
      assert.ok(summary.ci_low === null || typeof summary.ci_low === "number");
    }
  });

  it("accepts a summary file built with --as-of", async () => {
    const { VeracitySummaryFileSchema } = await import("@/lib/schemas");
    const file = path.resolve(process.cwd(), "..", "data", "processed", "veracity_summary.json");
    const raw = JSON.parse(fs.readFileSync(file, "utf-8")) as Record<string, unknown>;
    const parsed = VeracitySummaryFileSchema.parse({
      ...raw,
      as_of: "2026-06-30",
      claims_with_later_evidence: 3,
    });
    assert.equal(parsed.as_of, "2026-06-30");
  });
});
