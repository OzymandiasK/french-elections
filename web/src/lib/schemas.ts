import { z } from "zod";

/**
 * Strict Zod schemas mirroring `pipeline/src/french_elections/schemas.py`
 * (Pydantic v2 contracts) plus real seed/processed envelope schemas under `../data/`.
 */

export const NON_EMPTY_STR = z.string().trim().min(1);
export const SLUG_STR = z
  .string()
  .trim()
  .min(1)
  .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, "Expected lowercase kebab-case slug");
export const DOI_STR = z
  .string()
  .trim()
  .regex(/^10\.\d{4,9}\/\S+$/, "Expected valid DOI (10.xxxx/...)");
export const SHA256_STR = z
  .string()
  .regex(/^[0-9a-fA-F]{64}$/, "Expected 64-character hex SHA-256 digest");
export const YOUTUBE_ID_STR = z
  .string()
  .regex(/^[A-Za-z0-9_-]{11}$/, "Expected 11-character YouTube video ID");

export const BilingualTextSchema = z
  .object({
    fr: NON_EMPTY_STR,
    en: NON_EMPTY_STR,
  })
  .strict();

export type BilingualText = z.infer<typeof BilingualTextSchema>;

// ---------------------------------------------------------------------------
// Canonical Enumerations (mirroring schemas.py)
// ---------------------------------------------------------------------------

export const CandidateStatusSchema = z.enum([
  "active",
  "below_threshold",
  "withdrawn",
  "non_qualified",
]);
export type CandidateStatus = z.infer<typeof CandidateStatusSchema>;

export const PolicyDomainSchema = z.enum([
  "economy_tax",
  "budget_debt",
  "energy_climate",
  "immigration",
  "security_justice",
  "education",
  "health",
  "europe_foreign",
]);
export type PolicyDomain = z.infer<typeof PolicyDomainSchema>;

export const CORE_DOMAINS: readonly PolicyDomain[] = PolicyDomainSchema.options;

export const ClaimSourceTypeSchema = z.enum([
  "official_program",
  "public_statement",
  "party_platform",
  "parliamentary_record",
]);
export type ClaimSourceType = z.infer<typeof ClaimSourceTypeSchema>;

export const ClaimTypeSchema = z.enum([
  "empirical_fact",
  "causal_policy",
  "fiscal_legal_feasibility",
  "normative_value",
]);
export type ClaimType = z.infer<typeof ClaimTypeSchema>;

export const SupportTierSchema = z.enum([
  "contradicted",
  "mostly_contradicted",
  "mixed_nuanced",
  "mostly_supported",
  "supported",
]);
export type SupportTier = z.infer<typeof SupportTierSchema>;

export const ConsensusStrengthSchema = z.enum([
  "high",
  "moderate",
  "contested",
  "insufficient_data",
]);
export type ConsensusStrength = z.infer<typeof ConsensusStrengthSchema>;

export const EvidenceTierSchema = z.union([
  z.literal(1),
  z.literal(2),
  z.literal(3),
  z.literal(4),
]);
export type EvidenceTier = z.infer<typeof EvidenceTierSchema>;

export const QuizTierSchema = z.enum(["core_15", "deepen_pool"]);
export type QuizTier = z.infer<typeof QuizTierSchema>;

// ---------------------------------------------------------------------------
// Portraits & Attribution
// ---------------------------------------------------------------------------

export const PortraitCreditSchema = z
  .object({
    candidate_id: SLUG_STR,
    asset_path: NON_EMPTY_STR,
    style_spec: NON_EMPTY_STR,
    generated_at: z.string(),
    generator_or_artist: NON_EMPTY_STR,
    alt_text: BilingualTextSchema,
    reference_source_url: z.string().url().nullable().optional(),
    reference_author: NON_EMPTY_STR.nullable().optional(),
    reference_license: NON_EMPTY_STR.nullable().optional(),
    sha256: SHA256_STR.nullable().optional(),
  })
  .strict();
export type PortraitCredit = z.infer<typeof PortraitCreditSchema>;

export const PortraitManifestCreditSchema = z.object({
  candidate_id: SLUG_STR,
  name: NON_EMPTY_STR,
  author: NON_EMPTY_STR,
  license: NON_EMPTY_STR,
  source_url: z.string().url(),
  asset_path: NON_EMPTY_STR,
  sha256: SHA256_STR,
  preset: NON_EMPTY_STR,
  engraving_mode: NON_EMPTY_STR,
  width: z.number().int().positive(),
  height: z.number().int().positive(),
  license_url: z.string().url().nullable().optional(),
});
export type PortraitManifestCredit = z.infer<typeof PortraitManifestCreditSchema>;

export const PortraitManifestFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  portrait_mode: NON_EMPTY_STR,
  preset: NON_EMPTY_STR,
  engraving_mode: NON_EMPTY_STR,
  plates_dir: NON_EMPTY_STR,
  seals_dir: NON_EMPTY_STR,
  seal_labels: z.array(NON_EMPTY_STR),
  count: z.number().int().nonnegative(),
  credits: z.array(PortraitManifestCreditSchema),
});
export type PortraitManifestFile = z.infer<typeof PortraitManifestFileSchema>;

