import type { AppLocale } from "@/i18n/routing";
import type { BilingualText } from "./schemas";

/**
 * Imprimerie nationale French & bilingual editorial micro-typography utilities.
 * Mirrors `pipeline/src/french_elections/typography.py`.
 */

export const NNBSP = "\u202F";
export const NBSP = "\u00A0";
export const MINUS_SIGN = "\u2212";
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
    return "—";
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
