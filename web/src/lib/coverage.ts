import type { AppLocale } from "@/i18n/routing";
import { CORE_DOMAINS, type PolicyDomain } from "./schemas";
import { NNBSP } from "./typography";

/**
 * Minimum fraction of stance-hydrated benchmark propositions (40 items when
 * `core_15` + `deepen_pool` are both hydrated) that must be coded for a
 * candidate's 2D compass placement to be treated as full-coverage. Below this
 * threshold (e.g. Teddy Riner with 7/40 documented positions), the UI surfaces
 * a quiet Edition I — L’Enquête dashed outer ring and editorial caveat.
 */
export const PARTIAL_COVERAGE_THRESHOLD = 0.5;

/**
 * Minimum number of reconciled, scored verifiable claims required before a
 * candidate's consensus-weighted veracity percentage leaves the pilot-sample
 * regime. Candidates with `1 <= scored_claim_count < 8` display a quiet
 * "Échantillon pilote · N = X" / "Pilot sample · N = X" footnote so early
 * small-sample scores are never conflated with mature-corpus audits.
 * Candidates with `scored_claim_count === 0` retain their unscored
 * "audit in progress" messaging.
 */
export const MIN_RELIABLE_VERACITY_CLAIMS = 8;

/**
 * Returns `true` when a candidate has at least one coded proposition but fewer
 * than `PARTIAL_COVERAGE_THRESHOLD` (`50%`) of stance-hydrated benchmark items
 * documented. Candidates with `0` coded stances are excluded here because they
 * already use the separate "stances pending" / indicative-coordinate treatment.
 */
export function isPartialStanceCoverage(
  codedStanceCount: number,
  totalStanceItems: number,
): boolean {
  if (!Number.isFinite(codedStanceCount) || !Number.isFinite(totalStanceItems)) {
    return false;
  }
  return (
    totalStanceItems > 0 &&
    codedStanceCount > 0 &&
    codedStanceCount / totalStanceItems < PARTIAL_COVERAGE_THRESHOLD
  );
}

/**
 * Returns `true` when a candidate has a non-zero veracity sample that remains
 * below `MIN_RELIABLE_VERACITY_CLAIMS` (`1 <= scoredClaimCount < 8`).
 * Returns `false` for `0` (audit pending) and for mature samples (`>= 8`).
 */
export function isPilotVeracitySample(scoredClaimCount: number): boolean {
  if (!Number.isFinite(scoredClaimCount)) {
    return false;
  }
  return (
    scoredClaimCount > 0 && scoredClaimCount < MIN_RELIABLE_VERACITY_CLAIMS
  );
}

/**
 * Formats the Mode Masqué–safe bilingual partial-coverage editorial caveat
 * using dynamic `codedStanceCount/totalStanceItems` counts.
 */
export function formatPartialCoverageCaveat(
  codedStanceCount: number,
  totalStanceItems: number,
  locale: AppLocale,
): string {
  if (locale === "en") {
    return `Partial coverage (${codedStanceCount}/${totalStanceItems} documented positions)`;
  }
  return `Couverture partielle (${codedStanceCount}/${totalStanceItems} propositions documentées)`;
}

/**
 * Formats the Mode Masqué–safe bilingual pilot-sample veracity reliability
 * footnote following Imprimerie nationale micro-typography (`\u202F` in FR).
 */
export function formatPilotVeracityLabel(
  scoredClaimCount: number,
  locale: AppLocale,
): string {
  if (locale === "en") {
    return `Pilot sample · N = ${scoredClaimCount}`;
  }
  return `Échantillon pilote · N${NNBSP}=${NNBSP}${scoredClaimCount}`;
}

export const PARTIAL_PROGRAM_GAP_PREFIX = "partial_program:";

export interface ParsedPartialProgramNote {
  raw: string;
  candidateId: string;
  documentedCount: number | null;
  totalDomains: number | null;
  undocumentedDomains: PolicyDomain[];
}

export interface PartitionedSymmetryGaps {
  blockingGaps: string[];
  partialProgramNotes: ParsedPartialProgramNote[];
}

const VALID_POLICY_DOMAIN_SET = new Set<string>(CORE_DOMAINS);
const PARTIAL_PROGRAM_GAP_RE =
  /^partial_program:([^:]+):(\d+)\/(\d+)_domains(?::undocumented=(.*))?$/;

/**
 * Parses a non-blocking `partial_program:` annotation emitted by
 * `compute_coverage_symmetry()` in `pipeline/src/french_elections/audits.py`.
 * Returns `null` for blocking coverage gaps (e.g. `missing:*`, `candidate:*`).
 */
export function parsePartialProgramNote(
  gap: string,
): ParsedPartialProgramNote | null {
  if (!gap.startsWith(PARTIAL_PROGRAM_GAP_PREFIX)) {
    return null;
  }
  const match = PARTIAL_PROGRAM_GAP_RE.exec(gap);
  if (match) {
    const candidateId = match[1] ?? "";
    const documentedCount = Number.parseInt(match[2] ?? "", 10);
    const totalDomains = Number.parseInt(match[3] ?? "", 10);
    const rawUndoc = (match[4] ?? "").trim();
    const undocumentedDomains = rawUndoc
      ? rawUndoc
          .split(",")
          .map((domain) => domain.trim())
          .filter((domain): domain is PolicyDomain =>
            VALID_POLICY_DOMAIN_SET.has(domain),
          )
      : [];

    return {
      raw: gap,
      candidateId,
      documentedCount: Number.isFinite(documentedCount) ? documentedCount : null,
      totalDomains: Number.isFinite(totalDomains) ? totalDomains : null,
      undocumentedDomains,
    };
  }

  const parts = gap.split(":");
  return {
    raw: gap,
    candidateId: parts[1] ?? "",
    documentedCount: null,
    totalDomains: null,
    undocumentedDomains: [],
  };
}

/**
 * Partitions `CoverageSymmetryResult.gaps` into blocking coverage gaps vs.
 * non-blocking `partial_program:` notes (mirroring `audits.py`).
 */
export function partitionSymmetryGaps(
  gaps: readonly string[],
): PartitionedSymmetryGaps {
  const blockingGaps: string[] = [];
  const partialProgramNotes: ParsedPartialProgramNote[] = [];

  for (const gap of gaps) {
    const parsed = parsePartialProgramNote(gap);
    if (parsed !== null) {
      partialProgramNotes.push(parsed);
    } else {
      blockingGaps.push(gap);
    }
  }

  return { blockingGaps, partialProgramNotes };
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * Redacts candidate slug tokens inside published `AuditReport.notes` while
 * Mode Masqué is active so diagnostic footnotes never leak candidate identities
 * (e.g. `riner` in partial-program notes) into masked DOM views.
 */
export function veilAuditNoteForMaskedMode(
  note: string,
  candidateIds: readonly string[],
  locale: AppLocale,
): string {
  const uniqueIds = [...new Set(candidateIds.filter((id) => id.trim().length > 0))]
    .sort((a, b) => b.length - a.length);
  if (uniqueIds.length === 0) {
    return note;
  }
  const replacement =
    locale === "en" ? "veiled contender" : "candidature voilée";
  const pattern = new RegExp(
    `\\b(?:${uniqueIds.map(escapeRegExp).join("|")})\\b`,
    "gi",
  );
  return note.replace(pattern, replacement);
}