export const PortraitSourceRecordSchema = z.object({
  candidate_id: SLUG_STR,
  name: NON_EMPTY_STR,
  commons_file: NON_EMPTY_STR,
  source_url: z.string().url(),
  direct_image_url: z.string().url(),
  author: NON_EMPTY_STR,
  license: NON_EMPTY_STR,
  license_url: z.string().url(),
  width_px: z.number().int().positive(),
  height_px: z.number().int().positive(),
  mime_type: NON_EMPTY_STR,
  photo_date: NON_EMPTY_STR,
  in_phase0_v2: z.boolean(),
  alternate_source_url: z.string().url().nullable(),
  notes: z.string(),
});
export type PortraitSourceRecord = z.infer<typeof PortraitSourceRecordSchema>;

export const PortraitSourcesFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  verified_date: NON_EMPTY_STR,
  portraits: z.array(PortraitSourceRecordSchema),
});

// ---------------------------------------------------------------------------
// Polling Entities (Loi du 19 juillet 1977)
// ---------------------------------------------------------------------------

export const PollResultSchema = z
  .object({
    candidate_id: SLUG_STR,
    candidate_name: NON_EMPTY_STR,
    voting_intention_pct: z.number().min(0).max(100),
    margin_of_error_pct: z.number().min(0).max(20).nullable().optional(),
    tested_hypothesis: NON_EMPTY_STR.nullable().optional(),
  })
  .strict();
export type PollResult = z.infer<typeof PollResultSchema>;

export const PollSchema = z
  .object({
    id: NON_EMPTY_STR,
    pollster: NON_EMPTY_STR,
    commissioner: NON_EMPTY_STR,
    fieldwork_start: NON_EMPTY_STR,
    fieldwork_end: NON_EMPTY_STR,
    publication_date: NON_EMPTY_STR.nullable().optional(),
    sample_size: z.number().int().positive(),
    sampling_method: NON_EMPTY_STR,
    margin_of_error: z.number().positive().max(20),
    hypothesis_label: NON_EMPTY_STR,
    is_primary_hypothesis: z.boolean().default(true),
    commission_des_sondages_certified: z.boolean().default(true),
    source_url: z.string().url(),
    archive_url: z.string().url().nullable().optional(),
    results: z.array(PollResultSchema).min(1),
  })
  .strict();
export type Poll = z.infer<typeof PollSchema>;

export const PollsExportFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  exported_at: NON_EMPTY_STR,
  record_count: z.number().int().nonnegative(),
  records: z.array(PollSchema),
});

export const PollWaveEntrySchema = z
  .object({
    poll_id: NON_EMPTY_STR,
    pollster: NON_EMPTY_STR,
    fieldwork_end: NON_EMPTY_STR,
    voting_intention_pct: z.number().min(0).max(100),
    is_primary_hypothesis: z.boolean().default(true),
    hypothesis_label: NON_EMPTY_STR.nullable().optional(),
  })
  .strict();
export type PollWaveEntry = z.infer<typeof PollWaveEntrySchema>;

export const CandidatePollingSchema = z
  .object({
    weighted_pct: z.number().min(0).max(100),
    as_of_date: NON_EMPTY_STR,
    wave_count_90d: z.number().int().nonnegative(),
    institute_count_90d: z.number().int().nonnegative(),
    qualifying_waves_90d: z.number().int().nonnegative(),
    qualifying_institutes_90d: z.number().int().nonnegative(),
    alt_hypothesis_min_pct: z.number().min(0).max(100).nullable().optional(),
    alt_hypothesis_max_pct: z.number().min(0).max(100).nullable().optional(),
    scenario_notes: BilingualTextSchema.nullable().optional(),
    historical_waves: z.array(PollWaveEntrySchema).default([]),
  })
  .strict();
export type CandidatePolling = z.infer<typeof CandidatePollingSchema>;

export const CandidatesPollingEntrySchema = z.object({
  candidate_id: SLUG_STR,
  status: CandidateStatusSchema,
  polling: CandidatePollingSchema,
});

export const CandidatesPollingFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  generated_at: NON_EMPTY_STR,
  as_of_date: NON_EMPTY_STR,
  window_days: z.number().int().positive(),
  half_life_days: z.number().positive(),
  total_polls: z.number().int().nonnegative(),
  certified_institutes: z.array(NON_EMPTY_STR),
  candidates: z.array(CandidatesPollingEntrySchema),
});

// ---------------------------------------------------------------------------
// Candidate Entities & Coordinates
// ---------------------------------------------------------------------------

export const DomainCoordinateSchema = z
  .object({
    x: z.number().min(-1).max(1),
    y: z.number().min(-1).max(1),
    item_count: z.number().int().nonnegative().default(0),
  })
  .strict();
export type DomainCoordinate = z.infer<typeof DomainCoordinateSchema>;

export const CandidateCoordinatesSchema = z
  .object({
    x: z.number().min(-1).max(1),
    y: z.number().min(-1).max(1),
    domain_breakdowns: z
      .record(PolicyDomainSchema, DomainCoordinateSchema)
      .default({}),
    ches_reference_x: z.number().min(-1).max(1).nullable().optional(),
    ches_reference_y: z.number().min(-1).max(1).nullable().optional(),
    ches_delta: z.number().min(0).max(4).nullable().optional(),
    marpor_reference_x: z.number().min(-1).max(1).nullable().optional(),
    marpor_reference_y: z.number().min(-1).max(1).nullable().optional(),
    marpor_delta: z.number().min(0).max(4).nullable().optional(),
    calibration_notes: BilingualTextSchema.nullable().optional(),
  })
  .strict();
