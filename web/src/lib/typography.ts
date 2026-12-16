import type { AppLocale } from "@/i18n/routing";
import type { BilingualText } from "./schemas";

/**
 * Imprimerie nationale French & bilingual editorial micro-typography utilities.
 * Mirrors `pipeline/src/french_elections/typography.py`.
 */

export const NNBSP = "\u202F";
export const NBSP = "\u00A0";
export const MINUS_SIGN = "\u2212";
export const EN_DASH = "\u2013";
export const GUILLEMET_OPEN = "«";
export const GUILLEMET_CLOSE = "»";

function groupThousands(intDigits: string, sep: string): string {
  const chunks: string[] = [];
  for (let idx = intDigits.length; idx > 0; idx -= 3) {
    const start = Math.max(0, idx - 3);
    chunks.push(intDigits.slice(start, idx));
  }
  return chunks.reverse().join(sep);
}

/**
 * Format a numeric value with Imprimerie nationale French rules (`12\u202F450,4`, `−0,14`)
 * or English grouping (`12,450.4`, `−0.14`).
 */
export function formatNumber(
  value: number,
  locale: AppLocale,
  decimals = 0,
  options?: { signed?: boolean },
): string {
  if (!Number.isFinite(value)) {
    return EN_DASH;
  }
  const fixed = Math.abs(value).toFixed(decimals);
  const [intPart = "0", fracPart] = fixed.split(".");
  const isZero = /^0+$/.test(`${intPart}${fracPart ?? ""}`);

  const thousandsSep = locale === "fr" ? NNBSP : ",";
  const decimalSep = locale === "fr" ? "," : ".";
  const grouped = groupThousands(intPart, thousandsSep);
  const body = fracPart !== undefined ? `${grouped}${decimalSep}${fracPart}` : grouped;

  if (value < 0 && !isZero) {
    return `${MINUS_SIGN}${body}`;
  }
  if (options?.signed && value > 0 && !isZero) {
    return `+${body}`;
  }
  return body;
}

/**
 * Format a percentage value (`18,4\u202F%` in FR, `18.4%` in EN).
 */
export function formatPercent(
  value: number,
  locale: AppLocale,
  decimals = 1,
  options?: { signed?: boolean },
): string {
  const formatted = formatNumber(value, locale, decimals, options);
  return locale === "fr" ? `${formatted}${NNBSP}%` : `${formatted}%`;
}

/**
 * Format a signed political compass coordinate (`−0,14`, `+0,56` in FR).
 */
export function formatCoord(
  value: number,
  locale: AppLocale,
  decimals = 2,
): string {
  const rounded = Math.abs(value) < 0.004 ? 0 : value;
  return formatNumber(rounded, locale, decimals, { signed: true });
}

/**
 * Wrap a passage in French guillemets (`«\u202F…\u202F»`) or curly English quotes (`“…”`).
 */
export function formatQuote(text: string, locale: AppLocale): string {
  const cleaned = text.trim().replace(/^[«“"]+|[»”"]+$/g, "").trim();
  if (locale === "fr") {
    return `${GUILLEMET_OPEN}${NNBSP}${cleaned}${NNBSP}${GUILLEMET_CLOSE}`;
  }
  return `“${cleaned}”`;
}

/**
 * Format an ISO calendar date (`YYYY-MM-DD`) in long editorial FR or EN form.
 */
