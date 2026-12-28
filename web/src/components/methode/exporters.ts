import type { AppLocale } from "@/i18n/routing";
import type {
  CorpusSummary,
  HydratedCandidate,
  HydratedClaim,
  HydratedQuizItem,
} from "@/lib/data";
import type {
  CalibrationClaim,
  Citation,
  EvidenceTier,
  PolicyDomain,
  Poll,
  TopicBriefSeed,
} from "@/lib/schemas";

/**
 * Client-side open-data & bibliographic exporter mirroring
 * `pipeline/src/french_elections/exports.py` (JSON envelope, RFC-4180 UTF-8 CSV
 * with BOM, deduplicated ASCII-escaped BibTeX, and bilingual APA 7th).
 */

export type ExportDatasetId =
  | "candidates"
  | "polls"
  | "topic_briefs"
  | "quiz_items"
  | "calibration"
  | "claims";

export interface ExportFilterState {
  dataset: ExportDatasetId;
  domain: PolicyDomain | "all";
  candidateId: string | "all";
  minEvidenceTier: EvidenceTier;
}

export type LightweightCandidate = Omit<HydratedCandidate, "claims">;

export interface ExporterCorpusSlice {
  summary: CorpusSummary;
  candidates: readonly LightweightCandidate[];
  polls: readonly Poll[];
  topicBriefs: readonly TopicBriefSeed[];
  quizItems: readonly HydratedQuizItem[];
  calibrationClaims: readonly CalibrationClaim[];
  claims: readonly HydratedClaim[];
}

export interface FilteredExportResult {
  records: unknown[];
  citations: Citation[];
  citationScope: "direct" | "corpus";
  tierBreakdown: Record<EvidenceTier, number>;
}

export interface ExportArchiveBundleLinks {
  baseUrl: string;
  manifestUrl: string;
  claimsParquetUrl: string;
  pollsParquetUrl: string;
  auditReportUrl: string;
}

/**
 * Resolve versioned open-data archive URLs from `NEXT_PUBLIC_EXPORT_BASE_URL`
 * (Contract D). Strips trailing slashes and returns `null` when unset, blank,
 * or not an HTTP(S) base URL so UI callers never emit broken links.
 */
export function resolveExportArchiveLinks(
  rawBaseUrl: string | undefined,
): ExportArchiveBundleLinks | null {
  const trimmed = rawBaseUrl?.trim();
  if (!trimmed) return null;
  const baseUrl = trimmed.replace(/\/+$/, "");
  if (!/^https?:\/\/[^/\s]+/i.test(baseUrl)) return null;
  return {
    baseUrl,
    manifestUrl: `${baseUrl}/latest/manifest.json`,
    claimsParquetUrl: `${baseUrl}/latest/claims.parquet`,
    pollsParquetUrl: `${baseUrl}/latest/polls.parquet`,
    auditReportUrl: `${baseUrl}/latest/audit_report.json`,
  };
}

const SCHEMA_VERSION = "0.2.0";
const PROJECT_NAME = "France 2027 · Bas les masques";
const PROJECT_SLUG = "french-elections";
const NNBSP = "\u202F";

const EVIDENCE_TIER_DESC: Record<EvidenceTier, { fr: string; en: string }> = {
  1: {
    en: "Evidence Tier 1 (Peer-reviewed meta-analysis / systematic review)",
    fr: "Niveau de preuve 1 (Méta-analyse / revue systématique à comité de lecture)",
  },
  2: {
    en: "Evidence Tier 2 (Peer-reviewed study / independent public body)",
    fr: "Niveau de preuve 2 (Étude à comité de lecture / organisme public indépendant)",
  },
  3: {
    en: "Evidence Tier 3 (Academic working paper / institutional macro model)",
    fr: "Niveau de preuve 3 (Document de travail académique / modèle institutionnel)",
  },
  4: {
    en: "Evidence Tier 4 (Think tank / expert commentary)",
    fr: "Niveau de preuve 4 (Think tank / commentaire d’expert)",
  },
};