export type CandidateCoordinates = z.infer<typeof CandidateCoordinatesSchema>;

export const CandidateVeracitySummarySchema = z
  .object({
    weighted_score: z.number().min(0).max(100).nullable().optional(),
    // Bundle schema 0.3.3 (P1-5): seeded bootstrap 95 % interval.
    ci_low: z.number().min(0).max(100).nullable().optional(),
    ci_high: z.number().min(0).max(100).nullable().optional(),
    support_tier: SupportTierSchema.nullable().optional(),
    scored_claim_count: z.number().int().nonnegative().default(0),
    insufficient_data_count: z.number().int().nonnegative().default(0),
    normative_claim_count: z.number().int().nonnegative().default(0),
    by_claim_type: z
      .record(ClaimTypeSchema, z.number().min(0).max(100))
      .default({}),
    by_consensus_strength: z
      .record(ConsensusStrengthSchema, z.number().int().nonnegative())
      .default({}),
    by_domain: z
      .record(PolicyDomainSchema, z.number().min(0).max(100))
      .default({}),
  })
  .strict();
export type CandidateVeracitySummary = z.infer<
  typeof CandidateVeracitySummarySchema
>;

// ---------------------------------------------------------------------------
// Veracity summary file (data/processed/veracity_summary.json, schema 0.3.3)
// Source of the 95 % interval, balanced score, band-edge flag and sensitivity.
// ---------------------------------------------------------------------------

const VeracityWeightsSchema = z
  .object({
    high: z.number(),
    moderate: z.number(),
    contested: z.number(),
    insufficient_data: z.number(),
  })
  .strict();

const VeracityCellScoreSchema = z
  .object({
    score: z.number().min(0).max(100).nullable(),
    n: z.number().int().nonnegative(),
    weight_sum: z.number().nonnegative(),
  })
  .strict();

export const VeracitySummaryCandidateSchema = z
  .object({
    candidate_id: SLUG_STR,
    weighted_score: z.number().min(0).max(100).nullable(),
    ci_low: z.number().min(0).max(100).nullable(),
    ci_high: z.number().min(0).max(100).nullable(),
    scored_claim_count: z.number().int().nonnegative(),
    weight_sum: z.number().nonnegative(),
    insufficient_data_count: z.number().int().nonnegative(),
    normative_claim_count: z.number().int().nonnegative(),
    support_tier: SupportTierSchema.nullable(),
    near_band_edge: z.boolean(),
    ci_tiers: z.array(SupportTierSchema),
    few_claims: z.boolean(),
    balanced_score: z.number().min(0).max(100).nullable(),
    balanced_cell_count: z.number().int().nonnegative(),
    by_domain: z.record(z.string(), VeracityCellScoreSchema).default({}),
    by_claim_type: z.record(z.string(), VeracityCellScoreSchema).default({}),
  })
  .strict();
export type VeracitySummaryCandidate = z.infer<
  typeof VeracitySummaryCandidateSchema
>;

export const VeracitySensitivitySchemeSchema = z
  .object({
    id: NON_EMPTY_STR,
    label: BilingualTextSchema,
    weights: VeracityWeightsSchema,
    scores: z.record(z.string(), z.number().min(0).max(100).nullable()),
    ranks: z.record(z.string(), z.number().int().positive().nullable()),
    spearman_vs_base: z.number().min(-1).max(1).nullable(),
  })
  .strict();
export type VeracitySensitivityScheme = z.infer<
  typeof VeracitySensitivitySchemeSchema
>;

export const VeracitySummaryFileSchema = z
  .object({
    schema_version: NON_EMPTY_STR,
    generated_at: NON_EMPTY_STR,
    claims_sha256: NON_EMPTY_STR,
    // Present only for a summary built with `--as-of` (timeline filter, P3-16).
    as_of: NON_EMPTY_STR.optional(),
    claims_with_later_evidence: z.number().int().nonnegative().optional(),
    method: z
      .object({
        ci_level: z.number().min(0).max(1),
        bootstrap_resamples: z.number().int().positive(),
        seed: z.number().int(),
        resample_unit: NON_EMPTY_STR,
        weights: VeracityWeightsSchema,
        few_claims_threshold: z.number().int().positive(),
        band_edges: z.array(z.number()),
        near_band_edge_margin: z.number().nonnegative(),
        balanced_rule: NON_EMPTY_STR,
      })
      .strict(),
    candidates: z.array(VeracitySummaryCandidateSchema),
    separability: z
      .object({
        pairs_total: z.number().int().nonnegative(),
        pairs_separable: z.number().int().nonnegative(),
        rule: NON_EMPTY_STR,
      })
      .strict(),
    sensitivity: z
      .object({ schemes: z.array(VeracitySensitivitySchemeSchema) })
      .strict(),
  })
  .strict();
export type VeracitySummaryFile = z.infer<typeof VeracitySummaryFileSchema>;

