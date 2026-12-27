import assert from "node:assert/strict";
import { describe, it } from "node:test";
import * as React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import {
  LONG_QUOTE_CHARS,
  PositionQuote,
  hasQuotedStance,
  quoteExcerpt,
  wrapExactQuote,
} from "@/components/candidates/PositionQuote";
import type { CandidateStance } from "@/lib/schemas";

// The test runner uses the classic JSX transform, which reads a global React.
(globalThis as { React?: typeof React }).React = React;

const POSITION: CandidateStance = {
  candidate_id: "exemple",
  stance: 1,
  verbatim_quote_fr: "Il faut baisser l’impôt",
  source_urls: ["https://www.example.org/discours"],
  rationale: { fr: "Propos du candidat.", en: "The candidate's own words." },
  linked_claim_ids: [],
};

function render(
  position: CandidateStance,
  masked: boolean,
  locale: "fr" | "en" = "fr",
): string {
  return renderToStaticMarkup(
    React.createElement(PositionQuote, { position, locale, masked }),
  );
}

describe("comparator quotes", () => {
  it("shows the exact words, the source link and the rationale", () => {
    for (const locale of ["fr", "en"] as const) {
      const html = render(POSITION, false, locale);
      assert.match(html, /<blockquote[^>]*lang="fr"/);
      assert.ok(html.includes("«\u202FIl faut baisser l’impôt\u202F»"));
      assert.match(html, /<cite[^>]*><a href="https:\/\/www\.example\.org\/discours"/);
      assert.ok(html.includes("example.org ↗"));
      assert.ok(!html.includes("<details"));
    }
    assert.ok(render(POSITION, false, "fr").includes("Propos du candidat."));
    assert.ok(render(POSITION, false, "en").includes("own words."));
  });

  it("renders no quote, link or rationale in Mode Masqué", () => {
    const html = render(POSITION, true);
    assert.ok(html.includes("Citation et source voilées en Mode Masqué."));
    assert.ok(!/impôt|example\.org|href|Propos|blockquote/.test(html));
  });

  it("puts a long quote in a native details element, with all its words", () => {
    const long = "mot ".repeat(200).trim();
    const html = render({ ...POSITION, verbatim_quote_fr: long }, false);
    assert.ok(html.includes("<details"));
    assert.ok(html.includes(`«\u202F${long}\u202F»</blockquote>`));
    const excerpt = quoteExcerpt(long);
    assert.ok(excerpt.endsWith("mot\u00A0[…]"));
    assert.ok(excerpt.length <= LONG_QUOTE_CHARS + 4);
  });

  it("keeps the quote marks of the source", () => {
    const own = "« Oui », dit-il, « non ».";
    assert.equal(wrapExactQuote(own), own);
    assert.equal(wrapExactQuote("Il dit « non »"), "«\u202FIl dit « non »\u202F»");
  });

  it("does not apply to a position without a quote or without a value", () => {
    assert.equal(hasQuotedStance(POSITION), true);
    assert.equal(hasQuotedStance({ ...POSITION, verbatim_quote_fr: null }), false);
    assert.equal(hasQuotedStance({ ...POSITION, stance: null }), false);
    assert.equal(hasQuotedStance(null), false);
  });
});
