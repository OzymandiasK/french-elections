import type { HydratedCandidate, HydratedClaim } from "@/lib/data";
import type { CandidateVeracitySummary } from "@/lib/schemas";
import type { CandidateSnapshotPolling } from "./timeline";

export interface PlottedCandidateNode {
  cand: HydratedCandidate;
  /** Live X coordinate in [-1, +1] (domain-recomputed when available) */
  x: number;
  /** Live Y coordinate in [-1, +1] (domain-recomputed when available) */
  y: number;
  /** True when the candidate uses indicative archived party-family/CHES coordinates */
  isIndicativeCoord: boolean;
  /** True when the candidate has < 50% of stance-hydrated benchmark items coded (e.g. 7/40) */
  isPartialCoverage: boolean;
  /** True when candidate is withdrawn or below the 2% active threshold */
  isArchived: boolean;
  /** Live recency-weighted polling stats for the selected campaign timeline snapshot */
  snapshotPolling: CandidateSnapshotPolling;
  /** True when the candidate had 0 certified waves in the selected 90-day timeline window */
  untestedInWindow: boolean;
  /** Claims matching all active lenses (domain, source, claim type, timeline asOf) */
  filteredClaims: readonly HydratedClaim[];
  /** Live consensus-weighted veracity summary over filteredClaims */
  veracity: CandidateVeracitySummary;
  /** True when a claim-level lens (source or claimType) is active and matches 0 claims */
  mutedByClaimLens: boolean;
  /** Circle radius in SVG units (r ∝ √poll%) */
  r: number;
  /** Desaturated mineral-pigment X-axis ring color */
  ringColor: string;
  /** Exact data-projected SVG anchor coordinates */
  anchorX: number;
  anchorY: number;
  /** Collision-resolved SVG display coordinates */
  px: number;
  py: number;
  /** True when resolveCollisions displaced the circle from its exact anchor */
  displaced: boolean;
}
