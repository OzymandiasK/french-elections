import type { ConsensusStrength, PolicyDomain, SupportTier } from "@/lib/schemas";
import type { VerdictKind } from "@/lib/verdict";

/**
 * Pure layout of the evidence field. It has no React and no DOM.
 * The same input and width give the same result on the server and on the client.
 * The input holds no candidate field, so the layout cannot depend on the candidate.
 */

export type RowKey = "high" | "moderate" | "contested";
export type SideKey = "open" | "value" | "pending";
export type GroupKey = RowKey | SideKey;

export const ROW_KEYS: readonly RowKey[] = ["high", "moderate", "contested"];
export const SIDE_KEYS: readonly SideKey[] = ["open", "value", "pending"];
/** Keyboard order, top to bottom: the three rows, then the side groups. */
export const GROUP_ORDER: readonly GroupKey[] = [...ROW_KEYS, ...SIDE_KEYS];

/** The fields that the layout reads. A StatementView fits this shape. */
export interface FieldItem {
  id: string;
  slug: string;
  kind: VerdictKind;
  consensus: ConsensusStrength | null;
  tier: SupportTier | null;
  score: number | null;
  domain: PolicyDomain;
}

export interface Geometry {
  /** Width of the SVG viewBox. */
  width: number;
  padX: number;
  padY: number;
  markW: number;
  markH: number;
  /** Vertical distance between two lanes. */
  pitch: number;
  /** Smallest free space between two marks in one lane. */
  gap: number;
  /** Lanes above and below the centre that a row always keeps. */
  minHalfLanes: number;
}

export interface PlacedMark {
  id: string;
  x: number;
  y: number;
  lane: number;
  score: number;
}

export interface RowLayout {
  key: RowKey;
  height: number;
  /** Reading order: score from low to high. */
  marks: PlacedMark[];
}

export interface FieldLayout {
  geometry: Geometry;
  rows: RowLayout[];
  side: Record<SideKey, string[]>;
}

/** Wide layout (desktop) and narrow layout (phone). */
export const WIDE_WIDTH = 1000;
export const NARROW_WIDTH = 360;

export function geometryFor(width: number): Geometry {
  if (width < 600) {
    const k = width / NARROW_WIDTH;
    return { width, padX: 8 * k, padY: 8, markW: 11 * k, markH: 4, pitch: 9, gap: 2.5 * k, minHalfLanes: 1 };
  }
  const k = width / WIDE_WIDTH;
  return { width, padX: 12 * k, padY: 10, markW: 18 * k, markH: 5, pitch: 11, gap: 4 * k, minHalfLanes: 1 };
}

const TIER_MIDDLE: Record<SupportTier, number> = {
  contradicted: 10,
  mostly_contradicted: 30,
  mixed_nuanced: 50,
  mostly_supported: 70,
  supported: 90,
};

/** The score on the axis. A scored item with no number takes the middle of its tier. */
export function axisScore(item: FieldItem): number | null {
  if (item.score !== null) return Math.min(100, Math.max(0, item.score));
  return item.tier ? TIER_MIDDLE[item.tier] : null;
}

/** The group of one item. Missing proof goes to the side, never onto the axis. */
export function groupOf(item: FieldItem): GroupKey {
  if (item.kind === "value") return "value";
  if (item.kind === "open") return "open";
  if (item.kind === "pending") return "pending";
  const c = item.consensus;
  if ((c === "high" || c === "moderate" || c === "contested") && axisScore(item) !== null) return c;
  return "pending";
}

/** Zone index 0..4 for [0,20) [20,40) [40,60) [60,80) [80,100]. */
export function zoneOf(score: number): number {
  return Math.min(4, Math.max(0, Math.floor(score / 20)));
}

/** The x of a score in viewBox units. The axis keeps half a mark free at each end. */
export function xAt(score: number, g: Geometry): number {
  return g.padX + g.markW / 2 + (score / 100) * (g.width - 2 * g.padX - g.markW);
}

function byScoreThenSlug(a: { s: number; item: FieldItem }, b: { s: number; item: FieldItem }): number {
  return a.s - b.s || a.item.slug.localeCompare(b.item.slug) || a.item.id.localeCompare(b.item.id);
}

/** Lane order from the centre out: 0, -1, 1, -2, 2, ... */
function laneAt(index: number): number {
  return index === 0 ? 0 : index % 2 === 1 ? -(index + 1) / 2 : index / 2;
}

/**
 * Beeswarm packing of one row. Each mark keeps its true x. A mark goes to the first
 * lane (from the centre out) where it has free space after the last mark of that lane.
 * Items come in score order, so one check against the last mark is enough.
 */
