import { ClaimTypeSchema, PolicyDomainSchema, type ClaimType, type PolicyDomain } from "@/lib/schemas";
import type { StatementView } from "@/lib/statements";
import { isChecked } from "@/lib/verdict";

/**
 * Filters of the /verifications list. Pure functions, no JSX: tests import this file.
 * The address holds the filters: ?sujet=, ?reponse=, ?candidat=, ?type=.
 */

/** One key for each answer, in the order of the scale, then the answers off the scale. */
export const ANSWER_KEYS = [
  "non",
  "plutot-non",
  "en-partie",
  "plutot-oui",
  "oui",
  "indecidable",
  "valeur",
  "en-cours",
] as const;
export type AnswerKey = (typeof ANSWER_KEYS)[number];

/** Short words for the type in the address. They name nobody. */
export const TYPE_KEYS: Record<ClaimType, string> = {
  empirical_fact: "fait",
  causal_policy: "effet",
  fiscal_legal_feasibility: "faisabilite",
  normative_value: "valeur",
};

export interface Filters {
  sujet: PolicyDomain | null;
  reponse: AnswerKey | null;
  candidat: string | null;
  type: ClaimType | null;
}

export const NO_FILTERS: Filters = { sujet: null, reponse: null, candidat: null, type: null };

/** The fields of a statement that the filters read. */
export type Filterable = Pick<StatementView, "kind" | "tier" | "domain" | "claimType"> & {
  speaker: Pick<StatementView["speaker"], "id">;
};

/** The answer of a statement as a filter key. */
export function answerKeyOf(statement: Pick<StatementView, "kind" | "tier">): AnswerKey {
  if (statement.kind === "value") return "valeur";
  if (statement.kind === "pending") return "en-cours";
  if (statement.kind === "open" || statement.tier === null) return "indecidable";
  switch (statement.tier) {
    case "contradicted":
      return "non";
    case "mostly_contradicted":
      return "plutot-non";
    case "mixed_nuanced":
      return "en-partie";
    case "mostly_supported":
      return "plutot-oui";
    case "supported":
      return "oui";
  }
}

type Params = Record<string, string | string[] | undefined>;

function first(params: Params, key: string): string | null {
  const value = params[key];
  const text = Array.isArray(value) ? value[0] : value;
  return text && text.length > 0 ? text : null;
}

/** Read the filters from the address. An unknown value counts as no filter. */
export function parseFilters(params: Params, candidateIds: ReadonlySet<string>): Filters {
  const sujet = PolicyDomainSchema.safeParse(first(params, "sujet"));
  const reponse = first(params, "reponse");
  const candidat = first(params, "candidat");
  const typeKey = first(params, "type");
  const type = ClaimTypeSchema.options.find((t) => TYPE_KEYS[t] === typeKey) ?? null;
  return {
    sujet: sujet.success ? sujet.data : null,
    reponse: (ANSWER_KEYS as readonly string[]).includes(reponse ?? "")
      ? (reponse as AnswerKey)
      : null,
    candidat: candidat && candidateIds.has(candidat) ? candidat : null,
    type,
  };
}

/** In masked mode the candidate filter does not exist. */
export function effectiveFilters(filters: Filters, masked: boolean): Filters {
  return masked ? { ...filters, candidat: null } : filters;
}

/** The number of rows to show: `?lignes=60`. A wrong value gives the first page. */
export function parseShown(value: string | null, pageSize: number): number {
  const rows = Number(value);
  return Number.isInteger(rows) && rows > pageSize && rows <= 1000 ? rows : pageSize;
}

/** The query string for the address, with "?" when it is not empty. */
export function filtersToQuery(filters: Filters, masked: boolean, rows: number | null = null): string {
  const f = effectiveFilters(filters, masked);
  const params = new URLSearchParams();
  if (f.sujet) params.set("sujet", f.sujet);
  if (f.reponse) params.set("reponse", f.reponse);
  if (f.candidat) params.set("candidat", f.candidat);
  if (f.type) params.set("type", TYPE_KEYS[f.type]);
  if (rows !== null) params.set("lignes", String(rows));
  const query = params.toString();
  return query ? `?${query}` : "";
}

export function isFiltered(filters: Filters, masked: boolean): boolean {
  return filtersToQuery(filters, masked) !== "";
}

/**
 * A value choice and a pending statement have no verdict. The list shows them only when the
 * reader asks for them. The page always says how many value choices there are.
 */
function isAskedFor(s: Filterable, f: Filters): boolean {
  if (s.kind === "value") return f.reponse === "valeur" || f.type === "normative_value";
  if (s.kind === "pending") return f.reponse === "en-cours";
  return true;
}

/** Statements that the site checked. */
export function checkedOnly<T extends Pick<Filterable, "kind">>(items: readonly T[]): T[] {
  return items.filter(isChecked);
}

/** Keep the statements that pass all filters. The order does not change. */
export function applyFilters<T extends Filterable>(
  items: readonly T[],
  filters: Filters,
  masked: boolean,
): T[] {
  const f = effectiveFilters(filters, masked);
  return items.filter(
    (s) =>
      isAskedFor(s, f) &&
      (f.sujet === null || s.domain === f.sujet) &&
      (f.reponse === null || answerKeyOf(s) === f.reponse) &&
      (f.candidat === null || s.speaker.id === f.candidat) &&
      (f.type === null || s.claimType === f.type),
  );
}

/** Answer keys that at least one statement has, in the order of ANSWER_KEYS. */
export function presentAnswers(items: readonly Filterable[]): AnswerKey[] {
  const found = new Set(items.map(answerKeyOf));
  return ANSWER_KEYS.filter((key) => found.has(key));
}

/** Month key "2026-12" of an ISO date, for the month headings of the list. */
export function monthKey(isoDate: string): string {
  return isoDate.slice(0, 7);
}
