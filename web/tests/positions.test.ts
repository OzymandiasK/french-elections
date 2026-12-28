import assert from "node:assert/strict";
import { describe, it } from "node:test";
import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import {
  PositionsSection,
  excerpt,
  quoteForm,
  visibleRow,
} from "@/components/candidates/PositionsSection";
import { levelWords, stanceWords } from "@/components/candidates/positions-copy";
import { getCorpusData } from "@/lib/data";
import { hasPublishedQuote, isReportedText } from "@/lib/evidence";
import { getPositions, type PositionQuoteData } from "@/lib/positions";

// The test runner uses the classic JSX transform, which reads a global React.
(globalThis as { React?: typeof React }).React = React;

const corpus = getCorpusData();
const ids = [
  ...new Set(corpus.quizItems.flatMap((q) => q.candidate_positions.map((p) => p.candidate_id))),
];
const all = ids.map((id) => getPositions(id));

describe("candidate positions", () => {
  it("holds each position of the quiz data that has a quote", () => {
    const expected = corpus.quizItems
      .flatMap((q) => q.candidate_positions)
      .filter((p) => p.stance !== null && hasPublishedQuote(p)).length;
    assert.ok(expected > 0);
    assert.equal(all.reduce((sum, p) => sum + p.quotedCount, 0), expected);
  });

  it("gives no quotation marks to a sentence of the press", () => {
    const quotes = all.flatMap((p) =>
      p.groups.flatMap((g) => g.rows.flatMap((r) => (r.quote ? [r.quote] : []))),
    );
    assert.ok(quotes.some((q) => q.reported));
    for (const quote of quotes) {
      if (quote.reported) assert.equal(quote.level, "S1");
      if (quote.level === "S1" && !quote.reported) {
        assert.equal(quote.text.includes("«"), false);
      }
      if (quote.reported) assert.equal(quoteForm(quote, quote.text), quote.text);
    }
    assert.equal(levelWords("S1", "fr", true), "Propos rapportés");
    assert.equal(isReportedText("Le maire doit pouvoir sanctionner", "Philippe"), false);
    assert.equal(isReportedText("« Oui », assure Fabien Roussel", "Roussel"), true);
  });

  it("gives each candidate 40 questions in 8 subjects", () => {
    assert.ok(ids.length > 0);
    for (const p of all) {
      assert.equal(p.questionCount, 40, p.candidateId);
      assert.equal(p.groups.length, 8, p.candidateId);
      const rows = p.groups.flatMap((g) => g.rows);
      assert.equal(rows.length, 40);
      assert.equal(new Set(rows.map((r) => r.itemId)).size, 40);
    }
  });

  it("gives each quote a level and a source address", () => {
    for (const p of all) {
      for (const row of p.groups.flatMap((g) => g.rows)) {
        if (!row.quote) continue;
        assert.ok(row.quote.level, `${p.candidateId} ${row.itemId}`);
        assert.ok(row.quote.url);
        assert.equal(row.stance === null, false);
      }
    }
  });

  it("never labels S2 or S3 as the person's own words", () => {
    for (const locale of ["fr", "en"] as const) {
      const own = levelWords("S1", locale);
      assert.notEqual(levelWords("S2", locale), own);
      assert.notEqual(levelWords("S3", locale), own);
    }
    const base: PositionQuoteData = {
      text: "Un plan d’économies",
      level: "S3",
      reported: false,
      date: null,
      dateEstimated: true,
      url: "https://www.example.org/",
      archiveUrl: null,
    };
    assert.equal(quoteForm(base, base.text).includes("«"), false);
    assert.equal(quoteForm({ ...base, level: "S2" }, base.text).includes("«"), false);
    assert.ok(quoteForm({ ...base, level: "S1" }, base.text).startsWith("«"));
  });

  it("uses the five words of the quiz and one word for no position", () => {
    assert.equal(stanceWords(1, "fr"), "D’accord");
    assert.equal(stanceWords(-0.5, "fr"), "Plutôt pas d’accord");
    assert.equal(stanceWords(null, "fr"), "Pas de position trouvée");
  });

  it("cuts long quotes between two words", () => {
    const long = "mot ".repeat(120);
    const cut = excerpt(long);
    assert.ok(cut.length <= 270);
    assert.ok(cut.endsWith("[…]"));
  });
});