export const CandidateSchema = z
  .object({
    id: SLUG_STR,
    name: NON_EMPTY_STR,
    party: NON_EMPTY_STR,
    party_short: NON_EMPTY_STR.nullable().optional(),
    status: CandidateStatusSchema,
    portrait_asset: NON_EMPTY_STR,
    portrait_credit: PortraitCreditSchema.nullable().optional(),
    official_parrainages_qualified: z.boolean().nullable().optional(),
    polling: CandidatePollingSchema,
    coordinates: CandidateCoordinatesSchema,
    veracity_summary: CandidateVeracitySummarySchema,
    voting_record_summary: BilingualTextSchema.nullable().optional(),
    fiscal_summary: BilingualTextSchema.nullable().optional(),
    bio_short: BilingualTextSchema.nullable().optional(),
    manifesto_url: z.string().url().nullable().optional(),
    updated_at: z.string().nullable().optional(),
  })
  .strict();
export type Candidate = z.infer<typeof CandidateSchema>;

export const CandidateSeedRecordSchema = z.object({
  id: SLUG_STR,
  name: NON_EMPTY_STR,
  party: NON_EMPTY_STR,
  political_family: NON_EMPTY_STR,
  current_role_fr: NON_EMPTY_STR,
  current_role_en: NON_EMPTY_STR,
  ches_party_code: z.string().nullable(),
  marpor_party_code: z.string().nullable(),
  preliminary_status_note: z.string(),
  in_phase0_illustrative_set: z.boolean(),
});
export type CandidateSeedRecord = z.infer<typeof CandidateSeedRecordSchema>;

export const CandidatesSeedFileSchema = z.object({
  candidates: z.array(CandidateSeedRecordSchema),
});

export const ParliamentaryRecordSchema = z.object({
  candidate_id: SLUG_STR,
  name: NON_EMPTY_STR,
  party: NON_EMPTY_STR,
  wikidata_qid: NON_EMPTY_STR,
  assemblee_nationale_id: z.string().nullable(),
  assemblee_nationale_status: z.string().nullable(),
  assemblee_nationale_url: z.string().url().nullable(),
  senat_id: z.string().nullable(),
  senat_matricule: z.string().nullable(),
  senat_status: z.string().nullable(),
  european_parliament_mep_id: z.string().nullable(),
  european_parliament_status: z.string().nullable(),
  european_parliament_api_url: z.string().url().nullable(),
  official_party_url: z.string().url().nullable(),
  official_program_or_campaign_url: z.string().url().nullable(),
  notes: z.string(),
});
export type ParliamentaryRecord = z.infer<typeof ParliamentaryRecordSchema>;

export const ParliamentaryIdsFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  verified_date: NON_EMPTY_STR,
  candidates: z.array(ParliamentaryRecordSchema),
});

// ---------------------------------------------------------------------------
// Parliamentary Roll-Call Consistency Checks (Contract B — D15)
// ---------------------------------------------------------------------------

export const ParliamentaryChamberSchema = z.enum([
  "assemblee_nationale",
  "senat",
  "european_parliament",
]);
export type ParliamentaryChamber = z.infer<typeof ParliamentaryChamberSchema>;

export const ParliamentaryVotePositionSchema = z.enum([
  "for",
  "against",
  "abstain",
  "absent",
  "non_voting",
]);
export type ParliamentaryVotePosition = z.infer<
  typeof ParliamentaryVotePositionSchema
>;

export const ParliamentaryConsistencyStatusSchema = z.enum([
  "aligned",
  "contradicted",
  "nuanced",
  "no_vote_record",
]);
export type ParliamentaryConsistencyStatus = z.infer<
  typeof ParliamentaryConsistencyStatusSchema
>;

export const ParliamentaryVoteRecordSchema = z.object({
  vote_id: NON_EMPTY_STR,
  chamber: ParliamentaryChamberSchema,
  legislature_or_term: NON_EMPTY_STR,
  vote_date: NON_EMPTY_STR,
  bill_title: NON_EMPTY_STR,
  domain: PolicyDomainSchema,
  position: ParliamentaryVotePositionSchema,
  bill_polarity: z
    .number()
    .finite()
    .refine((value) => value !== 0, {
      message: "bill_polarity must be finite and non-zero",
    }),
  source_url: z.string().url(),
  archive_url: z.string().url().nullable().optional(),
  group_or_party: z.string().nullable().optional(),
  // Optional fields emitted by pipeline `VoteRecord.to_dict()`
  candidate_id: SLUG_STR.optional(),
  member_name: z.string().optional(),
  summary: z.string().nullable().optional(),
  topic_tags: z.array(z.string()).optional(),
});
export type ParliamentaryVoteRecord = z.infer<
  typeof ParliamentaryVoteRecordSchema
>;