const BIBTEX_CHAR_MAP: Record<string, string> = {
  "\\": "{\\textbackslash}",
  "{": "\\{",
  "}": "\\}",
  "&": "\\&",
  "%": "\\%",
  $: "\\$",
  "#": "\\#",
  _: "\\_",
  "~": "{\\textasciitilde}",
  "^": "{\\textasciicircum}",
  à: "{\\`a}",
  À: "{\\`A}",
  á: "{\\'a}",
  Á: "{\\'A}",
  â: "{\\^a}",
  Â: "{\\^A}",
  ä: '{\\"a}',
  Ä: '{\\"A}',
  ã: "{\\~a}",
  Ã: "{\\~A}",
  å: "{\\aa}",
  Å: "{\\AA}",
  æ: "{\\ae}",
  Æ: "{\\AE}",
  ç: "{\\c{c}}",
  Ç: "{\\c{C}}",
  è: "{\\`e}",
  È: "{\\`E}",
  é: "{\\'e}",
  É: "{\\'E}",
  ê: "{\\^e}",
  Ê: "{\\^E}",
  ë: '{\\"e}',
  Ë: '{\\"E}',
  ì: "{\\`i}",
  Ì: "{\\`I}",
  í: "{\\'i}",
  Í: "{\\'I}",
  î: "{\\^i}",
  Î: "{\\^I}",
  ï: '{\\"i}',
  Ï: '{\\"I}',
  ñ: "{\\~n}",
  Ñ: "{\\~N}",
  ò: "{\\`o}",
  Ò: "{\\`O}",
  ó: "{\\'o}",
  Ó: "{\\'O}",
  ô: "{\\^o}",
  Ô: "{\\^O}",
  ö: '{\\"o}',
  Ö: '{\\"O}',
  õ: "{\\~o}",
  Õ: "{\\~O}",
  ø: "{\\o}",
  Ø: "{\\O}",
  œ: "{\\oe}",
  Œ: "{\\OE}",
  ù: "{\\`u}",
  Ù: "{\\`U}",
  ú: "{\\'u}",
  Ú: "{\\'U}",
  û: "{\\^u}",
  Û: "{\\^U}",
  ü: '{\\"u}',
  Ü: '{\\"U}',
  ý: "{\\'y}",
  Ý: "{\\'Y}",
  ÿ: '{\\"y}',
  Ÿ: '{\\"Y}',
  ß: "{\\ss}",
  "«": "{\\guillemotleft}",
  "»": "{\\guillemotright}",
  "\u202F": "\\,",
  "\u00A0": "~",
  "—": "---",
  "–": "--",
  "’": "'",
  "‘": "`",
  "“": "``",
  "”": "''",
  "…": "{\\dots}",
  "€": "{\\texteuro}",
  "°": "{\\textdegree}",
  "±": "{\\textpm}",
  "§": "{\\S}",
  "×": "{\\texttimes}",
  "−": "-",
};

const STOP_WORDS = new Set([
  "a",
  "an",
  "and",
  "au",
  "aux",
  "avec",
  "by",
  "d",
  "dans",
  "de",
  "des",
  "du",
  "en",
  "et",
  "for",
  "from",
  "in",
  "l",
  "la",
  "le",
  "les",
  "of",
  "on",
  "or",
  "ou",
  "par",
  "pour",
  "sur",
  "the",
  "to",
  "un",
  "une",
  "with",
]);

const INSTITUTION_PREFIXES = new Set([
  "ademe",
  "agence",
  "assemblee",
  "banque",
  "centre",
  "cepii",
  "cepr",
  "commission",
  "conseil",
  "cour",
  "direction",
  "ecb",
  "european",
  "eurostat",
  "fondation",
  "france",
  "groupe",
  "haut",
  "ifrap",
  "imf",
  "insee",
  "institut",
  "intergovernmental",
  "international",
  "ipbes",
  "ipcc",
  "ipp",
  "ministere",
  "national",
  "nber",
  "observatoire",
  "oecd",
  "ofce",
  "organisation",
  "organization",
  "rte",
  "senat",
  "terra",
  "united",
  "world",
]);

const SURNAME_PARTICLES = new Set([
  "da",
  "de",
  "del",
  "des",
  "di",
  "du",
  "la",
  "le",
  "van",
  "von",
]);

function asciiTransliterate(text: string): string {
  return text
    .replaceAll("œ", "oe")
    .replaceAll("Œ", "OE")
    .replaceAll("æ", "ae")
    .replaceAll("Æ", "AE")
    .replaceAll("ß", "ss")
    .replaceAll("ø", "o")
    .replaceAll("Ø", "O")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "");
}

function normalizeDoi(doi: string | null | undefined): string | null {
  if (!doi) return null;
  let cleaned = doi.trim();
  try {
    cleaned = decodeURIComponent(cleaned);
  } catch {
    // Keep original if malformed percent-encoding
  }
  cleaned = cleaned
    .replace(/^(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)/i, "")
    .trim()
    .replace(/\/+$/, "")
    .toLowerCase();
  return cleaned || null;
}

function extractDoiKey(citation: Citation): string | null {
  if (citation.doi) {
    return normalizeDoi(citation.doi);
  }
  try {
    const parsed = new URL(citation.url.trim());
    const host = parsed.hostname.toLowerCase();
    if (host === "doi.org" || host === "dx.doi.org") {
      const pathPart = decodeURIComponent(parsed.pathname).replace(/^\/+|\/+$/g, "");
      if (pathPart.toLowerCase().startsWith("10.")) {
        return normalizeDoi(pathPart);
      }
    }
  } catch {
    return null;
  }
  return null;
}

