import fs from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import { hasLocale } from "next-intl";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { routing, type AppLocale } from "@/i18n/routing";
import { getCorpusData } from "@/lib/data";
import { buildPageMetadata } from "@/lib/seo";
import { MethodologyView } from "@/components/methode/MethodologyView";
import type { BlindBatchMetadata } from "@/components/methode/CrossModelReliabilityPanel";
import type { LightweightCandidate } from "@/components/methode/exporters";

/**
 * Safely read non-identifying public metadata for Blinded Batch 001
 * (`batch_001_envelope.json` and pass completion counts) without ever
 * accessing `relink_vault.json` or exposing internal model codenames.
 */
function readBlindBatchMetadata(fallbackAsOfDate: string, fallbackClaimsCount: number): BlindBatchMetadata {
  const blindDir = path.resolve(process.cwd(), "..", "data", "blind");
  let batchId = "batch-2026-12-15-001";
  let createdAt = `${fallbackAsOfDate}T00:00:00Z`;
  let propositionCount = fallbackClaimsCount;
  let geminiScoredCount = 0;
  let geminiEvaluatedAt: string | null = null;
  let claudeScoredCount = 0;

  try {
    const envPath = path.join(blindDir, "batch_001_envelope.json");
    if (fs.existsSync(envPath)) {
      const parsed = JSON.parse(fs.readFileSync(envPath, "utf-8")) as {
        batch_id?: string;
        created_at?: string;
        propositions?: unknown[];
      };
      if (typeof parsed.batch_id === "string") batchId = parsed.batch_id;
      if (typeof parsed.created_at === "string") createdAt = parsed.created_at;
      if (Array.isArray(parsed.propositions)) {
        propositionCount = parsed.propositions.length;
      }
    }
  } catch {
    // Fall back cleanly to summary counts
  }

  try {
    const gemPath = path.join(blindDir, "gemini_batch_001_scores.json");
    if (fs.existsSync(gemPath)) {
      const parsed = JSON.parse(fs.readFileSync(gemPath, "utf-8")) as {
        evaluated_at?: string;
        items?: unknown[];
      };
      if (Array.isArray(parsed.items)) {
        geminiScoredCount = parsed.items.length;
      }
      if (typeof parsed.evaluated_at === "string") {
        geminiEvaluatedAt = parsed.evaluated_at;
      }
    }
  } catch {
    // Ignore optional blind pass file errors
  }

  try {
    const claudePath = path.join(blindDir, "claude_batch_001_scores.json");
    if (fs.existsSync(claudePath)) {
      const parsed = JSON.parse(fs.readFileSync(claudePath, "utf-8")) as {
        items?: unknown[];
      };
      if (Array.isArray(parsed.items)) {
        claudeScoredCount = parsed.items.length;
      }
    }
  } catch {
    // Ignore optional blind pass file errors
  }

  return {
    batchId,
    createdAt,
    propositionCount,
    geminiScoredCount,
    geminiEvaluatedAt,
    claudeScoredCount,
  };
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const resolvedLocale: AppLocale = hasLocale(routing.locales, locale)
    ? locale
    : routing.defaultLocale;
  const t = await getTranslations({ locale: resolvedLocale, namespace: "meta" });
  return buildPageMetadata({
    locale: resolvedLocale,
    routePath: "/methode",
    title: t("methodeTitle"),
    description: t("methodeDescription"),
    siteName: t("siteTitle"),
  });
}

export default async function MethodePage({
  params,
}: {
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const corpus = getCorpusData();

  // Strip duplicate nested `claims` array from candidate objects since `corpus.claims` is passed flat
  const lightweightCandidates: LightweightCandidate[] = corpus.candidates.map(
    ({ claims: _omitted, ...rest }) => {
      void _omitted;
      return rest;
    },
  );

  const batchMeta = readBlindBatchMetadata(
    corpus.summary.asOfDate,
    corpus.summary.totalExtractedClaims,
  );

  return (
    <MethodologyView
      summary={corpus.summary}
      candidates={lightweightCandidates}
      polls={corpus.polls}
      topicBriefs={corpus.topicBriefs}
      quizItems={corpus.quizItems}
      calibrationClaims={corpus.calibrationClaims}
      claims={corpus.claims}
      portraitCredits={corpus.portraitCredits}
      auditReport={corpus.auditReport}
      veracitySummary={corpus.veracitySummary}
      batchMeta={batchMeta}
    />
  );
}
