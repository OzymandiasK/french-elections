import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import {
  partitionSymmetryGaps,
  veilAuditNoteForMaskedMode,
} from "@/lib/coverage";
import {
  computeCoordinates,
  computeItemStanceVariance,
  rankCandidateMatches,
  selectNextDeepenItem,
  type LikertResponseMap,
} from "@/lib/math";
import {
  CORE_DOMAINS,
  CandidateStancesSeedFileSchema,
  ParliamentaryConsistencyFileSchema,
  QuizItemSchema,
  type LikertValue,
} from "@/lib/schemas";
import { extractYouTubeInfo } from "@/components/candidates/copy";
import { collectCheckCitations } from "@/components/candidates/parliamentary-copy";
import { parseYouTubeSource } from "@/components/compass/timeline";

// ---------------------------------------------------------------------------
// Schema Contracts — CandidateStancesSeedFileSchema vs QuizItemSchema
// ---------------------------------------------------------------------------

describe("Phase 7A — Quiz tier schema contracts", () => {
  const baseSeedEnvelope = {
    schema_version: "0.2.0",
    as_of_date: "2026-12-16",
    ches_reference_coords: {},
    stances_by_quiz_item: {},
  };

  it("accepts all_40, core_15, and deepen_pool on CandidateStancesSeedFileSchema", () => {
    for (const tier of ["all_40", "core_15", "deepen_pool"] as const) {
      const parsed = CandidateStancesSeedFileSchema.safeParse({
        ...baseSeedEnvelope,
        quiz_tier: tier,
      });
      assert.equal(parsed.success, true, `Expected quiz_tier="${tier}" to pass`);
    }

    const invalid = CandidateStancesSeedFileSchema.safeParse({
      ...baseSeedEnvelope,
      quiz_tier: "custom_tier",
    });
    assert.equal(invalid.success, false);
  });

  it("keeps QuizItemSchema.tier strictly restricted to core_15 | deepen_pool", () => {
    const baseItem = {
      id: "q-test-01",
      domain: "economy_tax",
      statement: { fr: "Proposition test.", en: "Test proposition." },
      axis_weights: { x: 1, y: 0 },
      polarity: 1 as const,
      candidate_positions: [],
    };

    assert.equal(
      QuizItemSchema.safeParse({ ...baseItem, tier: "core_15" }).success,
      true,
    );
    assert.equal(
      QuizItemSchema.safeParse({ ...baseItem, tier: "deepen_pool" }).success,
      true,
    );
    assert.equal(
      QuizItemSchema.safeParse({ ...baseItem, tier: "all_40" }).success,
      false,
    );
  });
});

// ---------------------------------------------------------------------------
// S2 Merged 40/40 Quiz Stances & Live Deepen Precision L1 Updates
// ---------------------------------------------------------------------------