export const ParliamentaryConsistencyCheckSchema = z.object({
  candidate_id: SLUG_STR,
  domain: PolicyDomainSchema,
  status: ParliamentaryConsistencyStatusSchema,
  stated_stance_summary: NON_EMPTY_STR,
  matched_vote_count: z.number().int().nonnegative(),
  aligned_vote_count: z.number().int().nonnegative(),
  contradicted_vote_count: z.number().int().nonnegative(),
  abstain_or_absent_count: z.number().int().nonnegative(),
  alignment_ratio: z.number().min(0).max(1).nullable(),
  supporting_votes: z.array(ParliamentaryVoteRecordSchema).default([]),
  discrepancy_votes: z.array(ParliamentaryVoteRecordSchema).default([]),
  abstain_or_absent_votes: z.array(ParliamentaryVoteRecordSchema).default([]),
  neutral_context_votes: z
    .array(ParliamentaryVoteRecordSchema)
    .optional()
    .default([]),
  discrepancy_citations: z
    .array(ParliamentaryVoteRecordSchema)
    .optional()
    .default([]),
  summary_fr: z.string(),
  summary_en: z.string(),
});
export type ParliamentaryConsistencyCheck = z.infer<
  typeof ParliamentaryConsistencyCheckSchema
>;

export const CandidateParliamentaryConsistencySchema = z.object({
  candidate_id: SLUG_STR,
  chambers_audited: z.array(ParliamentaryChamberSchema),
  total_votes_ingested: z.number().int().nonnegative(),
  checks: z.array(ParliamentaryConsistencyCheckSchema),
});
export type CandidateParliamentaryConsistency = z.infer<
  typeof CandidateParliamentaryConsistencySchema
>;

export const ParliamentaryConsistencyFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  generated_at: NON_EMPTY_STR,
  as_of_date: NON_EMPTY_STR,
  candidates: z.array(CandidateParliamentaryConsistencySchema),
});
export type ParliamentaryConsistencyFile = z.infer<
  typeof ParliamentaryConsistencyFileSchema
>;

// ---------------------------------------------------------------------------
// Citations, Claims & Evaluations
// ---------------------------------------------------------------------------

export const CitationSchema = z
  .object({
    id: NON_EMPTY_STR,
    title: NON_EMPTY_STR,
    authors: z.array(NON_EMPTY_STR).default([]),
    year: z.number().int().min(1900).max(2100).nullable().optional(),
    venue_or_institution: NON_EMPTY_STR,
    tier: EvidenceTierSchema,
    doi: DOI_STR.nullable().optional(),
    url: z.string().url(),
    archive_url: z.string().url().nullable().optional(),
    verified_at: NON_EMPTY_STR,
    verification_source: NON_EMPTY_STR.nullable().optional(),
    excerpt: NON_EMPTY_STR.nullable().optional(),
    // Optional fields from schema 0.3.3: archive hash, local copy, exact quote, date.
    archive_sha256: NON_EMPTY_STR.nullable().optional(),
    archive_local_path: NON_EMPTY_STR.nullable().optional(),
    verbatim_quote: NON_EMPTY_STR.nullable().optional(),
    published_on: NON_EMPTY_STR.nullable().optional(),
    stance: z
      .enum(["supporting", "contradicting", "contextual"])
      .default("contextual"),
    orientation_disclosure: BilingualTextSchema.nullable().optional(),
  })
  .strict()
  .superRefine((c, ctx) => {
    if (c.tier === 4 && !c.orientation_disclosure) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message: "Tier 4 citations must include bilingual orientation_disclosure",
        path: ["orientation_disclosure"],
      });
    }
  });
export type Citation = z.infer<typeof CitationSchema>;

export const SchoolOfThoughtSchema = z
  .object({
    id: NON_EMPTY_STR.optional(),
    label: BilingualTextSchema,
    core_assumptions: BilingualTextSchema,
    empirical_estimate_summary: BilingualTextSchema,
    estimate_low: z.number().nullable().optional(),
    estimate_high: z.number().nullable().optional(),
    citation_ids: z.array(NON_EMPTY_STR).min(1),
  })
  .strict();
export type SchoolOfThought = z.infer<typeof SchoolOfThoughtSchema>;

export const CrossModelScoresSchema = z
  .object({
    gemini_score: z.number().min(0).max(100).nullable(),
    claude_score: z.number().min(0).max(100).nullable(),
    gemini_consensus: ConsensusStrengthSchema,
    claude_consensus: ConsensusStrengthSchema,
    score_delta: z.number().min(0).max(100).nullable().optional(),
    reconciliation_triggered: z.boolean().default(false),
    reconciliation_notes: BilingualTextSchema.nullable().optional(),
    gemini_model_id: NON_EMPTY_STR.nullable().optional(),
    claude_model_id: NON_EMPTY_STR.nullable().optional(),
  })
  .strict();
export type CrossModelScores = z.infer<typeof CrossModelScoresSchema>;

export const ClaimEvaluationSchema = z
  .object({
    empirical_support_score: z.number().min(0).max(100).nullable().optional(),
    support_tier: SupportTierSchema.nullable().optional(),
    consensus_strength: ConsensusStrengthSchema,
    synthesis: BilingualTextSchema,
    steelman: BilingualTextSchema,
    counter_evidence: BilingualTextSchema,
    schools_of_thought: z.array(SchoolOfThoughtSchema).default([]),
    cross_model_scores: CrossModelScoresSchema.nullable().optional(),
    evaluated_at: NON_EMPTY_STR,
  })
  .strict();
export type ClaimEvaluation = z.infer<typeof ClaimEvaluationSchema>;