function packRow(key: RowKey, entries: { s: number; item: FieldItem }[], g: Geometry): RowLayout {
  const lastX: number[] = [];
  const placed: { id: string; x: number; lane: number; score: number }[] = [];
  let halfLanes = g.minHalfLanes;
  for (const { s, item } of entries) {
    const x = xAt(s, g);
    let index = 0;
    while (lastX[index] !== undefined && x - (lastX[index] as number) < g.markW + g.gap) index += 1;
    lastX[index] = x;
    const lane = laneAt(index);
    halfLanes = Math.max(halfLanes, Math.abs(lane));
    placed.push({ id: item.id, x, lane, score: s });
  }
  const height = (2 * halfLanes + 1) * g.pitch + 2 * g.padY;
  const centre = height / 2;
  return {
    key,
    height,
    marks: placed.map((m) => ({ ...m, y: centre + m.lane * g.pitch })),
  };
}

export function layoutField(items: readonly FieldItem[], width: number): FieldLayout {
  const g = geometryFor(width);
  const buckets: Record<GroupKey, { s: number; item: FieldItem }[]> = {
    high: [], moderate: [], contested: [], open: [], value: [], pending: [],
  };
  for (const item of items) buckets[groupOf(item)].push({ s: axisScore(item) ?? 0, item });
  const rows = ROW_KEYS.map((key) => packRow(key, [...buckets[key]].sort(byScoreThenSlug), g));
  const side = Object.fromEntries(
    SIDE_KEYS.map((key) => [
      key,
      [...buckets[key]].sort((a, b) => a.item.slug.localeCompare(b.item.slug)).map((e) => e.item.id),
    ]),
  ) as Record<SideKey, string[]>;
  return { geometry: g, rows, side };
}

/** Ids per group in keyboard order. The width does not change this order. */
export function groupOrder(layout: FieldLayout): Record<GroupKey, string[]> {
  const out = { ...layout.side } as Record<GroupKey, string[]>;
  for (const row of layout.rows) out[row.key] = row.marks.map((m) => m.id);
  return out;
}

/** The first selection: the active partial-evidence mark nearest to 50. */
export function initialSelection(
  layout: FieldLayout,
  isActive: (id: string) => boolean,
): string | null {
  const ordered = [layout.rows[1], layout.rows[0], layout.rows[2]];
  for (const row of ordered) {
    let best: PlacedMark | null = null;
    for (const m of row?.marks ?? []) {
      if (!isActive(m.id)) continue;
      if (!best || Math.abs(m.score - 50) < Math.abs(best.score - 50)) best = m;
    }
    if (best) return best.id;
  }
  for (const key of SIDE_KEYS) {
    const id = layout.side[key].find(isActive);
    if (id) return id;
  }
  return null;
}

export type Move = "left" | "right" | "up" | "down" | "first" | "last";

/**
 * Next id for one key press. Left and right follow the reading order of a group.
 * Up and down go to the nearest active item, by relative position, in the next group.
 */
export function moveSelection(
  order: Record<GroupKey, string[]>,
  current: string,
  move: Move,
  isActive: (id: string) => boolean,
): string {
  const groups = GROUP_ORDER.map((key) => order[key].filter(isActive)).filter((g) => g.length > 0);
  const gi = groups.findIndex((g) => g.includes(current));
  if (gi < 0) return groups[0]?.[0] ?? current;
  const group = groups[gi] as string[];
  const i = group.indexOf(current);
  if (move === "left") return group[Math.max(0, i - 1)] as string;
  if (move === "right") return group[Math.min(group.length - 1, i + 1)] as string;
  if (move === "first") return group[0] as string;
  if (move === "last") return group[group.length - 1] as string;
  const target = groups[move === "up" ? gi - 1 : gi + 1];
  if (!target) return current;
  const rel = group.length > 1 ? i / (group.length - 1) : 0.5;
  return target[Math.round(rel * (target.length - 1))] as string;
}

/** Nearest mark of a row to a point in viewBox units. Used for tap and drag. */
export function nearestMark(row: RowLayout, x: number, y: number, isActive: (id: string) => boolean): string | null {
  let best: string | null = null;
  let bestD = Infinity;
  for (const m of row.marks) {
    if (!isActive(m.id)) continue;
    const d = (m.x - x) ** 2 + 4 * (m.y - y) ** 2;
    if (d < bestD) {
      bestD = d;
      best = m.id;
    }
  }
  return best;
}

export interface FieldSummary {
  scored: number;
  yes: number;
  no: number;
  zones: [number, number, number, number, number];
  groups: Record<GroupKey, number>;
}

/** Counts for the title and the labels, from the active items only. */
export function summarize(items: readonly FieldItem[]): FieldSummary {
  const zones: FieldSummary["zones"] = [0, 0, 0, 0, 0];
  const groups: Record<GroupKey, number> = { high: 0, moderate: 0, contested: 0, open: 0, value: 0, pending: 0 };
  for (const item of items) {
    const group = groupOf(item);
    groups[group] += 1;
    if ((ROW_KEYS as readonly string[]).includes(group)) {
      const zone = zoneOf(axisScore(item) ?? 0);
      zones[zone] = (zones[zone] ?? 0) + 1;
    }
  }
  return {
    scored: groups.high + groups.moderate + groups.contested,
    yes: zones[3] + zones[4],
    no: zones[0] + zones[1],
    zones,
    groups,
  };
}
