import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import { getClaimOfStatement, getStatements } from "@/lib/statements";
import { DOSSIER_COPY, LIST_COPY } from "@/components/verifications/copy";
import { buildDossier, shortTitle } from "@/components/verifications/dossier";
import {
  ANSWER_KEYS,
  NO_FILTERS,
  answerKeyOf,
  applyFilters,
  checkedOnly,
  filtersToQuery,
  parseFilters,
  parseShown,
  presentAnswers,
} from "@/components/verifications/filters";
import { arbiterReason } from "@/components/verifications/copy";
import { nameMatcher } from "@/components/verifications/masking";

const corpus = getCorpusData();
const statements = getStatements();
const people = corpus.candidates.map((c) => ({ id: c.id, name: c.name, party: c.party }));
const speakerIds = new Set(statements.map((s) => s.speaker.id));

describe("verifications: filters", () => {
  it("gives each statement exactly one answer key, and the keys cover all statements", () => {
    const total = ANSWER_KEYS.reduce(
      (sum, key) => sum + applyFilters(statements, { ...NO_FILTERS, reponse: key }, false).length,
      0,
    );
    assert.equal(total, statements.length);
  });

  it("reads the address and writes it back", () => {
    const first = statements[0];
    assert.ok(first);
    const query = `?sujet=${first.domain}&reponse=${answerKeyOf(first)}&candidat=${first.speaker.id}&type=fait`;
    const params = Object.fromEntries(new URLSearchParams(query));
    const filters = parseFilters(params, speakerIds);
    assert.equal(filters.sujet, first.domain);
    assert.equal(filters.candidat, first.speaker.id);
    assert.equal(filters.type, "empirical_fact");
    assert.equal(filtersToQuery(filters, false), query);
  });

  it("ignores unknown values", () => {
    assert.deepEqual(
      parseFilters({ sujet: "nope", reponse: "peut-etre", candidat: "nobody", type: "x" }, speakerIds),
      NO_FILTERS,
    );
  });

  it("keeps the candidate out of the address and out of the filter in masked mode", () => {
    const id = [...speakerIds][0] ?? "";
    const filters = { ...NO_FILTERS, candidat: id };
    assert.equal(filtersToQuery(filters, true), "");
    const all = checkedOnly(statements).length;
    assert.equal(applyFilters(statements, filters, true).length, all);
    assert.ok(applyFilters(statements, filters, false).length < all);
  });

  it("shows a value choice only when the reader asks for it", () => {
    const isValue = (s: { kind: string }) => s.kind === "value";
    const byDefault = applyFilters(statements, NO_FILTERS, false);
    assert.equal(byDefault.some(isValue), false);
    assert.equal(byDefault.length, checkedOnly(statements).length);
    const values = statements.filter(isValue).length;
    const asked = applyFilters(statements, { ...NO_FILTERS, reponse: "valeur" }, false);
    assert.equal(asked.length, values);
    const byType = applyFilters(statements, { ...NO_FILTERS, type: "normative_value" }, false);
    assert.equal(byType.filter(isValue).length, values);
  });

  it("keeps the number of rows in the address", () => {
    assert.equal(filtersToQuery(NO_FILTERS, false, 60), "?lignes=60");
    assert.equal(parseShown("60", 30), 60);
    for (const wrong of [null, "", "-5", "12", "1e9", "abc", "31.5"]) {
      assert.equal(parseShown(wrong, 30), 30, String(wrong));
    }
  });

  it("keeps the order of the list (newest first)", () => {
    const rows = applyFilters(statements, NO_FILTERS, false);
    for (let i = 1; i < rows.length; i += 1) {
      assert.ok((rows[i - 1]?.date ?? "") >= (rows[i]?.date ?? ""));
    }
  });

  it("offers only the answers that the data has", () => {
    const present = presentAnswers(statements);
    for (const key of present) {
      assert.ok(applyFilters(statements, { ...NO_FILTERS, reponse: key }, false).length > 0, key);
    }
  });
});