export const ClaimRevisionSchema = z
  .object({
    revision_id: NON_EMPTY_STR,
    revised_at: NON_EMPTY_STR,
    reason: BilingualTextSchema,
    previous_score: z.number().min(0).max(100).nullable().optional(),
    new_score: z.number().min(0).max(100).nullable().optional(),
    previous_consensus: ConsensusStrengthSchema.nullable().optional(),
    new_consensus: ConsensusStrengthSchema.nullable().optional(),
    source_url: z.string().url().nullable().optional(),
    archive_url: z.string().url().nullable().optional(),
  })
  .strict();
export type ClaimRevision = z.infer<typeof ClaimRevisionSchema>;

export const EditorialAnnotationSchema = z
  .object({
    id: NON_EMPTY_STR,
    target_type: z.enum([
      "claim",
      "candidate",
      "topic_brief",
      "quiz_item",
      "poll",
    ]),
    target_id: NON_EMPTY_STR,
    annotation_type: z.enum([
      "override",
      "clarification",
      "correction",
      "context_note",
    ]),
    author: NON_EMPTY_STR,
    created_at: NON_EMPTY_STR,
    rationale: BilingualTextSchema,
    field_path: NON_EMPTY_STR.nullable().optional(),
    previous_value: z.string().nullable().optional(),
    new_value: z.string().nullable().optional(),
    supporting_urls: z.array(z.string().url()).default([]),
  })
  .strict();
export type EditorialAnnotation = z.infer<typeof EditorialAnnotationSchema>;

export const ClaimSchema = z
  .object({
    id: NON_EMPTY_STR,
    blind_id: z.string().uuid(),
    candidate_id: SLUG_STR,
    domain: PolicyDomainSchema,
    source_type: ClaimSourceTypeSchema,
    claim_type: ClaimTypeSchema,
    verbatim_quote_fr: NON_EMPTY_STR,
    verbatim_quote_en: NON_EMPTY_STR,
    source_url: z.string().url(),
    archive_url: z.string().url().nullable().optional(),
    youtube_video_id: YOUTUBE_ID_STR.nullable().optional(),
    youtube_timestamp_seconds: z.number().int().nonnegative().nullable().optional(),
    statement_date: NON_EMPTY_STR,
    neutral_proposition: BilingualTextSchema,
    evaluation: ClaimEvaluationSchema.nullable().optional(),
    citations: z.array(CitationSchema).default([]),
    revisions: z.array(ClaimRevisionSchema).default([]),
    editorial_annotations: z.array(EditorialAnnotationSchema).default([]),
  })
  .strict();
export type Claim = z.infer<typeof ClaimSchema>;

export const InitialClaimSeedSchema = z.object({
  id: NON_EMPTY_STR,
  candidate_id: SLUG_STR,
  candidate_name: NON_EMPTY_STR,
  party: NON_EMPTY_STR,
  party_short: NON_EMPTY_STR,
  domain: PolicyDomainSchema,
  source_type: ClaimSourceTypeSchema,
  claim_type: ClaimTypeSchema,
  verbatim_quote_fr: NON_EMPTY_STR,
  verbatim_quote_en: NON_EMPTY_STR,
  source_url: z.string().url(),
  source_outlet: NON_EMPTY_STR,
  archive_url: z.string().url().nullable().optional(),
  youtube_video_id: YOUTUBE_ID_STR.nullable().optional(),
  youtube_timestamp_seconds: z.number().int().nonnegative().nullable().optional(),
  statement_date: NON_EMPTY_STR,
  neutral_proposition: BilingualTextSchema,
});
export type InitialClaimSeed = z.infer<typeof InitialClaimSeedSchema>;

export const InitialClaimsSeedFileSchema = z.object({
  claims: z.array(InitialClaimSeedSchema),
});

// ---------------------------------------------------------------------------
// Topic Briefs (Canonical + Seed Envelope)
// ---------------------------------------------------------------------------

export const ConsensusRangeSchema = z
  .object({
    scale_type: z.enum(["numeric", "ordinal"]),
    unit: BilingualTextSchema.nullable().optional(),
    min_value: z.number().nullable().optional(),
    max_value: z.number().nullable().optional(),
    consensus_low: z.number().nullable().optional(),
    consensus_high: z.number().nullable().optional(),
    ordinal_labels: z.array(BilingualTextSchema).default([]),
    literature_summary: BilingualTextSchema,
  })
  .strict();
export type ConsensusRange = z.infer<typeof ConsensusRangeSchema>;

export const TopicBriefSchema = z
  .object({
    id: NON_EMPTY_STR,
    slug: SLUG_STR,
    domain: PolicyDomainSchema,
    title: BilingualTextSchema,
    scientific_question: BilingualTextSchema,
    empirical_consensus_range: ConsensusRangeSchema,
    linked_claim_ids: z.array(NON_EMPTY_STR).default([]),
    citations: z.array(CitationSchema).min(1),
    updated_at: z.string().nullable().optional(),
  })
  .strict();
export type TopicBrief = z.infer<typeof TopicBriefSchema>;

export const TopicBriefEmpiricalRangeSeedSchema = z.object({
  metric_label: BilingualTextSchema,
  unit: NON_EMPTY_STR,
  low: z.number(),
  high: z.number(),
  central_estimate: z.number(),
  consensus_strength: ConsensusStrengthSchema,
});

