import type { AppLocale } from "@/i18n/routing";
import type { HydratedCandidate } from "@/lib/data";
import {
  mineralSpectrum,
  onlyRankedMatches,
  type RankedMatchResult,
} from "@/lib/math";
import { formatCoord, formatPercent } from "@/lib/typography";
import { getQuizCopy } from "./copy";
import type { SharedQuizPlacement } from "./types";

/**
 * Client-side PNG Share Card renderer (`1200 × 630`) and stateless
 * quantized share URL serializer/parser.
 *
 * No name and no individual quiz answer. The Cloud Run request log keeps the address of a
 * shared link that a person opens, with its coordinates and percentages:
 * - Coordinates are quantized to 0.05 increments (matching the 20×20 grid).
 * - Only top-3 candidate match percentages are encoded (masked to blind codes when
 *   Mode Masqué is active). Candidates without a rank are never encoded (D48).
 */

export const SHARE_CARD_WIDTH = 1200;
export const SHARE_CARD_HEIGHT = 630;

/**
 * Version of the match percentage in share links. Links without this value come from the
 * v0.2 formula. Their percentages are not comparable, so the parser ignores them.
 */
export const MATCH_SCALE_VERSION = "3";

export function quantizeCoord(value: number): number {
  const clamped = Math.max(-1, Math.min(1, Number.isFinite(value) ? value : 0));
  const q = Math.round(clamped * 20) / 20;
  return Object.is(q, -0) ? 0 : q;
}

export function buildQuantizedShareUrl(params: {
  origin: string;
  locale: AppLocale;
  x: number;
  y: number;
  rankedMatches: readonly RankedMatchResult[];
  masked: boolean;
}): string {
  const qx = quantizeCoord(params.x).toFixed(2);
  const qy = quantizeCoord(params.y).toFixed(2);
  const search = new URLSearchParams();
  search.set("x", qx);
  search.set("y", qy);

  // Never leak candidate IDs into a URL while Mode Masqué is enabled
  if (!params.masked) {
    const top3 = onlyRankedMatches(params.rankedMatches)
      .slice(0, 3)
      .map((m) => `${m.candidateId}:${Math.round(m.matchPct ?? 0)}`);
    if (top3.length > 0) {
      search.set("m", top3.join(","));
      search.set("s", MATCH_SCALE_VERSION);
    }
  }

  return `${params.origin}/${params.locale}/quiz?${search.toString()}`;
}

export function parseQuantizedShareUrl(
  searchString: string,
  validCandidateIds: ReadonlySet<string>,
): SharedQuizPlacement | null {
  const params = new URLSearchParams(searchString);
  const rawX = params.get("x");
  const rawY = params.get("y");
  if (rawX === null || rawY === null) return null;

  const x = Number.parseFloat(rawX);
  const y = Number.parseFloat(rawY);
  if (!Number.isFinite(x) || !Number.isFinite(y) || x < -1 || x > 1 || y < -1 || y > 1) {
    return null;
  }

  const rawM =
    params.get("s") === MATCH_SCALE_VERSION ? (params.get("m") ?? "") : "";
  const topMatches: Array<{ candidateId: string; pct: number }> = [];
  if (rawM.trim().length > 0) {
    for (const part of rawM.split(",").slice(0, 3)) {
      const [id, pctStr] = part.split(":");
      if (!id || !pctStr) continue;
      if (!validCandidateIds.has(id)) continue;
      const pct = Number.parseInt(pctStr, 10);
      if (!Number.isFinite(pct) || pct < 0 || pct > 100) continue;
      if (!topMatches.some((entry) => entry.candidateId === id)) {
        topMatches.push({ candidateId: id, pct });
      }
    }
  }

  return {
    x: quantizeCoord(x),
    y: quantizeCoord(y),
    topMatches,
  };
}

export type ShareCardTheme = "light" | "dark";