describe("mixed positions", () => {
  const rows = all.flatMap((p) =>
    p.groups.flatMap((g) => g.rows.map((row) => ({ id: p.candidateId, row }))),
  );
  const mixed = rows.filter(({ row }) => row.stance === 0);
  const find = (id: string, itemId: string) =>
    mixed.find((m) => m.id === id && m.row.itemId === itemId)?.row;

  it("gives a reason to each mixed position and to no other position", () => {
    assert.ok(mixed.length > 0);
    for (const { id, row } of rows) {
      assert.equal(row.mixedReason !== null, row.stance === 0, `${id} ${row.itemId}`);
      if (row.stance !== 0) assert.deepEqual(row.otherQuotes, []);
    }
  });

  it("shows the refusal beside the support", () => {
    for (const [id, itemId, words] of [
      ["attal", "q-deep-15", "prisons"],
      ["glucksmann", "q-core-03", "efforts"],
      ["lepen", "q-deep-06", "règle d’or"],
      ["villepin", "q-deep-06", "déficits"],
    ] as const) {
      const row = find(id, itemId);
      assert.equal(row?.mixedReason, "condition_refused", id);
      assert.equal(row?.otherQuotes.length, 1, id);
      assert.ok(row?.otherQuotes[0]?.text.includes(words), id);
    }
    // One quote holds both parts.
    const philippe = find("philippe", "q-core-09");
    assert.equal(philippe?.mixedReason, "condition_refused");
    assert.deepEqual(philippe?.otherQuotes, []);
  });

  it("gives each second quote a level, a source and its own date mark", () => {
    const second = mixed.flatMap(({ row }) => row.otherQuotes);
    assert.ok(second.length > 0);
    for (const q of second) {
      assert.ok(q.level);
      assert.ok(q.url);
      assert.ok(q.date);
    }
    // The first quote of this position has an estimated date, the second has an exact one.
    const row = find("attal", "q-deep-23");
    assert.equal(row?.quote?.dateEstimated, true);
    assert.equal(row?.otherQuotes[0]?.dateEstimated, false);
  });

  it("puts both quotes and the reason in the markup, and only the reason in masked mode", () => {
    const positions = all.find((p) => p.candidateId === "attal");
    const row = find("attal", "q-deep-15");
    const other = row?.otherQuotes[0];
    assert.ok(positions && row?.quote && other);
    const render = (masked: boolean) =>
      renderToStaticMarkup(
        React.createElement(PositionsSection, {
          positions,
          displayName: "Candidat A",
          locale: "fr",
          masked,
        }),
      );
    const reason = "mais refuse l’une de ses conditions";
    const texts = [row.quote.text, other.text].map((t) => t.slice(0, 30));
    for (const words of [reason, ...texts]) assert.ok(render(false).includes(words), words);
    assert.ok(render(true).includes(reason));
    for (const words of texts) assert.equal(render(true).includes(words), false);
  });
});

describe("masked mode", () => {
  const sample = all.find((p) => p.quotedCount > 0);
  assert.ok(sample);
  const candidate = corpus.candidates.find((c) => c.id === sample.candidateId);
  assert.ok(candidate);

  it("removes quote and rationale by the pure helper", () => {
    for (const row of sample.groups.flatMap((g) => g.rows)) {
      const shown = visibleRow(row, true);
      assert.equal(shown.quote, null);
      assert.deepEqual(shown.otherQuotes, []);
      assert.equal(shown.rationale, null);
      assert.equal(visibleRow(row, false), row);
    }
  });

  it("puts no quote, source or name in the markup", () => {
    const html = renderToStaticMarkup(
      React.createElement(PositionsSection, {
        positions: sample,
        displayName: "Candidat C",
        locale: "fr",
        masked: true,
      }),
    );
    assert.equal(html.includes(candidate.name), false);
    assert.equal(/<blockquote|href=/.test(html), false);
    for (const row of sample.groups.flatMap((g) => g.rows)) {
      if (row.quote) assert.equal(html.includes(row.quote.text.slice(0, 40)), false);
    }
    assert.equal(html.includes("\u2014"), false);
  });

  it("shows quotes and links when the mode is off", () => {
    const html = renderToStaticMarkup(
      React.createElement(PositionsSection, {
        positions: sample,
        displayName: candidate.name,
        locale: "fr",
        masked: false,
      }),
    );
    assert.match(html, /<blockquote/);
    assert.match(html, /href="https?:/);
  });
});