describe("Phase 7A — S2 40/40 candidate_stances_seed.json & Deepen Precision L1", () => {
  it("hydrates all 40/40 quiz items with 12 declared candidates each (361 non-null, 119 null)", () => {
    const seedPath = path.resolve(
      process.cwd(),
      "..",
      "data",
      "seeds",
      "candidate_stances_seed.json",
    );
    const raw: unknown = JSON.parse(fs.readFileSync(seedPath, "utf-8"));
    const parsed = CandidateStancesSeedFileSchema.safeParse(raw);
    assert.equal(
      parsed.success,
      true,
      parsed.success ? undefined : parsed.error.message,
    );
    if (!parsed.success) return;

    assert.equal(parsed.data.quiz_tier, "all_40");
    assert.equal(Object.keys(parsed.data.stances_by_quiz_item).length, 40);

    const corpus = getCorpusData();
    assert.equal(corpus.quizItems.length, 40);
    const coreItems = corpus.quizItems.filter((q) => q.tier === "core_15");
    const deepenItems = corpus.quizItems.filter((q) => q.tier === "deepen_pool");
    assert.equal(coreItems.length, 15);
    assert.equal(deepenItems.length, 25);

    const activeIds = new Set(corpus.compassCandidates.map((c) => c.id));
    assert.equal(activeIds.size, 12);

    let totalSlots = 0;
    let nonNullSlots = 0;
    let nullSlots = 0;
    for (const item of corpus.quizItems) {
      assert.equal(
        item.candidate_positions.length,
        12,
        `Expected 12 declared candidates on ${item.id}`,
      );
      for (const pos of item.candidate_positions) {
        assert.equal(
          activeIds.has(pos.candidate_id),
          true,
          `Unexpected candidate_id "${pos.candidate_id}" on ${item.id}`,
        );
        totalSlots += 1;
        if (pos.stance === null) nullSlots += 1;
        else nonNullSlots += 1;
      }
    }

    assert.equal(totalSlots, 480);
    assert.equal(nonNullSlots, 361);
    assert.equal(nullSlots, 119);
  });

  it("yields positive variance >= 0.15 across all 25 deepen_pool items and orders adaptively", () => {
    const corpus = getCorpusData();
    // Owner exceptions to the variance rule D20 (retrieval-v1 deviation 22), read from the seed.
    const stanceSeed = JSON.parse(
      fs.readFileSync(
        path.resolve(process.cwd(), "..", "data", "seeds", "candidate_stances_seed.json"),
        "utf-8",
      ),
    ) as { metadata: { deepen_variance_exceptions?: Record<string, string> } };
    const varianceExceptions = new Set(
      Object.keys(stanceSeed.metadata.deepen_variance_exceptions ?? {}),
    );
    // The owner accepted exactly this item; a new item below the rule must fail.
    assert.deepEqual([...varianceExceptions].sort(), ["q-deep-16"]);
    const activeIds = corpus.compassCandidates.map((c) => c.id);
    const answered = new Set<string>(
      corpus.quizItems.filter((q) => q.tier === "core_15").map((q) => q.id),
    );

    const selectedOrder: Array<{ id: string; variance: number }> = [];
    for (let step = 0; step < 25; step += 1) {
      const nextItem = selectNextDeepenItem(answered, corpus.quizItems, activeIds);
      assert.ok(nextItem, `Expected deepen item at step ${step + 1}`);
      assert.equal(nextItem.tier, "deepen_pool");
      assert.equal(answered.has(nextItem.id), false);

      const variance = computeItemStanceVariance(nextItem, activeIds);
      assert.ok(
        variance >= 0.15 || varianceExceptions.has(nextItem.id),
        `Expected variance >= 0.15 for ${nextItem.id}, got ${variance}`,
      );
      selectedOrder.push({ id: nextItem.id, variance });
      answered.add(nextItem.id);
    }

    // All 25 deepen items exhausted cleanly
    assert.equal(
      selectNextDeepenItem(answered, corpus.quizItems, activeIds),
      null,
    );
    assert.equal(selectedOrder.length, 25);

    // Strictly non-increasing variance order across adaptive sequence
    for (let i = 1; i < selectedOrder.length; i += 1) {
      const prev = selectedOrder[i - 1]!;
      const curr = selectedOrder[i]!;
      assert.ok(
        prev.variance + 1e-12 >= curr.variance,
        `Expected non-increasing variance: ${prev.id} (${prev.variance}) >= ${curr.id} (${curr.variance})`,
      );
    }
  });

  it("dynamically updates BOTH user (X, Y) coordinates and candidate match % / rankings during Deepen Precision", () => {
    const corpus = getCorpusData();
    const activeIds = corpus.compassCandidates.map((c) => c.id);
    const coreItems = corpus.quizItems.filter((q) => q.tier === "core_15");

    // 1. Complete Core-15 with balanced baseline responses
    const responses: LikertResponseMap = {};
    const visited = new Set<string>();
    const baselinePattern: readonly LikertValue[] = [0.5, -0.5, 0, 0.5, -0.5];
    coreItems.forEach((item, idx) => {
      responses[item.id] = baselinePattern[idx % baselinePattern.length]!;
      visited.add(item.id);
    });

    const coreCoords = computeCoordinates(responses, corpus.quizItems);
    const coreMatches = rankCandidateMatches(
      responses,
      activeIds,
      corpus.quizItems,
    );
    const corePctById = new Map(
      coreMatches.map((m) => [m.candidateId, m.matchPct]),
    );
    const coreComparedMax = Math.max(
      ...coreMatches.map((m) => m.comparedItemCount),
    );
    assert.equal(coreComparedMax, 15);

    // 2. Answer 6 top-variance Deepen Precision items strongly in one coherent direction
    //    (choosing stances aligned with a clear ideological shift so both X and Y move)
    const deepenAnswers: readonly LikertValue[] = [1, 1, -1, -1, -1, 1];
    for (let i = 0; i < deepenAnswers.length; i += 1) {
      const nextItem = selectNextDeepenItem(visited, corpus.quizItems, activeIds);
      assert.ok(nextItem, `Expected deepen item #${i + 1}`);
      responses[nextItem.id] = deepenAnswers[i]!;
      visited.add(nextItem.id);
    }

    const refinedCoords = computeCoordinates(responses, corpus.quizItems);
    const refinedMatches = rankCandidateMatches(
      responses,
      activeIds,
      corpus.quizItems,
    );
    const refinedComparedMax = Math.max(
      ...refinedMatches.map((m) => m.comparedItemCount),
    );

    // Both X and Y shifted after answering Deepen Precision items
    assert.ok(
      Math.abs(refinedCoords.x - coreCoords.x) > 1e-4,
      `Expected user X coordinate to update (${coreCoords.x} -> ${refinedCoords.x})`,
    );
    assert.ok(
      Math.abs(refinedCoords.y - coreCoords.y) > 1e-4,
      `Expected user Y coordinate to update (${coreCoords.y} -> ${refinedCoords.y})`,
    );

    // Compared item count increased beyond 15 (incorporating deepen_pool stances!)
    assert.ok(
      refinedComparedMax > 15,
      `Expected comparedItemCount > 15 after Deepen Precision, got ${refinedComparedMax}`,
    );

    // Candidate match percentages dynamically updated across contenders
    let changedMatchPctCount = 0;
    for (const match of refinedMatches) {
      const before = corePctById.get(match.candidateId);
      if (
        before != null &&
        match.matchPct != null &&
        Math.abs(match.matchPct - before) > 1e-4
      ) {
        changedMatchPctCount += 1;
      }
    }
    assert.ok(
      changedMatchPctCount >= 10,
      `Expected at least 10 active contenders to update match %, got ${changedMatchPctCount}`,
    );

    // Ranking order itself reflects the deepen-item shift
    const coreOrder = coreMatches.map((m) => m.candidateId).join(",");
    const refinedOrder = refinedMatches.map((m) => m.candidateId).join(",");
    assert.notEqual(
      refinedOrder,
      coreOrder,
      "Expected candidate ranking order to shift after answering 6 high-variance deepen items",
    );
  });
});

