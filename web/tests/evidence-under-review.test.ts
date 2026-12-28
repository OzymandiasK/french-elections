import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import { hasPublishedQuote, isEvidenceUnderReview } from "@/lib/evidence";

const WEB_ROOT = path.resolve(__dirname, "..");

function readMessages(locale: "fr" | "en"): Record<string, Record<string, string>> {
  return JSON.parse(
    fs.readFileSync(path.join(WEB_ROOT, `messages/${locale}.json`), "utf8"),
  );
}

describe("evidence helper: hasPublishedQuote", () => {
  it("is true for a non-empty quote", () => {
    assert.equal(hasPublishedQuote({ verbatim_quote_fr: "Une citation." }), true);
  });

  it("is false for an empty quote, a blank quote, null and a missing field", () => {
    assert.equal(hasPublishedQuote({ verbatim_quote_fr: "" }), false);
    assert.equal(hasPublishedQuote({ verbatim_quote_fr: "  \n " }), false);
    assert.equal(hasPublishedQuote({ verbatim_quote_fr: null }), false);
    assert.equal(hasPublishedQuote({}), false);
    assert.equal(hasPublishedQuote(null), false);
    assert.equal(hasPublishedQuote(undefined), false);
  });
});

describe("evidence helper: isEvidenceUnderReview", () => {
  it("is false when the position has a quote", () => {
    assert.equal(
      isEvidenceUnderReview({ stance: 1, verbatim_quote_fr: "Une citation." }),
      false,
    );
  });

  it("is true for a coded position with an empty, null or missing quote", () => {
    assert.equal(isEvidenceUnderReview({ stance: -0.5, verbatim_quote_fr: "" }), true);
    assert.equal(isEvidenceUnderReview({ stance: 0, verbatim_quote_fr: null }), true);
    assert.equal(
      isEvidenceUnderReview({ stance: 0.5 } as { stance: 0.5; verbatim_quote_fr?: string }),
      true,
    );
  });

  it("is false when there is no position or the stance is null", () => {
    assert.equal(isEvidenceUnderReview(null), false);
    assert.equal(isEvidenceUnderReview(undefined), false);
    assert.equal(isEvidenceUnderReview({ stance: null, verbatim_quote_fr: "" }), false);
  });

  it("removes the label by itself when a position gets a quote", () => {
    const before = { stance: 1 as const, verbatim_quote_fr: null };
    const after = { ...before, verbatim_quote_fr: "Nouvelle citation." };
    assert.equal(isEvidenceUnderReview(before), true);
    assert.equal(isEvidenceUnderReview(after), false);
  });

  it("follows the published data: label if and only if coded and no quote", () => {
    const { quizItems } = getCorpusData();
    let coded = 0;
    let labelled = 0;
    for (const item of quizItems) {
      for (const pos of item.candidate_positions) {
        const expected =
          pos.stance !== null && !(pos.verbatim_quote_fr ?? "").trim();
        assert.equal(isEvidenceUnderReview(pos), expected, `${item.id}/${pos.candidate_id}`);
        if (pos.stance !== null) coded += 1;
        if (expected) labelled += 1;
      }
    }
    assert.ok(coded > 0);
    assert.ok(labelled <= coded);
  });
});

describe("evidence messages (fr.json and en.json)", () => {
  it("define the label and the note in both languages", () => {
    assert.equal(readMessages("fr").evidence?.underReview, "Preuve en cours de vérification");
    assert.equal(readMessages("en").evidence?.underReview, "Evidence under review");
    assert.equal(
      readMessages("fr").evidence?.underReviewNote,
      "Aucune citation publiée ne soutient encore cette position. Elle est en cours de réexamen.",
    );
    assert.equal(
      readMessages("en").evidence?.underReviewNote,
      "No published quote supports this position yet. It is being reviewed again.",
    );
  });

  it("have no em dash, no space before a French mark and no straight double quote", () => {
    for (const locale of ["fr", "en"] as const) {
      for (const [key, text] of Object.entries(readMessages(locale).evidence ?? {})) {
        assert.ok(!text.includes("—"), `${locale}.evidence.${key} has an em dash`);
        assert.ok(!/ [:;!?]/.test(text), `${locale}.evidence.${key} has a plain space before a mark`);
        assert.ok(!text.includes('"'), `${locale}.evidence.${key} has a straight quote`);
      }
    }
  });
});

describe("evidence label wiring", () => {
  const SITES = [
    "src/components/quiz/CandidateMatchList.tsx",
    "src/components/candidates/ComparatorView.tsx",
    "src/components/candidates/ParliamentaryRecordPanel.tsx",
    "src/components/candidates/MacroFiscalRealityCheck.tsx",
    "src/components/themes/EmpiricalConsensusPlot.tsx",
  ];

  it("shows the label from the helper in each position view", () => {
    for (const site of SITES) {
      const source = fs.readFileSync(path.join(WEB_ROOT, site), "utf8");
      assert.ok(source.includes("isEvidenceUnderReview("), `${site} must call the helper`);
      assert.ok(source.includes("<EvidenceUnderReviewLabel"), `${site} must render the label`);
    }
  });

  it("renders the label as text with an accessible name and without a candidate name", () => {
    const source = fs.readFileSync(
      path.join(WEB_ROOT, "src/components/layout/EvidenceUnderReviewLabel.tsx"),
      "utf8",
    );
    assert.ok(source.includes("aria-label"));
    assert.ok(source.includes("{label}"));
    assert.ok(!/candidate|maskedLetter|useModeMasque/i.test(source.replace(/\/\*[\s\S]*?\*\//, "")));
  });
});