export interface ShareCardPalette {
  theme: ShareCardTheme;
  masked: boolean;
  /** Archival canvas ground fill (`#F8F9FA` light; `#12161B` dark — identical in Mode Masqué). */
  ground: string;
  /** Primary broadsheet ink (`#161D24` light; `#F1F3F5` dark; >= 15:1 contrast). */
  ink: string;
  /** Secondary prose ink (`#57544D` light; `#B4BCC6` dark). */
  inkMuted: string;
  /** Faint metadata/kicker ink (`#6B665D` light; `#8B95A3` dark). */
  inkFaint: string;
  /** Institutional press accent (`#025E8A` light; `#4DA6D4` dark). */
  accent: string;
  /** Ochre editorial hairline highlight (`#C69214` light; `#DDA932` dark). */
  ochre: string;
  /** Neutral Mode Masqué ring & bar tone (`#6E6A62` light; `#969EA8` dark). */
  maskedRing: string;
  /** Outer 1px broadsheet frame stroke. */
  frameStroke: string;
  /** Structural hairline separator stroke. */
  rule: string;
  /** Lighter internal divider hairline stroke. */
  ruleSubtle: string;
  /** Subtle horizontal gridline stroke. */
  gridLine: string;
  /** Central 0-axis stroke. */
  axisLine: string;
  /** Candidate reference dot interior tint. */
  dotFill: string;
  /** Dashed crosshair stroke linking user pin to 0-axes. */
  crosshairStroke: string;
  /** Soft ochre halo fill behind user pin. */
  ochreHaloFill: string;
  /** Hairline progress bar track fill. */
  barTrack: string;
}

/**
 * Returns the calibrated Edition I / Édition Nuit color palette for the
 * client-side 1200×630 PNG Share Card renderer across Light, Light + Masqué,
 * Dark, and Dark + Masqué states.
 */
export function getShareCardPalette(
  theme: ShareCardTheme = "light",
  masked = false,
): ShareCardPalette {
  if (theme === "dark") {
    return {
      theme: "dark",
      masked,
      ground: "#12161B",
      ink: "#F1F3F5",
      inkMuted: "#B4BCC6",
      inkFaint: "#8B95A3",
      accent: "#4DA6D4",
      ochre: "#DDA932",
      maskedRing: "#969EA8",
      frameStroke: "rgba(241, 243, 245, 0.14)",
      rule: "rgba(241, 243, 245, 0.12)",
      ruleSubtle: "rgba(241, 243, 245, 0.11)",
      gridLine: "rgba(241, 243, 245, 0.09)",
      axisLine: "rgba(241, 243, 245, 0.28)",
      dotFill: "rgba(241, 243, 245, 0.08)",
      crosshairStroke: "rgba(77, 166, 212, 0.44)",
      ochreHaloFill: "rgba(221, 169, 50, 0.20)",
      barTrack: "rgba(241, 243, 245, 0.12)",
    };
  }

  return {
    theme: "light",
    masked,
    ground: "#F8F9FA",
    ink: "#161D24",
    inkMuted: "#57544D",
    inkFaint: "#6B665D",
    accent: "#025E8A",
    ochre: "#C69214",
    maskedRing: "#6E6A62",
    frameStroke: "rgba(22, 29, 36, 0.14)",
    rule: "rgba(22, 29, 36, 0.12)",
    ruleSubtle: "rgba(22, 29, 36, 0.11)",
    gridLine: "rgba(22, 29, 36, 0.09)",
    axisLine: "rgba(22, 29, 36, 0.26)",
    dotFill: "rgba(22, 29, 36, 0.06)",
    crosshairStroke: "rgba(2, 94, 138, 0.36)",
    ochreHaloFill: "rgba(198, 146, 20, 0.16)",
    barTrack: "rgba(22, 29, 36, 0.09)",
  };
}

export interface RenderShareCardOptions {
  canvas: HTMLCanvasElement;
  locale: AppLocale;
  x: number;
  y: number;
  candidates: readonly HydratedCandidate[];
  rankedMatches: readonly RankedMatchResult[];
  masked: boolean;
  /** Editorial surface theme (`"light"` default, `"dark"` for Édition Nuit). */
  theme?: ShareCardTheme;
  maskedCandidateLabel: (letter: string) => string;
}

