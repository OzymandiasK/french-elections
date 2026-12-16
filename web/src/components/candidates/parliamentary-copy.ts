import type { AppLocale } from "@/i18n/routing";
import type {
  ParliamentaryChamber,
  ParliamentaryConsistencyCheck,
  ParliamentaryConsistencyStatus,
  ParliamentaryVotePosition,
  ParliamentaryVoteRecord,
} from "@/lib/schemas";
import { formatPercent } from "@/lib/typography";

/**
 * Bilingual FR/EN editorial copy and pure formatting helpers for structured
 * parliamentary roll-call consistency checks (`Contract B`, D15).
 *
 * Kept separate from `candidates/copy.ts` to preserve clean modular ownership.
 * All French strings follow Imprimerie nationale micro-typography (`\u202F`, `’`,
 * accented capitals, proper singular/plural agreement).
 */

export interface GroupedRollCallCitations {
  discrepancies: ParliamentaryVoteRecord[];
  supporting: ParliamentaryVoteRecord[];
  abstains: ParliamentaryVoteRecord[];
  neutral: ParliamentaryVoteRecord[];
  total: number;
}

/**
 * Collect and deduplicate roll-call vote citations from a domain consistency
 * check, merging `discrepancy_votes` with optional `discrepancy_citations`.
 */
export function collectCheckCitations(
  check: ParliamentaryConsistencyCheck,
): GroupedRollCallCitations {
  const seenDiscrepancy = new Set<string>();
  const discrepancies: ParliamentaryVoteRecord[] = [];
  for (const vote of [
    ...check.discrepancy_votes,
    ...(check.discrepancy_citations ?? []),
  ]) {
    if (seenDiscrepancy.has(vote.vote_id)) continue;
    seenDiscrepancy.add(vote.vote_id);
    discrepancies.push(vote);
  }

  const supporting = [...check.supporting_votes];
  const abstains = [...check.abstain_or_absent_votes];
  const neutral = [...(check.neutral_context_votes ?? [])];
  const total =
    discrepancies.length +
    supporting.length +
    abstains.length +
    neutral.length;

  return { discrepancies, supporting, abstains, neutral, total };
}

export function formatChamberLabel(
  chamber: ParliamentaryChamber,
  locale: AppLocale,
): string {
  if (locale === "fr") {
    switch (chamber) {
      case "assemblee_nationale":
        return "Assemblée nationale";
      case "senat":
        return "Sénat";
      case "european_parliament":
        return "Parlement européen";
    }
  }
  switch (chamber) {
    case "assemblee_nationale":
      return "National Assembly";
    case "senat":
      return "Senate";
    case "european_parliament":
      return "European Parliament";
  }
}

export function formatVotePositionLabel(
  position: ParliamentaryVotePosition,
  locale: AppLocale,
): string {
  if (locale === "fr") {
    switch (position) {
      case "for":
        return "Pour";
      case "against":
        return "Contre";
      case "abstain":
        return "Abstention";
      case "absent":
        return "Absent";
      case "non_voting":
        return "Non-votant";
    }
  }
  switch (position) {
    case "for":
      return "For";
    case "against":
      return "Against";
    case "abstain":
      return "Abstain";
    case "absent":
      return "Absent";
    case "non_voting":
      return "Non-voting";
  }
}

export function formatConsistencyStatusLabel(
  status: ParliamentaryConsistencyStatus,
  locale: AppLocale,
): string {
  if (locale === "fr") {
    switch (status) {
      case "aligned":
        return "Cohérent";
      case "contradicted":
        return "En contradiction";
      case "nuanced":
        return "Nuancé";
      case "no_vote_record":
        return "Aucun scrutin";
    }
  }
  switch (status) {
    case "aligned":
      return "Aligned";
    case "contradicted":
      return "Contradicted";
    case "nuanced":
      return "Nuanced";
    case "no_vote_record":
      return "No vote record";
  }
}

export function consistencyStatusColor(
  status: ParliamentaryConsistencyStatus,
): string {
  switch (status) {
    case "aligned":
      return "var(--accent)";
    case "contradicted":
      return "var(--spectrum-far-left)";
    case "nuanced":
      return "var(--ochre)";
    case "no_vote_record":
      return "var(--ink-faint)";
  }
}

export function formatAlignmentRatioLabel(
  alignedCount: number,
  contradictedCount: number,
  alignmentRatio: number | null,
  locale: AppLocale,
): string | null {
  const decisive = alignedCount + contradictedCount;
  if (decisive <= 0) return null;
  const pct =
    alignmentRatio !== null
      ? ` (${formatPercent(alignmentRatio * 100, locale, 0)})`
      : "";
  if (locale === "fr") {
    const noun = alignedCount > 1 ? "votes alignés" : "vote aligné";
    return `${alignedCount}/${decisive} ${noun}${pct}`;
  }
  const noun = alignedCount === 1 ? "aligned vote" : "aligned votes";
  return `${alignedCount}/${decisive} ${noun}${pct}`;
}

