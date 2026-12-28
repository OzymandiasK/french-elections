import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import sitemap from "@/app/sitemap";
import { getStatements } from "@/lib/statements";

// Checks of the new menu, the new page titles and the sitemap.

const WEB_ROOT = path.resolve(__dirname, "..");
const read = (rel: string) => fs.readFileSync(path.join(WEB_ROOT, rel), "utf8");
const messages = (locale: "fr" | "en") =>
  JSON.parse(read(`messages/${locale}.json`)) as Record<string, Record<string, string>>;

describe("menu: six sections", () => {
  const nav = read("src/components/layout/MastheadNav.tsx");

  it("links the six sections in order, and the brand to the home page", () => {
    const hrefs = [...nav.matchAll(/href: "([^"]+)"/g)].map((m) => m[1]);
    assert.deepEqual(hrefs, [
      "/verifications",
      "/candidats",
      "/themes",
      "/boussole",
      "/quiz",
      "/methode",
    ]);
    assert.ok(nav.includes('<Link href="/" className="masthead-brand">'));
  });

  it("marks Candidats as active for the comparison pages too", () => {
    assert.ok(nav.includes('p.startsWith("/candidats") || p.startsWith("/comparer")'));
  });

  it("keeps the masked mode button and the theme button", () => {
    assert.ok(nav.includes("toggleMasked"));
    assert.ok(nav.includes('data-testid="theme-toggle"'));
  });

  it("has the section names in both languages", () => {
    const want = {
      fr: ["Vérifications", "Candidats", "Thèmes", "Boussole", "Quiz", "Méthode"],
      en: ["Fact checks", "Candidates", "Topics", "Compass", "Quiz", "Method"],
    } as const;
    for (const locale of ["fr", "en"] as const) {
      const n = messages(locale).nav ?? {};
      const got = ["verifications", "candidates", "themes", "compass", "quiz", "method"].map(
        (key) => n[key],
      );
      assert.deepEqual(got, [...want[locale]]);
    }
  });
});

describe("page titles for the new pages", () => {
  const keys = [
    "homeTitle",
    "homeDescription",
    "verificationsTitle",
    "verificationsDescription",
    "candidatesTitle",
    "candidatesDescription",
    "boussoleTitle",
    "boussoleDescription",
    "siteSubtitle",
  ];

  it("exists in French and English, with no em dash and no model name", () => {
    for (const locale of ["fr", "en"] as const) {
      const meta = messages(locale).meta ?? {};
      for (const key of keys) {
        const value = meta[key];
        assert.ok(typeof value === "string" && value.length > 0, `${locale}.meta.${key}`);
        assert.ok(!value.includes("\u2014"), `${locale}.meta.${key} has an em dash`);
        assert.ok(!/gemini|claude|gpt/i.test(value), `${locale}.meta.${key} names a model`);
      }
    }
  });

  it("asks the question of the site in the home title", () => {
    assert.ok(messages("fr").meta?.homeTitle?.startsWith("Présidentielle 2027\u202F: qui dit vrai\u202F?"));
    assert.ok(messages("en").meta?.homeTitle?.startsWith("French election 2027: who is telling the truth?"));
  });
});

describe("the map moved to /boussole", () => {
  it("has its own page with its own title", () => {
    const page = read("src/app/[locale]/boussole/page.tsx");
    assert.ok(page.includes('routePath: "/boussole"'));
    assert.ok(page.includes('t("boussoleTitle")'));
    assert.ok(page.includes("<CompassStage"));
  });

  it("shows no column of veracity percentages in the table of candidates", () => {
    const stage = read("src/components/compass/CompassStage.tsx");
    assert.ok(!stage.includes('t("veracityLabel")'));
  });
});

describe("sitemap", () => {
  const urls = new Set(sitemap().map((entry) => entry.url));
  const has = (suffix: string) => [...urls].some((url) => url.endsWith(suffix));

  it("lists the new sections in both languages", () => {
    for (const route of ["/verifications", "/candidats", "/boussole"]) {
      assert.ok(has(`/fr${route}`), `fr ${route}`);
      assert.ok(has(`/en${route}`), `en ${route}`);
    }
  });

  it("lists one page for each statement", () => {
    for (const statement of getStatements()) {
      assert.ok(has(`/verifications/${statement.slug}`), statement.slug);
    }
  });
});
