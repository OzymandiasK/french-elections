import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import { getCorpusData } from "@/lib/data";
import { mineralSpectrum } from "@/lib/math";
import {
  getShareCardPalette,
  renderShareCardCanvas,
  SHARE_CARD_HEIGHT,
  SHARE_CARD_WIDTH,
} from "@/components/quiz/shareCard";
import { COVERAGE_HEATMAP_RAMPS } from "@/components/methode/CoverageSymmetryVisualizer";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const WEB_ROOT = path.resolve(__dirname, "..");

/**
 * Compute WCAG 2.1 relative luminance for a 6-digit hex color.
 */
function relativeLuminance(hex: string): number {
  const match = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex.trim());
  assert.ok(match, `Expected 6-digit hex color, got "${hex}"`);
  const channels = [match[1]!, match[2]!, match[3]!].map((byte) => {
    const srgb = Number.parseInt(byte, 16) / 255;
    return srgb <= 0.03928
      ? srgb / 12.92
      : Math.pow((srgb + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * channels[0]! + 0.7152 * channels[1]! + 0.0722 * channels[2]!;
}

/**
 * Compute WCAG 2.1 contrast ratio between two 6-digit hex colors.
 */
function contrastRatio(hexA: string, hexB: string): number {
  const lA = relativeLuminance(hexA);
  const lB = relativeLuminance(hexB);
  const lighter = Math.max(lA, lB);
  const darker = Math.min(lA, lB);
  return (lighter + 0.05) / (darker + 0.05);
}

/**
 * Collect all string leaf entries from a JSON object for exhaustive copy audits.
 */
function collectJsonStrings(
  value: unknown,
  prefix = "",
): Array<[string, string]> {
  if (typeof value === "string") return [[prefix, value]];
  if (Array.isArray(value)) {
    return value.flatMap((entry, idx) =>
      collectJsonStrings(entry, `${prefix}[${idx}]`),
    );
  }
  if (value !== null && typeof value === "object") {
    return Object.entries(value as Record<string, unknown>).flatMap(([k, v]) =>
      collectJsonStrings(v, prefix ? `${prefix}.${k}` : k),
    );
  }
  return [];
}

/**
 * Recursively collect all text/code files under a directory.
 */
function collectSourceFiles(dir: string): string[] {
  const entries = fs.readdirSync(dir, { withFileTypes: true });
  const results: string[] = [];
  for (const entry of entries) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      results.push(...collectSourceFiles(full));
    } else if (/\.(?:ts|tsx|css|svg|mjs|js|json)$/i.test(entry.name)) {
      results.push(full);
    }
  }
  return results;
}

/**
 * Minimal deterministic 2D canvas mock for testing `renderShareCardCanvas()`
 * in Node without DOM/Canvas binaries.
 */
function createMockCanvas() {
  const fillRectCalls: Array<{
    fillStyle: string;
    x: number;
    y: number;
    w: number;
    h: number;
  }> = [];
  const fillTextCalls: string[] = [];

  const ctx = {
    fillStyle: "",
    strokeStyle: "",
    lineWidth: 1,
    font: "",
    textAlign: "left" as CanvasTextAlign,
    textBaseline: "alphabetic" as CanvasTextBaseline,
    fillRect(x: number, y: number, w: number, h: number) {
      fillRectCalls.push({ fillStyle: String(this.fillStyle), x, y, w, h });
    },
    strokeRect() {},
    beginPath() {},
    moveTo() {},
    lineTo() {},
    arc() {},
    fill() {},
    stroke() {},
    save() {},
    restore() {},
    setLineDash() {},
    fillText(text: string) {
      fillTextCalls.push(String(text));
    },
    measureText(text: string) {
      return { width: String(text).length * 8 };
    },
  };

  const canvas = {
    width: 0,
    height: 0,
    getContext(kind: string) {
      return kind === "2d" ? ctx : null;
    },
  } as unknown as HTMLCanvasElement;

  return { canvas, fillRectCalls, fillTextCalls };
}

describe("mineralSpectrum() Light & Édition Nuit dark stops", () => {
  it("preserves exact Edition I light-mode stops and defaults to light", () => {
    const expectedLight: ReadonlyArray<[number, string]> = [
      [-1.0, "#9a3434"],
      [-0.45, "#b5674a"],
      [0.0, "#7b7263"],
      [0.45, "#3d6a73"],
      [1.0, "#1e4b7a"],
    ];

    for (const [x, hex] of expectedLight) {
      assert.equal(mineralSpectrum(x, "light").toLowerCase(), hex);
      assert.equal(mineralSpectrum(x).toLowerCase(), hex);
    }
  });

  it("outputs exact calibrated Édition Nuit dark-mode stops with >= 4.5:1 visibility on #12161B", () => {
    const expectedDark: ReadonlyArray<[number, string]> = [
      [-1.0, "#d96868"],
      [-0.45, "#df8e6e"],
      [0.0, "#9c968a"],
      [0.45, "#5e9aa6"],
      [1.0, "#588ec9"],
    ];

    for (const [x, hex] of expectedDark) {
      const actual = mineralSpectrum(x, "dark").toLowerCase();
      assert.equal(actual, hex);
      assert.ok(
        contrastRatio(actual, "#12161B") >= 4.5,
        `Expected dark mineral stop ${actual} at x=${x} to have >= 4.5:1 contrast on #12161B`,
      );
    }

    // Out-of-bounds values clamp cleanly to the endpoints
    assert.equal(mineralSpectrum(-2.5, "dark").toLowerCase(), "#d96868");
    assert.equal(mineralSpectrum(2.5, "dark").toLowerCase(), "#588ec9");
  });

  it("hydrates every candidate with a calibrated ringColorDark", () => {
    const corpus = getCorpusData();
    assert.ok(corpus.candidates.length > 0);
    for (const cand of corpus.candidates) {
      assert.match(cand.ringColor, /^#[0-9a-f]{6}$/i);
      assert.match(cand.ringColorDark, /^#[0-9a-f]{6}$/i);
      assert.ok(
        contrastRatio(cand.ringColorDark, "#12161B") >= 4.5,
        `Expected ${cand.id}.ringColorDark (${cand.ringColorDark}) to have >= 4.5:1 contrast on #12161B`,
      );
    }
  });
});

describe("shareCard.ts Unified #F8F9FA Light & #12161B Édition Nuit palettes & rendering", () => {
  it("returns unified #F8F9FA Light and #12161B Dark grounds with zero Mode Masqué tint shift", () => {
    const light = getShareCardPalette("light", false);
    assert.equal(light.ground, "#F8F9FA");
    assert.equal(light.ink, "#161D24");
    assert.equal(light.accent, "#025E8A");
    assert.equal(light.ochre, "#C69214");

    const lightMasked = getShareCardPalette("light", true);
    assert.equal(lightMasked.ground, "#F8F9FA");
    assert.equal(lightMasked.ground, light.ground);
    assert.equal(lightMasked.ink, "#161D24");
    assert.equal(lightMasked.accent, "#025E8A");

    const dark = getShareCardPalette("dark", false);
    assert.equal(dark.ground, "#12161B");
    assert.equal(dark.ink, "#F1F3F5");
    assert.equal(dark.accent, "#4DA6D4");
    assert.equal(dark.ochre, "#DDA932");

    const darkMasked = getShareCardPalette("dark", true);
    assert.equal(darkMasked.ground, "#12161B");
    assert.equal(darkMasked.ground, dark.ground);
    assert.equal(darkMasked.ink, "#F1F3F5");
    assert.equal(darkMasked.accent, "#4DA6D4");
    assert.equal(darkMasked.ochre, "#DDA932");

    // Distinct light vs dark ink, rule, and accent tokens
    assert.notEqual(light.ink, dark.ink);
    assert.notEqual(light.rule, dark.rule);
    assert.notEqual(light.accent, dark.accent);
    assert.notEqual(light.ochre, dark.ochre);
  });

  it("guarantees WCAG AAA (>= 7:1) primary ink contrast and AA (>= 4.5:1) muted & accent contrast", () => {
    const cases: ReadonlyArray<["light" | "dark", boolean]> = [
      ["light", false],
      ["light", true],
      ["dark", false],
      ["dark", true],
    ];

    for (const [theme, masked] of cases) {
      const p = getShareCardPalette(theme, masked);
      const primaryCr = contrastRatio(p.ink, p.ground);
      const mutedCr = contrastRatio(p.inkMuted, p.ground);
      const accentCr = contrastRatio(p.accent, p.ground);

      assert.ok(
        primaryCr >= 7.0,
        `${theme}/${masked} primary ink contrast ${primaryCr.toFixed(2)} < 7.0`,
      );
      assert.ok(
        mutedCr >= 4.5,
        `${theme}/${masked} muted ink contrast ${mutedCr.toFixed(2)} < 4.5`,
      );
      assert.ok(
        accentCr >= 4.5,
        `${theme}/${masked} accent contrast ${accentCr.toFixed(2)} < 4.5`,
      );
      if (theme === "dark") {
        assert.ok(
          contrastRatio(p.ochre, p.ground) >= 7.0,
          `dark/${masked} ochre contrast < 7.0`,
        );
      }
    }
  });

  it("renders 1200×630 share cards cleanly onto canvas in both light (#F8F9FA) and dark (#12161B)", () => {
    const corpus = getCorpusData();
    const active = corpus.candidates.filter((c) => c.status === "active").slice(0, 4);
    const rankedMatches = active.map((c, idx) => ({
      candidateId: c.id,
      rank: idx + 1,
      matchPct: 82 - idx * 8,
      comparedItemCount: 15,
      answeredItemCount: 15,
      totalWeight: 15,
      weightedPoints: 12 - idx,
      identicalCount: 5,
      weightedL1Distance: 0.18 + idx * 0.08,
      agreeCount: 10 - idx,
      partialCount: 3,
      disagreeCount: 2 + idx,
      breakdown: [],
    }));

    for (const [theme, expectedGround] of [
      ["light", "#F8F9FA"],
      ["dark", "#12161B"],
    ] as const) {
      const { canvas, fillRectCalls, fillTextCalls } = createMockCanvas();
      renderShareCardCanvas({
        canvas,
        locale: "fr",
        x: -0.25,
        y: 0.35,
        candidates: active,
        rankedMatches,
        masked: false,
        theme,
        maskedCandidateLabel: (letter) => `Candidat ${letter}`,
      });

      assert.equal(canvas.width, SHARE_CARD_WIDTH);
      assert.equal(canvas.height, SHARE_CARD_HEIGHT);
      assert.ok(fillRectCalls.length > 0);
      assert.equal(fillRectCalls[0]!.fillStyle, expectedGround);
      assert.equal(fillRectCalls[0]!.w, SHARE_CARD_WIDTH);
      assert.equal(fillRectCalls[0]!.h, SHARE_CARD_HEIGHT);
      assert.ok(
        fillTextCalls.some((t) => t.includes("FRANCE 2027")),
        `Expected masthead wordmark in ${theme} share card`,
      );
    }
  });
});

describe("COVERAGE_HEATMAP_RAMPS light & dark accessibility", () => {
  it("uses #ECEFF2 empty cell in light mode and obsidian (#1E252F) with >= 4.5:1 dark stops", () => {
    assert.equal(COVERAGE_HEATMAP_RAMPS.light[0], "#ECEFF2");
    assert.equal(COVERAGE_HEATMAP_RAMPS.dark[0], "#1E252F");
    for (const stop of COVERAGE_HEATMAP_RAMPS.dark.slice(1)) {
      const cr = contrastRatio(stop, "#F1F3F5");
      assert.ok(
        cr >= 4.5,
        `Dark heatmap stop ${stop} contrast against #F1F3F5 is ${cr.toFixed(2)} (< 4.5)`,
      );
    }
  });
});

describe("CNIL Art. 9 zero-cookie & zero-storage static guard", () => {
  it("ThemeContext.tsx never touches cookies, localStorage, sessionStorage, or indexedDB", () => {
    const themeCtxPath = path.join(
      WEB_ROOT,
      "src/components/layout/ThemeContext.tsx",
    );
    const source = fs.readFileSync(themeCtxPath, "utf8");

    assert.ok(!source.includes("document.cookie"), "ThemeContext must not use document.cookie");
    assert.ok(!source.includes("localStorage"), "ThemeContext must not use localStorage");
    assert.ok(!source.includes("sessionStorage"), "ThemeContext must not use sessionStorage");
    assert.ok(!source.includes("indexedDB"), "ThemeContext must not use indexedDB");
  });

  it("MastheadNav.tsx wires the quiet Sun/Moon theme toggle to useTheme()", () => {
    const navPath = path.join(
      WEB_ROOT,
      "src/components/layout/MastheadNav.tsx",
    );
    const source = fs.readFileSync(navPath, "utf8");

    assert.ok(source.includes("useTheme"), "MastheadNav must consume useTheme()");
    assert.ok(source.includes('data-testid="theme-toggle"'), "MastheadNav must expose theme-toggle");
    assert.ok(source.includes("themeToDark"), "MastheadNav must reference themeToDark copy");
    assert.ok(source.includes("themeToLight"), "MastheadNav must reference themeToLight copy");
  });
});

describe("globals.css unified #F8F9FA light, #12161B Édition Nuit & portrait polarity invariants", () => {
  const cssPath = path.join(WEB_ROOT, "src/app/globals.css");
  const css = fs.readFileSync(cssPath, "utf8");

  it("sets unified #F8F9FA Light Mode paper and zero-tint-shift --paper-masked: var(--paper)", () => {
    const rootBlockMatch = /:root\s*\{([\s\S]*?)\}/.exec(css);
    assert.ok(rootBlockMatch, "globals.css must define :root { ... }");
    const rootBlock = rootBlockMatch[1]!;

    assert.match(rootBlock, /--paper:\s*#F8F9FA\s*;/i);
    assert.match(rootBlock, /--paper-recessed:\s*#F1F3F5\s*;/i);
    assert.match(rootBlock, /--paper-masked:\s*var\(--paper\)\s*;/i);
    assert.match(rootBlock, /--chart-empty-cell:\s*#ECEFF2\s*;/i);
    assert.match(css, /:root\[data-theme="light"\]\s*\{/);
  });

  it("defines calibrated dark tokens in BOTH @media (prefers-color-scheme: dark) and :root[data-theme=\"dark\"]", () => {
    const mediaBlockMatch =
      /@media\s*\(prefers-color-scheme:\s*dark\)\s*\{\s*:root:not\(\[data-theme="light"\]\)\s*\{([\s\S]*?)\}\s*\}/.exec(
        css,
      );
    assert.ok(
      mediaBlockMatch,
      'globals.css must define @media (prefers-color-scheme: dark) { :root:not([data-theme="light"]) { ... } }',
    );

    const explicitBlockMatch =
      /:root\[data-theme="dark"\]\s*\{([\s\S]*?)\}/.exec(css);
    assert.ok(
      explicitBlockMatch,
      'globals.css must define :root[data-theme="dark"] { ... }',
    );

    const requiredDeclarations = [
      /--paper:\s*#12161B\s*;/i,
      /--paper-masked:\s*var\(--paper\)\s*;/i,
      /--ink:\s*#F1F3F5\s*;/i,
      /--accent:\s*#4DA6D4\s*;/i,
      /--ochre:\s*#DDA932\s*;/i,
      /--chart-empty-cell:\s*#1E252F\s*;/i,
    ];

    for (const [label, block] of [
      ["@media prefers-color-scheme: dark", mediaBlockMatch[1]!],
      [':root[data-theme="dark"]', explicitBlockMatch[1]!],
    ] as const) {
      for (const decl of requiredDeclarations) {
        assert.match(
          block,
          decl,
          `Missing required dark token ${decl} in ${label}`,
        );
      }

      const plateFilterMatch = /--portrait-plate-filter:\s*([^;]+);/.exec(block);
      assert.ok(
        plateFilterMatch,
        `Missing --portrait-plate-filter in ${label}`,
      );
      assert.ok(
        !/invert\s*\(/i.test(plateFilterMatch[1]!),
        `Human portraits must NEVER be inverted (${label}: ${plateFilterMatch[1]})`,
      );
    }
  });

  it("defines .portrait-plate (never invert), .portrait-seal, and dual-mode .svg-ring-stroke", () => {
    const plateRule = /\.portrait-plate\s*\{([\s\S]*?)\}/.exec(css);
    assert.ok(plateRule, "globals.css must define .portrait-plate");
    assert.ok(
      !/invert\s*\(/i.test(plateRule[1]!),
      ".portrait-plate rule must never contain invert(",
    );

    assert.match(css, /\.portrait-seal\s*\{/);
    assert.match(css, /\.svg-ring-stroke\s*\{/);
    assert.match(css, /:root\[data-theme="dark"\]\s+\.svg-ring-stroke\s*\{/);
  });

  it("contains zero legacy #FEFDFC hex occurrences anywhere under web/src/", () => {
    const srcRoot = path.join(WEB_ROOT, "src");
    const files = collectSourceFiles(srcRoot);
    assert.ok(files.length > 0);
    const hits: string[] = [];
    for (const file of files) {
      const content = fs.readFileSync(file, "utf8");
      if (/#fefdfc/i.test(content)) {
        hits.push(path.relative(WEB_ROOT, file));
      }
    }
    assert.deepEqual(
      hits,
      [],
      `Found legacy #FEFDFC warm-ivory hex in web/src/: ${hits.join(", ")}`,
    );
  });
});

describe("Bilingual i18n messages (fr.json & en.json) theme & quiz CTA keys", () => {
  const frJson = JSON.parse(
    fs.readFileSync(path.join(WEB_ROOT, "messages/fr.json"), "utf8"),
  ) as Record<string, Record<string, string>>;
  const enJson = JSON.parse(
    fs.readFileSync(path.join(WEB_ROOT, "messages/en.json"), "utf8"),
  ) as Record<string, Record<string, string>>;

  it("exposes required nav.theme* and home.quizInvite* keys in both FR and EN", () => {
    const requiredNavKeys = ["themeToDark", "themeToLight", "themeToggleAria"];
    const requiredHomeKeys = [
      "quizInviteCta",
      "quizInviteWhisper",
      "quizInviteAriaLabel",
    ];

    for (const [locale, messages] of [
      ["fr", frJson],
      ["en", enJson],
    ] as const) {
      for (const key of requiredNavKeys) {
        const val = messages.nav?.[key];
        assert.ok(
          typeof val === "string" && val.trim().length > 0,
          `Missing ${locale}.nav.${key}`,
        );
      }
      for (const key of requiredHomeKeys) {
        const val = messages.home?.[key];
        assert.ok(
          typeof val === "string" && val.trim().length > 0,
          `Missing ${locale}.home.${key}`,
        );
      }
    }
  });

  it("contains zero em dashes (\\u2014) and zero 'Gemini × Claude' mentions across FR and EN messages", () => {
    for (const [locale, messages] of [
      ["fr", frJson],
      ["en", enJson],
    ] as const) {
      const entries = collectJsonStrings(messages);
      const emDashHits = entries.filter(([, text]) => text.includes("\u2014"));
      assert.equal(
        emDashHits.length,
        0,
        `Found em dashes in ${locale}.json: ${emDashHits.map(([k]) => k).join(", ")}`,
      );

      const brandHits = entries.filter(([, text]) =>
        /gemini\s*[×x]\s*claude/i.test(text),
      );
      assert.equal(
        brandHits.length,
        0,
        `Found 'Gemini × Claude' in ${locale}.json: ${brandHits.map(([k]) => k).join(", ")}`,
      );
    }
  });
});

describe("CompassStage.tsx Home Hero Quiz CTA & side-by-side Mode Masqué structure", () => {
  it("links to /quiz with quizInviteCta and quizInviteWhisper alongside mask-trigger", () => {
    const stagePath = path.join(
      WEB_ROOT,
      "src/components/compass/CompassStage.tsx",
    );
    const source = fs.readFileSync(stagePath, "utf8");

    assert.ok(source.includes('href="/quiz"'), "CompassStage must link to /quiz");
    assert.ok(source.includes("quizInviteCta"), "CompassStage must render quizInviteCta");
    assert.ok(source.includes("quizInviteWhisper"), "CompassStage must render quizInviteWhisper");
    assert.ok(source.includes("mask-trigger"), "CompassStage must pair CTA alongside mask-trigger");
    assert.ok(source.includes("portrait-plate"), "CompassStage must apply portrait-plate class");
    assert.ok(source.includes("portrait-seal"), "CompassStage must apply portrait-seal class");
    assert.ok(source.includes("svg-ring-stroke"), "CompassStage must apply svg-ring-stroke class");
  });
});
