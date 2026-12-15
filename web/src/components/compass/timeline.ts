import type { ClaimSourceType, Poll } from "@/lib/schemas";
import type { SourceFilterKey } from "./copy";

/**
 * Multi-wave campaign timeline engine & zero-cookie YouTube source parser
 * for the Home 2D Political Compass.
 *
 * Mirrors the exact exponential recency-weighting formula from
 * `pipeline/src/french_elections/polls.py`:
 *   w(poll) = 0.5 ^ ((asOfDate - fieldworkEnd) / halfLifeDays)
 * across a rolling `windowDays` window (default 90 days, half-life 21 days),
 * prioritizing primary hypotheses with wave-averaged alternative fallback.
 */

export interface CandidateSnapshotPolling {
  weightedPct: number;
  waveCount: number;
  instituteCount: number;
  usedAltFallback: boolean;
}

export interface TimelineSnapshot {
  id: string;
  asOfDate: string;
  shortTickFr: string;
  shortTickEn: string;
  labelFr: string;
  labelEn: string;
  windowWavesTotal: number;
  cumulativeWavesTotal: number;
  byCandidate: Record<string, CandidateSnapshotPolling>;
}

/**
 * Transparent indicative party-family / CHES reference coordinates strictly
 * for withdrawn or actively-polled below-threshold contenders whose 15-item
 * stances have not yet been coded in `candidate_stances_seed.json`.
 * Whenever full coded coordinates land in `data.ts`, those take precedence.
 */
export const ARCHIVED_REFERENCE_COORDS: Readonly<
  Record<string, { x: number; y: number }>
> = {
  tondelier: { x: -0.56, y: 0.76 }, // Les Écologistes (CHES 605 benchmark)
  ruffin: { x: -0.7, y: 0.16 }, // Debout ! (social-left)
  bouamrane: { x: -0.2, y: 0.34 }, // La France humaine et forte (center-left)
  polony: { x: -0.46, y: -0.24 }, // Sovereignist left (below 2% threshold)
  arthaud: { x: -0.96, y: 0.14 }, // Lutte ouvrière (below 2% threshold)
};

export const ARCHIVED_COMPASS_IDS = new Set<string>(
  Object.keys(ARCHIVED_REFERENCE_COORDS),
);

const MONTHS_FR_SHORT = [
  "Janv.",
  "Févr.",
  "Mars",
  "Avr.",
  "Mai",
  "Juin",
  "Juil.",
  "Août",
  "Sept.",
  "Oct.",
  "Nov.",
  "Déc.",
] as const;

const MONTHS_FR_LONG = [
  "Janvier",
  "Février",
  "Mars",
  "Avril",
  "Mai",
  "Juin",
  "Juillet",
  "Août",
  "Septembre",
  "Octobre",
  "Novembre",
  "Décembre",
] as const;

const MONTHS_EN_SHORT = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
] as const;

const MONTHS_EN_LONG = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
] as const;

const MS_PER_DAY = 86_400_000;

function parseIsoUtcDay(isoDate: string): number {
  const [yStr, mStr, dStr] = isoDate.slice(0, 10).split("-");
  const y = Number(yStr) || 2026;
  const m = (Number(mStr) || 1) - 1;
  const d = Number(dStr) || 1;
  return Date.UTC(y, m, d);
}

function diffDays(laterIso: string, earlierIso: string): number {
  return Math.round(
    (parseIsoUtcDay(laterIso) - parseIsoUtcDay(earlierIso)) / MS_PER_DAY,
  );
}

function formatMonthLabels(isoDate: string): {
  shortTickFr: string;
  shortTickEn: string;
  labelFr: string;
  labelEn: string;
} {
  const [yStr = "2026", mStr = "01"] = isoDate.slice(0, 10).split("-");
  const yearNum = Number(yStr) || 2026;
  const yearShort = String(yearNum).slice(-2);
  const monthIdx = Math.max(0, Math.min(11, (Number(mStr) || 1) - 1));

  const mFrShort = MONTHS_FR_SHORT[monthIdx] ?? "Déc.";
  const mFrLong = MONTHS_FR_LONG[monthIdx] ?? "Décembre";
  const mEnShort = MONTHS_EN_SHORT[monthIdx] ?? "Dec";
  const mEnLong = MONTHS_EN_LONG[monthIdx] ?? "December";

  return {
    shortTickFr: `${mFrShort} ${yearShort}`,
    shortTickEn: `${mEnShort} ${yearShort}`,
    labelFr: `${mFrLong} ${yearNum}`,
    labelEn: `${mEnLong} ${yearNum}`,
  };
}

function waveKey(poll: Pick<Poll, "fieldwork_end" | "pollster">): string {
  return `${poll.fieldwork_end}::${poll.pollster}`;
}