export function formatEditorialDate(isoDate: string, locale: AppLocale): string {
  const parsed = new Date(
    isoDate.length === 10 ? `${isoDate}T12:00:00Z` : isoDate,
  );
  if (Number.isNaN(parsed.getTime())) {
    return isoDate;
  }
  return new Intl.DateTimeFormat(locale === "fr" ? "fr-FR" : "en-GB", {
    day: "numeric",
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

/**
 * Pick the localized text from a canonical BilingualText pair.
 */
export function pickLocaleText(text: BilingualText, locale: AppLocale): string {
  return locale === "en" ? text.en : text.fr;
}

/**
 * Split dual-language `"FR / EN"` measurement unit labels (e.g. `"% du PIB / % of GDP"`,
 * `"Md€/an / €bn/year"`) into clean monolingual text for the active locale.
 */
export function formatLocalizedUnit(unit: string, locale: AppLocale): string {
  const parts = unit
    .split(" / ")
    .map((part) => part.trim())
    .filter(Boolean);
  if (parts.length >= 2) {
    return locale === "en" ? (parts[1] ?? parts[0] ?? unit) : (parts[0] ?? unit);
  }
  return unit;
}

/**
 * Deterministic display normalizer removing every literal em dash (`\u2014`)
 * from hydrated corpus strings without mutating immutable JSON artifacts.
 * Preserves Imprimerie nationale French micro-typography (`\u202F:`, `\u202F;`, `’`).
 */
export function stripEmDashes(text: string, locale: AppLocale = "fr"): string {
  if (!text.includes("\u2014")) {
    return text;
  }

  const colon = locale === "fr" ? `${NNBSP}: ` : ": ";
  let out = text;

  // 1. Standalone em dash placeholder (e.g. empty cell) -> en dash
  if (/^\s*\u2014\s*$/.test(out)) {
    return out.replace("\u2014", EN_DASH);
  }

  // 2. Project brand title separator
  out = out.replace(/France 2027\s*\u2014\s*Bas les masques/g, "France 2027 · Bas les masques");

  // 3. Structured polling hypothesis / configuration prefixes (e.g. "Hypothèse 1 — ...", "Configuration 2 — ...")
  out = out.replace(
    /((?:Hypothèse|Configuration)\s+[^\u2014()\n]{1,40}?)\s*\u2014\s*/g,
    `$1${colon}`,
  );

  // 4. Paired parenthetical em dashes in prose (spaced or unspaced) -> commas
  // Spaced: " ... — clause — ..."
  out = out.replace(
    /\s+\u2014\s+([^\u2014\n]{2,180}?)\s+\u2014(\s+|[,.;:!?)\]])/g,
    (_m, inner: string, tail: string) => `, ${inner.trim()},${tail.startsWith(" ") ? tail : ` ${tail}`}`,
  );
  // Unspaced EN style: "word—clause—word"
  out = out.replace(
    /(\S)\u2014([^\u2014\n]{2,180}?)\u2014(\S)/g,
    (_m, left: string, inner: string, right: string) => `${left}, ${inner.trim()}, ${right}`,
  );

  // 5. Institutional / bibliographic subtitle separators inside parentheses (e.g. "(IPP — Note n° 92)")
  out = out.replace(
    /\(([^()\u2014]{1,40}?)\s*\u2014\s*([^()\u2014]+?)\)/g,
    "($1 · $2)",
  );

  // 6. Remaining spaced em dashes:
  //    - Before lowercase prose continuation -> ", "
  //    - Before uppercase/number label or subtitle (e.g. "LCP — Assemblée nationale", "Eurostat — Statistical Office") -> " · "
  out = out.replace(
    /\s*\u2014\s*([a-zà-öø-ÿ])/g,
    ", $1",
  );
  out = out.replace(
    /\s*\u2014\s*([A-ZÀ-ÖØ-Þ0-9«“‘])/g,
    " · $1",
  );

  // 7. Final safety net: any remaining literal em dash -> en dash
  out = out.replace(/\u2014/g, EN_DASH);

  // Clean up accidental double commas or space before comma
  out = out.replace(/\s+,/g, ",").replace(/,\s*,/g, ",");
  return out;
}

/**
 * Apply `stripEmDashes` to both locales of a `BilingualText` pair.
 */
export function stripEmDashesBilingual(text: BilingualText): BilingualText {
  return {
    fr: stripEmDashes(text.fr, "fr"),
    en: stripEmDashes(text.en, "en"),
  };
}

/**
 * Neutralize AI-model names (`Gemini × Claude`, `Gemini`, `Claude`) inside
 * claim evaluation syntheses and reconciliation notes for non-methodology pages,
 * while strictly preserving human proper names (e.g. "Claude Malhuret", "Jean-Claude").
 */
export function neutralizeAiModelNames(
  text: string,
  locale: AppLocale = "fr",
): string {
  let out = text;

  // 1. Cross-model brand shorthand first
  out = out.replace(
    /\bGemini\s*[×x]\s*Claude\b/gi,
    locale === "fr" ? "double arbitrage indépendant" : "independent cross-check",
  );

  if (locale === "fr") {
    // Specific idiomatic French phrases in reconciliation notes & syntheses
    out = out.replace(/\bLe juge Gemini\b/g, "L’évaluateur A");
    out = out.replace(/\ble juge Gemini\b/g, "l’évaluateur A");
    out = out.replace(/\bLe juge Claude\b/g, "L’évaluateur B");
    out = out.replace(/\ble juge Claude\b/g, "l’évaluateur B");
    out = out.replace(/\bdossier Gemini\b/g, "dossier de l’évaluateur A");
    out = out.replace(/\bdossier Claude\b/g, "dossier de l’évaluateur B");
    out = out.replace(/\bpasse Gemini\b/g, "passe évaluateur A");
    out = out.replace(/\bpasse Claude\b/g, "passe évaluateur B");

    // Prepositional forms ("de Gemini", "par Claude", etc.)
    out = out.replace(/\bdu\s+Gemini\b/g, "de l’évaluateur A");
    out = out.replace(/\b(de|par|pour|chez|selon)\s+Gemini\b/g, "$1 l’évaluateur A");
    out = out.replace(
      /\bdu\s+Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/g,
      "de l’évaluateur B",
    );
    out = out.replace(
      /\b(de|par|pour|chez|selon)\s+Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/g,
      "$1 l’évaluateur B",
    );

    // Sentence-initial standalone Gemini / Claude
    out = out.replace(/(^|[.!?]\s+)Gemini\b/g, "$1L’évaluateur A");
    out = out.replace(
      /(^|[.!?]\s+)Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/g,
      "$1L’évaluateur B",
    );

    // Remaining mid-sentence AI-model Gemini / Claude (never matching hyphenated human names like Jean-Claude
    // or full human names like Claude Malhuret)
    out = out.replace(/(?<![-\p{L}])Gemini\b/gu, "l’évaluateur A");
    out = out.replace(
      /(?<![-\p{L}])Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/gu,
      "l’évaluateur B",
    );
  } else {
    // English possessive & standalone forms
    out = out.replace(/(^|[.!?]\s+)Gemini([’']s)\b/g, "$1Evaluator A$2");
    out = out.replace(/(?<![-\p{L}])Gemini([’']s)\b/gu, "evaluator A$1");
    out = out.replace(
      /(^|[.!?]\s+)Claude([’']s)\b/g,
      "$1Evaluator B$2",
    );
    out = out.replace(
      /(?<![-\p{L}])Claude([’']s)\b/gu,
      "evaluator B$1",
    );

    // Sentence-initial standalone Gemini / Claude
    out = out.replace(/(^|[.!?]\s+)Gemini\b/g, "$1Evaluator A");
    out = out.replace(
      /(^|[.!?]\s+)Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/g,
      "$1Evaluator B",
    );

    // Mid-sentence standalone Gemini / Claude (preserving Jean-Claude, Claude Malhuret, etc.)
    out = out.replace(/(?<![-\p{L}])Gemini\b/gu, "evaluator A");
    out = out.replace(
      /(?<![-\p{L}])Claude\b(?![ \u00A0]+[A-ZÀ-ÖØ-Þ][a-zà-öø-ÿ]+)/gu,
      "evaluator B",
    );
  }

  return out;
}

/**
 * Remove the `"Gemini × Claude"` / `"Gemini x Claude"` brand shorthand (and any
 * literal em dashes) in `/methode` audit report notes while keeping clean prose
 * mentions of Gemini and Claude intact.
 */
export function scrubCrossModelBrand(
  text: string,
  locale: AppLocale = "fr",
): string {
  let out = stripEmDashes(text, locale);
  if (locale === "fr") {
    out = out.replace(
      /\bcombiné\s+Gemini\s*[×x]\s*Claude\b/gi,
      "combiné en double arbitrage indépendant",
    );
    out = out.replace(
      /\bGemini\s*[×x]\s*Claude\b/gi,
      "double arbitrage indépendant",
    );
  } else {
    out = out.replace(
      /\bCombined\s+Gemini\s*[×x]\s*Claude\b/g,
      "Combined Independent Cross-Check",
    );
    out = out.replace(
      /\bGemini\s*[×x]\s*Claude\b/gi,
      "independent cross-check",
    );
  }
  return out;
}