function normalizeUrl(url: string): string {
  try {
    const parsed = new URL(url.trim());
    const scheme = parsed.protocol.toLowerCase();
    const host = parsed.hostname.toLowerCase();
    const port =
      parsed.port &&
      !((scheme === "http:" && parsed.port === "80") || (scheme === "https:" && parsed.port === "443"))
        ? `:${parsed.port}`
        : "";
    const pathname = parsed.pathname.replace(/\/+$/, "") || "/";
    return `${scheme}//${host}${port}${pathname}${parsed.search}`;
  } catch {
    return url.trim().toLowerCase();
  }
}

function citationRichnessScore(c: Citation): number {
  let score = 0;
  if (c.doi) score += 1000;
  score += (5 - c.tier) * 100;
  if (c.orientation_disclosure) score += 50;
  if (c.archive_url) score += 20;
  score += Math.min(c.authors.length, 15);
  return score;
}

function citationSortCompare(a: Citation, b: Citation): number {
  const aAuth = (a.authors[0] ?? a.venue_or_institution).toLowerCase();
  const bAuth = (b.authors[0] ?? b.venue_or_institution).toLowerCase();
  const authCmp = aAuth.localeCompare(bAuth, "fr");
  if (authCmp !== 0) return authCmp;
  const yearCmp = (b.year ?? 0) - (a.year ?? 0);
  if (yearCmp !== 0) return yearCmp;
  return a.title.localeCompare(b.title, "fr");
}

/**
 * Deduplicate citations by normalized DOI and normalized URL, keeping the richest
 * verified record when two citations refer to the same underlying work.
 */
export function deduplicateCitations(citations: readonly Citation[]): Citation[] {
  const slots: Array<Citation | null> = [];
  const doiToIdx = new Map<string, number>();
  const urlToIdx = new Map<string, number>();

  const ordered = [...citations].sort((a, b) => a.id.localeCompare(b.id));
  for (const cit of ordered) {
    const doiKey = extractDoiKey(cit);
    const urlKey = normalizeUrl(cit.url);

    const doiIdx = doiKey ? doiToIdx.get(doiKey) : undefined;
    const urlIdx = urlToIdx.get(urlKey);

    if (doiIdx === undefined && urlIdx === undefined) {
      const idx = slots.length;
      slots.push(cit);
      if (doiKey) doiToIdx.set(doiKey, idx);
      urlToIdx.set(urlKey, idx);
      continue;
    }

    let targetIdx: number;
    if (doiIdx !== undefined && urlIdx !== undefined && doiIdx !== urlIdx) {
      const keepIdx = Math.min(doiIdx, urlIdx);
      const dropIdx = Math.max(doiIdx, urlIdx);
      const pool = [slots[keepIdx], slots[dropIdx], cit].filter(
        (x): x is Citation => x !== null && x !== undefined,
      );
      pool.sort((x, y) => citationRichnessScore(y) - citationRichnessScore(x));
      slots[keepIdx] = pool[0] ?? cit;
      slots[dropIdx] = null;
      for (const [k, v] of doiToIdx.entries()) {
        if (v === dropIdx) doiToIdx.set(k, keepIdx);
      }
      for (const [k, v] of urlToIdx.entries()) {
        if (v === dropIdx) urlToIdx.set(k, keepIdx);
      }
      targetIdx = keepIdx;
    } else {
      targetIdx = doiIdx !== undefined ? doiIdx : (urlIdx as number);
      const incumbent = slots[targetIdx];
      if (!incumbent || citationRichnessScore(cit) > citationRichnessScore(incumbent)) {
        slots[targetIdx] = cit;
      }
    }

    if (doiKey) doiToIdx.set(doiKey, targetIdx);
    urlToIdx.set(urlKey, targetIdx);
  }

  return slots
    .filter((c): c is Citation => c !== null)
    .sort(citationSortCompare);
}

function isInstitutionalAuthor(author: string, venue: string): boolean {
  const stripped = author.trim();
  if (!stripped) return true;
  if (stripped.includes(",")) return false;
  if (stripped.toLowerCase() === venue.trim().toLowerCase()) return true;
  const tokens = stripped.split(/\s+/);
  if (tokens.length === 1) return true;
  const firstAscii = asciiTransliterate(tokens[0] ?? "")
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "");
  return INSTITUTION_PREFIXES.has(firstAscii);
}

function splitPersonalName(author: string): { surname: string; givenTokens: string[] } {
  const stripped = author.trim();
  if (stripped.includes(",")) {
    const [surname = stripped, given = ""] = stripped.split(",", 2).map((s) => s.trim());
    return { surname, givenTokens: given ? given.split(/\s+/) : [] };
  }
  const tokens = stripped.split(/\s+/);
  if (tokens.length <= 1) {
    return { surname: stripped, givenTokens: [] };
  }
  let surnameStart = tokens.length - 1;
  while (
    surnameStart > 1 &&
    SURNAME_PARTICLES.has(asciiTransliterate(tokens[surnameStart - 1] ?? "").toLowerCase())
  ) {
    surnameStart -= 1;
  }
  return {
    surname: tokens.slice(surnameStart).join(" "),
    givenTokens: tokens.slice(0, surnameStart),
  };
}

