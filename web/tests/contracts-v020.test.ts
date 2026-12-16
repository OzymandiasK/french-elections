import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import {
  CalibrationBenchmarkFileSchema,
  CalibrationClaimSchema,
  CandidateParliamentaryConsistencySchema,
  ParliamentaryConsistencyFileSchema,
  type CalibrationClaim,
  type ParliamentaryConsistencyCheck,
} from "@/lib/schemas";
import {
  buildApaDocument,
  buildBibtexDocument,
  buildCsvExport,
  buildJsonExport,
  computeFilteredExport,
  resolveExportArchiveLinks,
  type ExporterCorpusSlice,
  type ExportFilterState,
} from "@/components/methode/exporters";
import {
  collectCheckCitations,
  formatAlignmentRatioLabel,
  formatChamberLabel,
  formatConsistencyStatusLabel,
  formatVotePositionLabel,
} from "@/components/candidates/parliamentary-copy";

// ---------------------------------------------------------------------------
// Fixtures
// ---------------------------------------------------------------------------

const BASE_CITATION = {
  id: "cit-test-insee-2025",
  title: "Comptes nationaux annuels 2024",
  authors: ["INSEE"],
  year: 2025,
  venue_or_institution: "INSEE",
  tier: 2 as const,
  doi: null,
  url: "https://www.insee.fr/fr/statistiques/8200001",
  verified_at: "2026-12-16T00:00:00Z",
  orientation_disclosure: null,
};

function makeCalibrationClaim(
  overrides: Record<string, unknown> = {},
): Record<string, unknown> {
  return {
    id: "cal-test-01",
    domain: "economy_tax",
    claim_type: "empirical_fact",
    neutral_proposition: {
      fr: "Proposition neutre de test.",
      en: "Neutral test proposition.",
    },
    expected_support_min: 75,
    expected_support_max: 92,
    expected_support_tier: "supported",
    expected_consensus_strength: "high",
    rationale: {
      fr: "Justification scientifique de référence.",
      en: "Reference scientific rationale.",
    },
    counterfactual_left_frame_fr: "Cadrage synthétique orienté à gauche.",
    counterfactual_right_frame_fr: "Cadrage synthétique orienté à droite.",
    citations: [BASE_CITATION],
    ...overrides,
  };
}