function countWindowWaves(
  polls: readonly Poll[],
  asOfDate: string,
  windowDays: number,
): { windowWaves: number; cumulativeWaves: number } {
  const windowSet = new Set<string>();
  const cumulativeSet = new Set<string>();
  for (const poll of polls) {
    if (!poll.commission_des_sondages_certified) continue;
    const delta = diffDays(asOfDate, poll.fieldwork_end);
    if (delta < 0) continue;
    const key = waveKey(poll);
    cumulativeSet.add(key);
    if (delta <= windowDays) {
      windowSet.add(key);
    }
  }
  return {
    windowWaves: windowSet.size,
    cumulativeWaves: cumulativeSet.size,
  };
}

function computeCandidateSnapshot(
  candidateId: string,
  windowPolls: readonly Poll[],
  asOfDate: string,
  halfLifeDays: number,
): CandidateSnapshotPolling {
  const primaryEntries: Array<{ deltaDays: number; pct: number }> = [];
  const altByWave = new Map<string, { deltaDays: number; values: number[] }>();
  const waves = new Set<string>();
  const institutes = new Set<string>();

  for (const poll of windowPolls) {
    const res = poll.results.find((r) => r.candidate_id === candidateId);
    if (!res) continue;

    const deltaDays = diffDays(asOfDate, poll.fieldwork_end);
    const key = waveKey(poll);
    waves.add(key);
    institutes.add(poll.pollster);

    if (poll.is_primary_hypothesis) {
      primaryEntries.push({ deltaDays, pct: res.voting_intention_pct });
    } else {
      const existing = altByWave.get(key);
      if (existing) {
        existing.values.push(res.voting_intention_pct);
      } else {
        altByWave.set(key, {
          deltaDays,
          values: [res.voting_intention_pct],
        });
      }
    }
  }

  let weightedPct = 0;
  let usedAltFallback = false;

  if (primaryEntries.length > 0) {
    let weightedSum = 0;
    let totalWeight = 0;
    for (const entry of primaryEntries) {
      const w = Math.pow(0.5, entry.deltaDays / halfLifeDays);
      weightedSum += w * entry.pct;
      totalWeight += w;
    }
    weightedPct =
      totalWeight > 0
        ? Math.min(100, Math.max(0, weightedSum / totalWeight))
        : 0;
  } else if (altByWave.size > 0) {
    usedAltFallback = true;
    let weightedSum = 0;
    let totalWeight = 0;
    for (const { deltaDays, values } of altByWave.values()) {
      const meanPct =
        values.reduce((sum, val) => sum + val, 0) / Math.max(1, values.length);
      const w = Math.pow(0.5, deltaDays / halfLifeDays);
      weightedSum += w * meanPct;
      totalWeight += w;
    }
    weightedPct =
      totalWeight > 0
        ? Math.min(100, Math.max(0, weightedSum / totalWeight))
        : 0;
  }

  return {
    weightedPct: Math.round(weightedPct * 100) / 100,
    waveCount: waves.size,
    instituteCount: institutes.size,
    usedAltFallback,
  };
}

/**
 * Derive up to 6 clean chronological campaign timeline snapshots directly
 * from the real certified polls in `data/processed/polls.json`.
 */
export function buildCampaignTimelineSnapshots(
  polls: readonly Poll[],
  candidateIds: readonly string[],
  finalAsOfDate: string,
  windowDays = 90,
  halfLifeDays = 21,
): TimelineSnapshot[] {
  const certified = polls.filter(
    (p) => p.commission_des_sondages_certified && p.fieldwork_end <= finalAsOfDate,
  );

  // Collect latest fieldwork_end per YYYY-MM month
  const latestByMonth = new Map<string, string>();
  for (const poll of certified) {
    const ym = poll.fieldwork_end.slice(0, 7);
    const prev = latestByMonth.get(ym);
    if (!prev || poll.fieldwork_end > prev) {
      latestByMonth.set(ym, poll.fieldwork_end);
    }
  }

  // Ensure the final month snaps to the authoritative corpus as_of_date
  const finalMonth = finalAsOfDate.slice(0, 7);
  latestByMonth.set(finalMonth, finalAsOfDate);

  const sortedMonths = Array.from(latestByMonth.entries())
    .sort((a, b) => a[0].localeCompare(b[0]))
    .map(([ym, isoDate]) => ({ ym, isoDate }));

  let selectedDates: Array<{ ym: string; isoDate: string }>;
  if (sortedMonths.length <= 6) {
    selectedDates = sortedMonths;
  } else {
    // Keep earliest benchmark wave, best-covered mid-campaign milestone, and latest 4 campaign months
    const first = sortedMonths[0]!;
    const tail = sortedMonths.slice(-4);
    const middlePool = sortedMonths.slice(1, -4);

    let bestMid = middlePool[Math.floor(middlePool.length / 2)]!;
    let bestScore = -1;
    for (const candidate of middlePool) {
      const { windowWaves } = countWindowWaves(
        certified,
        candidate.isoDate,
        windowDays,
      );
      // Prefer richer multi-wave snapshots (and earlier tie-break for balanced spacing)
      const score = windowWaves;
      if (score > bestScore) {
        bestScore = score;
        bestMid = candidate;
      }
    }

    selectedDates = [first, bestMid, ...tail];
  }

  return selectedDates.map(({ ym, isoDate }) => {
    const windowPolls = certified.filter((p) => {
      const delta = diffDays(isoDate, p.fieldwork_end);
      return delta >= 0 && delta <= windowDays;
    });
    const { windowWaves, cumulativeWaves } = countWindowWaves(
      certified,
      isoDate,
      windowDays,
    );
    const labels = formatMonthLabels(isoDate);

    const byCandidate: Record<string, CandidateSnapshotPolling> = {};
    for (const cid of candidateIds) {
      byCandidate[cid] = computeCandidateSnapshot(
        cid,
        windowPolls,
        isoDate,
        halfLifeDays,
      );
    }

    return {
      id: ym,
      asOfDate: isoDate,
      shortTickFr: labels.shortTickFr,
      shortTickEn: labels.shortTickEn,
      labelFr: labels.labelFr,
      labelEn: labels.labelEn,
      windowWavesTotal: windowWaves,
      cumulativeWavesTotal: cumulativeWaves,
      byCandidate,
    };
  });
}