export function escapeBibtex(text: string, protectAcronyms = false): string {
  if (protectAcronyms) {
    const regex = /\b([A-Z]{2,}(?:[0-9]+|-[A-Z0-9]+)*)\b/g;
    let out = "";
    let last = 0;
    for (const match of text.matchAll(regex)) {
      const idx = match.index ?? 0;
      const word = match[1] ?? "";
      out += escapeBibtex(text.slice(last, idx), false);
      out += `{${escapeBibtex(word, false)}}`;
      last = idx + match[0].length;
    }
    out += escapeBibtex(text.slice(last), false);
    return out;
  }

  let out = "";
  for (const ch of text) {
    const mapped = BIBTEX_CHAR_MAP[ch];
    if (mapped !== undefined) {
      out += mapped;
    } else if (ch.charCodeAt(0) < 128) {
      out += ch;
    } else {
      const fallback = asciiTransliterate(ch);
      for (const fc of fallback) {
        if (fc.charCodeAt(0) < 128) {
          out += BIBTEX_CHAR_MAP[fc] ?? fc;
        }
      }
    }
  }
  return out;
}

function makeBibtexKey(citation: Citation, usedKeys: Set<string>): string {
  const rawAuthor = citation.authors[0] ?? citation.venue_or_institution;
  const authorRawToken = isInstitutionalAuthor(rawAuthor, citation.venue_or_institution)
    ? rawAuthor.split(/\s+/).slice(0, 3).join("")
    : splitPersonalName(rawAuthor).surname;

  let authorPart = asciiTransliterate(authorRawToken)
    .toLowerCase()
    .replace(/[^a-z0-9]/g, "")
    .slice(0, 18);
  if (!authorPart) authorPart = "anon";
  if (!/^[a-z]/.test(authorPart)) authorPart = `ref${authorPart}`;

  const yearPart = citation.year ? String(citation.year) : "nd";
  const words = asciiTransliterate(citation.title)
    .toLowerCase()
    .match(/[a-z0-9]+/g) ?? [];
  const significant = words.filter((w) => !STOP_WORDS.has(w) && w.length > 1);
  const slugPart = (significant[0] ?? words[0] ?? "work").slice(0, 20);

  const baseKey = `${authorPart}${yearPart}${slugPart}`;
  let candidate = baseKey;
  let suffix = 2;
  while (usedKeys.has(candidate)) {
    candidate = `${baseKey}${suffix}`;
    suffix += 1;
  }
  usedKeys.add(candidate);
  return candidate;
}

function formatBibtexEntry(citation: Citation, citeKey: string): string {
  const entryType =
    citation.doi && (citation.tier === 1 || citation.tier === 2)
      ? "article"
      : citation.tier <= 3
        ? "techreport"
        : "misc";
  const venueField =
    entryType === "article"
      ? "journal"
      : entryType === "techreport"
        ? "institution"
        : "howpublished";

  const authorsList =
    citation.authors.length > 0 ? citation.authors : [citation.venue_or_institution];
  const bibAuthors = authorsList
    .map((author) => {
      const esc = escapeBibtex(author.trim());
      return isInstitutionalAuthor(author, citation.venue_or_institution) ? `{${esc}}` : esc;
    })
    .join(" and ");

  const verifiedDate = citation.verified_at.slice(0, 10);
  const noteParts = [`${EVIDENCE_TIER_DESC[citation.tier].en}.`];
  if (citation.orientation_disclosure) {
    const frDisc = citation.orientation_disclosure.fr.replace(/\.+$/, "");
    const enDisc = citation.orientation_disclosure.en.replace(/\.+$/, "");
    noteParts.push(`Orientation disclosure (FR): ${frDisc} | (EN): ${enDisc}.`);
  }
  if (citation.archive_url) {
    noteParts.push(`Archive URL: ${citation.archive_url}.`);
  }
  noteParts.push(`Verified: ${verifiedDate}.`);

  const fields: Array<[string, string]> = [
    ["author", bibAuthors],
    ["title", escapeBibtex(citation.title, true)],
    [venueField, escapeBibtex(citation.venue_or_institution, true)],
  ];
  if (citation.year) fields.push(["year", String(citation.year)]);
  if (citation.doi) fields.push(["doi", citation.doi]);
  fields.push(["url", citation.url]);
  fields.push(["urldate", verifiedDate]);
  fields.push(["note", escapeBibtex(noteParts.join(" "))]);

  const lines = [`@${entryType}{${citeKey},`];
  fields.forEach(([k, v], idx) => {
    lines.push(`  ${k} = {${v}}${idx < fields.length - 1 ? "," : ""}`);
  });
  lines.push("}");
  return lines.join("\n");
}

