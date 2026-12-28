import type { HydratedClaim } from "@/lib/data";
import type { BilingualText, EvidenceTier, PolicyDomain } from "@/lib/schemas";
import type { StatementView } from "@/lib/statements";
import { extractYouTubeInfo, type YouTubeEmbedInfo } from "@/components/candidates/copy";
import type { NamedPerson } from "./masking";
import { nameMatcher } from "./masking";

/**
 * The demonstration of one statement, built on the server.
 * It holds only the fields that the page shows, and a flag for each text that names a
 * candidate or a party (masked mode hides those texts).
 * Client components import only the types of this file.
 */

export interface DossierText {
  text: BilingualText;
  /** True when the text names a candidate or a party. */
  named: boolean;
}

export interface DossierSchool {
  label: BilingualText;
  assumptions: BilingualText;
  estimate: BilingualText;
  /** Numbers of the sources in the list below. */
  sources: number[];
  named: boolean;
}

export interface DossierCitation {
  n: number;
  title: string;
  url: string;
  venue: string;
  authors: string[];
  year: number | null;
  doi: string | null;
  archiveUrl: string | null;
  localCopy: boolean;
  publishedOn: string | null;
  stance: "supporting" | "contradicting" | "contextual";
  tier: EvidenceTier;
  quote: string | null;
  excerpt: string | null;
  disclosure: BilingualText | null;
  /** True when the title, address, outlet or authors name a candidate or a party. */
  named: boolean;
}

export interface DossierRevision {
  id: string;
  date: string;
  reason: BilingualText;
  from: number | null;
  to: number | null;
}

export interface DossierLink {
  slug: string;
  proposition: BilingualText;
}

export interface Dossier {
  synthesis: DossierText | null;
  steelman: DossierText | null;
  counter: DossierText | null;
  schools: DossierSchool[];
  citations: DossierCitation[];
  original: {
    url: string;
    outlet: string;
    archiveUrl: string | null;
    video: YouTubeEmbedInfo | null;
  };
  revisions: DossierRevision[];
  previous: DossierLink | null;
  next: DossierLink | null;
  brief: { slug: string; title: BilingualText } | null;
}

function outletOf(claim: HydratedClaim): string {
  const stored = claim.sourceOutlet?.replace(/\s*\([^)]*\)\s*$/, "").trim();
  if (stored) return stored;
  try {
    return new URL(claim.sourceUrl).hostname.replace(/^www\./, "");
  } catch {
    return claim.sourceUrl;
  }
}

/** Sources by level of evidence (synthesis first), then in the stored order. */
function sortedCitations(claim: HydratedClaim): HydratedClaim["citations"] {
  return [...claim.citations]
    .map((c, index) => ({ c, index }))
    .sort((a, b) => a.c.tier - b.c.tier || a.index - b.index)
    .map(({ c }) => c);
}

function numberedCitations(
  sorted: HydratedClaim["citations"],
  named: ReturnType<typeof nameMatcher>,
): DossierCitation[] {
  return sorted.map((c, i) => ({
      n: i + 1,
      title: c.title,
      url: c.url,
      venue: c.venue_or_institution,
      authors: c.authors,
      year: c.year ?? null,
      doi: c.doi ?? null,
      archiveUrl: c.archive_url ?? null,
      localCopy: !c.archive_url && Boolean(c.archive_local_path),
      publishedOn: c.published_on ?? null,
      stance: c.stance,
      tier: c.tier,
      quote: c.verbatim_quote ?? null,
      excerpt: c.excerpt ?? null,
      disclosure: c.tier === 4 ? (c.orientation_disclosure ?? null) : null,
      named: named(c.title, c.url, c.archive_url, c.venue_or_institution, c.authors.join(" ")),
    }));
}

const link = (s: StatementView | undefined): DossierLink | null =>
  s ? { slug: s.slug, proposition: s.proposition } : null;

export function buildDossier(input: {
  statement: StatementView;
  claim: HydratedClaim;
  statements: readonly StatementView[];
  people: readonly NamedPerson[];
  briefs: readonly { slug: string; domain: PolicyDomain; title: BilingualText; linked_claim_ids: string[] }[];
}): Dossier {
  const { statement, claim, statements, people, briefs } = input;
  const named = nameMatcher(people);
  const evaluation = claim.evaluation;
  const text = (value: BilingualText | undefined): DossierText | null =>
    value ? { text: value, named: named(value.fr, value.en) } : null;

  const sorted = sortedCitations(claim);
  const citations = numberedCitations(sorted, named);
  const numberOf = new Map(sorted.map((c, i) => [c.id, i + 1]));

  // Previous and next in the list order (newest first), on the same subject.
  const sameSubject = statements.filter((s) => s.domain === statement.domain);
  const at = sameSubject.findIndex((s) => s.id === statement.id);

  // The background file: the one that cites this claim, else the first one of the subject.
  const brief =
    briefs.find((b) => b.linked_claim_ids.includes(claim.id)) ??
    briefs.find((b) => b.domain === statement.domain) ??
    null;

  return {
    synthesis: text(evaluation?.synthesis),
    steelman: text(evaluation?.steelman),
    counter: text(evaluation?.counter_evidence),
    schools: (evaluation?.schools_of_thought ?? []).map((school) => ({
      label: school.label,
      assumptions: school.core_assumptions,
      estimate: school.empirical_estimate_summary,
      sources: school.citation_ids
        .map((id) => numberOf.get(id))
        .filter((n): n is number => typeof n === "number")
        .sort((a, b) => a - b),
      named: named(
        school.label.fr,
        school.core_assumptions.fr,
        school.empirical_estimate_summary.fr,
        school.label.en,
        school.core_assumptions.en,
        school.empirical_estimate_summary.en,
      ),
    })),
    citations,
    original: {
      url: claim.sourceUrl,
      outlet: outletOf(claim),
      archiveUrl: claim.archiveUrl,
      video: extractYouTubeInfo(claim.sourceUrl, claim.youtubeVideoId, claim.youtubeTimestampSeconds),
    },
    revisions: (claim.revisions ?? []).map((r) => ({
      id: r.revision_id,
      date: r.revised_at,
      reason: r.reason,
      from: r.previous_score ?? null,
      to: r.new_score ?? null,
    })),
    previous: at > 0 ? link(sameSubject[at - 1]) : null,
    next: at >= 0 ? link(sameSubject[at + 1]) : null,
    brief: brief ? { slug: brief.slug, title: brief.title } : null,
  };
}

/** The neutral proposition cut near `limit` characters, between two words. */
export function shortTitle(text: string, limit = 70): string {
  const clean = text.trim().replace(/\s+/g, " ");
  if (clean.length <= limit) return clean;
  const cut = clean.lastIndexOf(" ", limit);
  return `${clean.slice(0, cut > 40 ? cut : limit).replace(/[,;:.\s]+$/, "")}…`;
}
