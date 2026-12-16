import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import {
  computeAdaptiveBandwidthDays,
  computeSmoothedPollingTrend,
  DEFAULT_MASKED_CANDIDATE_NAMES,
  hasPrimaryHypothesisWaves,
  redactHypothesisLabel,
  resolveInitialPrimaryOnly,
  selectSmoothingInputWaves,
  type PollingObservation,
} from "@/components/candidates/PollingTrendChart";

interface RawHistoricalWave {
  poll_id: string;
  pollster: string;
  fieldwork_end: string;
  voting_intention_pct: number;
  is_primary_hypothesis: boolean;
  hypothesis_label: string;
}

interface RawCandidatePollingEntry {
  candidate_id: string;
  status: string;
  polling: {
    weighted_pct: number;
    as_of_date: string;
    wave_count_90d: number;
    historical_waves: RawHistoricalWave[];
  };
}

interface RawCandidatesPollingFile {
  as_of_date: string;
  window_days: number;
  half_life_days: number;
  candidates: RawCandidatePollingEntry[];
}

function loadRealCandidatesPolling(): RawCandidatesPollingFile {
  const candidatesPath = path.resolve(
    process.cwd(),
    "..",
    "data",
    "processed",
    "candidates_polling.json",
  );
  const raw = fs.readFileSync(candidatesPath, "utf-8");
  return JSON.parse(raw) as RawCandidatesPollingFile;
}

function toObservations(
  waves: readonly RawHistoricalWave[],
): Array<PollingObservation & { isPrimaryHypothesis: boolean }> {
  return waves.map((w) => ({
    fieldworkEnd: w.fieldwork_end,
    votingIntentionPct: w.voting_intention_pct,
    isPrimaryHypothesis: w.is_primary_hypothesis,
  }));
}

function totalVariation(values: readonly number[]): number {
  let tv = 0;
  for (let i = 1; i < values.length; i += 1) {
    const curr = values[i];
    const prev = values[i - 1];
    if (curr !== undefined && prev !== undefined) {
      tv += Math.abs(curr - prev);
    }
  }
  return tv;
}

function rawDailyAverageSeries(
  waves: readonly PollingObservation[],
): number[] {
  const byDay = new Map<string, { sum: number; n: number }>();
  for (const w of waves) {
    const entry = byDay.get(w.fieldworkEnd) ?? { sum: 0, n: 0 };
    entry.sum += w.votingIntentionPct;
    entry.n += 1;
    byDay.set(w.fieldworkEnd, entry);
  }
  return [...byDay.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([, v]) => v.sum / v.n);
}