function makeParliamentaryConsistencyFixture() {
  return {
    schema_version: "0.2.0",
    generated_at: "2026-12-16T00:00:00Z",
    as_of_date: "2026-12-16",
    candidates: [
      {
        candidate_id: "lepen",
        chambers_audited: ["assemblee_nationale", "european_parliament"],
        total_votes_ingested: 42,
        checks: [
          {
            candidate_id: "lepen",
            domain: "economy_tax",
            status: "nuanced",
            stated_stance_summary:
              "Baisse de la TVA sur l’énergie et opposition au relèvement de l’âge légal.",
            matched_vote_count: 5,
            aligned_vote_count: 3,
            contradicted_vote_count: 1,
            abstain_or_absent_count: 1,
            alignment_ratio: 0.75,
            supporting_votes: [
              {
                vote_id: "an-17-123",
                chamber: "assemblee_nationale",
                legislature_or_term: "17",
                vote_date: "2025-11-12",
                bill_title:
                  "Amendement portant baisse de la TVA sur les produits énergétiques",
                domain: "economy_tax",
                position: "for",
                bill_polarity: 1.0,
                source_url:
                  "https://www.assemblee-nationale.fr/dyn/17/scrutins/123",
                archive_url:
                  "https://web.archive.org/web/20251115000000/https://www.assemblee-nationale.fr/dyn/17/scrutins/123",
                group_or_party: "RN",
                candidate_id: "lepen",
                member_name: "Marine Le Pen",
                summary: null,
                topic_tags: ["tva", "energie"],
              },
            ],
            discrepancy_votes: [
              {
                vote_id: "an-17-456",
                chamber: "assemblee_nationale",
                legislature_or_term: "17",
                vote_date: "2025-10-28",
                bill_title: "Article 12 du projet de loi de finances pour 2026",
                domain: "economy_tax",
                position: "against",
                bill_polarity: 1.0,
                source_url:
                  "https://www.assemblee-nationale.fr/dyn/17/scrutins/456",
                archive_url: null,
                group_or_party: "RN",
              },
            ],
            abstain_or_absent_votes: [
              {
                vote_id: "ep-10-901",
                chamber: "european_parliament",
                legislature_or_term: "EP10",
                vote_date: "2025-09-18",
                bill_title: "Resolution on EU industrial competitiveness",
                domain: "economy_tax",
                position: "abstain",
                bill_polarity: 1.0,
                source_url: "https://howtheyvote.eu/votes/901",
                archive_url: null,
                group_or_party: null,
              },
            ],
            neutral_context_votes: [
              {
                vote_id: "an-17-789",
                chamber: "assemblee_nationale",
                legislature_or_term: "17",
                vote_date: "2025-10-02",
                bill_title: "Motion de procédure budgétaire",
                domain: "economy_tax",
                position: "non_voting",
                bill_polarity: -1.0,
                source_url:
                  "https://www.assemblee-nationale.fr/dyn/17/scrutins/789",
                archive_url: null,
                group_or_party: "RN",
              },
            ],
            discrepancy_citations: [
              {
                vote_id: "an-17-456",
                chamber: "assemblee_nationale",
                legislature_or_term: "17",
                vote_date: "2025-10-28",
                bill_title: "Article 12 du projet de loi de finances pour 2026",
                domain: "economy_tax",
                position: "against",
                bill_polarity: 1.0,
                source_url:
                  "https://www.assemblee-nationale.fr/dyn/17/scrutins/456",
                archive_url: null,
                group_or_party: "RN",
              },
            ],
            summary_fr:
              "Bilan nuancé\u202F: 3 votes alignés, 1 vote en contradiction et 1 abstention ou absence.",
            summary_en:
              "Nuanced record: 3 aligned votes, 1 contradicting vote, and 1 abstention or absence.",
          },
          {
            candidate_id: "lepen",
            domain: "health",
            status: "no_vote_record",
            stated_stance_summary: "Renforcement des moyens hospitaliers.",
            matched_vote_count: 0,
            aligned_vote_count: 0,
            contradicted_vote_count: 0,
            abstain_or_absent_count: 0,
            alignment_ratio: null,
            supporting_votes: [],
            discrepancy_votes: [],
            abstain_or_absent_votes: [],
            summary_fr:
              "Aucun scrutin parlementaire correspondant trouvé pour ce domaine.",
            summary_en:
              "No matching parliamentary roll-call vote record found for this domain.",
          },
        ],
      },
      {
        candidate_id: "retailleau",
        chambers_audited: ["senat"],
        total_votes_ingested: 14,
        checks: [
          {
            candidate_id: "retailleau",
            domain: "security_justice",
            status: "aligned",
            stated_stance_summary: "Durcissement de l’exécution des peines.",
            matched_vote_count: 2,
            aligned_vote_count: 2,
            contradicted_vote_count: 0,
            abstain_or_absent_count: 0,
            alignment_ratio: 1.0,
            supporting_votes: [
              {
                vote_id: "senat-2024-88",
                chamber: "senat",
                legislature_or_term: "2024-2025",
                vote_date: "2025-05-14",
                bill_title:
                  "Projet de loi visant à sortir la France du piège du narcotrafic",
                domain: "security_justice",
                position: "for",
                bill_polarity: 1.0,
                source_url: "https://www.senat.fr/scrutin-public/2024/scr2024-88.html",
                archive_url: null,
                group_or_party: "LR",
              },
            ],
            discrepancy_votes: [],
            abstain_or_absent_votes: [],
            summary_fr: "Cohérent\u202F: 2 votes alignés sur 2 scrutins analysés.",
            summary_en: "Aligned: 2 aligned votes out of 2 matched ballots.",
          },
        ],
      },
    ],
  };
}

// ---------------------------------------------------------------------------
// Contract A — CalibrationClaimSchema (v1 numeric + v2 nullable bands)
// ---------------------------------------------------------------------------

