/**
 * Find the texts that name a candidate or a party. Masked mode hides these texts.
 * The server runs this check; the client gets only a true or false flag.
 * A false alarm only hides a text in masked mode, so the check is wide on purpose.
 */

export interface NamedPerson {
  id: string;
  name: string;
  party: string;
}

/** Lower case, no accents, and a space for each sign that is not a letter or a digit. */
export function flatten(text: string): string {
  return ` ${text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/œ/g, "oe")
    .replace(/[^a-z0-9]+/g, " ")
    .trim()} `;
}

/** Party names that are too general to show who speaks. */
const GENERAL_PARTY_NAMES = new Set(["sans etiquette"]);

/** Two-letter short forms that are clear enough to search for (case kept). */
const CLEAR_SHORT_FORMS = new Set(["RN", "PS", "LR"]);

/** The words to search for: the last names, the ids and the party names. */
export function nameTerms(people: readonly NamedPerson[]): { words: string[]; shortForms: string[] } {
  const words = new Set<string>();
  const shortForms = new Set<string>();
  for (const person of people) {
    // The last name: every word after the first name ("le pen", "de villepin").
    const parts = person.name.trim().split(/\s+/);
    const last = flatten(parts.slice(1).join(" ")).trim();
    if (last.length > 2) words.add(last);
    const core = last.replace(/^(de|d|le|la) /, "");
    if (core.length > 3) words.add(core);
    words.add(flatten(person.id).trim());
    // The party: the full name before the short form in brackets.
    const party = flatten(person.party.replace(/\(.*$/, "")).trim();
    if (party.length > 3 && !GENERAL_PARTY_NAMES.has(party)) words.add(party);
    for (const match of person.party.matchAll(/\(([^)]+)\)/g)) {
      const short = (match[1] ?? "").trim();
      if (/^[A-Z][A-Za-z-]{2,}$/.test(short) || CLEAR_SHORT_FORMS.has(short)) shortForms.add(short);
    }
  }
  return { words: [...words].filter((w) => w.length > 2), shortForms: [...shortForms] };
}

/** Build a test: true when one of the texts names a candidate or a party. */
export function nameMatcher(people: readonly NamedPerson[]): (...texts: (string | null | undefined)[]) => boolean {
  const { words, shortForms } = nameTerms(people);
  const shortRe =
    shortForms.length > 0
      ? new RegExp(`(^|[^A-Za-z])(${shortForms.map((s) => s.replace(/-/g, "\\-")).join("|")})(?![A-Za-z])`)
      : null;
  return (...texts) =>
    texts.some((text) => {
      if (!text) return false;
      const flat = flatten(text);
      return words.some((word) => flat.includes(` ${word} `)) || (shortRe?.test(text) ?? false);
    });
}
