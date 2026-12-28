import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getCorpusData } from "@/lib/data";
import { CORE_DOMAINS } from "@/lib/schemas";
import { getStatements, homeSeries } from "@/lib/statements";
import { homeData } from "@/components/home/home-data";
import { isChecked } from "@/lib/verdict";
import { HOME_COPY } from "@/components/home/home-copy";

const read = (file: string) => fs.readFileSync(path.join(process.cwd(), file), "utf-8");
const HOME_DIR = "src/components/home";
const HOME_FILES = ["HomeView.tsx", "HomeStatement.tsx", "HomeSubjects.tsx", "HomeCandidates.tsx", "home-copy.ts"];

/** All reader strings of the copy file, with sample counts. */
function copyStrings(): string[] {
  return Object.values(HOME_COPY).flatMap((copy) =>
    Object.values(copy).map((value) =>
      typeof value === "function" ? String((value as (a: number, b: number) => string)(3, 12)) : String(value),
    ),
  );
}

describe("home: counts from the data", () => {
  const statements = getStatements();
  const data = homeData(statements, getCorpusData().activeCandidates);

  it("counts scored and open statements, never value choices", () => {
    const expected = statements.filter((s) => s.kind === "scored" || s.kind === "open").length;
    assert.equal(data.checkedCount, expected);
    assert.ok(statements.some((s) => s.kind === "value"), "the corpus has value choices to leave out");
    assert.ok(data.checkedCount < statements.length);
  });

  it("splits the checked statements over the eight subjects", () => {
    const sum = CORE_DOMAINS.reduce((total, d) => total + (data.byDomain.get(d) ?? 0), 0);
    assert.equal(sum, data.checkedCount);
  });

  it("lists each active candidate once, in alphabetical order, with an own count", () => {
    const active = getCorpusData().activeCandidates;
    assert.equal(data.candidates.length, active.length);
    const keys = data.candidates.map((c) => c.sortKey);
    assert.deepEqual(keys, [...keys].sort((a, b) => a.localeCompare(b, "fr", { sensitivity: "base" })));
    for (const c of data.candidates) {
      const own = statements.filter((s) => s.speaker.id === c.id && isChecked(s)).length;
      assert.equal(c.checked, own, c.id);
    }
  });

  it("gives the candidate list no score and no percentage", () => {
    const fields = Object.keys(data.candidates[0] ?? {});
    for (const banned of ["score", "percent", "tiers", "rank"]) {
      assert.ok(!fields.some((f) => f.toLowerCase().includes(banned)), banned);
    }
  });

  it("has one statement for each candidate in the series of the day", () => {
    const series = homeSeries("2026-12-27");
    assert.ok(series.length > 1);
    assert.equal(new Set(series.map((s) => s.speaker.id)).size, series.length);
  });
});

describe("home: words for readers", () => {
  it("asks the question of the site in the title", () => {
    assert.equal(`${HOME_COPY.fr.titleSubject} ${HOME_COPY.fr.titleQuestion}`, "Présidentielle 2027\u202F: qui dit vrai\u202F?");
    assert.equal(`${HOME_COPY.en.titleSubject} ${HOME_COPY.en.titleQuestion}`, "French election 2027: who is telling the truth?");
  });

  it("uses French typography and no forbidden words", () => {
    for (const text of copyStrings()) {
      assert.ok(!text.includes("\u2014"), `em dash: ${text}`);
      assert.ok(!/'/.test(text), `straight apostrophe: ${text}`);
      assert.ok(!/(mensonge|\bment\b|fake|gemini|claude|gpt)/i.test(text), text);
    }
    for (const text of Object.values(HOME_COPY.fr).map(String)) {
      assert.ok(!/[^\u202F\u00A0][?!;:%]/.test(text.replace(/https?:/g, "")), `space before sign: ${text}`);
    }
  });

  it("names two independent readings in the method sentence", () => {
    assert.ok(HOME_COPY.fr.method.includes("deux lectures indépendantes"));
  });
});

describe("home: page and components", () => {
  const page = read("src/app/[locale]/page.tsx");

  it("computes the day on the server and revalidates each hour", () => {
    assert.match(page, /export const revalidate = 3600;/);
    assert.ok(page.includes("homeSeries(day)"));
    assert.ok(page.includes('t("homeTitle")') && page.includes('t("homeDescription")'));
    assert.ok(page.includes("<HomeView"));
  });

  it("keeps the clock, chance and storage out of the components", () => {
    for (const file of HOME_FILES) {
      const source = read(path.join(HOME_DIR, file));
      for (const banned of ["new Date", "Date.now", "Math.random", "localStorage", "sessionStorage", "document.cookie"]) {
        assert.ok(!source.includes(banned), `${file}: ${banned}`);
      }
    }
  });

  it("shows the first answer at once and asks the reader first on the next ones", () => {
    const source = read(path.join(HOME_DIR, "HomeStatement.tsx"));
    assert.ok(source.includes("revealed={index === 0 ? undefined : opened.has(index)}"));
    assert.ok(source.includes("onReveal="));
  });

  it("links subjects to the filtered list and the tools by plain links", () => {
    assert.ok(read(path.join(HOME_DIR, "HomeSubjects.tsx")).includes("/verifications?sujet=${s.domain}"));
    const view = read(path.join(HOME_DIR, "HomeView.tsx"));
    for (const href of ['href="/quiz"', 'href="/boussole"', 'href="/methode"']) assert.ok(view.includes(href), href);
  });
});