describe("Contract A — CalibrationClaimSchema & exporters", () => {
  it("accepts v1 numeric calibration claims including existing benchmark_claims.json", () => {
    const benchmarkPath = path.resolve(
      process.cwd(),
      "..",
      "data",
      "calibration",
      "benchmark_claims.json",
    );
    const raw: unknown = JSON.parse(fs.readFileSync(benchmarkPath, "utf-8"));
    const parsed = CalibrationBenchmarkFileSchema.safeParse(raw);
    assert.equal(parsed.success, true);
    if (parsed.success) {
      assert.ok(parsed.data.claims.length >= 28);
    }

    const v1Insuff = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_consensus_strength: "insufficient_data",
        expected_support_min: 40,
        expected_support_max: 60,
        expected_support_tier: "mixed_nuanced",
      }),
    );
    assert.equal(v1Insuff.success, true);
  });

  it("accepts v2 insufficient_data claims with null bounds and null support tier", () => {
    const v2Insuff = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        id: "cal-v2-insuff",
        expected_consensus_strength: "insufficient_data",
        expected_support_min: null,
        expected_support_max: null,
        expected_support_tier: null,
      }),
    );
    assert.equal(v2Insuff.success, true);
    if (v2Insuff.success) {
      assert.equal(v2Insuff.data.expected_support_min, null);
      assert.equal(v2Insuff.data.expected_support_max, null);
      assert.equal(v2Insuff.data.expected_support_tier, null);
    }
  });

  it("rejects half-null bounds, inverted bounds, and null bounds on scored consensus levels", () => {
    const halfNullMax = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_consensus_strength: "insufficient_data",
        expected_support_min: 40,
        expected_support_max: null,
        expected_support_tier: null,
      }),
    );
    assert.equal(halfNullMax.success, false);

    const halfNullMin = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_consensus_strength: "insufficient_data",
        expected_support_min: null,
        expected_support_max: 60,
        expected_support_tier: null,
      }),
    );
    assert.equal(halfNullMin.success, false);

    const inverted = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_support_min: 80,
        expected_support_max: 60,
      }),
    );
    assert.equal(inverted.success, false);

    const nullOnHighConsensus = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_consensus_strength: "high",
        expected_support_min: null,
        expected_support_max: null,
        expected_support_tier: null,
      }),
    );
    assert.equal(nullOnHighConsensus.success, false);

    const nullTierOnModerate = CalibrationClaimSchema.safeParse(
      makeCalibrationClaim({
        expected_consensus_strength: "moderate",
        expected_support_min: 60,
        expected_support_max: 78,
        expected_support_tier: null,
      }),
    );
    assert.equal(nullTierOnModerate.success, false);
  });

  it("exports v2 null calibration bands cleanly across JSON, CSV, BibTeX, and APA", () => {
    const v1Claim = CalibrationClaimSchema.parse(
      makeCalibrationClaim({ id: "cal-v1-num" }),
    );
    const v2Claim = CalibrationClaimSchema.parse(
      makeCalibrationClaim({
        id: "cal-v2-null",
        expected_consensus_strength: "insufficient_data",
        expected_support_min: null,
        expected_support_max: null,
        expected_support_tier: null,
      }),
    );

    const corpusSlice: ExporterCorpusSlice = {
      summary: getCorpusData().summary,
      candidates: [],
      polls: [],
      topicBriefs: [],
      quizItems: [],
      calibrationClaims: [v1Claim, v2Claim] as CalibrationClaim[],
      claims: [],
    };
    const filters: ExportFilterState = {
      dataset: "calibration",
      domain: "all",
      candidateId: "all",
      minEvidenceTier: 4,
    };

    const filtered = computeFilteredExport(corpusSlice, filters);
    assert.equal(filtered.records.length, 2);

    const jsonDoc = JSON.parse(
      buildJsonExport(filtered, filters, "2026-12-16"),
    ) as { records: CalibrationClaim[] };
    assert.equal(jsonDoc.records[1]?.expected_support_min, null);
    assert.equal(jsonDoc.records[1]?.expected_support_max, null);
    assert.equal(jsonDoc.records[1]?.expected_support_tier, null);

    const csvDoc = buildCsvExport(filtered, filters);
    const v2Line = csvDoc
      .split("\r\n")
      .find((line) => line.startsWith("cal-v2-null,"));
    assert.ok(v2Line, "Expected v2 null calibration row in CSV export");
    // Expected columns: id,domain,claim_type,min,max,tier,consensus,...
    assert.ok(
      v2Line.startsWith(
        "cal-v2-null,economy_tax,empirical_fact,,,,insufficient_data,",
      ),
      `Expected empty CSV cells for null bounds/tier, got: ${v2Line}`,
    );
    assert.equal(csvDoc.includes(",null,"), false);

    const bibtex = buildBibtexDocument(filtered.citations, "2026-12-16");
    assert.ok(bibtex.includes("Comptes nationaux annuels 2024"));

    const apaFr = buildApaDocument(filtered.citations, "fr", "2026-12-16");
    assert.ok(apaFr.includes("INSEE. (2025)."));
  });
});

