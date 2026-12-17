import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { getQuizCopy } from "../src/components/quiz/copy";
import { buildCoreCompletionPayload } from "../src/components/quiz/ordering";
import {
  buildQuantizedShareUrl,
  parseQuantizedShareUrl,
} from "../src/components/quiz/shareCard";
import { getCorpusData } from "../src/lib/data";
import {
  computeHybridMatch,
  computeItemAgreement,
  onlyRankedMatches,
  rankCandidateMatches,
  topRankedCandidateId,
  type LikertResponseMap,
  type PriorityWeightMap,
} from "../src/lib/math";

/** Match score v0.3 (D48): parity with Python, coverage rule and its consumers. */

interface ParityFixture {
  candidate_ids: string[];
  points: Array<[number, number, number]>;
  cases: Array<{
    responses: LikertResponseMap;
    priorities: PriorityWeightMap;
    expected: Array<Array<string | number | null>>;
  }>;
}

const fixture = JSON.parse(
  readFileSync(
    path.resolve(
      process.cwd(),
      "../pipeline/tests/fixtures/match_parity.json",
    ),
    "utf8",
  ),
) as ParityFixture;

const corpus = getCorpusData();
const activeIds = corpus.compassCandidates.map((c) => c.id);
const core = corpus.quizItems.filter((q) => q.tier === "core_15");

/** Answers that copy Teddy Riner's documented Core-15 stances, with 0 elsewhere. */
function rinerLikeAnswers(): LikertResponseMap {
  const out: LikertResponseMap = {};
  for (const item of core) {
    const pos = item.candidate_positions.find((p) => p.candidate_id === "riner");
    out[item.id] = pos?.stance ?? 0;
  }
  return out;
}

describe("match score parity with compass_math.py", () => {
  it("gives the same points table", () => {
    assert.equal(fixture.points.length, 25);
    for (const [u, c, expected] of fixture.points) {
      assert.equal(computeItemAgreement(u, c), expected, `u=${u} c=${c}`);
    }
  });

  it("gives exactly the same ranking and percentages (no tolerance)", () => {
    assert.equal(fixture.cases.length, 120);
    for (const [idx, c] of fixture.cases.entries()) {
      const actual = rankCandidateMatches(
        c.responses,
        fixture.candidate_ids,
        corpus.quizItems,
        c.priorities,
      ).map((m) => [
        m.candidateId,
        m.rank,
        m.matchPct,
        m.weightedPoints,
        m.weightedL1Distance,
        m.comparedItemCount,
        m.answeredItemCount,
        m.identicalCount,
        m.agreeCount,
        m.partialCount,
        m.disagreeCount,
      ]);
      assert.deepEqual(actual, c.expected, `case ${idx}`);
    }
  });
});

describe("match percentage and drawer counts", () => {
  it("lets the respondent compute the percentage from the counts", () => {
    for (const c of fixture.cases) {
      for (const m of rankCandidateMatches(
        c.responses,
        activeIds,
        corpus.quizItems,
      )) {
        if (m.matchPct === null) continue;
        const sameSide = m.agreeCount - m.identicalCount;
        const pct =
          (100 * m.identicalCount + 75 * sameSide + 25 * m.partialCount) /
          m.comparedItemCount;
        assert.ok(Math.abs(pct - m.matchPct) < 1e-9);
      }
    }
  });

  it("counts 2× priorities twice, as the drawer text says", () => {
    let checked = 0;
    for (const c of fixture.cases) {
      for (const id of activeIds) {
        const m = computeHybridMatch(
          c.responses,
          id,
          corpus.quizItems,
          c.priorities,
        );
        let points = 0;
        let weight = 0;
        for (const item of corpus.quizItems) {
          const u = c.responses[item.id];
          const s = item.candidate_positions.find(
            (p) => p.candidate_id === id,
          )?.stance;
          if (typeof u !== "number" || typeof s !== "number") continue;
          const p = c.priorities[item.id] ?? 1;
          weight += p;
          points +=
            p * (u === s ? 100 : u * s > 0 ? 75 : u * s < 0 ? 0 : 25);
        }
        if (weight === 0) {
          assert.equal(m.matchPct, null);
          continue;
        }
        assert.ok(m.matchPct !== null);
        assert.ok(Math.abs(points / weight - m.matchPct) < 1e-9);
        checked += 1;
      }
    }
    assert.ok(checked > 500);
  });

  it("is symmetric for candidate pairs in the comparator", () => {
    const stancesOf = (id: string) =>
      Object.fromEntries(
        core.flatMap((item) => {
          const s = item.candidate_positions.find((p) => p.candidate_id === id)?.stance;
          return s === null || s === undefined ? [] : [[item.id, s]];
        }),
      ) as LikertResponseMap;
    for (const a of activeIds) {
      for (const b of activeIds) {
        assert.equal(
          computeHybridMatch(stancesOf(a), b, core).matchPct,
          computeHybridMatch(stancesOf(b), a, core).matchPct,
        );
      }
    }
  });
});

