import type { AppLocale } from "@/i18n/routing";
import type { StatementView } from "@/lib/statements";
import { GUILLEMET_OPEN, GUILLEMET_CLOSE, NBSP, NNBSP } from "@/lib/typography";
import { STATEMENT_COPY } from "./copy";

/**
 * Pure helpers for the statement display. No JSX here, so tests can import this file.
 * The components only render what these helpers return.
 */

/** A quote with more characters than this value shows a passage around the focus words. */
export const LONG_QUOTE = 420;
/** Characters to keep on each side of the focus words in a passage. */
const CONTEXT = 150;
const ELLIPSIS = "[…]";

/** The text before, inside and after the tested words. `focus` is null when it is not found. */
export interface SentenceParts {
  before: string;
  focus: string | null;
  after: string;
}

/** Replace a straight apostrophe between two letters with the typographic one. */
export function curlApostrophes(text: string): string {
  return text.replace(/(\p{L})'(?=\p{L})/gu, "$1’");
}

/** Split the text around the first match of the focus words. No match: no underline. */
export function splitFocus(text: string, focus: string | null): SentenceParts {
  if (!focus) return { before: text, focus: null, after: "" };
  const at = text.indexOf(focus);
  if (at < 0) return { before: text, focus: null, after: "" };
  return {
    before: text.slice(0, at),
    focus,
    after: text.slice(at + focus.length),
  };
}

/**
 * Keep the passage around the focus words of a long quote, with […] where text is cut.
 * Cuts fall between two words. A short quote, or a quote without the focus, keeps its start.
 */
export function excerptAround(text: string, focus: string | null, limit = LONG_QUOTE): string {
  const words = text.trim();
  if (words.length <= limit) return words;
  const at = focus ? words.indexOf(focus) : -1;
  const start = at < 0 ? 0 : Math.max(0, at - CONTEXT);
  const end = at < 0 ? limit - 20 : Math.min(words.length, at + (focus?.length ?? 0) + CONTEXT);
  // Move the cuts outward to the next space, so no word is cut in two.
  const from = start === 0 ? 0 : Math.max(0, words.lastIndexOf(" ", start));
  const spaceAfter = words.indexOf(" ", end);
  const to = end >= words.length || spaceAfter < 0 ? words.length : spaceAfter;
  const middle = words.slice(from, to).trim();
  const head = from > 0 ? `${ELLIPSIS}${NBSP}` : "";
  const tail = to < words.length ? `${NBSP}${ELLIPSIS}` : "";
  return `${head}${middle}${tail}`;
}

/**
 * Put quotation marks around exact words. It does not remove inner marks.
 * A text that already starts with an opening mark keeps its own marks.
 */
export function wrapQuote(text: string, locale: AppLocale): string {
  const words = text.trim();
  if (locale === "fr") {
    if (words.startsWith(GUILLEMET_OPEN)) return words;
    return `${GUILLEMET_OPEN}${NNBSP}${words}${NNBSP}${GUILLEMET_CLOSE}`;
  }
  if (words.startsWith("“") || words.startsWith('"')) return words;
  return `“${words}”`;
}

/** The name of the outlet: the stored name without its note in brackets, else the host. */
export function outletName(statement: Pick<StatementView, "sourceOutlet" | "sourceUrl">): string {
  const stored = statement.sourceOutlet?.replace(/\s*\([^)]*\)\s*$/, "").trim();
  if (stored) return stored;
  try {
    return new URL(statement.sourceUrl).hostname.replace(/^www\./, "");
  } catch {
    return statement.sourceUrl;
  }
}

/** Who speaks, and if the text takes quotation marks. Only direct words take them. */
export function whoSpeaks(
  statement: Pick<StatementView, "quoteKind" | "sourceOutlet" | "sourceUrl">,
  locale: AppLocale,
): { label: string; quoted: boolean } {
  const copy = STATEMENT_COPY[locale];
  if (statement.quoteKind === "direct") return { label: copy.ownWords, quoted: true };
  if (statement.quoteKind === "programme") return { label: copy.programme, quoted: false };
  return { label: copy.reportedBy(outletName(statement)), quoted: false };
}