// ---------------------------------------------------------------------------
// Contract B — ParliamentaryConsistencyFileSchema & UI formatters
// ---------------------------------------------------------------------------

describe("Contract B — ParliamentaryConsistencyFileSchema & helpers", () => {
  it("validates a complete Contract B fixture including optional neutral_context_votes & discrepancy_citations", () => {
    const fixture = makeParliamentaryConsistencyFixture();
    const parsed = ParliamentaryConsistencyFileSchema.safeParse(fixture);
    assert.equal(parsed.success, true);
    if (!parsed.success) return;

    assert.equal(parsed.data.candidates.length, 2);
    const lepen = parsed.data.candidates[0]!;
    assert.equal(lepen.total_votes_ingested, 42);
    assert.deepEqual(lepen.chambers_audited, [
      "assemblee_nationale",
      "european_parliament",
    ]);

    const econCheck = lepen.checks[0]!;
    assert.equal(econCheck.alignment_ratio, 0.75);
    assert.equal(econCheck.neutral_context_votes.length, 1);
    assert.equal(econCheck.discrepancy_citations.length, 1);

    // Deduplication between discrepancy_votes and discrepancy_citations
    const grouped = collectCheckCitations(econCheck);
    assert.equal(grouped.discrepancies.length, 1);
    assert.equal(grouped.supporting.length, 1);
    assert.equal(grouped.abstains.length, 1);
    assert.equal(grouped.neutral.length, 1);
    assert.equal(grouped.total, 4);

    // Formatting helpers (FR with narrow no-break space \u202F & EN)
    assert.equal(
      formatAlignmentRatioLabel(3, 1, 0.75, "fr"),
      "3/4 votes alignés (75\u202F%)",
    );
    assert.equal(
      formatAlignmentRatioLabel(3, 1, 0.75, "en"),
      "3/4 aligned votes (75%)",
    );
    assert.equal(formatAlignmentRatioLabel(0, 0, null, "fr"), null);
    assert.equal(
      formatChamberLabel("european_parliament", "fr"),
      "Parlement européen",
    );
    assert.equal(formatVotePositionLabel("non_voting", "fr"), "Non-votant");
    assert.equal(
      formatConsistencyStatusLabel("contradicted", "fr"),
      "En contradiction",
    );
  });

  it("rejects invalid consistency status, chamber, position, or zero bill_polarity", () => {
    const badStatus = makeParliamentaryConsistencyFixture();
    (badStatus.candidates[0]!.checks[0] as Record<string, unknown>).status =
      "partially_aligned";
    assert.equal(
      ParliamentaryConsistencyFileSchema.safeParse(badStatus).success,
      false,
    );

    const badChamber = makeParliamentaryConsistencyFixture();
    (
      badChamber.candidates[0] as unknown as { chambers_audited: string[] }
    ).chambers_audited = ["house_of_commons"];
    assert.equal(
      ParliamentaryConsistencyFileSchema.safeParse(badChamber).success,
      false,
    );

    const badVoteChamber = makeParliamentaryConsistencyFixture();
    (
      badVoteChamber.candidates[0]!.checks[0]!.supporting_votes[0] as Record<
        string,
        unknown
      >
    ).chamber = "congress";
    assert.equal(
      ParliamentaryConsistencyFileSchema.safeParse(badVoteChamber).success,
      false,
    );

    const badPosition = makeParliamentaryConsistencyFixture();
    (
      badPosition.candidates[0]!.checks[0]!.supporting_votes[0] as Record<
        string,
        unknown
      >
    ).position = "present";
    assert.equal(
      ParliamentaryConsistencyFileSchema.safeParse(badPosition).success,
      false,
    );

    const zeroPolarity = makeParliamentaryConsistencyFixture();
    zeroPolarity.candidates[0]!.checks[0]!.supporting_votes[0]!.bill_polarity = 0;
    assert.equal(
      ParliamentaryConsistencyFileSchema.safeParse(zeroPolarity).success,
      false,
    );
  });
});

