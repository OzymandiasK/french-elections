import type { BilingualText, ConsensusStrength, PolicyDomain } from "@/lib/schemas";

export type { QuizPhase } from "./ordering";

export type LikertBucketKey = "-1" | "-0.5" | "0" | "0.5" | "1" | "skip";

export interface QuestionHistogramBucket {
  "-1": number;
  "-0.5": number;
  "0": number;
  "0.5": number;
  "1": number;
  skip: number;
  priority2x: number;
  total: number;
}

export interface QuizStatsSnapshot {
  totalCompletions: number;
  threshold: number;
  thresholdMet: boolean;
  gridBins: number;
  densityGrid: number[][] | null;
  questionHistograms: Record<string, QuestionHistogramBucket> | null;
  topMatchCounts: Record<string, number> | null;
  disclaimer: BilingualText;
  privacyNote: BilingualText;
  storageBackend: "memory_sharded" | "firestore_sharded";
  updatedAt: string;
}

export interface QuizTopicBriefLink {
  id: string;
  slug: string;
  domain: PolicyDomain;
  title: BilingualText;
  consensusStrength: ConsensusStrength;
  citationCount: number;
}

export interface SharedQuizPlacement {
  x: number;
  y: number;
  topMatches: Array<{ candidateId: string; pct: number }>;
}