function resolveFontStack(varName: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const val = getComputedStyle(document.documentElement)
    .getPropertyValue(varName)
    .trim();
  return val.length > 0 ? val : fallback;
}

/**
 * Draws a crisp Edition I · L’Enquête (or Édition Nuit) 1200×630 PNG Share Card onto `canvas`.
 */
export function renderShareCardCanvas(opts: RenderShareCardOptions): void {
  const {
    canvas,
    locale,
    x,
    y,
    candidates,
    rankedMatches,
    masked,
    theme = "light",
    maskedCandidateLabel,
  } = opts;

  const W = SHARE_CARD_WIDTH;
  const H = SHARE_CARD_HEIGHT;
  canvas.width = W;
  canvas.height = H;

  const ctx = canvas.getContext("2d");
  if (!ctx) return;

  const copy = getQuizCopy(locale);
  const palette = getShareCardPalette(theme, masked);
  const qx = quantizeCoord(x);
  const qy = quantizeCoord(y);

  const fontSerif = resolveFontStack("--font-serif", 'Georgia, "Times New Roman", serif');
  const fontSans = resolveFontStack("--font-sans", '-apple-system, BlinkMacSystemFont, sans-serif');
  const fontKicker = resolveFontStack("--font-kicker", '"Arial Narrow", sans-serif');

  // 1. Crisp archival ground (Light: unified #F8F9FA; Édition Nuit: #12161B)
  ctx.fillStyle = palette.ground;
  ctx.fillRect(0, 0, W, H);

  // Subtle archival outer framing hairline
  ctx.strokeStyle = palette.frameStroke;
  ctx.lineWidth = 1;
  ctx.strokeRect(24.5, 24.5, W - 49, H - 49);

  // Top double editorial rule + ochre mark
  ctx.fillStyle = palette.ochre;
  ctx.fillRect(52, 46, 36, 3);

  ctx.fillStyle = palette.inkMuted;
  ctx.font = `600 15px ${fontKicker}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText("FRANCE 2027  ·  BAS LES MASQUES", 100, 48);

  if (masked) {
    ctx.fillStyle = palette.maskedRing;
    ctx.font = `600 13px ${fontKicker}`;
    ctx.textAlign = "right";
    ctx.fillText(copy.shareCanvasMaskedTag.toUpperCase(), W - 52, 48);
  } else {
    ctx.fillStyle = palette.inkFaint;
    ctx.font = `400 14px ${fontSans}`;
    ctx.textAlign = "right";
    ctx.fillText("baslesmasques.fr", W - 52, 48);
  }

  // Hairline below masthead strip
  ctx.strokeStyle = palette.rule;
  ctx.beginPath();
  ctx.moveTo(52, 72.5);
  ctx.lineTo(W - 52, 72.5);
  ctx.stroke();

  // -------------------------------------------------------------------------
  // Left Panel: Miniature 2D Cartesian Compass
  // -------------------------------------------------------------------------
  const plotLeft = 104;
  const plotRight = 564;
  const plotTop = 136;
  const plotBottom = 516;
  const plotW = plotRight - plotLeft;
  const plotH = plotBottom - plotTop;

  const toPxX = (vx: number) => plotLeft + ((vx + 1) / 2) * plotW;
  const toPxY = (vy: number) => plotBottom - ((vy + 1) / 2) * plotH;

  // Horizontal hairlines only (Economist / FT restraint)
  for (const tick of [-1, -0.5, 0, 0.5, 1]) {
    const py = Math.round(toPxY(tick)) + 0.5;
    ctx.strokeStyle = tick === 0 ? palette.axisLine : palette.gridLine;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(plotLeft, py);
    ctx.lineTo(plotRight, py);
    ctx.stroke();
  }

  // Central vertical 0-axis
  const cx0 = Math.round(toPxX(0)) + 0.5;
  ctx.strokeStyle = palette.axisLine;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(cx0, plotTop);
  ctx.lineTo(cx0, plotBottom);
  ctx.stroke();

  // Neutral D21 axis pole labels
  ctx.fillStyle = palette.inkMuted;
  ctx.font = `italic 14px ${fontSerif}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "bottom";
  ctx.fillText(copy.axisCulturalTop, cx0, plotTop - 12);

  ctx.textBaseline = "top";
  ctx.fillText(copy.axisCulturalBottom, cx0, plotBottom + 12);

  ctx.font = `italic 12.5px ${fontSerif}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "bottom";
  ctx.fillText(
    locale === "fr" ? "← Interventionnisme" : "← State intervention",
    plotLeft,
    toPxY(0) - 8,
  );
  ctx.textAlign = "right";
  ctx.fillText(
    locale === "fr" ? "Économie de marché →" : "Free market →",
    plotRight,
    toPxY(0) - 8,
  );

  // Subtle candidate reference dots (unlabeled so card stays serene & legible)
  for (const cand of candidates) {
    if (!cand.coordinates) continue;
    const px = toPxX(cand.coordinates.x);
    const py = toPxY(cand.coordinates.y);
    const r = 6 + Math.min(7, Math.sqrt(Math.max(1, cand.polling.weighted_pct)) * 1.15);

    ctx.beginPath();
    ctx.arc(px, py, r, 0, Math.PI * 2);
    ctx.fillStyle = palette.dotFill;
    ctx.fill();
    ctx.lineWidth = 1.6;
    ctx.strokeStyle = masked
      ? palette.maskedRing
      : mineralSpectrum(cand.coordinates.x, theme);
    ctx.stroke();
  }

  // User quantized (X, Y) crosshair + double-ring marker
  const ux = toPxX(qx);
  const uy = toPxY(qy);

  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = palette.crosshairStroke;
  ctx.lineWidth = 1.25;
  ctx.beginPath();
  ctx.moveTo(ux, toPxY(0));
  ctx.lineTo(ux, uy);
  ctx.moveTo(cx0, uy);
  ctx.lineTo(ux, uy);
  ctx.stroke();
  ctx.restore();

  // Outer ochre halo
  ctx.beginPath();
  ctx.arc(ux, uy, 17, 0, Math.PI * 2);
  ctx.fillStyle = palette.ochreHaloFill;
  ctx.fill();
  ctx.lineWidth = 1.5;
  ctx.strokeStyle = palette.ochre;
  ctx.stroke();

  // Core institutional-blue circle
  ctx.beginPath();
  ctx.arc(ux, uy, 9.5, 0, Math.PI * 2);
  ctx.fillStyle = palette.accent;
  ctx.fill();
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = palette.ground;
  ctx.stroke();

  // Direct editorial "Vous / You" callout label
  const labelOnLeft = qx > 0.55;
  ctx.fillStyle = palette.accent;
  ctx.font = `600 16px ${fontSerif}`;
  ctx.textAlign = labelOnLeft ? "right" : "left";
  ctx.textBaseline = "middle";
  ctx.fillText(
    copy.youMarkerLabel,
    labelOnLeft ? ux - 23 : ux + 23,
    uy,
  );

  // Vertical separator hairline
  ctx.strokeStyle = palette.ruleSubtle;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(616.5, 98);
  ctx.lineTo(616.5, 550);
  ctx.stroke();

  // -------------------------------------------------------------------------
  // Right Panel: Headline, Quantized Coords & Top-3 Matches
  // -------------------------------------------------------------------------
  const rx = 656;
  const rWidth = W - 52 - rx;

  ctx.fillStyle = palette.ink;
  ctx.font = `400 36px ${fontSerif}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(copy.shareCanvasTitle, rx, 102, rWidth);

  ctx.fillStyle = palette.inkMuted;
  ctx.font = `italic 15.5px ${fontSerif}`;
  ctx.fillText(copy.shareCanvasSubtitle, rx, 152, rWidth);

  // Coordinates readout row
  ctx.strokeStyle = palette.rule;
  ctx.beginPath();
  ctx.moveTo(rx, 192.5);
  ctx.lineTo(rx + rWidth, 192.5);
  ctx.moveTo(rx, 276.5);
  ctx.lineTo(rx + rWidth, 276.5);
  ctx.stroke();

  const halfW = rWidth / 2;
  ctx.strokeStyle = palette.ruleSubtle;
  ctx.beginPath();
  ctx.moveTo(Math.round(rx + halfW) + 0.5, 204);
  ctx.lineTo(Math.round(rx + halfW) + 0.5, 265);
  ctx.stroke();

  ctx.fillStyle = palette.inkFaint;
  ctx.font = `600 12px ${fontKicker}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "top";
  ctx.fillText(copy.axisEconomicLabel.toUpperCase(), rx, 206);
  ctx.fillText(copy.axisCulturalLabel.toUpperCase(), rx + halfW + 20, 206);

  ctx.fillStyle = palette.ink;
  ctx.font = `400 32px ${fontSerif}`;
  ctx.fillText(formatCoord(qx, locale, 2), rx, 228);
  ctx.fillText(formatCoord(qy, locale, 2), rx + halfW + 20, 228);

  // Top-3 Candidate Matches
  ctx.fillStyle = palette.inkFaint;
  ctx.font = `600 12.5px ${fontKicker}`;
  ctx.fillText(copy.shareCanvasTop3Heading, rx, 304);

  const candById = new Map(candidates.map((c) => [c.id, c]));
  const top3 = onlyRankedMatches(rankedMatches).slice(0, 3);

  let rowY = 336;
  top3.forEach((match, idx) => {
    const cand = candById.get(match.candidateId);
    if (!cand) return;
    const pct = match.matchPct ?? 0;
    const displayName = masked ? maskedCandidateLabel(cand.maskedLetter) : cand.name;
    const displaySub = masked ? "" : cand.partyShort;

    ctx.fillStyle = palette.inkFaint;
    ctx.font = `500 14px ${fontSans}`;
    ctx.textAlign = "left";
    ctx.textBaseline = "alphabetic";
    ctx.fillText(`${idx + 1}.`, rx, rowY + 18);

    ctx.fillStyle = palette.ink;
    ctx.font = `500 20px ${fontSerif}`;
    ctx.fillText(displayName, rx + 26, rowY + 19, rWidth - 135);

    if (displaySub) {
      const nameW = Math.min(ctx.measureText(displayName).width, rWidth - 135);
      const subMaxW = rWidth - 110 - nameW;
      if (subMaxW > 55) {
        ctx.fillStyle = palette.inkFaint;
        ctx.font = `400 13px ${fontSans}`;
        ctx.fillText(displaySub, rx + 36 + nameW, rowY + 18, subMaxW);
      }
    }

    ctx.fillStyle = idx === 0 ? palette.accent : palette.ink;
    ctx.font = `500 22px ${fontSerif}`;
    ctx.textAlign = "right";
    ctx.fillText(formatPercent(pct, locale, 0), rx + rWidth, rowY + 19);

    // Hairline progress bar
    const barY = rowY + 32;
    ctx.fillStyle = palette.barTrack;
    ctx.fillRect(rx + 26, barY, rWidth - 26, 4);
    ctx.fillStyle =
      idx === 0
        ? palette.accent
        : masked
          ? palette.maskedRing
          : theme === "dark"
            ? cand.ringColorDark
            : cand.ringColor;
    ctx.fillRect(rx + 26, barY, ((rWidth - 26) * Math.max(0, Math.min(100, pct))) / 100, 4);

    rowY += 66;
  });

  // -------------------------------------------------------------------------
  // Quiet Broadsheet Footer Colophon
  // -------------------------------------------------------------------------
  ctx.strokeStyle = palette.rule;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(52, H - 64.5);
  ctx.lineTo(W - 52, H - 64.5);
  ctx.stroke();

  ctx.fillStyle = palette.inkFaint;
  ctx.font = `400 13px ${fontSans}`;
  ctx.textAlign = "left";
  ctx.textBaseline = "middle";
  ctx.fillText(copy.shareCanvasFooter, 52, H - 44);
}
