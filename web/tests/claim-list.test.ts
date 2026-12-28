import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { rowStatement } from "@/components/statement/display";
import { getCorpusData } from "@/lib/data";
import { getStatements } from "@/lib/statements";
import { ANSWERS } from "@/lib/verdict";
import {
  ANSWER_ORDER,
  CLAIM_LIST_COPY,
  tallySentences,
  tallyStatements,
} from "@/components/candidates/copy";
import { VERDICT_READING_COPY } from "@/components/methode/veracity-copy";
import { getVeracityMethodCopy } from "@/components/methode/veracity-copy";
import { getMethodeCopy } from "@/components/methode/copy";
import { getThemesCopy } from "@/components/themes/copy";

const LOCALES = ["fr", "en"] as const;
const EM_DASH = "\u2014";

describe("claim list: tally in words", () => {
  it("counts each statement once, for each candidate", () => {
    const statements = getStatements();
    for (const cand of getCorpusData().candidates) {
      const own = statements.filter((s) => s.speaker.id === cand.id);
      const t = tallyStatements(own);
      const sum = ANSWER_ORDER.reduce((n, tier) => n + t.answers[tier], t.open + t.value + t.pending);
      assert.equal(sum, own.length, cand.id);
    }
  });

  it("writes the counts from the data, from yes to no, and leaves out zero counts", () => {
    const tally = {
      answers: { supported: 3, mostly_supported: 4, mixed_nuanced: 2, mostly_contradicted: 3, contradicted: 0 },
      open: 1,
      value: 2,
      pending: 0,
    };
    const [fr, ...frMore] = tallySentences(tally, "fr");
    assert.equal(
      fr,
      "13 affirmations vérifiées\u202F: 3\u00A0oui, 4\u00A0plutôt oui, 2\u00A0en partie, 3\u00A0plutôt non, 1\u00A0qu’on ne peut pas trancher.",
    );
    assert.equal(frMore.length, 1);
    assert.ok(frMore[0]?.startsWith("2 choix de valeur"));
    const [en] = tallySentences(tally, "en");
    assert.equal(en, "13 statements checked: 3\u00A0yes, 4\u00A0mostly yes, 2\u00A0in part, 3\u00A0mostly no, 1\u00A0that the evidence cannot settle.");
  });

  it("uses the answer words of verdict.ts", () => {
    for (const locale of LOCALES) {
      const tally = tallyStatements(getStatements());
      const [line] = tallySentences(tally, locale);
      for (const tier of ANSWER_ORDER) {
        if (tally.answers[tier] > 0) {
          assert.ok(line?.includes(`\u00A0${ANSWERS[locale][tier].toLowerCase()}`), `${locale} ${tier}`);
        }
      }
    }
  });
});

describe("claim list: row data", () => {
  it("keeps the quote, the source and the claim id on the server", () => {
    for (const s of getStatements()) {
      const row = rowStatement(s);
      assert.equal(row.id, s.slug);
      assert.equal(row.quote.fr, "");
      assert.equal(row.quote.en, "");
      assert.equal(row.sourceUrl, "");
      assert.equal(row.sourceOutlet, null);
      assert.equal(row.proposition, s.proposition);
      assert.equal(row.score, s.score);
    }
  });
});

describe("claim list: masked mode", () => {
  // The row shows the proposition and the note while the names are hidden.
  it("does not name the speaker or the party in the text of a row", () => {
    const people = new Map(getCorpusData().candidates.map((c) => [c.id, c]));
    const found: string[] = [];
    for (const s of getStatements()) {
      const person = people.get(s.speaker.id);
      assert.ok(person, s.speaker.id);
      const row = rowStatement(s);
      const lastName = person.name.split(/\s+/).slice(1).join(" ").replace(/^de\s+/i, "");
      for (const text of [row.proposition.fr, row.proposition.en, row.note?.fr, row.note?.en]) {
        if (!text) continue;
        // "Nouvelle Énergie (NE)" gives the name and the short name.
        const party = person.party.split(/[()]/).map((part) => part.trim()).filter(Boolean);
        const words = text.split(/[^\p{L}\p{N}]+/u);
        for (const word of [lastName, ...party]) {
          if (word.includes(" ") ? text.includes(word) : words.includes(word)) found.push(`${s.slug}: ${word}: ${text}`);
        }
      }
    }
    assert.deepEqual(found, []);
  });
});

describe("reader copy of the claim lists and the method", () => {
  const texts = (value: unknown): string[] => {
    if (typeof value === "string") return [value];
    if (typeof value === "function") return [];
    if (Array.isArray(value)) return value.flatMap(texts);
    if (value && typeof value === "object") return Object.values(value).flatMap(texts);
    return [];
  };

  it("has no em dash, no straight apostrophe in French, no word of blame", () => {
    for (const locale of LOCALES) {
      const all = [
        ...texts(CLAIM_LIST_COPY[locale]),
        ...texts(VERDICT_READING_COPY[locale]),
        ...texts(getThemesCopy(locale).claimsHeading),
        ...tallySentences(tallyStatements(getStatements()), locale),
      ];
      for (const text of all) {
        assert.ok(!text.includes(EM_DASH), text);
        assert.ok(!/\b(mensonge|ment|menteur|fake|liar|lie)\b/i.test(text), text);
        if (locale === "fr") assert.ok(!/\p{L}'\p{L}/u.test(text), text);
      }
    }
  });

  it("gives each answer and evidence level a band or a meaning in the method table", () => {
    for (const locale of LOCALES) {
      const copy = VERDICT_READING_COPY[locale];
      for (const tier of ANSWER_ORDER) assert.ok(copy.bands[tier].band.length > 0);
      assert.equal(Object.keys(copy.evidence).length, 4);
    }
  });

  it("uses the public answer words for the band edges", () => {
    const params = { resamples: 1, ciLevel: 0.95, seed: 1, pairsSeparable: 0, pairsTotal: 0, threshold: 8, margin: 1 };
    assert.ok(getVeracityMethodCopy("fr", params).bandsBody.includes("Plutôt oui"));
    assert.ok(getVeracityMethodCopy("en", params).bandsBody.includes("Mostly yes"));
    assert.ok(getMethodeCopy("fr").tocItems.some((item) => item.id === "lire-une-reponse"));
  });
});
