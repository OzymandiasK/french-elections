import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import { getStatement, getStatements, homeSeries } from "@/lib/statements";
import { getVerdict } from "@/lib/verdict";

const DAYS = Array.from({ length: 60 }, (_, i) =>
  new Date(Date.UTC(2026, 11, 27 + i)).toISOString().slice(0, 10),
);

describe("statements: view of the claims", () => {
  it("has one statement for each claim, with a unique address", () => {
    const statements = getStatements();
    assert.equal(statements.length, getCorpusData().claims.length);
    assert.equal(new Set(statements.map((s) => s.slug)).size, statements.length);
  });

  it("keeps names of candidates and parties out of each address", () => {
    const names = getCorpusData().candidates.flatMap((c) => [
      c.id,
      ...c.name.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().split(/[^a-z]+/),
    ]);
    const words = new Set(names.filter((n) => n.length > 3));
    for (const s of getStatements()) {
      assert.deepEqual(s.slug.split("-").filter((w) => words.has(w)), [], s.slug);
    }
  });

  it("finds a statement by address and by claim id", () => {
    const first = getStatements()[0];
    assert.ok(first);
    assert.equal(getStatement(first.slug)?.id, first.id);
    assert.equal(getStatement(first.id)?.id, first.id);
    assert.equal(getStatement("no-such-statement"), undefined);
  });

  it("gives a score only to the scored kind", () => {
    for (const s of getStatements()) {
      assert.equal(s.kind === "scored", s.score !== null, s.id);
    }
  });
});

describe("verdict words", () => {
  it("asks one question and takes the answer from the tier", () => {
    assert.deepEqual(
      getVerdict(
        { claimType: "fiscal_legal_feasibility", tier: "mostly_contradicted", consensus: "moderate" },
        "fr",
      ),
      {
        kind: "scored",
        question: "Les preuves confirment-elles cette affirmation\u202F?",
        answer: "Plutôt non",
        evidence: "Preuves partielles",
      },
    );
  });

  it("gives no answer of the scale to an open question or a value choice", () => {
    const open = getVerdict(
      { claimType: "empirical_fact", tier: null, consensus: "insufficient_data" },
      "fr",
    );
    assert.equal(open.kind, "open");
    assert.equal(open.answer, "On ne peut pas trancher");
    const value = getVerdict({ claimType: "normative_value", tier: null, consensus: null }, "fr");
    assert.equal(value.kind, "value");
    assert.equal(value.question, null);
    assert.equal(value.evidence, null);
  });
});

describe("home series", () => {
  it("is the same for the same day and has at most one statement for each candidate", () => {
    for (const day of DAYS) {
      const series = homeSeries(day);
      assert.deepEqual(series.map((s) => s.id), homeSeries(day).map((s) => s.id));
      assert.equal(new Set(series.map((s) => s.speaker.id)).size, series.length);
    }
  });
});