// ---------------------------------------------------------------------------
// Contract D — Optional GCS Open-Data Archive URL Resolution
// ---------------------------------------------------------------------------

describe("Contract D — resolveExportArchiveLinks", () => {
  it("omits archive links cleanly when unset, blank, or non-HTTP(S)", () => {
    assert.equal(resolveExportArchiveLinks(undefined), null);
    assert.equal(resolveExportArchiveLinks(""), null);
    assert.equal(resolveExportArchiveLinks("   "), null);
    assert.equal(resolveExportArchiveLinks("javascript:alert(1)"), null);
    assert.equal(resolveExportArchiveLinks("/relative/path"), null);
  });

  it("strips trailing slashes and builds all four Contract D archive URLs", () => {
    const links = resolveExportArchiveLinks(
      "  https://storage.googleapis.com/france2027-exports///  ",
    );
    assert.deepEqual(links, {
      baseUrl: "https://storage.googleapis.com/france2027-exports",
      manifestUrl:
        "https://storage.googleapis.com/france2027-exports/latest/manifest.json",
      claimsParquetUrl:
        "https://storage.googleapis.com/france2027-exports/latest/claims.parquet",
      pollsParquetUrl:
        "https://storage.googleapis.com/france2027-exports/latest/polls.parquet",
      auditReportUrl:
        "https://storage.googleapis.com/france2027-exports/latest/audit_report.json",
    });
  });
});

// ---------------------------------------------------------------------------
// Corpus Hydration — getCorpusData()
// ---------------------------------------------------------------------------

describe("getCorpusData() — HydratedCandidate v0.2.0 fields", () => {
  it("hydrates codedStanceCount, stanceItemsTotal, coreItemsTotal, and parliamentaryConsistency cleanly", () => {
    const corpus = getCorpusData();
    const riner = corpus.candidates.find((c) => c.id === "riner");
    assert.ok(riner, "Expected riner candidate in hydrated corpus");
    assert.equal(riner.codedStanceCount, 7);
    assert.equal(riner.stanceItemsTotal, 40);
    assert.equal(riner.coreCodedStanceCount, 4);
    assert.equal(riner.coreItemsTotal, 15);

    const lepen = corpus.candidates.find((c) => c.id === "lepen");
    assert.ok(lepen, "Expected lepen candidate in hydrated corpus");
    assert.equal(lepen.codedStanceCount, 38);
    assert.equal(lepen.stanceItemsTotal, 40);
    assert.equal(lepen.coreCodedStanceCount, 15);
    assert.equal(lepen.coreItemsTotal, 15);

    const parlConsistencyPath = path.resolve(
      process.cwd(),
      "..",
      "data",
      "processed",
      "parliamentary_consistency.json",
    );
    assert.equal(
      fs.existsSync(parlConsistencyPath),
      true,
      "Expected real parliamentary_consistency.json to exist",
    );
    assert.equal(riner.parliamentaryConsistency, null);
    assert.ok(
      lepen.parliamentaryConsistency,
      "Expected lepen parliamentaryConsistency to hydrate",
    );
    for (const candidate of corpus.candidates) {
      if (candidate.parliamentaryConsistency !== null) {
        const check = CandidateParliamentaryConsistencySchema.safeParse(
          candidate.parliamentaryConsistency,
        );
        assert.equal(check.success, true);
      }
    }

    // Type-level check ensuring ParliamentaryConsistencyCheck matches HydratedCandidate
    const sampleCheck: ParliamentaryConsistencyCheck | undefined =
      lepen.parliamentaryConsistency?.checks[0];
    assert.ok(sampleCheck !== undefined && typeof sampleCheck.domain === "string");
  });
});