// ---------------------------------------------------------------------------
// S4 -> S5 Live Parliamentary Roll-Call Consistency Hydration
// ---------------------------------------------------------------------------

describe("Phase 7A — Real data/processed/parliamentary_consistency.json hydration", () => {
  it("parses the real S4 JSON cleanly and hydrates audited contenders into getCorpusData()", () => {
    const filePath = path.resolve(
      process.cwd(),
      "..",
      "data",
      "processed",
      "parliamentary_consistency.json",
    );
    assert.equal(
      fs.existsSync(filePath),
      true,
      "Expected data/processed/parliamentary_consistency.json to exist",
    );

    const raw: unknown = JSON.parse(fs.readFileSync(filePath, "utf-8"));
    const parsed = ParliamentaryConsistencyFileSchema.safeParse(raw);
    assert.equal(
      parsed.success,
      true,
      parsed.success ? undefined : parsed.error.message,
    );
    if (!parsed.success) return;

    assert.equal(parsed.data.candidates.length, 8);

    const corpus = getCorpusData();
    const expectedChambers: Record<string, readonly string[]> = {
      lepen: ["assemblee_nationale", "european_parliament"],
      attal: ["assemblee_nationale"],
      retailleau: ["senat"],
      glucksmann: ["european_parliament"],
      roussel: ["assemblee_nationale"],
      melenchon: ["assemblee_nationale", "senat", "european_parliament"],
      "dupont-aignan": ["assemblee_nationale"],
      philippe: ["assemblee_nationale"],
    };

    for (const [slug, chambers] of Object.entries(expectedChambers)) {
      const cand = corpus.candidates.find((c) => c.id === slug);
      assert.ok(cand, `Expected candidate "${slug}" in hydrated corpus`);
      assert.ok(
        cand.parliamentaryConsistency,
        `Expected parliamentaryConsistency hydrated for "${slug}"`,
      );
      assert.deepEqual(cand.parliamentaryConsistency.chambers_audited, chambers);
      assert.ok(
        cand.parliamentaryConsistency.total_votes_ingested > 0,
        `Expected positive total_votes_ingested for "${slug}"`,
      );
      assert.equal(
        cand.parliamentaryConsistency.checks.length,
        CORE_DOMAINS.length,
        `Expected all ${CORE_DOMAINS.length} domains audited for "${slug}"`,
      );

      let totalCitedVotes = 0;
      for (const check of cand.parliamentaryConsistency.checks) {
        assert.ok(check.summary_fr.trim().length > 0);
        assert.ok(check.summary_en.trim().length > 0);
        const grouped = collectCheckCitations(check);
        totalCitedVotes += grouped.total;
      }
      assert.ok(
        totalCitedVotes > 0,
        `Expected roll-call citations to hydrate for "${slug}"`,
      );
    }

    // Candidates without national/EU parliamentary seats remain cleanly null
    for (const nonParlSlug of ["riner", "zemmour", "lisnard", "villepin"]) {
      const cand = corpus.candidates.find((c) => c.id === nonParlSlug);
      assert.ok(cand, `Expected "${nonParlSlug}" in hydrated corpus`);
      assert.equal(cand.parliamentaryConsistency, null);
    }
  });
});