describe("low-coverage candidates", () => {
  const responses = rinerLikeAnswers();
  const matches = rankCandidateMatches(responses, activeIds, corpus.quizItems);

  it("keeps Teddy Riner visible but without a rank, also at 100 %", () => {
    const riner = matches.find((m) => m.candidateId === "riner");
    assert.ok(riner);
    assert.equal(riner.matchPct, 100);
    assert.equal(riner.comparedItemCount, 4);
    assert.equal(riner.answeredItemCount, 15);
    assert.equal(riner.rank, null);
    assert.equal(matches.at(-1)?.candidateId, "riner");
    assert.equal(onlyRankedMatches(matches).length, activeIds.length - 1);
  });

  it("stays without a rank when only the four documented items are answered", () => {
    const four = Object.fromEntries(
      core
        .filter((i) =>
          i.candidate_positions.some((p) => p.candidate_id === "riner" && p.stance !== null),
        )
        .map((i) => [i.id, responses[i.id]]),
    );
    const top = rankCandidateMatches(four, activeIds, corpus.quizItems);
    assert.equal(top.find((m) => m.candidateId === "riner")?.rank, null);
  });

  it("never reaches the stats payload or the share URL", () => {
    const payload = buildCoreCompletionPayload({
      answeredItems: core,
      allQuizItems: corpus.quizItems,
      activeCandidateIds: activeIds,
      responses,
      priorities: {},
    });
    assert.ok(payload);
    assert.notEqual(payload.topMatchCandidateId, "riner");
    assert.equal(payload.topMatchCandidateId, topRankedCandidateId(matches));

    const url = buildQuantizedShareUrl({
      origin: "https://example.org",
      locale: "fr",
      x: 0,
      y: 0,
      rankedMatches: matches,
      masked: false,
    });
    assert.ok(!url.includes("riner"));
    const parsed = parseQuantizedShareUrl(new URL(url).search, new Set(activeIds));
    assert.equal(parsed?.topMatches.length, 3);
  });

  it("records no first place for fully neutral or very short answer sets", () => {
    const topOf = (answers: LikertResponseMap) =>
      buildCoreCompletionPayload({
        answeredItems: core,
        allQuizItems: corpus.quizItems,
        activeCandidateIds: activeIds,
        responses: answers,
        priorities: {},
      })?.topMatchCandidateId;
    const fill = (n: number, v: 0 | 1) =>
      Object.fromEntries(core.slice(0, n).map((i) => [i.id, v])) as LikertResponseMap;
    assert.equal(topOf(fill(15, 0)), null);
    assert.equal(topOf(fill(7, 1)), null);
    assert.notEqual(topOf(fill(8, 1)), null);
  });

  it("records no first place when two candidates share the first percentage", () => {
    let tied = 0;
    let recorded = 0;
    for (const c of fixture.cases) {
      const answers = Object.fromEntries(
        core.map((i) => [i.id, c.responses[i.id] ?? 1]),
      ) as LikertResponseMap;
      const payload = buildCoreCompletionPayload({
        answeredItems: core,
        allQuizItems: corpus.quizItems,
        activeCandidateIds: activeIds,
        responses: answers,
        priorities: {},
      });
      const [first, second] = onlyRankedMatches(
        rankCandidateMatches(answers, activeIds, corpus.quizItems),
      );
      assert.ok(payload && first && second);
      if (first.matchPct === second.matchPct) {
        tied += 1;
        assert.equal(payload.topMatchCandidateId, null);
      } else if (payload.topMatchCandidateId !== null) {
        recorded += 1;
        assert.equal(payload.topMatchCandidateId, first.candidateId);
      }
    }
    assert.ok(tied > 0 && recorded > 0, `tied=${tied} recorded=${recorded}`);
  });

  it("counts answered items without any documented stance as answered", () => {
    const items = core.map((item, idx) => ({
      id: item.id,
      domain: item.domain,
      candidate_positions: idx === 0 ? item.candidate_positions : [],
    }));
    const answers = Object.fromEntries(
      items.map((i) => [i.id, 1]),
    ) as LikertResponseMap;
    const result = rankCandidateMatches(answers, activeIds, items);
    assert.ok(result.every((m) => m.rank === null && m.answeredItemCount === 15));
  });

  it("returns no first candidate when nobody has a rank", () => {
    assert.equal(
      topRankedCandidateId(rankCandidateMatches({}, activeIds, corpus.quizItems)),
      null,
    );
  });
});

describe("share links and copy", () => {
  it("ignores percentages from the v0.2 formula but keeps the coordinates", () => {
    const parsed = parseQuantizedShareUrl(
      "?x=0.25&y=-0.10&m=riner:88,philippe:82",
      new Set(activeIds),
    );
    assert.deepEqual(parsed, { x: 0.25, y: -0.1, topMatches: [] });
  });

  it("has no em dash and no L1 wording in FR and EN", () => {
    for (const locale of ["fr", "en"] as const) {
      const copy = getQuizCopy(locale);
      const text = [
        copy.introMethodology,
        copy.matchesSubhead(15),
        copy.matchesUnrankedHeading,
        copy.matchesUnrankedBody,
        copy.matchesUnrankedRow(4, 15),
        copy.matchesUnrankedTag,
        copy.matchesNoRanked,
        copy.drawerSummary(1, 2, 3, 4),
        copy.drawerScale,
        copy.topMatchSub,
        copy.shareCanvasTop3Heading,
      ].join(" ");
      assert.ok(!text.includes("—"));
      assert.ok(!/\bL1\b/.test(text));
    }
  });
});