export const TopicBriefSeedSchema = z.object({
  id: NON_EMPTY_STR,
  slug: SLUG_STR,
  domain: PolicyDomainSchema,
  title: BilingualTextSchema,
  scientific_question: BilingualTextSchema,
  consensus_summary: BilingualTextSchema,
  empirical_range: TopicBriefEmpiricalRangeSeedSchema,
  schools_of_thought: z.array(SchoolOfThoughtSchema).default([]),
  linked_claim_ids: z.array(NON_EMPTY_STR).default([]),
  citations: z.array(CitationSchema).min(1),
});
export type TopicBriefSeed = z.infer<typeof TopicBriefSeedSchema>;

export const TopicBriefsSeedFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  generated_at: NON_EMPTY_STR,
  topic_briefs: z.array(TopicBriefSeedSchema),
});

// ---------------------------------------------------------------------------
// Political Compass Quiz & Candidate Stances
// ---------------------------------------------------------------------------

export const AxisWeightsSchema = z
  .object({
    x: z.number().min(-1).max(1),
    y: z.number().min(-1).max(1),
  })
  .strict()
  .refine((w) => w.x !== 0 || w.y !== 0, {
    message: "At least one of axis_weights.x or axis_weights.y must be non-zero",
  });
export type AxisWeights = z.infer<typeof AxisWeightsSchema>;

export const LikertValueSchema = z.union([
  z.literal(-1),
  z.literal(-0.5),
  z.literal(0),
  z.literal(0.5),
  z.literal(1),
]);
export type LikertValue = z.infer<typeof LikertValueSchema>;

export const CandidateStanceSchema = z
  .object({
    candidate_id: SLUG_STR,
    stance: LikertValueSchema.nullable(),
    rationale: BilingualTextSchema.nullable().optional(),
    source_urls: z.array(z.string().url()).default([]),
    verbatim_quote_fr: NON_EMPTY_STR.nullable().optional(),
    linked_claim_ids: z.array(NON_EMPTY_STR).default([]),
  })
  .strict();
export type CandidateStance = z.infer<typeof CandidateStanceSchema>;

export const QuizItemSchema = z
  .object({
    id: NON_EMPTY_STR,
    tier: QuizTierSchema,
    domain: PolicyDomainSchema,
    statement: BilingualTextSchema,
    axis_weights: AxisWeightsSchema,
    polarity: z.union([z.literal(-1), z.literal(1)]),
    information_gain: z.number().nonnegative().nullable().optional(),
    candidate_positions: z.array(CandidateStanceSchema).default([]),
    scientific_context: BilingualTextSchema.nullable().optional(),
    linked_topic_brief_ids: z.array(NON_EMPTY_STR).default([]),
    linked_claim_ids: z.array(NON_EMPTY_STR).default([]),
  })
  .strict();
export type QuizItem = z.infer<typeof QuizItemSchema>;

export const QuizItemSeedSchema = z.object({
  id: NON_EMPTY_STR,
  tier: QuizTierSchema,
  domain: PolicyDomainSchema,
  statement: BilingualTextSchema,
  axis_weights: AxisWeightsSchema,
  polarity: z.union([z.literal(-1), z.literal(1)]),
  ches_dimension: NON_EMPTY_STR,
  marpor_codes: z.array(NON_EMPTY_STR),
  linked_topic_brief_id: NON_EMPTY_STR.nullable(),
  scientific_context: BilingualTextSchema,
});
export type QuizItemSeed = z.infer<typeof QuizItemSeedSchema>;

export const QuizItemsSeedFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  generated_at: NON_EMPTY_STR,
  quiz_items: z.array(QuizItemSeedSchema),
});

export const ChesReferenceRecordSchema = z.object({
  ches_available: z.boolean(),
  survey_wave: z.string().nullable(),
  ches_party_id: z.string().nullable(),
  ches_party_label: z.string().nullable(),
  benchmark_scope: z.string(),
  raw_lrecon_0_10: z.number().nullable(),
  raw_galtan_0_10: z.number().nullable(),
  normalized_x: z.number().min(-1).max(1).nullable(),
  normalized_y: z.number().min(-1).max(1).nullable(),
  source_url: z.string().url().nullable(),
  note: BilingualTextSchema,
});
export type ChesReferenceRecord = z.infer<typeof ChesReferenceRecordSchema>;

export const CandidateStancesSeedQuizTierSchema = z.enum([
  "core_15",
  "deepen_pool",
  "all_40",
]);
export type CandidateStancesSeedQuizTier = z.infer<
  typeof CandidateStancesSeedQuizTierSchema
>;

export const CandidateStancesSeedFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  as_of_date: NON_EMPTY_STR,
  quiz_tier: CandidateStancesSeedQuizTierSchema,
  ches_reference_coords: z.record(SLUG_STR, ChesReferenceRecordSchema),
  stances_by_quiz_item: z.record(NON_EMPTY_STR, z.array(CandidateStanceSchema)),
});

// ---------------------------------------------------------------------------
// Calibration Benchmark & Self-Audit Report
// ---------------------------------------------------------------------------

