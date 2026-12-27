import type { PolicyDomain } from "@/lib/schemas";
import type { StatementView } from "@/lib/statements";
import type { HomeCandidateEntry } from "./HomeCandidates";

/**
 * Counts for the home page. Pure functions: tests import this file.
 * A checked statement has a verdict or an open question. A value choice is restated,
 * not checked, so it is not counted.
 */

interface CandidateSource {
  id: string;
  name: string;
  maskedLetter: string;
  portraitPlateUrl: string;
  blindSealUrl: string;
  ringColor: string;
  ringColorDark: string;
}

export function isChecked(s: Pick<StatementView, "kind">): boolean {
  return s.kind === "scored" || s.kind === "open";
}

/** The last name for the order: "Dominique de Villepin" gives "Villepin". */
export function lastNameKey(fullName: string): string {
  const rest = fullName.trim().split(/\s+/).slice(1).join(" ");
  return (rest || fullName).replace(/^(de|d’|d')\s*/i, "");
}

export interface HomeData {
  checkedCount: number;
  byDomain: Map<PolicyDomain, number>;
  candidates: HomeCandidateEntry[];
}

export function homeData(
  statements: readonly StatementView[],
  active: readonly CandidateSource[],
): HomeData {
  const checked = statements.filter(isChecked);
  const byDomain = new Map<PolicyDomain, number>();
  const bySpeaker = new Map<string, number>();
  for (const s of checked) {
    byDomain.set(s.domain, (byDomain.get(s.domain) ?? 0) + 1);
    bySpeaker.set(s.speaker.id, (bySpeaker.get(s.speaker.id) ?? 0) + 1);
  }
  const candidates = active
    .map((c) => ({
      id: c.id,
      name: c.name,
      letter: c.maskedLetter,
      sortKey: lastNameKey(c.name),
      portraitUrl: c.portraitPlateUrl,
      sealUrl: c.blindSealUrl,
      ringColor: c.ringColor,
      ringColorDark: c.ringColorDark,
      checked: bySpeaker.get(c.id) ?? 0,
    }))
    .sort((a, b) => a.sortKey.localeCompare(b.sortKey, "fr", { sensitivity: "base" }));
  return { checkedCount: checked.length, byDomain, candidates };
}