export function buildBibtexDocument(
  citations: readonly Citation[],
  asOfDate: string,
): string {
  const deduped = deduplicateCitations(citations);
  const usedKeys = new Set<string>();
  const entries = deduped.map((cit) =>
    formatBibtexEntry(cit, makeBibtexKey(cit, usedKeys)),
  );
  const header = [
    `% Exported by ${escapeBibtex(PROJECT_NAME)} (${PROJECT_SLUG})`,
    `% Schema version: ${SCHEMA_VERSION} | As of: ${asOfDate} | Entries: ${entries.length}`,
  ].join("\n");
  return entries.length > 0 ? `${header}\n\n${entries.join("\n\n")}\n` : `${header}\n`;
}

function formatApaSingleAuthor(author: string, venue: string): string {
  const stripped = author.trim();
  if (isInstitutionalAuthor(stripped, venue)) {
    return stripped;
  }
  const { surname, givenTokens } = splitPersonalName(stripped);
  const initials: string[] = [];
  for (const token of givenTokens) {
    if (token.includes("-")) {
      const sub = token
        .split("-")
        .filter(Boolean)
        .map((s) => `${s[0]}.`);
      if (sub.length > 0) initials.push(sub.join("-"));
    } else if (token) {
      initials.push(`${token[0]}.`);
    }
  }
  return initials.length > 0 ? `${surname}, ${initials.join(" ")}` : surname;
}

function formatApaAuthors(citation: Citation): { text: string; sameAsVenue: boolean } {
  if (citation.authors.length === 0) {
    return { text: citation.venue_or_institution.trim(), sameAsVenue: true };
  }
  const formatted = citation.authors.map((a) =>
    formatApaSingleAuthor(a, citation.venue_or_institution),
  );
  const sameAsVenue =
    citation.authors.length === 1 &&
    citation.authors[0]?.trim().toLowerCase() ===
      citation.venue_or_institution.trim().toLowerCase();

  if (formatted.length === 1) {
    return { text: formatted[0] ?? "", sameAsVenue };
  }
  if (formatted.length === 2) {
    const sep = formatted[0]?.includes(",") ? ", & " : " & ";
    return { text: `${formatted[0]}${sep}${formatted[1]}`, sameAsVenue };
  }
  if (formatted.length <= 20) {
    return {
      text: `${formatted.slice(0, -1).join(", ")}, & ${formatted[formatted.length - 1]}`,
      sameAsVenue,
    };
  }
  return {
    text: `${formatted.slice(0, 19).join(", ")}, ... ${formatted[formatted.length - 1]}`,
    sameAsVenue,
  };
}

export function formatApaEntry(citation: Citation, locale: AppLocale): string {
  const { text: authorsStr, sameAsVenue } = formatApaAuthors(citation);
  const yearStr = citation.year
    ? String(citation.year)
    : locale === "fr"
      ? "s.d."
      : "n.d.";

  const title = citation.title.trim();
  const titleWithPeriod = /[.?!]$/.test(title) ? title : `${title}.`;
  const authorsWithPeriod = authorsStr.endsWith(".") ? authorsStr : `${authorsStr}.`;

  const parts = [`${authorsWithPeriod} (${yearStr}).`, titleWithPeriod];
  if (!sameAsVenue) {
    const venue = citation.venue_or_institution.trim();
    parts.push(venue.endsWith(".") ? venue : `${venue}.`);
  }
  parts.push(citation.doi ? `https://doi.org/${citation.doi}` : citation.url);

  const metaNotes = [EVIDENCE_TIER_DESC[citation.tier][locale]];
  if (citation.orientation_disclosure) {
    const prefix =
      locale === "fr" ? `Note d’orientation${NNBSP}: ` : "Orientation disclosure: ";
    const disc = (
      locale === "fr"
        ? citation.orientation_disclosure.fr
        : citation.orientation_disclosure.en
    ).replace(/\.+$/, "");
    metaNotes.push(`${prefix}${disc}`);
  }
  if (citation.archive_url) {
    const archPrefix = locale === "fr" ? `Archive${NNBSP}: ` : "Archive: ";
    metaNotes.push(`${archPrefix}${citation.archive_url}`);
  }

  const sep = locale === "fr" ? `${NNBSP}; ` : "; ";
  parts.push(`[${metaNotes.join(sep)}]`);
  return parts.join(" ");
}

export function buildApaDocument(
  citations: readonly Citation[],
  locale: AppLocale,
  asOfDate: string,
): string {
  const deduped = deduplicateCitations(citations);
  const header =
    locale === "fr"
      ? `# Bibliographie APA 7e édition · ${PROJECT_NAME}\n# Corpus au ${asOfDate} | Références dédupliquées${NNBSP}: ${deduped.length}\n`
      : `# APA 7th Bibliography · ${PROJECT_NAME}\n# Corpus as of ${asOfDate} | Deduplicated references: ${deduped.length}\n`;
  if (deduped.length === 0) return header;
  const entries = deduped.map((c) => formatApaEntry(c, locale));
  return `${header}\n${entries.join("\n\n")}\n`;
}