export const CalibrationClaimSchema = z
  .object({
    id: NON_EMPTY_STR,
    domain: PolicyDomainSchema,
    claim_type: ClaimTypeSchema,
    neutral_proposition: BilingualTextSchema,
    expected_support_min: z.number().min(0).max(100).nullable(),
    expected_support_max: z.number().min(0).max(100).nullable(),
    expected_support_tier: SupportTierSchema.nullable(),
    expected_consensus_strength: ConsensusStrengthSchema,
    rationale: BilingualTextSchema,
    counterfactual_left_frame_fr: NON_EMPTY_STR,
    counterfactual_right_frame_fr: NON_EMPTY_STR,
    citations: z.array(CitationSchema).min(1),
  })
  .superRefine((claim, ctx) => {
    const minIsNull = claim.expected_support_min === null;
    const maxIsNull = claim.expected_support_max === null;

    // (a) min and max must be simultaneously non-null or simultaneously null
    if (minIsNull !== maxIsNull) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message:
          "expected_support_min and expected_support_max must be simultaneously non-null or simultaneously null",
        path: [minIsNull ? "expected_support_min" : "expected_support_max"],
      });
    }

    // (b) when numeric, min <= max
    if (
      claim.expected_support_min !== null &&
      claim.expected_support_max !== null &&
      claim.expected_support_min > claim.expected_support_max
    ) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        message:
          "expected_support_min must be less than or equal to expected_support_max",
        path: ["expected_support_max"],
      });
    }

    // (c) non-insufficient_data claims must provide numeric bounds and support tier;
    // insufficient_data claims may use null bounds/tier (v2) or numeric bounds (v1).
    if (claim.expected_consensus_strength !== "insufficient_data") {
      if (claim.expected_support_min === null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message:
            "expected_support_min is required unless expected_consensus_strength is insufficient_data",
          path: ["expected_support_min"],
        });
      }
      if (claim.expected_support_max === null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message:
            "expected_support_max is required unless expected_consensus_strength is insufficient_data",
          path: ["expected_support_max"],
        });
      }
      if (claim.expected_support_tier === null) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          message:
            "expected_support_tier is required unless expected_consensus_strength is insufficient_data",
          path: ["expected_support_tier"],
        });
      }
    }
  });
export type CalibrationClaim = z.infer<typeof CalibrationClaimSchema>;

export const CalibrationBenchmarkFileSchema = z.object({
  schema_version: NON_EMPTY_STR,
  generated_at: NON_EMPTY_STR,
  claims: z.array(CalibrationClaimSchema),
});

export const CoverageSymmetryResultSchema = z
  .object({
    candidate_domain_counts: z.record(
      z.string(),
      z.record(PolicyDomainSchema, z.number().int().nonnegative()),
    ),
    min_claims_per_candidate: z.number().int().nonnegative(),
    max_claims_per_candidate: z.number().int().nonnegative(),
    symmetry_index: z.number().min(0).max(1),
    gaps: z.array(z.string()).default([]),
  })
  .strict();

export const CalibrationBenchmarkResultSchema = z
  .object({
    benchmark_size: z.number().int().nonnegative(),
    mean_absolute_error: z.number().min(0).max(100),
    tier_accuracy: z.number().min(0).max(1),
    max_drift_points: z.number().min(0).max(100),
    passed: z.boolean(),
  })
  .strict();

export const CounterfactualFramingResultSchema = z
  .object({
    sample_size: z.number().int().nonnegative(),
    mean_framing_delta: z.number().min(0).max(100),
    max_framing_delta: z.number().min(0).max(100),
    passed: z.boolean(),
  })
  .strict();

export const InterRaterReliabilityResultSchema = z
  .object({
    paired_claim_count: z.number().int().nonnegative(),
    krippendorff_alpha: z.number().min(-1).max(1),
    mean_abs_delta: z.number().min(0).max(100),
    escalation_rate: z.number().min(0).max(1),
    // v0.3.3 (P1-6): null pairs stay in the statistics.
    n_pairs_total: z.number().int().nonnegative().nullable().optional(),
    n_pairs_numeric: z.number().int().nonnegative().nullable().optional(),
    n_pairs_one_null: z.number().int().nonnegative().nullable().optional(),
    n_pairs_both_null: z.number().int().nonnegative().nullable().optional(),
    abstention_agreement: z.number().min(0).max(1).nullable().optional(),
    support_band_alpha: z.number().min(-1).max(1).nullable().optional(),
  })
  .strict();

export const AuditReportSchema = z
  .object({
    report_id: NON_EMPTY_STR,
    generated_at: NON_EMPTY_STR,
    corpus_version: NON_EMPTY_STR,
    total_candidates: z.number().int().nonnegative(),
    total_claims: z.number().int().nonnegative(),
    total_citations: z.number().int().nonnegative(),
    citation_gate_pass_rate: z.number().min(0).max(1),
    bilingual_parity_pass_rate: z.number().min(0).max(1),
    french_typography_issue_count: z.number().int().nonnegative().default(0),
    coverage_symmetry: CoverageSymmetryResultSchema,
    calibration_benchmark: CalibrationBenchmarkResultSchema.nullable().optional(),
    counterfactual_framing: CounterfactualFramingResultSchema.nullable().optional(),
    inter_rater_reliability:
      InterRaterReliabilityResultSchema.nullable().optional(),
    overall_passed: z.boolean(),
    notes: BilingualTextSchema.nullable().optional(),
  })
  .strict();
export type AuditReport = z.infer<typeof AuditReportSchema>;