/** Size step of the sentence: long quotes get a smaller size, so they never become a wall. */
export function lengthStep(text: string): "short" | "long" | "longer" {
  if (text.length > 300) return "longer";
  if (text.length > 180) return "long";
  return "short";
}

/** Everything the figure prints about the speaker and the sentence. */
export interface FigureModel {
  /** Null in masked mode. */
  speaker: { id: string; name: string; party: string } | null;
  /** "Candidat C". */
  letterLabel: string;
  /** "Ses mots", or the label of the masked view. */
  label: string;
  /** The text to set large, cut to a passage when it is long. */
  sentence: SentenceParts;
  /** The full text, when `sentence` is a passage. Null otherwise. */
  full: SentenceParts | null;
  step: "short" | "long" | "longer";
  /** True when an English page shows a translation of French words. */
  translated: boolean;
  /** The neutral proposition below the quote. Null in masked mode (it is the sentence). */
  checked: string | null;
}

/**
 * Build the text of the figure. In masked mode it holds no name, party, outlet, address
 * or quote: the sentence is the neutral proposition.
 */
export function figureModel(statement: StatementView, locale: AppLocale, masked: boolean): FigureModel {
  const copy = STATEMENT_COPY[locale];
  const letterLabel = copy.letter(statement.speaker.letter);
  const proposition = curlApostrophes(statement.proposition[locale]);
  if (masked) {
    return {
      speaker: null,
      letterLabel,
      label: statement.kind === "value" ? copy.restated : copy.checked,
      sentence: splitFocus(proposition, null),
      full: null,
      step: lengthStep(proposition),
      translated: false,
      checked: null,
    };
  }
  const who = whoSpeaks(statement, locale);
  const raw = curlApostrophes(statement.quote[locale].trim());
  const focus = statement.focus[locale] ? curlApostrophes(statement.focus[locale] ?? "") : null;
  const shown = excerptAround(raw, focus);
  const dress = (text: string) => (who.quoted ? wrapQuote(text, locale) : text);
  return {
    speaker: {
      id: statement.speaker.id,
      name: statement.speaker.name,
      party: statement.speaker.party,
    },
    letterLabel,
    label: who.label,
    sentence: splitFocus(dress(shown), focus),
    full: shown === raw ? null : splitFocus(dress(raw), focus),
    step: lengthStep(shown),
    translated: locale === "en",
    checked: proposition,
  };
}

/** Text alternative of the evidence scale, in the page language. */
export function scaleLabel(
  score: number | null,
  readings: number[],
  locale: AppLocale,
): string {
  const copy = STATEMENT_COPY[locale];
  const num = (value: number) =>
    Number.isInteger(value) ? String(value) : value.toFixed(1).replace(".", locale === "fr" ? "," : ".");
  const parts: string[] = [];
  parts.push(score === null ? copy.scaleNoResult : copy.scaleResult(num(score)));
  if (readings.length >= 2) parts.push(copy.scaleReadings(num(readings[0] ?? 0), num(readings[1] ?? 0)));
  else if (readings.length === 1) parts.push(copy.scaleOneReading(num(readings[0] ?? 0)));
  return parts.join(" ");
}

/** The text of a list row. In masked mode the speaker is only the letter. */
export function rowModel(
  statement: StatementView,
  locale: AppLocale,
  masked: boolean,
): { speakerLabel: string; text: string; note: string | null } {
  return {
    speakerLabel: masked
      ? STATEMENT_COPY[locale].letter(statement.speaker.letter)
      : statement.speaker.name,
    text: curlApostrophes(statement.proposition[locale]),
    note: statement.note ? curlApostrophes(statement.note[locale]) : null,
  };
}

/**
 * Keep only what a list row needs. The row shows the neutral sentence, never the quote,
 * so the quote, the source and the claim id stay on the server. The id becomes the slug,
 * because some claim ids hold a name. The note stays: it names nobody.
 */
export function rowStatement(s: StatementView): StatementView {
  return {
    ...s,
    id: s.slug,
    sourceUrl: "",
    sourceOutlet: null,
    quote: { fr: "", en: "" },
    focus: { fr: null, en: null },
  };
}