describe("PollingTrendChart pure smoothing & helper layer", () => {
  describe("primary-only default & wave selection helpers", () => {
    it("defaults primaryOnly to true when >= 1 primary wave exists and false when 0 exist", () => {
      const mixed = [
        { isPrimaryHypothesis: false },
        { isPrimaryHypothesis: true },
        { isPrimaryHypothesis: false },
      ];
      const altOnly = [
        { isPrimaryHypothesis: false },
        { isPrimaryHypothesis: false },
      ];

      assert.equal(hasPrimaryHypothesisWaves(mixed), true);
      assert.equal(resolveInitialPrimaryOnly(mixed), true);

      assert.equal(hasPrimaryHypothesisWaves(altOnly), false);
      assert.equal(resolveInitialPrimaryOnly(altOnly), false);

      assert.equal(hasPrimaryHypothesisWaves([]), false);
      assert.equal(resolveInitialPrimaryOnly([]), false);
    });

    it("anchors smoothing on primary waves when >= 2 exist, and falls back to all waves otherwise", () => {
      const manyPrimary = [
        { id: "p1", isPrimaryHypothesis: true },
        { id: "a1", isPrimaryHypothesis: false },
        { id: "p2", isPrimaryHypothesis: true },
        { id: "a2", isPrimaryHypothesis: false },
      ];
      assert.deepEqual(
        selectSmoothingInputWaves(manyPrimary, true).map((w) => w.id),
        ["p1", "p2"],
      );
      assert.deepEqual(
        selectSmoothingInputWaves(manyPrimary, false).map((w) => w.id),
        ["p1", "p2"],
      );

      // Single primary + several alt waves (e.g. hollande):
      // primaryOnly=true shows the 1 primary wave; primaryOnly=false uses all waves for a curve
      const onePrimary = [
        { id: "p1", isPrimaryHypothesis: true },
        { id: "a1", isPrimaryHypothesis: false },
        { id: "a2", isPrimaryHypothesis: false },
      ];
      assert.deepEqual(
        selectSmoothingInputWaves(onePrimary, true).map((w) => w.id),
        ["p1"],
      );
      assert.deepEqual(
        selectSmoothingInputWaves(onePrimary, false).map((w) => w.id),
        ["p1", "a1", "a2"],
      );

      // Zero primary waves (alt-only): never returns empty when alt waves exist
      const zeroPrimary = [
        { id: "a1", isPrimaryHypothesis: false },
        { id: "a2", isPrimaryHypothesis: false },
      ];
      assert.deepEqual(
        selectSmoothingInputWaves(zeroPrimary, true).map((w) => w.id),
        ["a1", "a2"],
      );
      assert.deepEqual(
        selectSmoothingInputWaves(zeroPrimary, false).map((w) => w.id),
        ["a1", "a2"],
      );
    });
  });

  describe("computeAdaptiveBandwidthDays", () => {
    it("stays strictly within [14, 18] days and increases monotonically with span", () => {
      const b0 = computeAdaptiveBandwidthDays(0);
      const b28 = computeAdaptiveBandwidthDays(28);
      const b180 = computeAdaptiveBandwidthDays(180);
      const b365 = computeAdaptiveBandwidthDays(365);
      const b700 = computeAdaptiveBandwidthDays(700);

      assert.equal(b0, 14);
      assert.equal(b28, 14);
      assert.ok(b180 > 14 && b180 < 18);
      assert.equal(b365, 18);
      assert.equal(b700, 18);
      assert.ok(b28 <= b180 && b180 <= b365);
      assert.equal(computeAdaptiveBandwidthDays(Number.NaN), 14);
    });
  });

  describe("computeSmoothedPollingTrend — math, bounds & edge cases", () => {
    it("is strictly deterministic and does not mutate caller input", () => {
      const input: PollingObservation[] = [
        { fieldworkEnd: "2026-12-10", votingIntentionPct: 14.5 },
        { fieldworkEnd: "2026-10-20", votingIntentionPct: 6.0 },
        { fieldworkEnd: "2026-11-15", votingIntentionPct: 10.5 },
        { fieldworkEnd: "2026-11-28", votingIntentionPct: 12.0 },
      ];
      const snapshot = JSON.stringify(input);

      const first = computeSmoothedPollingTrend(input);
      const second = computeSmoothedPollingTrend(input);
      const reversed = computeSmoothedPollingTrend([...input].reverse());

      assert.equal(JSON.stringify(input), snapshot);
      assert.deepEqual(first, second);
      assert.deepEqual(first, reversed);
    });

    it("handles 0, 1, same-day cluster, and 2-wave edge cases cleanly", () => {
      // 0 waves
      const empty = computeSmoothedPollingTrend([]);
      assert.equal(empty.points.length, 0);
      assert.equal(empty.latestPct, null);
      assert.equal(empty.hasDispersionBand, false);
      assert.equal(empty.inputWaveCount, 0);

      // 1 wave
      const single = computeSmoothedPollingTrend([
        { fieldworkEnd: "2026-11-26", votingIntentionPct: 1.5 },
      ]);
      assert.equal(single.points.length, 1);
      const singlePt = single.points[0];
      assert.ok(singlePt);
      assert.equal(singlePt.isoDate, "2026-11-26");
      assert.equal(singlePt.pct, 1.5);
      assert.equal(singlePt.spread, 0);
      assert.equal(single.latestPct, 1.5);
      assert.equal(single.hasDispersionBand, false);

      // Same-day multi-wave cluster (spanDays === 0)
      const sameDay = computeSmoothedPollingTrend([
        { fieldworkEnd: "2026-03-27", votingIntentionPct: 3.0 },
        { fieldworkEnd: "2026-03-27", votingIntentionPct: 4.5 },
      ]);
      assert.equal(sameDay.points.length, 1);
      const sameDayPt = sameDay.points[0];
      assert.ok(sameDayPt);
      assert.equal(sameDayPt.pct, 3.75);
      assert.equal(sameDayPt.spread, 0.75);
      assert.equal(sameDay.hasDispersionBand, false);

      // 2 waves across a positive span
      const twoWaves = computeSmoothedPollingTrend([
        { fieldworkEnd: "2026-10-01", votingIntentionPct: 10 },
        { fieldworkEnd: "2026-12-01", votingIntentionPct: 20 },
      ]);
      assert.ok(twoWaves.points.length >= 24);
      const firstTwo = twoWaves.points[0];
      const lastTwo = twoWaves.points[twoWaves.points.length - 1];
      assert.ok(firstTwo && lastTwo);
      assert.equal(firstTwo.isoDate, "2026-10-01");
      assert.equal(lastTwo.isoDate, "2026-12-01");
      assert.equal(twoWaves.hasDispersionBand, false);
      // Monotonically non-decreasing from 10 toward 20
      for (let i = 1; i < twoWaves.points.length; i += 1) {
        const curr = twoWaves.points[i];
        const prev = twoWaves.points[i - 1];
        assert.ok(curr && prev);
        assert.ok(curr.pct >= prev.pct - 1e-12);
      }
    });

    it("reduces roughness strictly compared to a jagged alternating house-effect series", () => {
      const jagged: PollingObservation[] = [
        { fieldworkEnd: "2026-10-01", votingIntentionPct: 28 },
        { fieldworkEnd: "2026-10-08", votingIntentionPct: 36 },
        { fieldworkEnd: "2026-10-15", votingIntentionPct: 29 },
        { fieldworkEnd: "2026-10-22", votingIntentionPct: 35 },
        { fieldworkEnd: "2026-10-29", votingIntentionPct: 28 },
        { fieldworkEnd: "2026-11-05", votingIntentionPct: 36 },
        { fieldworkEnd: "2026-11-12", votingIntentionPct: 30 },
        { fieldworkEnd: "2026-11-19", votingIntentionPct: 35 },
      ];

      const rawTv = totalVariation(jagged.map((w) => w.votingIntentionPct));
      const smoothed = computeSmoothedPollingTrend(jagged);
      const smoothTv = totalVariation(smoothed.points.map((p) => p.pct));

      assert.equal(smoothed.hasDispersionBand, true);
      assert.ok(
        smoothTv < rawTv * 0.25,
        `expected smoothed TV (${smoothTv.toFixed(2)}) << raw TV (${rawTv.toFixed(2)})`,
      );
    });

    it("never overshoots [0, 100] or the observed convex hull, even on extreme 0%–100% steps", () => {
      const extreme: PollingObservation[] = [
        { fieldworkEnd: "2026-01-01", votingIntentionPct: 0 },
        { fieldworkEnd: "2026-01-10", votingIntentionPct: 0 },
        { fieldworkEnd: "2026-01-20", votingIntentionPct: 100 },
        { fieldworkEnd: "2026-01-30", votingIntentionPct: 100 },
        { fieldworkEnd: "2026-02-10", votingIntentionPct: 0 },
      ];

      const result = computeSmoothedPollingTrend(extreme);
      assert.ok(result.points.length >= 24);
      for (const pt of result.points) {
        assert.ok(Number.isFinite(pt.pct));
        assert.ok(Number.isFinite(pt.lower));
        assert.ok(Number.isFinite(pt.upper));
        assert.ok(Number.isFinite(pt.spread));
        assert.ok(pt.pct >= 0 && pt.pct <= 100);
        assert.ok(pt.lower >= 0 && pt.lower <= pt.pct + 1e-12);
        assert.ok(pt.upper >= pt.pct - 1e-12 && pt.upper <= 100);
        assert.ok(pt.spread >= 0);
        assert.ok(pt.effectiveWaves >= 1 - 1e-9);
      }
    });

    it("preserves constant series exactly with zero spread", () => {
      const constant: PollingObservation[] = [
        { fieldworkEnd: "2026-09-01", votingIntentionPct: 12.5 },
        { fieldworkEnd: "2026-10-01", votingIntentionPct: 12.5 },
        { fieldworkEnd: "2026-11-01", votingIntentionPct: 12.5 },
        { fieldworkEnd: "2026-12-01", votingIntentionPct: 12.5 },
      ];
      const result = computeSmoothedPollingTrend(constant);
      for (const pt of result.points) {
        assert.ok(Math.abs(pt.pct - 12.5) < 1e-9);
        assert.ok(pt.spread < 1e-9);
      }
    });

    it("bridges sparse multi-month gaps cleanly alongside dense Nov–Dec clusters without NaN or step jumps", () => {
      const sparsePlusDense: PollingObservation[] = [
        { fieldworkEnd: "2025-04-04", votingIntentionPct: 32 },
        { fieldworkEnd: "2026-07-10", votingIntentionPct: 37 },
        { fieldworkEnd: "2026-11-12", votingIntentionPct: 33 },
        { fieldworkEnd: "2026-11-19", votingIntentionPct: 31 },
        { fieldworkEnd: "2026-11-26", votingIntentionPct: 32 },
        { fieldworkEnd: "2026-12-03", votingIntentionPct: 31 },
        { fieldworkEnd: "2026-12-09", votingIntentionPct: 34 },
        { fieldworkEnd: "2026-12-11", votingIntentionPct: 30 },
      ];

      const result = computeSmoothedPollingTrend(sparsePlusDense);
      assert.equal(result.hasDispersionBand, true);
      const firstPt = result.points[0];
      const lastPt = result.points[result.points.length - 1];
      assert.ok(firstPt && lastPt);
      assert.equal(firstPt.isoDate, "2025-04-04");
      assert.equal(lastPt.isoDate, "2026-12-11");

      let maxAdjacentStep = 0;
      for (let i = 0; i < result.points.length; i += 1) {
        const pt = result.points[i];
        assert.ok(pt);
        assert.ok(Number.isFinite(pt.pct));
        assert.ok(pt.pct >= 30 - 1e-9 && pt.pct <= 37 + 1e-9);
        if (i > 0) {
          const prev = result.points[i - 1];
          assert.ok(prev);
          assert.ok(
            pt.date.getTime() > prev.date.getTime(),
            "grid timestamps must be strictly increasing",
          );
          maxAdjacentStep = Math.max(
            maxAdjacentStep,
            Math.abs(pt.pct - prev.pct),
          );
        }
      }
      // Smooth bridge across the 462-day gap must never produce a sharp mid-gap cliff
      assert.ok(
        maxAdjacentStep < 1.5,
        `expected smooth step < 1.5 pp, got ${maxAdjacentStep.toFixed(3)} pp`,
      );
    });

    it("ignores malformed dates and non-finite scores safely", () => {
      const dirty: PollingObservation[] = [
        { fieldworkEnd: "not-a-date", votingIntentionPct: 20 },
        { fieldworkEnd: "2026-11-01", votingIntentionPct: Number.NaN },
        { fieldworkEnd: "2026-11-10", votingIntentionPct: -5 },
        { fieldworkEnd: "2026-12-10", votingIntentionPct: 120 },
      ];
      const result = computeSmoothedPollingTrend(dirty);
      assert.equal(result.inputWaveCount, 2);
      for (const pt of result.points) {
        assert.ok(pt.pct >= 0 && pt.pct <= 100);
      }
    });
  });

  describe("real corpus integration (data/processed/candidates_polling.json)", () => {
    const data = loadRealCandidatesPolling();

    function getCandidate(id: string): RawCandidatePollingEntry {
      const found = data.candidates.find((c) => c.candidate_id === id);
      assert.ok(found, `expected candidate ${id} in candidates_polling.json`);
      return found;
    }

    it("smooths lepen, melenchon, and lisnard primary series cleanly and coherently with weighted_pct", () => {
      for (const id of ["lepen", "melenchon", "lisnard"] as const) {
        const entry = getCandidate(id);
        const obs = toObservations(entry.polling.historical_waves);

        assert.equal(resolveInitialPrimaryOnly(obs), true);
        const primaryInput = selectSmoothingInputWaves(obs, true);
        const smoothed = computeSmoothedPollingTrend(primaryInput);

        assert.equal(smoothed.hasDispersionBand, true);
        assert.ok(smoothed.points.length >= 24);
        assert.ok(smoothed.latestPct !== null);

        // Endpoint must stay coherent with the 21-day half-life weighted_pct (< 1.0 pp)
        const endpointDiff = Math.abs(
          smoothed.latestPct - entry.polling.weighted_pct,
        );
        assert.ok(
          endpointDiff < 1.0,
          `${id}: expected |latestPct (${smoothed.latestPct.toFixed(2)}) - weighted_pct (${entry.polling.weighted_pct.toFixed(2)})| < 1.0 pp, got ${endpointDiff.toFixed(2)}`,
        );

        // Smoothed curve must have strictly lower total variation than jagged daily averages
        const rawTv = totalVariation(rawDailyAverageSeries(primaryInput));
        const smoothTv = totalVariation(smoothed.points.map((p) => p.pct));
        assert.ok(
          smoothTv < rawTv,
          `${id}: expected smoothed TV (${smoothTv.toFixed(2)}) < raw TV (${rawTv.toFixed(2)})`,
        );

        // Strict bounds
        for (const pt of smoothed.points) {
          assert.ok(pt.pct >= 0 && pt.pct <= 100);
          assert.ok(pt.lower >= 0 && pt.lower <= pt.pct + 1e-12);
          assert.ok(pt.upper >= pt.pct - 1e-12 && pt.upper <= 100);
        }
      }
    });

    it("handles hollande (1 historical primary + 4 alt waves) and real 0-primary alt-only candidates (ruffin, faure)", () => {
      // hollande has 1 historical primary wave (2025-04-04) and 4 alt waves through 2026-12-11
      const hollande = getCandidate("hollande");
      const hollandeObs = toObservations(hollande.polling.historical_waves);
      assert.equal(resolveInitialPrimaryOnly(hollandeObs), true);
      const hollandePrimaryOnly = computeSmoothedPollingTrend(
        selectSmoothingInputWaves(hollandeObs, true),
      );
      assert.equal(hollandePrimaryOnly.points.length, 1);

      // When viewing all hypotheses, < 2 primary waves triggers fallback to all 5 waves
      const hollandeAll = computeSmoothedPollingTrend(
        selectSmoothingInputWaves(hollandeObs, false),
      );
      assert.equal(hollandeAll.inputWaveCount, 5);
      assert.equal(hollandeAll.hasDispersionBand, true);
      assert.ok(hollandeAll.latestPct !== null);
      assert.ok(
        Math.abs(hollandeAll.latestPct - hollande.polling.weighted_pct) < 0.5,
      );

      // Real 0-primary alt-only candidates automatically default to primaryOnly = false
      for (const id of ["ruffin", "faure", "knafo", "darmanin"] as const) {
        const entry = getCandidate(id);
        const obs = toObservations(entry.polling.historical_waves);
        assert.equal(
          resolveInitialPrimaryOnly(obs),
          false,
          `expected ${id} (0 primary waves) to default primaryOnly = false`,
        );
        const selected = selectSmoothingInputWaves(obs, false);
        assert.ok(selected.length > 0, `${id} must never produce an empty chart`);
        const smoothed = computeSmoothedPollingTrend(selected);
        assert.ok(smoothed.points.length >= 1);
      }
    });

    it("handles real single-wave candidate (asselineau) cleanly", () => {
      const asselineau = getCandidate("asselineau");
      const obs = toObservations(asselineau.polling.historical_waves);
      assert.equal(obs.length, 1);
      assert.equal(resolveInitialPrimaryOnly(obs), true);

      const smoothed = computeSmoothedPollingTrend(obs);
      assert.equal(smoothed.points.length, 1);
      const onlyPt = smoothed.points[0];
      assert.ok(onlyPt);
      assert.equal(onlyPt.isoDate, "2026-11-26");
      assert.equal(onlyPt.pct, 1.5);
      assert.equal(smoothed.latestPct, 1.5);
      assert.equal(smoothed.hasDispersionBand, false);
    });

    it("produces finite, [0, 100]-bounded, chronologically ordered output for all 26 candidates", () => {
      assert.equal(data.candidates.length, 26);
      for (const entry of data.candidates) {
        const obs = toObservations(entry.polling.historical_waves);
        const initialPrimary = resolveInitialPrimaryOnly(obs);
        const selected = selectSmoothingInputWaves(obs, initialPrimary);
        const smoothed = computeSmoothedPollingTrend(selected);

        assert.ok(
          smoothed.points.length >= 1,
          `${entry.candidate_id} should have >= 1 smoothed point`,
        );
        for (let i = 0; i < smoothed.points.length; i += 1) {
          const pt = smoothed.points[i];
          assert.ok(pt);
          assert.ok(Number.isFinite(pt.pct));
          assert.ok(pt.pct >= 0 && pt.pct <= 100);
          assert.ok(pt.lower >= 0 && pt.lower <= pt.upper && pt.upper <= 100);
          if (i > 0) {
            const prev = smoothed.points[i - 1];
            assert.ok(prev);
            assert.ok(pt.date.getTime() > prev.date.getTime());
          }
        }
      }
    });
  });

  describe("Mode Masqué hypothesisLabel redaction (redactHypothesisLabel)", () => {
    it("returns label verbatim when masked === false", () => {
      const label =
        "Configuration 3 — F. Hollande (sans R. Glucksmann), É. Philippe et D. Lisnard";
      assert.equal(
        redactHypothesisLabel(label, DEFAULT_MASKED_CANDIDATE_NAMES, false),
        label,
      );
    });

    it("strips full names, initial-prefixed surnames, particle surnames, and bare surnames when masked === true", () => {
      const samples = [
        "Configuration 1 — Hollande / Philippe / Retailleau / Le Pen",
        "Hypothèse 1 — Avec Teddy Riner (14 candidats)",
        "Hypothèse élargie avec F. Ruffin, D. de Villepin et D. Lisnard",
        "Hypothèse unique — Post-réhabilitation en appel de M. Le Pen (8 candidats principaux)",
        "Hypothèse 1 — Offre élargie (16 candidats incl. Polony, Riner, Asselineau)",
        "Hypothèse E. Philippe et J.-L. Melenchon (test sans accents)",
      ];

      const forbiddenTokens = [
        "Hollande",
        "Philippe",
        "Retailleau",
        "Le Pen",
        "Teddy",
        "Riner",
        "Ruffin",
        "Villepin",
        "Lisnard",
        "Polony",
        "Asselineau",
        "Melenchon",
        "Mélenchon",
      ];

      for (const sample of samples) {
        const redacted = redactHypothesisLabel(
          sample,
          DEFAULT_MASKED_CANDIDATE_NAMES,
          true,
        );
        assert.ok(redacted.includes("candidat masqué"));
        for (const token of forbiddenTokens) {
          assert.equal(
            redacted.toLowerCase().includes(token.toLowerCase()),
            false,
            `leaked "${token}" in redacted label: "${redacted}"`,
          );
        }
      }
    });

    it("preserves neutral non-identifying hypothesis labels unchanged even when masked === true", () => {
      const neutral = "Configuration 1 — Offre large (15 candidats)";
      assert.equal(
        redactHypothesisLabel(neutral, DEFAULT_MASKED_CANDIDATE_NAMES, true),
        neutral,
      );
    });

    it("leaves zero candidate-name leaks across all 70 real hypothesis_label values in candidates_polling.json", () => {
      const data = loadRealCandidatesPolling();
      const uniqueLabels = new Set<string>();
      for (const c of data.candidates) {
        for (const w of c.polling.historical_waves) {
          if (w.hypothesis_label) uniqueLabels.add(w.hypothesis_label);
        }
      }
      assert.ok(uniqueLabels.size >= 50);

      // Build surname leak-check list from the canonical 26-candidate roster
      const surnames = DEFAULT_MASKED_CANDIDATE_NAMES.map((full) => {
        const parts = full.split(" ");
        return parts.length >= 2 ? parts.slice(1).join(" ") : full;
      });

      for (const label of uniqueLabels) {
        const redacted = redactHypothesisLabel(
          label,
          DEFAULT_MASKED_CANDIDATE_NAMES,
          true,
        );
        const folded = redacted
          .normalize("NFD")
          .replace(/[\u0300-\u036f]/g, "")
          .toLowerCase();

        for (const surname of surnames) {
          const foldedSurname = surname
            .normalize("NFD")
            .replace(/[\u0300-\u036f]/g, "")
            .toLowerCase();
          assert.equal(
            folded.includes(foldedSurname),
            false,
            `leaked surname "${surname}" in redacted label "${redacted}" (original: "${label}")`,
          );
        }
      }
    });
  });
});
