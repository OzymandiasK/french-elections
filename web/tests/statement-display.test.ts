import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getStatement, getStatements, type StatementView } from "@/lib/statements";
import { ANSWERS } from "@/lib/verdict";
import { STATEMENT_COPY } from "@/components/statement/copy";
import {
  LONG_QUOTE,
  curlApostrophes,
  excerptAround,
  figureModel,
  rowModel,
  scaleLabel,
  splitFocus,
  whoSpeaks,
  wrapQuote,
} from "@/components/statement/display";

const must = (id: string): StatementView => {
  const statement = getStatement(id);
  assert.ok(statement, id);
  return statement;
};

describe("statement display: who speaks", () => {
  const base = { sourceOutlet: "Public Sénat", sourceUrl: "https://www.publicsenat.fr/a" };

  it("puts quotation marks only around direct words", () => {
    assert.deepEqual(whoSpeaks({ ...base, quoteKind: "direct" }, "fr"), { label: "Ses mots", quoted: true });
    assert.deepEqual(whoSpeaks({ ...base, quoteKind: "programme" }, "fr"), {
      label: "Texte de sa campagne ou de son parti",
      quoted: false,
    });
    assert.deepEqual(whoSpeaks({ ...base, quoteKind: "reported" }, "fr"), {
      label: "Propos rapportés par Public Sénat",
      quoted: false,
    });
    assert.equal(whoSpeaks({ ...base, quoteKind: "reported" }, "en").label, "As reported by Public Sénat");
  });

  it("names the outlet without its note, else the host of the address", () => {
    const noted = { quoteKind: "reported" as const, sourceOutlet: "LCP (conférence de presse)", sourceUrl: "x" };
    assert.equal(whoSpeaks(noted, "fr").label, "Propos rapportés par LCP");
    const bare = { quoteKind: "reported" as const, sourceOutlet: null, sourceUrl: "https://www.lemonde.fr/a/b" };
    assert.equal(whoSpeaks(bare, "fr").label, "Propos rapportés par lemonde.fr");
  });

  it("wraps direct words once and keeps the inner marks", () => {
    assert.equal(wrapQuote("Il dit « non ».", "fr"), "«\u202FIl dit « non ».\u202F»");
    assert.equal(wrapQuote("« Déjà cité »", "fr"), "« Déjà cité »");
    assert.equal(wrapQuote("Words", "en"), "“Words”");
  });

  it("gives each kind of real statement the right form", () => {
    const direct = figureModel(must("clm-2026-attal-yt-01"), "fr", false);
    assert.equal(direct.label, "Ses mots");
    assert.ok(direct.sentence.before.startsWith("«\u202F"));
    const programme = figureModel(must("clm-2026-philippe-01"), "fr", false);
    assert.equal(programme.label, "Texte de sa campagne ou de son parti");
    assert.ok(!programme.sentence.before.includes("«\u202F"));
    const reported = figureModel(must("clm-2026-melenchon-01"), "fr", false);
    assert.equal(reported.label, "Propos rapportés par Public Sénat");
    assert.ok(!reported.sentence.before.startsWith("«"));
    const english = figureModel(must("clm-2026-attal-yt-01"), "en", false);
    assert.equal(english.translated, true);
    assert.ok(english.sentence.before.startsWith("“"));
  });
});

describe("statement display: focus words", () => {
  it("splits the text before, inside and after the focus", () => {
    assert.deepEqual(splitFocus("a b c", "b"), { before: "a ", focus: "b", after: " c" });
  });

  it("draws no underline when the focus is missing or not found", () => {
    assert.deepEqual(splitFocus("a b c", "z"), { before: "a b c", focus: null, after: "" });
    assert.deepEqual(splitFocus("a b c", null), { before: "a b c", focus: null, after: "" });
  });

  it("finds the focus in each real quote after the apostrophes change", () => {
    for (const s of getStatements()) {
      for (const locale of ["fr", "en"] as const) {
        const model = figureModel(s, locale, false);
        if (s.focus[locale] && s.quote[locale].includes(s.focus[locale] ?? "")) {
          assert.ok(model.sentence.focus, `${s.id} ${locale}`);
        }
      }
    }
  });

  it("curls only the apostrophes between two letters", () => {
    assert.equal(curlApostrophes("d'élèves 'passed'"), "d’élèves 'passed'");
  });
});

describe("statement display: long quotes", () => {
  const long = `${"mot ".repeat(120)}LE FOCUS ICI ${"fin ".repeat(120)}`;

  it("keeps the focus words in the passage and marks the cuts", () => {
    const passage = excerptAround(long, "LE FOCUS ICI");
    assert.ok(passage.includes("LE FOCUS ICI"));
    assert.ok(passage.startsWith("[…]"));
    assert.ok(passage.endsWith("[…]"));
    assert.ok(passage.length < long.length);
    assert.ok(!/\bmo$|\bfi$/.test(passage.replace(/\u00A0\[…\]$/, "")));
  });

  it("leaves a short quote whole", () => {
    assert.equal(excerptAround("court", "court"), "court");
  });

  it("keeps the focus of every real long quote, and offers the full text", () => {
    const longs = getStatements().filter((s) => s.quote.fr.length > LONG_QUOTE);
    assert.ok(longs.length > 0);
    for (const s of longs) {
      const model = figureModel(s, "fr", false);
      assert.ok(model.full, s.id);
      assert.ok(model.sentence.focus, s.id);
    }
  });
});

describe("statement display: masked mode", () => {
  it("prints no name, party, outlet, address or quote", () => {
    for (const s of getStatements()) {
      for (const locale of ["fr", "en"] as const) {
        const text = JSON.stringify(figureModel(s, locale, true));
        // A short quote can be a part of the neutral proposition. Then it is not a secret.
        const quote = curlApostrophes(s.proposition[locale]).includes(curlApostrophes(s.quote[locale])) ? s.speaker.name : s.quote[locale];
        for (const secret of [s.speaker.name, s.speaker.party, s.sourceUrl, quote]) {
          assert.ok(!text.includes(secret), `${s.id}: ${secret}`);
        }
        if (s.sourceOutlet) assert.ok(!text.includes(s.sourceOutlet), s.id);
        assert.ok(text.includes(`Candidat${locale === "en" ? "e" : ""} ${s.speaker.letter}`));
        assert.ok(!JSON.stringify(rowModel(s, locale, true)).includes(s.speaker.name));
      }
    }
  });
});

describe("statement display: scale text", () => {
  it("says the result and the two readings", () => {
    assert.equal(scaleLabel(35, [33, 39], "fr"), "Résultat\u202F: 35 sur 100. Les deux lectures\u202F: 33 et 39.");
    assert.equal(scaleLabel(91.5, [91, 92], "en"), "Result: 91.5 out of 100. The two readings: 91 and 92.");
    assert.ok(scaleLabel(null, [26], "fr").startsWith("Pas de résultat"));
  });
});

describe("guess before the answer", () => {
  it("never uses the words of a verdict for the reader's own view", () => {
    for (const locale of ["fr", "en"] as const) {
      const copy = STATEMENT_COPY[locale];
      const verdictWords: string[] = Object.values(ANSWERS[locale]);
      for (const word of [copy.guessYes, copy.guessNo, copy.guessUnsure]) {
        assert.equal(verdictWords.includes(word), false, word);
      }
    }
  });
});
