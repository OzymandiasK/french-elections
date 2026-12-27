import { NextResponse } from "next/server";

/**
 * Lightweight zero-cookie liveness and readiness probe for Cloud Run (`europe-west9`)
 * and local container verification.
 *
 * Privacy rules of this code (the Cloud Run request log is separate):
 * - Zero cookies read or set (`Set-Cookie` is never emitted).
 * - This code does not read request metadata.
 * - Does not instantiate Firestore or perform upstream I/O so liveness probes stay
 *   fast and cost-free even when Cloud Run scales from zero.
 */

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

type QuizStatsBackendName = "firestore_sharded" | "memory_sharded";

function resolveConfiguredQuizStatsBackend(): QuizStatsBackendName {
  const explicit = process.env.QUIZ_STATS_BACKEND?.trim().toLowerCase();
  if (explicit === "firestore") {
    return "firestore_sharded";
  }
  if (explicit === "memory") {
    return "memory_sharded";
  }
  if (process.env.FIRESTORE_PROJECT_ID || process.env.K_SERVICE) {
    return "firestore_sharded";
  }
  return "memory_sharded";
}

export function GET(): NextResponse {
  const payload = {
    status: "ok" as const,
    service: process.env.K_SERVICE?.trim() || "french-elections-web",
    region:
      process.env.GCP_REGION?.trim() ||
      process.env.CLOUD_RUN_REGION?.trim() ||
      "local",
    quizStatsBackend: resolveConfiguredQuizStatsBackend(),
    timestamp: new Date().toISOString(),
  };

  return NextResponse.json(payload, {
    status: 200,
    headers: {
      "Cache-Control": "no-store",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