describe("verifications: masking", () => {
  const named = nameMatcher(people);

  it("finds a last name, an id, a party and a short form", () => {
    const someone = corpus.candidates[0];
    assert.ok(someone);
    const last = someone.name.split(" ").slice(1).join(" ");
    assert.ok(named(`Interview de ${last.toUpperCase()} hier`));
    assert.ok(named(`https://example.org/${someone.id}/page`));
    assert.ok(named("Le programme du RN pour 2027"));
    assert.ok(!named("Les dépenses de santé en 2024, comptes de la santé"));
  });

  it("flags each citation title that names a candidate", () => {
    for (const s of statements.slice(0, 40)) {
      const claim = getClaimOfStatement(s);
      assert.ok(claim);
      const dossier = buildDossier({ statement: s, claim, statements, people, briefs: corpus.topicBriefs });
      for (const c of dossier.citations) {
        if (!c.named) assert.ok(!named(c.title, c.url), c.title);
      }
    }
  });
});

describe("verifications: dossier", () => {
  it("numbers the sources from 1, and links each school to listed sources", () => {
    for (const s of statements) {
      const claim = getClaimOfStatement(s);
      assert.ok(claim, s.slug);
      const dossier = buildDossier({ statement: s, claim, statements, people, briefs: corpus.topicBriefs });
      assert.deepEqual(
        dossier.citations.map((c) => c.n),
        dossier.citations.map((_, i) => i + 1),
      );
      assert.equal(dossier.citations.length, s.citationCount);
      for (const school of dossier.schools) {
        for (const n of school.sources) assert.ok(n >= 1 && n <= dossier.citations.length);
      }
      // Previous and next stay on the same subject.
      for (const link of [dossier.previous, dossier.next]) {
        if (link) assert.equal(statements.find((x) => x.slug === link.slug)?.domain, s.domain);
      }
    }
  });

  it("cuts the title between two words, near 70 characters", () => {
    for (const s of statements) {
      const title = shortTitle(s.proposition.fr);
      assert.ok(title.length <= 71, title);
    }
  });

  it("puts no candidate name in the page title", () => {
    const named = nameMatcher(people);
    for (const s of statements) assert.ok(!named(shortTitle(s.proposition.fr)), s.slug);
  });
});

describe("verifications: words", () => {
  const texts = JSON.stringify([LIST_COPY, DOSSIER_COPY].map((c) => JSON.stringify(c)));
  const sources = ["copy.ts", "SourcesList.tsx", "DossierSections.tsx", "DossierAside.tsx"].map((f) =>
    fs.readFileSync(path.join(process.cwd(), "src/components/verifications", f), "utf-8"),
  );

  it("has no em dash, no model name and no word about lying", () => {
    for (const text of [texts, ...sources]) {
      assert.ok(!text.includes("\u2014"));
      assert.ok(!/gemini|claude|gpt/i.test(text));
      assert.ok(!/mensonge|\bment\b|fake/i.test(text));
    }
  });

  it("uses a thin space before the French colon", () => {
    for (const copy of Object.values(LIST_COPY.fr).filter((v) => typeof v === "string")) {
      assert.ok(!/[^\u202F]:/.test(copy as string), copy as string);
    }
  });
});

describe("verifications: why a third reading decided", () => {
  it("says far apart only when the scores are more than 15 points apart", () => {
    assert.equal(arbiterReason([22, 22]), "evidence");
    assert.equal(arbiterReason([20, 35]), "evidence");
    assert.equal(arbiterReason([20, 36]), "scores");
    assert.equal(arbiterReason([40]), "missing");
    assert.equal(arbiterReason([]), "missing");
  });

  it("fits the stored data: close scores always have two views of the evidence", () => {
    for (const claim of corpus.claims) {
      const cross = claim.evaluation?.cross_model_scores;
      if (!cross?.reconciliation_triggered) continue;
      const readings = [cross.gemini_score, cross.claude_score].filter((n) => n !== null && n !== undefined);
      if (arbiterReason(readings) === "evidence") {
        assert.notEqual(cross.gemini_consensus, cross.claude_consensus, claim.id);
      }
    }
  });
});