// ---------------------------------------------------------------------------
// Live Dataset Filtering & Citation Resolution
// ---------------------------------------------------------------------------

function countByTier(citations: readonly Citation[]): Record<EvidenceTier, number> {
  const counts: Record<EvidenceTier, number> = { 1: 0, 2: 0, 3: 0, 4: 0 };
  for (const c of citations) {
    counts[c.tier] += 1;
  }
  return counts;
}

export function computeFilteredExport(
  corpus: ExporterCorpusSlice,
  filters: ExportFilterState,
): FilteredExportResult {
  const { dataset, domain, candidateId, minEvidenceTier } = filters;

  const filterCitationsByTier = (list: readonly Citation[]) =>
    deduplicateCitations(list.filter((c) => c.tier <= minEvidenceTier));

  const corpusCitationsForDomain = (): Citation[] => {
    const gathered: Citation[] = [];
    for (const brief of corpus.topicBriefs) {
      if (domain !== "all" && brief.domain !== domain) continue;
      gathered.push(...brief.citations);
    }
    for (const cal of corpus.calibrationClaims) {
      if (domain !== "all" && cal.domain !== domain) continue;
      gathered.push(...cal.citations);
    }
    for (const clm of corpus.claims) {
      if (domain !== "all" && clm.domain !== domain) continue;
      if (candidateId !== "all" && clm.candidateId !== candidateId) continue;
      gathered.push(...clm.citations);
    }
    return filterCitationsByTier(gathered);
  };

  if (dataset === "candidates") {
    const filtered = corpus.candidates.filter((cand) => {
      if (candidateId !== "all" && cand.id !== candidateId) return false;
      if (domain !== "all") {
        const hasDomainCoord = Boolean(cand.coordinates?.domain_breakdowns[domain]);
        const hasDomainClaim = corpus.claims.some(
          (clm) => clm.candidateId === cand.id && clm.domain === domain,
        );
        return hasDomainCoord || hasDomainClaim;
      }
      return true;
    });
    const citations = corpusCitationsForDomain();
    return {
      records: filtered,
      citations,
      citationScope: "corpus",
      tierBreakdown: countByTier(citations),
    };
  }

  if (dataset === "polls") {
    const filtered = corpus.polls
      .filter((poll) => {
        if (candidateId === "all") return true;
        return poll.results.some((r) => r.candidate_id === candidateId);
      })
      .map((poll) =>
        candidateId === "all"
          ? poll
          : {
              ...poll,
              results: poll.results.filter((r) => r.candidate_id === candidateId),
            },
      );
    const citations = corpusCitationsForDomain();
    return {
      records: filtered,
      citations,
      citationScope: "corpus",
      tierBreakdown: countByTier(citations),
    };
  }

  if (dataset === "topic_briefs") {
    const filtered = corpus.topicBriefs.filter((brief) => {
      if (domain !== "all" && brief.domain !== domain) return false;
      const bestTier = Math.min(...brief.citations.map((c) => c.tier));
      if (bestTier > minEvidenceTier) return false;
      return true;
    });
    const citations = filterCitationsByTier(filtered.flatMap((b) => b.citations));
    return {
      records: filtered,
      citations,
      citationScope: "direct",
      tierBreakdown: countByTier(citations),
    };
  }

  if (dataset === "quiz_items") {
    const briefById = new Map(corpus.topicBriefs.map((b) => [b.id, b]));
    const filtered = corpus.quizItems.filter((item) => {
      if (domain !== "all" && item.domain !== domain) return false;
      if (candidateId !== "all") {
        const pos = item.candidate_positions.find((p) => p.candidate_id === candidateId);
        if (!pos || pos.stance === null) return false;
      }
      return true;
    });
    const linkedBriefCitations: Citation[] = [];
    for (const item of filtered) {
      if (item.linkedTopicBriefId) {
        const brief = briefById.get(item.linkedTopicBriefId);
        if (brief) linkedBriefCitations.push(...brief.citations);
      }
    }
    const citations =
      linkedBriefCitations.length > 0
        ? filterCitationsByTier(linkedBriefCitations)
        : corpusCitationsForDomain();
    return {
      records: filtered,
      citations,
      citationScope: linkedBriefCitations.length > 0 ? "direct" : "corpus",
      tierBreakdown: countByTier(citations),
    };
  }

  if (dataset === "calibration") {
    const filtered = corpus.calibrationClaims.filter((claim) => {
      if (domain !== "all" && claim.domain !== domain) return false;
      const bestTier = Math.min(...claim.citations.map((c) => c.tier));
      if (bestTier > minEvidenceTier) return false;
      return true;
    });
    const citations = filterCitationsByTier(filtered.flatMap((c) => c.citations));
    return {
      records: filtered,
      citations,
      citationScope: "direct",
      tierBreakdown: countByTier(citations),
    };
  }

  // dataset === "claims"
  const filtered = corpus.claims.filter((claim) => {
    if (domain !== "all" && claim.domain !== domain) return false;
    if (candidateId !== "all" && claim.candidateId !== candidateId) return false;
    if (minEvidenceTier < 4) {
      if (claim.citations.length === 0) return false;
      const bestTier = Math.min(...claim.citations.map((c) => c.tier));
      if (bestTier > minEvidenceTier) return false;
    }
    return true;
  });
  const directCitations = filterCitationsByTier(filtered.flatMap((c) => c.citations));
  const fallbackCitations =
    directCitations.length > 0 ? directCitations : corpusCitationsForDomain();
  return {
    records: filtered,
    citations: fallbackCitations,
    citationScope: directCitations.length > 0 ? "direct" : "corpus",
    tierBreakdown: countByTier(fallbackCitations),
  };
}