// ---------------------------------------------------------------------------
// S1 & S3 Promoted Assets — Polling, Contract A Benchmark & Wayback Claims
// ---------------------------------------------------------------------------

describe("Phase 7A — Promoted S1 & S3 canonical corpus hydration", () => {
  it("hydrates exactly 12 active declared contenders with hollande non_qualified", () => {
    const corpus = getCorpusData();
    assert.equal(corpus.activeCandidates.length, 12);
    assert.equal(corpus.compassCandidates.length, 12);
    assert.equal(corpus.summary.activeCandidatesCount, 12);
    assert.equal(corpus.summary.compassCandidatesCount, 12);

    const hollande = corpus.candidates.find((c) => c.id === "hollande");
    assert.ok(hollande, "Expected hollande in tracked candidates");
    assert.equal(hollande.status, "non_qualified");
    assert.equal(
      corpus.activeCandidates.some((c) => c.id === "hollande"),
      false,
    );
    assert.equal(
      corpus.compassCandidates.some((c) => c.id === "hollande"),
      false,
    );
  });

  it("hydrates 28 benchmark claims with Contract A nullable bands on cal-12, cal-22, and cal-25", () => {
    const corpus = getCorpusData();
    assert.equal(corpus.calibrationClaims.length, 28);

    const nullableIds = new Set(["cal-12", "cal-22", "cal-25"]);
    for (const claim of corpus.calibrationClaims) {
      if (nullableIds.has(claim.id)) {
        assert.equal(claim.expected_consensus_strength, "insufficient_data");
        assert.equal(claim.expected_support_min, null);
        assert.equal(claim.expected_support_max, null);
        assert.equal(claim.expected_support_tier, null);
      } else {
        assert.notEqual(claim.expected_support_min, null);
        assert.notEqual(claim.expected_support_max, null);
        assert.notEqual(claim.expected_support_tier, null);
      }
    }
  });

  it("hydrates 151 claims (v0.3.3: 154 minus 3 duplicates; 13 normative claims without a score) with Wayback archives, source outlets, 17 YouTube timestamps, and preserved Batch 001 revisions", () => {
    const corpus = getCorpusData();
    assert.equal(corpus.claims.length, 151);
    assert.equal(corpus.summary.totalExtractedClaims, 151);
    assert.equal(corpus.summary.totalEvaluatedClaims, 138);
    let batch004Count = 0;
    let batch004ArchivedCount = 0;

    const sourceTypeCounts: Record<string, number> = {};
    const candidateClaimCounts: Record<string, number> = {};
    let youtubeClaimsCount = 0;
    let claimsWithRevisionsCount = 0;
    let pairedCrossModelCount = 0;
    let nullCrossModelCount = 0;
    let insufficientDataCount = 0;
    let normativeCount = 0;

    for (const claim of corpus.claims) {
      // v0.3.3 (P1-2): a "should" claim is normative_value, has no evaluation and no score.
      if (claim.claimType === "normative_value") {
        normativeCount += 1;
        assert.equal(claim.auditStatus, "normative_not_scored");
        assert.equal(claim.evaluation, null);
      } else {
        assert.equal(claim.auditStatus, "evaluated");
        assert.ok(claim.evaluation, `Expected evaluation on ${claim.id}`);
      }
      // Batch 004 follows retrieval protocol v1, section 10: gate G6 (a Wayback address)
      // never removes a claim; a failed lookup stores null. Batches 001 and 002 are all archived.
      const isBatch004 = claim.id.startsWith("batch_004");
      if (isBatch004) batch004Count += 1;
      if (isBatch004 && claim.archiveUrl === null) {
        // allowed: no Wayback copy was found
      } else {
        assert.ok(
          claim.archiveUrl && claim.archiveUrl.startsWith("https://web.archive.org/web/"),
          `Expected Wayback archiveUrl on ${claim.id}, got ${String(claim.archiveUrl)}`,
        );
        if (isBatch004) batch004ArchivedCount += 1;
      }
      assert.ok(
        claim.sourceOutlet && claim.sourceOutlet.trim().length > 0,
        `Expected resolved French sourceOutlet on ${claim.id}`,
      );

      sourceTypeCounts[claim.sourceType] =
        (sourceTypeCounts[claim.sourceType] ?? 0) + 1;
      candidateClaimCounts[claim.candidateId] =
        (candidateClaimCounts[claim.candidateId] ?? 0) + 1;

      if (claim.revisions.length >= 1) {
        claimsWithRevisionsCount += 1;
      }

      if (claim.evaluation?.cross_model_scores) {
        pairedCrossModelCount += 1;
      } else if (claim.evaluation) {
        nullCrossModelCount += 1;
      }

      if (claim.evaluation?.consensus_strength === "insufficient_data") {
        insufficientDataCount += 1;
        assert.equal(claim.evaluation.empirical_support_score, null);
      }

      if (claim.youtubeVideoId !== null) {
        youtubeClaimsCount += 1;
        assert.equal(
          typeof claim.youtubeTimestampSeconds,
          "number",
          `Expected numeric youtubeTimestampSeconds on ${claim.id}`,
        );
        const explorerEmbed = extractYouTubeInfo(
          claim.sourceUrl,
          claim.youtubeVideoId,
          claim.youtubeTimestampSeconds,
        );
        const sheetEmbed = parseYouTubeSource(
          claim.sourceUrl,
          claim.youtubeVideoId,
          claim.youtubeTimestampSeconds,
        );
        assert.ok(explorerEmbed, `Expected ClaimExplorer YouTube info on ${claim.id}`);
        assert.ok(sheetEmbed, `Expected ClaimSheet YouTube info on ${claim.id}`);
        assert.equal(explorerEmbed.videoId, claim.youtubeVideoId);
        assert.equal(sheetEmbed.videoId, claim.youtubeVideoId);
        assert.equal(explorerEmbed.startSeconds, claim.youtubeTimestampSeconds);
        assert.equal(sheetEmbed.startSeconds, claim.youtubeTimestampSeconds);
      }
    }

    assert.equal(batch004Count, 43);
    assert.equal(batch004ArchivedCount, 33);
    assert.equal(youtubeClaimsCount, 17);
    // 32 before v0.3.3, plus 13 normative and 2 consensus-cap revisions.
    assert.equal(claimsWithRevisionsCount, 47);
    assert.equal(normativeCount, 13);
    // v0.3.3 (P1-6): the 13 one-sided pairs are filled; every scored claim has a pair.
    assert.equal(pairedCrossModelCount, 138);
    assert.equal(nullCrossModelCount, 0);
    assert.equal(insufficientDataCount, 9);

    assert.equal(sourceTypeCounts.official_program, 74);
    assert.equal(sourceTypeCounts.public_statement, 59);
    assert.equal(sourceTypeCounts.party_platform, 12);
    assert.equal(sourceTypeCounts.parliamentary_record, 6);

    // All 12 active declared contenders have verified claims. Batch 004 adds at most one claim
    // per candidate and domain (protocol 11.1), so lisnard and riner get none.
    assert.deepEqual(candidateClaimCounts, {
      attal: 14,
      "dupont-aignan": 17,
      glucksmann: 13,
      lepen: 15,
      lisnard: 9,
      melenchon: 17,
      philippe: 11,
      retailleau: 16,
      riner: 4,
      roussel: 15,
      villepin: 10,
      zemmour: 10,
    });

    // Verify all 5 D15 reclassified Batch 001 claims preserve public_statement + revisions[]
    for (const reclassifiedId of [
      "clm-2025-roussel-03",
      "clm-2025-attal-02",
      "clm-2026-lepen-02",
      "clm-2025-lepen-03",
      "clm-2026-lepen-04",
    ]) {
      const cl = corpus.claims.find((c) => c.id === reclassifiedId);
      assert.ok(cl, `Expected claim ${reclassifiedId} in hydrated corpus`);
      assert.equal(cl.sourceType, "public_statement");
      assert.ok(cl.revisions.length >= 1);
    }
  });

  it("hydrates the 4-pillar audit-v0.3.3 report with 0 blocking gaps and riner partial-program caveat", () => {
    const corpus = getCorpusData();
    const audit = corpus.auditReport;
    assert.ok(audit, "Expected data/exports/latest/audit_report.json to hydrate");

    assert.equal(audit.report_id, "audit-v0.3.3");
    assert.equal(audit.corpus_version, "0.3.3");
    assert.equal(audit.total_candidates, 12);
    assert.equal(audit.total_claims, 151);
    assert.equal(audit.total_citations, 1129);
    assert.equal(audit.citation_gate_pass_rate, 1);
    assert.equal(audit.bilingual_parity_pass_rate, 1);
    assert.equal(audit.french_typography_issue_count, 0);
    assert.equal(audit.overall_passed, false);

    // Pillar 1: Combined Batch 001 + 002 + 004 IRR (125 doubly-numeric pairs; v0.3.3 keeps
    // the 12 one-sided pairs and the 1 null-null pair in the statistics, P1-6).
    assert.ok(audit.inter_rater_reliability);
    assert.equal(audit.inter_rater_reliability.paired_claim_count, 125);
    assert.equal(audit.inter_rater_reliability.n_pairs_total, 138);
    assert.equal(audit.inter_rater_reliability.n_pairs_one_null, 12);
    assert.equal(audit.inter_rater_reliability.n_pairs_both_null, 1);
    assert.ok(audit.inter_rater_reliability.krippendorff_alpha >= 0.85);

    // Pillar 2: 12-candidate Coverage Symmetry (0 blocking gaps, 1 non-blocking riner partial_program note)
    assert.equal(audit.coverage_symmetry.min_claims_per_candidate, 4);
    assert.equal(audit.coverage_symmetry.max_claims_per_candidate, 17);
    // D17 acceptance rule: symmetry index of at least 0.70 (DEFAULT_MIN_SYMMETRY_INDEX).
    assert.ok(audit.coverage_symmetry.symmetry_index >= 0.7);

    const { blockingGaps, partialProgramNotes } = partitionSymmetryGaps(
      audit.coverage_symmetry.gaps,
    );
    assert.equal(blockingGaps.length, 0);
    assert.equal(partialProgramNotes.length, 1);
    assert.equal(partialProgramNotes[0]?.candidateId, "riner");
    assert.equal(partialProgramNotes[0]?.documentedCount, 4);
    assert.equal(partialProgramNotes[0]?.totalDomains, 8);
    assert.deepEqual(partialProgramNotes[0]?.undocumentedDomains, [
      "energy_climate",
      "health",
      "immigration",
      "security_justice",
    ]);

    // Pillars 3 & 4: Calibration v3 & Counterfactual Framing v3 (re-scored, deviation 41)
    assert.equal(audit.calibration_benchmark?.benchmark_size, 28);
    assert.equal(audit.counterfactual_framing?.sample_size, 28);

    // Mode Masqué redaction removes candidate slugs from auditReport.notes
    assert.ok(audit.notes);
    const ids = Object.keys(audit.coverage_symmetry.candidate_domain_counts);
    const maskedFr = veilAuditNoteForMaskedMode(audit.notes.fr, ids, "fr");
    const maskedEn = veilAuditNoteForMaskedMode(audit.notes.en, ids, "en");
    assert.equal(/\briner\b/i.test(maskedFr), false);
    assert.equal(/\briner\b/i.test(maskedEn), false);
    assert.ok(maskedFr.includes("candidature voilée"));
    assert.ok(maskedEn.includes("veiled contender"));
  });
});