export interface ParliamentaryConsistencyCopy {
  auditStripKicker: string;
  chambersAuditedLabel: string;
  votesIngestedLabel: string;
  domainsAuditedLabel: string;
  maskedAuditStripNotice: string;
  maskedDomainCheckNotice: string;
  maskedStatedSummaryPlaceholder: string;
  abstainCountLabel: (count: number) => string;
  matchedVotesOnlyLabel: (count: number) => string;
  expandCitationsCta: (count: number) => string;
  collapseCitationsCta: string;
  groupDiscrepancyHeading: (count: number) => string;
  groupSupportingHeading: (count: number) => string;
  groupAbstainHeading: (count: number) => string;
  groupNeutralHeading: (count: number) => string;
  sourceScrutinLink: string;
  archiveSnapshotLink: string;
  statusBreakdownSummary: (counts: {
    aligned: number;
    nuanced: number;
    contradicted: number;
  }) => string;
}

const FR_PARL_COPY: ParliamentaryConsistencyCopy = {
  auditStripKicker: "Audit des scrutins nominatifs",
  chambersAuditedLabel: "Assemblées auditées",
  votesIngestedLabel: "Scrutins analysés",
  domainsAuditedLabel: "Synthèse par domaine",
  maskedAuditStripNotice:
    "Les assemblées auditées, volumes de scrutins et synthèses nominatives sont voilés en Mode Masqué afin de ne révéler ni mandat ni groupe parlementaire.",
  maskedDomainCheckNotice:
    "Synthèse nominative, assemblée, groupe politique et liens vers les scrutins voilés en Mode Masqué.",
  maskedStatedSummaryPlaceholder:
    "Résumé nominatif de la position voilé en Mode Masqué.",
  abstainCountLabel: (count) =>
    count > 1
      ? `${count} abstentions ou absences`
      : `${count} abstention ou absence`,
  matchedVotesOnlyLabel: (count) =>
    count > 1 ? `${count} scrutins recensés` : `${count} scrutin recensé`,
  expandCitationsCta: (count) =>
    count > 1
      ? `Examiner les ${count} scrutins nominatifs`
      : "Examiner le scrutin nominatif",
  collapseCitationsCta: "Masquer les scrutins",
  groupDiscrepancyHeading: (count) =>
    count > 1
      ? `Scrutins en contradiction (${count})`
      : `Scrutin en contradiction (${count})`,
  groupSupportingHeading: (count) =>
    count > 1 ? `Scrutins alignés (${count})` : `Scrutin aligné (${count})`,
  groupAbstainHeading: (count) =>
    count > 1
      ? `Abstentions, absences ou non-votes (${count})`
      : `Abstention, absence ou non-vote (${count})`,
  groupNeutralHeading: (count) =>
    count > 1
      ? `Scrutins de contexte (${count})`
      : `Scrutin de contexte (${count})`,
  sourceScrutinLink: "Scrutin source",
  archiveSnapshotLink: "Archive",
  statusBreakdownSummary: ({ aligned, nuanced, contradicted }) =>
    `${aligned} cohérent${aligned > 1 ? "s" : ""} · ${nuanced} nuancé${nuanced > 1 ? "s" : ""} · ${contradicted} en contradiction`,
};

const EN_PARL_COPY: ParliamentaryConsistencyCopy = {
  auditStripKicker: "Roll-Call Voting Audit",
  chambersAuditedLabel: "Chambers audited",
  votesIngestedLabel: "Votes audited",
  domainsAuditedLabel: "Domain summary",
  maskedAuditStripNotice:
    "Audited chambers, roll-call volumes, and named summaries are veiled in Masked Mode so parliamentary seats and party groups stay hidden.",
  maskedDomainCheckNotice:
    "Named summary, chamber, parliamentary group, and roll-call links are veiled in Masked Mode.",
  maskedStatedSummaryPlaceholder:
    "Named stance summary veiled in Masked Mode.",
  abstainCountLabel: (count) =>
    count === 1 ? "1 abstention or absence" : `${count} abstentions or absences`,
  matchedVotesOnlyLabel: (count) =>
    count === 1 ? "1 matched ballot" : `${count} matched ballots`,
  expandCitationsCta: (count) =>
    count === 1
      ? "Inspect 1 roll-call vote"
      : `Inspect ${count} roll-call votes`,
  collapseCitationsCta: "Hide roll-call votes",
  groupDiscrepancyHeading: (count) => `Contradicting ballots (${count})`,
  groupSupportingHeading: (count) => `Aligned ballots (${count})`,
  groupAbstainHeading: (count) =>
    `Abstentions, absences & non-voting (${count})`,
  groupNeutralHeading: (count) => `Contextual ballots (${count})`,
  sourceScrutinLink: "Roll-call record",
  archiveSnapshotLink: "Archive",
  statusBreakdownSummary: ({ aligned, nuanced, contradicted }) =>
    `${aligned} aligned · ${nuanced} nuanced · ${contradicted} contradicted`,
};

export function getParliamentaryConsistencyCopy(
  locale: AppLocale,
): ParliamentaryConsistencyCopy {
  return locale === "en" ? EN_PARL_COPY : FR_PARL_COPY;
}