/**
 * Map the 3-choice Bret Victor source lens cleanly to canonical ClaimSourceType arrays
 * so 100% of corpus claims (including party platforms and parliamentary records)
 * remain reachable without losing coverage.
 */
export function expandSourceFilter(
  filter: SourceFilterKey,
): readonly ClaimSourceType[] | "all" {
  if (filter === "all") return "all";
  if (filter === "official_program") {
    return ["official_program", "party_platform"];
  }
  return ["public_statement", "parliamentary_record"];
}

export interface ParsedYouTubeSource {
  videoId: string;
  startSeconds: number | null;
  timestampLabel: string | null;
  canonicalWatchUrl: string;
}

function parseYouTubeTimestamp(raw: string | null): number | null {
  if (!raw) return null;
  const trimmed = raw.trim();
  if (/^\d+$/.test(trimmed)) {
    const secs = Number(trimmed);
    return Number.isFinite(secs) && secs >= 0 ? secs : null;
  }
  const match = /^(?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?$/i.exec(trimmed);
  if (!match) return null;
  const h = Number(match[1] ?? 0);
  const m = Number(match[2] ?? 0);
  const s = Number(match[3] ?? 0);
  const total = h * 3600 + m * 60 + s;
  return total > 0 ? total : null;
}

export function formatTimestampLabel(seconds: number | null): string | null {
  if (seconds === null || !Number.isFinite(seconds) || seconds < 0) return null;
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  const pad = (v: number) => (v < 10 ? `0${v}` : String(v));
  return h > 0 ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
}

/**
 * Extract an 11-character YouTube video ID and optional start timestamp from
 * a claim's source URL (or optional explicit metadata fields) for the D37
 * zero-cookie `youtube-nocookie.com` click-to-load facade.
 */
export function parseYouTubeSource(
  sourceUrl: string,
  explicitVideoId?: string | null,
  explicitTimestampSeconds?: number | null,
): ParsedYouTubeSource | null {
  const validIdRegex = /^[A-Za-z0-9_-]{11}$/;

  if (explicitVideoId && validIdRegex.test(explicitVideoId)) {
    const startSeconds =
      typeof explicitTimestampSeconds === "number" &&
      explicitTimestampSeconds >= 0
        ? Math.floor(explicitTimestampSeconds)
        : null;
    const suffix = startSeconds ? `&t=${startSeconds}s` : "";
    return {
      videoId: explicitVideoId,
      startSeconds,
      timestampLabel: formatTimestampLabel(startSeconds),
      canonicalWatchUrl: `https://www.youtube.com/watch?v=${explicitVideoId}${suffix}`,
    };
  }

  let url: URL;
  try {
    url = new URL(sourceUrl);
  } catch {
    return null;
  }

  const host = url.hostname.replace(/^www\./, "").toLowerCase();
  let videoId: string | null = null;

  if (host === "youtu.be") {
    const seg = url.pathname.split("/").filter(Boolean)[0] ?? "";
    if (validIdRegex.test(seg)) videoId = seg;
  } else if (
    host === "youtube.com" ||
    host === "m.youtube.com" ||
    host === "youtube-nocookie.com"
  ) {
    const vParam = url.searchParams.get("v");
    if (vParam && validIdRegex.test(vParam)) {
      videoId = vParam;
    } else {
      const segs = url.pathname.split("/").filter(Boolean);
      if (
        (segs[0] === "embed" || segs[0] === "shorts" || segs[0] === "live") &&
        segs[1] &&
        validIdRegex.test(segs[1])
      ) {
        videoId = segs[1];
      }
    }
  }

  if (!videoId) return null;

  const startSeconds =
    explicitTimestampSeconds ??
    parseYouTubeTimestamp(
      url.searchParams.get("t") ?? url.searchParams.get("start"),
    );

  const suffix = startSeconds ? `&t=${startSeconds}s` : "";
  return {
    videoId,
    startSeconds,
    timestampLabel: formatTimestampLabel(startSeconds),
    canonicalWatchUrl: `https://www.youtube.com/watch?v=${videoId}${suffix}`,
  };
}
