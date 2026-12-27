import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  formatPartialCoverageCaveat,
  formatPilotVeracityLabel,
  isPartialStanceCoverage,
  isPilotVeracitySample,
  MIN_RELIABLE_VERACITY_CLAIMS,
  parsePartialProgramNote,
  PARTIAL_COVERAGE_THRESHOLD,
  partitionSymmetryGaps,
  veilAuditNoteForMaskedMode,
} from "@/lib/coverage";
import { getCorpusData } from "@/lib/data";

describe("coverage & pilot-veracity methodological caveats", () => {
  it("exports frozen threshold constants", () => {
    assert.equal(PARTIAL_COVERAGE_THRESHOLD, 0.5);
    assert.equal(MIN_RELIABLE_VERACITY_CLAIMS, 8);
  });

  describe("isPartialStanceCoverage", () => {
    it("triggers strictly when 0 < codedStanceCount / totalStanceItems < 0.5", () => {
      assert.equal(isPartialStanceCoverage(1, 15), true);
      assert.equal(isPartialStanceCoverage(4, 15), true);
      assert.equal(isPartialStanceCoverage(7, 15), true);
      assert.equal(isPartialStanceCoverage(7, 40), true);
      assert.equal(isPartialStanceCoverage(19, 40), true);
    });

    it("does not trigger at or above 50% or when 0 stances are coded", () => {
      assert.equal(isPartialStanceCoverage(0, 40), false);
      assert.equal(isPartialStanceCoverage(1, 2), false);
      assert.equal(isPartialStanceCoverage(8, 15), false);
      assert.equal(isPartialStanceCoverage(20, 40), false);
      assert.equal(isPartialStanceCoverage(38, 40), false);
      assert.equal(isPartialStanceCoverage(40, 40), false);
    });

    it("guards safely against zero totals, negatives, and non-finite inputs", () => {
      assert.equal(isPartialStanceCoverage(7, 0), false);
      assert.equal(isPartialStanceCoverage(-1, 40), false);
      assert.equal(isPartialStanceCoverage(Number.NaN, 40), false);
      assert.equal(isPartialStanceCoverage(7, Number.NaN), false);
    });
  });

  describe("isPilotVeracitySample", () => {
    it("triggers for 1..7 scored claims", () => {
      for (let n = 1; n < MIN_RELIABLE_VERACITY_CLAIMS; n += 1) {
        assert.equal(
          isPilotVeracitySample(n),
          true,
          `expected pilot caveat for N = ${n}`,
        );
      }
    });

    it("does not trigger for 0 (audit pending) or >= 8 (mature sample)", () => {
      assert.equal(isPilotVeracitySample(0), false);
      assert.equal(isPilotVeracitySample(8), false);
      assert.equal(isPilotVeracitySample(9), false);
      assert.equal(isPilotVeracitySample(24), false);
      assert.equal(isPilotVeracitySample(-2), false);
      assert.equal(isPilotVeracitySample(Number.NaN), false);
    });
  });

  describe("real corpus hydration via getCorpusData()", () => {
    it("exposes codedStanceCount === 8 and stanceItemsTotal === 40 for riner and triggers partial coverage", () => {
      const corpus = getCorpusData();
      const riner = corpus.candidates.find((c) => c.id === "riner");
      assert.ok(riner, "expected riner candidate in hydrated corpus");
      assert.equal(riner.codedStanceCount, 8);
      assert.equal(riner.stanceItemsTotal, 40);
      assert.equal(riner.coreCodedStanceCount, 5);
      assert.equal(riner.coreItemsTotal, 15);
      assert.equal(
        isPartialStanceCoverage(riner.codedStanceCount, riner.stanceItemsTotal),
        true,
      );
    });

    it("does not trigger partial coverage for high-coverage active contenders across all 40 items", () => {
      const corpus = getCorpusData();
      // v0.3.4 values (retrieval protocol v1, supplement search of deviation 22 and coverage
      // rounds of deviations 45 to 49, source check of deviation 50).
      const expectedCounts: Record<string, number> = {
        melenchon: 40,
        lisnard: 40,
        retailleau: 34,
        attal: 37,
        "dupont-aignan": 34,
        villepin: 26,
        lepen: 31,
        roussel: 33,
        glucksmann: 26,
        zemmour: 31,
        philippe: 35,
      };
      for (const [id, expected] of Object.entries(expectedCounts)) {
        const cand = corpus.candidates.find((c) => c.id === id);
        assert.ok(cand, `expected ${id} in hydrated corpus`);
        assert.equal(cand.stanceItemsTotal, 40);
        assert.equal(cand.coreItemsTotal, 15);
        assert.equal(cand.codedStanceCount, expected);
        assert.equal(
          isPartialStanceCoverage(cand.codedStanceCount, cand.stanceItemsTotal),
          false,
        );
      }
    });

    it("aligns pilot veracity sample classification with hydrated scored_claim_count", () => {
      const corpus = getCorpusData();
      const riner = corpus.candidates.find((c) => c.id === "riner");
      assert.ok(riner);
      if (riner.veracity.scored_claim_count === 0) {
        assert.equal(isPilotVeracitySample(riner.veracity.scored_claim_count), false);
      }

      const scoredCompassCandidates = corpus.compassCandidates.filter(
        (c) => c.veracity.scored_claim_count > 0,
      );
      assert.ok(
        scoredCompassCandidates.length > 0,
        "expected at least one scored compass candidate in corpus",
      );
      for (const cand of scoredCompassCandidates) {
        assert.equal(
          isPilotVeracitySample(cand.veracity.scored_claim_count),
          cand.veracity.scored_claim_count < MIN_RELIABLE_VERACITY_CLAIMS,
        );
      }
    });
  });

  describe("bilingual Imprimerie nationale formatting & Mode Masqué safety", () => {
    it("formats partial-coverage caveats dynamically without leaking identities", () => {
      const fr = formatPartialCoverageCaveat(7, 40, "fr");
      const en = formatPartialCoverageCaveat(7, 40, "en");
      assert.equal(fr, "Couverture partielle (7/40 propositions documentées)");
      assert.equal(en, "Partial coverage (7/40 documented positions)");
      assert.equal(/riner/i.test(fr), false);
      assert.equal(/riner/i.test(en), false);
    });

    it("formats the single few-claims mark in FR and EN", () => {
      const fr = formatPilotVeracityLabel(4, "fr");
      const en = formatPilotVeracityLabel(4, "en");
      assert.equal(fr, "Peu d’affirmations (4)");
      assert.equal(en, "Few claims (4)");
    });
  });

  describe("partitionSymmetryGaps & Mode Masqué audit note veiling", () => {
    it("separates non-blocking partial_program notes from blocking coverage gaps", () => {
      const parsed = parsePartialProgramNote(
        "partial_program:riner:4/8_domains:undocumented=energy_climate,health,immigration,security_justice",
      );
      assert.ok(parsed);
      assert.equal(parsed.candidateId, "riner");
      assert.equal(parsed.documentedCount, 4);
      assert.equal(parsed.totalDomains, 8);
      assert.deepEqual(parsed.undocumentedDomains, [
        "energy_climate",
        "health",
        "immigration",
        "security_justice",
      ]);

      assert.equal(parsePartialProgramNote("missing:lepen:health"), null);

      const partitioned = partitionSymmetryGaps([
        "missing:lepen:health",
        "partial_program:riner:4/8_domains:undocumented=energy_climate,health",
        "candidate:zemmour:no_claims",
        "partial_program:custom:unstructured",
      ]);
      assert.deepEqual(partitioned.blockingGaps, [
        "missing:lepen:health",
        "candidate:zemmour:no_claims",
      ]);
      assert.equal(partitioned.partialProgramNotes.length, 2);
      assert.equal(partitioned.partialProgramNotes[0]?.candidateId, "riner");
      assert.equal(partitioned.partialProgramNotes[1]?.candidateId, "custom");
      assert.equal(partitioned.partialProgramNotes[1]?.documentedCount, null);
    });

    it("veils candidate slugs inside audit notes under Mode Masqué without disturbing metrics", () => {
      const frNote =
        "Symétrie (0,878, 0 lacune) : 1 programme partiel (riner, 4/8 domaines) ; dupont-aignan 8/8.";
      const enNote =
        "Symmetry (0.878, 0 gaps): 1 partial program (riner, 4/8 domains); dupont-aignan 8/8.";
      const ids = ["riner", "dupont-aignan", "lepen"];

      const maskedFr = veilAuditNoteForMaskedMode(frNote, ids, "fr");
      const maskedEn = veilAuditNoteForMaskedMode(enNote, ids, "en");
      assert.equal(/\b(riner|dupont-aignan)\b/i.test(maskedFr), false);
      assert.equal(/\b(riner|dupont-aignan)\b/i.test(maskedEn), false);
      assert.ok(maskedFr.includes("0,878"));
      assert.ok(maskedFr.includes("candidature voilée"));
      assert.ok(maskedEn.includes("0.878"));
      assert.ok(maskedEn.includes("veiled contender"));
    });
  });
});
