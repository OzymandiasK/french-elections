import type { BilingualText, CandidateStatus, PolicyDomain } from "@/lib/schemas";

/**
 * Slim serializable candidate projection passed from Server Components into
 * Topics/Briefs Client Components so RSC payloads stay lean while preserving
 * full Mode Masqué veil data (blindSealUrl + maskedLetter).
 */
export interface BriefCandidateSummary {
  id: string;
  name: string;
  shortName: string;
  party: string;
  partyShort: string;
  status: CandidateStatus;
  maskedLetter: string;
  portraitPlateUrl: string;
  blindSealUrl: string;
  ringColor: string;
  /** Optional calibrated Édition Nuit ring stroke color. */
  ringColorDark?: string;
  pollingPct: number;
}

/**
 * Lightweight metadata summary for adjacent or same-domain brief navigation.
 */
export interface BriefNavLink {
  id: string;
  slug: string;
  domain: PolicyDomain;
  title: BilingualText;
}