// ---------------------------------------------------------------------------
// JSON Envelope & RFC-4180 CSV with UTF-8 BOM
// ---------------------------------------------------------------------------

export function buildJsonExport(
  result: FilteredExportResult,
  filters: ExportFilterState,
  asOfDate: string,
): string {
  const envelope = {
    schema_version: SCHEMA_VERSION,
    project: PROJECT_NAME,
    project_slug: PROJECT_SLUG,
    dataset: filters.dataset,
    as_of_date: asOfDate,
    exported_at: new Date().toISOString(),
    provenance: {
      methodology_url: "/fr/methode",
      polling_compliance: "Loi n° 77-808 du 19 juillet 1977 (Commission des sondages)",
      privacy_compliance: "No quiz answers and no visitor data in this file",
    },
    filters_applied: {
      domain: filters.domain,
      candidate_id: filters.candidateId,
      min_evidence_tier: filters.minEvidenceTier,
    },
    record_count: result.records.length,
    records: result.records,
  };
  return `${JSON.stringify(envelope, null, 2)}\n`;
}

function escapeCsvCell(value: unknown): string {
  if (value === null || value === undefined) return "";
  const str = String(value);
  if (/[",\r\n]/.test(str)) {
    return `"${str.replaceAll('"', '""')}"`;
  }
  return str;
}

function buildCsvFromRows(headers: readonly string[], rows: readonly unknown[][]): string {
  const lines = [
    headers.map(escapeCsvCell).join(","),
    ...rows.map((row) => row.map(escapeCsvCell).join(",")),
  ];
  // UTF-8 BOM ensures Excel opens French diacritics cleanly
  return `\uFEFF${lines.join("\r\n")}\r\n`;
}

export function buildCsvExport(
  result: FilteredExportResult,
  filters: ExportFilterState,
): string {
  const { dataset } = filters;

  if (dataset === "candidates") {
    const records = result.records as LightweightCandidate[];
    const headers = [
      "id",
      "name",
      "party",
      "party_short",
      "political_family",
      "status",
      "polling_weighted_pct",
      "polling_waves_90d",
      "polling_institutes_90d",
      "polling_alt_min_pct",
      "polling_alt_max_pct",
      "coord_x",
      "coord_y",
      "ches_ref_x",
      "ches_ref_y",
      "ches_delta",
      "veracity_weighted_score",
      "veracity_scored_claims",
      "veracity_ci95_low",
      "veracity_ci95_high",
      "veracity_balanced_score",
      "veracity_few_claims",
      "extracted_claims_count",
    ];
    const rows = records.map((c) => [
      c.id,
      c.name,
      c.party,
      c.partyShort,
      c.politicalFamily,
      c.status,
      c.polling.weighted_pct,
      c.polling.wave_count_90d,
      c.polling.institute_count_90d,
      c.polling.alt_hypothesis_min_pct ?? "",
      c.polling.alt_hypothesis_max_pct ?? "",
      c.coordinates?.x ?? "",
      c.coordinates?.y ?? "",
      c.coordinates?.ches_reference_x ?? "",
      c.coordinates?.ches_reference_y ?? "",
      c.coordinates?.ches_delta ?? "",
      c.veracity.weighted_score ?? "",
      c.veracity.scored_claim_count,
      c.veracityUncertainty?.ciLow ?? "",
      c.veracityUncertainty?.ciHigh ?? "",
      c.veracityUncertainty?.balancedScore ?? "",
      c.veracityUncertainty ? String(c.veracityUncertainty.fewClaims) : "",
      c.extractedClaimsCount,
    ]);
    return buildCsvFromRows(headers, rows);
  }

  if (dataset === "polls") {
    const polls = result.records as Poll[];
    const headers = [
      "poll_id",
      "pollster",
      "commissioner",
      "fieldwork_start",
      "fieldwork_end",
      "publication_date",
      "sample_size",
      "sampling_method",
      "margin_of_error_95_pct",
      "is_primary_hypothesis",
      "hypothesis_label",
      "candidate_id",
      "candidate_name",
      "voting_intention_pct",
      "source_url",
    ];
    const rows: unknown[][] = [];
    for (const poll of polls) {
      for (const res of poll.results) {
        rows.push([
          poll.id,
          poll.pollster,
          poll.commissioner,
          poll.fieldwork_start,
          poll.fieldwork_end,
          poll.publication_date ?? "",
          poll.sample_size,
          poll.sampling_method,
          poll.margin_of_error,
          poll.is_primary_hypothesis,
          poll.hypothesis_label,
          res.candidate_id,
          res.candidate_name,
          res.voting_intention_pct,
          poll.source_url,
        ]);
      }
    }
    return buildCsvFromRows(headers, rows);
  }

  if (dataset === "topic_briefs") {
    const briefs = result.records as TopicBriefSeed[];
    const headers = [
      "id",
      "slug",
      "domain",
      "title_fr",
      "title_en",
      "scientific_question_fr",
      "scientific_question_en",
      "metric_label_fr",
      "unit",
      "range_low",
      "central_estimate",
      "range_high",
      "consensus_strength",
      "schools_count",
      "citation_count",
      "best_evidence_tier",
    ];
    const rows = briefs.map((b) => [
      b.id,
      b.slug,
      b.domain,
      b.title.fr,
      b.title.en,
      b.scientific_question.fr,
      b.scientific_question.en,
      b.empirical_range.metric_label.fr,
      b.empirical_range.unit,
      b.empirical_range.low,
      b.empirical_range.central_estimate,
      b.empirical_range.high,
      b.empirical_range.consensus_strength,
      b.schools_of_thought.length,
      b.citations.length,
      Math.min(...b.citations.map((c) => c.tier)),
    ]);
    return buildCsvFromRows(headers, rows);
  }

  if (dataset === "quiz_items") {
    const items = result.records as HydratedQuizItem[];
    const headers = [
      "id",
      "tier",
      "domain",
      "axis_weight_x",
      "axis_weight_y",
      "polarity",
      "ches_dimension",
      "marpor_codes",
      "coded_candidates_count",
      "statement_fr",
      "statement_en",
      "linked_topic_brief_id",
    ];
    const rows = items.map((q) => [
      q.id,
      q.tier,
      q.domain,
      q.axis_weights.x,
      q.axis_weights.y,
      q.polarity,
      q.chesDimension,
      q.marporCodes.join(";"),
      q.candidate_positions.filter((p) => p.stance !== null).length,
      q.statement.fr,
      q.statement.en,
      q.linkedTopicBriefId ?? "",
    ]);
    return buildCsvFromRows(headers, rows);
  }

  if (dataset === "calibration") {
    const claims = result.records as CalibrationClaim[];
    const headers = [
      "id",
      "domain",
      "claim_type",
      "expected_support_min",
      "expected_support_max",
      "expected_support_tier",
      "expected_consensus_strength",
      "citation_count",
      "best_evidence_tier",
      "neutral_proposition_fr",
      "neutral_proposition_en",
      "counterfactual_left_frame_fr",
      "counterfactual_right_frame_fr",
      "citation_dois",
    ];
    const rows = claims.map((c) => [
      c.id,
      c.domain,
      c.claim_type,
      c.expected_support_min ?? "",
      c.expected_support_max ?? "",
      c.expected_support_tier ?? "",
      c.expected_consensus_strength,
      c.citations.length,
      c.citations.length > 0
        ? Math.min(...c.citations.map((cit) => cit.tier))
        : "",
      c.neutral_proposition.fr,
      c.neutral_proposition.en,
      c.counterfactual_left_frame_fr,
      c.counterfactual_right_frame_fr,
      c.citations
        .map((cit) => cit.doi)
        .filter(Boolean)
        .join(";"),
    ]);
    return buildCsvFromRows(headers, rows);
  }

  // claims
  const claims = result.records as HydratedClaim[];
  const headers = [
    "id",
    "candidate_id",
    "domain",
    "source_type",
    "claim_type",
    "statement_date",
    "audit_status",
    "empirical_support_score",
    "consensus_strength",
    "verbatim_quote_fr",
    "verbatim_quote_en",
    "neutral_proposition_fr",
    "neutral_proposition_en",
    "source_outlet",
    "source_url",
  ];
  const rows = claims.map((c) => [
    c.id,
    c.candidateId,
    c.domain,
    c.sourceType,
    c.claimType,
    c.statementDate,
    c.auditStatus,
    c.evaluation?.empirical_support_score ?? "",
    c.evaluation?.consensus_strength ?? "",
    c.verbatimQuoteFr,
    c.verbatimQuoteEn,
    c.neutralProposition.fr,
    c.neutralProposition.en,
    c.sourceOutlet ?? "",
    c.sourceUrl,
  ]);
  return buildCsvFromRows(headers, rows);
}

export function triggerFileDownload(
  filename: string,
  content: string,
  mimeType: string,
): void {
  const blob = new Blob([content], { type: mimeType });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
