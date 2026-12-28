# Coverage recovery plan (v0.3.4)

Status: approved 2026-12-20; steps R1 to R5 done on 2026-12-21. Result: 29 new values, 390 of 480 cells. R2 and R4 gave 23 values (deviation 46, post hoc, after the agreement gate failed; one cell dropped after the review). R3 gave 6 values from the captions of 312 videos (deviation 47, agreement gate passed; deviation 48, post hoc, leaves out philippe q-deep-06; deviation 49, gate G11 removes 4 values). Not released. Deviation 45 holds the fixed rules. **Update 2026-12-27:** the source check of all positions (deviation 50) removed 15 values; v0.3.4 now has 375 of 480. **Update 2026-12-28:** these positions are live in v0.3.5. Five of them go from +0.5 to 0 in the local candidate v0.3.6 (deviation 52, refused condition); the count stays 375. First written 2026-12-20 16:05 UTC as "v0.3.3". Updated 2026-12-20 19:30 UTC as v0.3.4, after the merge of the veracity fixes.

Branch `claude/retrieval-part-a-be9d48` at `2ed7605`. This commit merges the veracity P1 to P3 branch (`claude/veracity-p1-p3-929aa2`, v0.3.3 claims data, deviations 36 to 44) into the v0.3.2 branch.

## 0. Changes from the first version

| Item | First version | This version | Why |
|---|---|---|---|
| Version name | v0.3.3 | v0.3.4 | The veracity fixes already use v0.3.3 in `docs/changelog.md`. |
| Deviation number | 36 | 45 | Deviations 36 to 44 belong to the veracity fixes. |
| Base commit | `a2d6fdf` | `2ed7605` | The base now holds the veracity fixes. The shared logs do not conflict. |
| Coder A | Opus 5.5 medium, Anthropic Batch API | unchanged | Owner exception of 2026-12-18, confirmed 2026-12-20: "Do it via the API so that we can skip R0". Same coder as P7, so no bridge test. |
| Step order | R1 to R4 one after the other | R4 does not wait for the coding of R1 and R2; one coding round for all statements | The Gemini week ends in about 2 days. |
| G1 fix (R1) | fetch the pages again with a block separator | a block rule on the frozen text | The page texts are frozen; a new fetch would change them. |

## 1. Goal

Fill more of the 119 empty positions (`null` cells) in the 40 × 12 grid. Keep the rule that each value has an exact quote, a URL and a date.

- Today: 361 of 480 cells have a value. The merge did not change `data/seeds/` (checked with `git diff a2d6fdf 2ed7605 -- data/seeds`).
- Target: about 400 to 420 of 480. This is an estimate, not a promise.
- All 12 candidates get the same procedure. No step searches for one person only.

Scope limit: this plan changes only the position data (`data/seeds/stance_evidence.json`, `data/seeds/candidate_stances_seed.json` and the files built from them). It does not change `data/processed/claims.json` or any veracity file.

## 2. The gaps (measured 2026-12-20 on `data/seeds/stance_evidence.json`)

| Candidate | Empty cells | Type | Searched once by the first supplement | Never searched | Had a quote in v0.3.0 |
|---|---|---|---|---|---|
| riner | 34 | `null_access` | 10 | 24 | 1 |
| philippe | 14 | `null_access` | 3 | 11 | 1 |
| villepin | 13 | `null_searched` | 7 | 6 | 0 |
| zemmour | 13 | 12 `null_searched`, 1 `null_off_clause` | 7 | 6 | 7 |
| glucksmann | 12 | `null_access` | 7 | 5 | 7 |
| lepen | 10 | `null_access` | 3 | 7 | 4 |
| roussel | 10 | 9 `null_searched`, 1 `null_off_clause` | 4 | 6 | 6 |
| attal | 6 | `null_searched` | 2 | 4 | 1 |
| dupont-aignan | 6 | `null_searched` | 6 | 0 | 2 |
| retailleau | 1 | `null_access` | 1 | 0 | 0 |
| lisnard, melenchon | 0 | — | — | — | — |
| **Total** | **119** | 71 access, 46 searched, 2 off clause | **50** | **69** | **29** |

Definitions (protocol table 6.5):
- `null_access`: more than half of the candidate's documents in one source type failed for technical reasons. Here this is always stream V (video): 1,207 videos have the code `A_wall` (YouTube blocked the caption download, deviation 6).
- `null_searched`: the full procedure ran, and no statement passed the checks.
- `null_off_clause`: statements exist, but none speaks about a core clause of the question.

Of the 29 old quotes, 7 have a URL that is already in the frozen corpus. The other 22 come from pages that the freeze did not collect.

## 3. Steps

Run the steps in this order. A cell that gets a value in one step leaves the later steps.

### Step R1. Fix the text-extraction fault in gate G1

G1 is the check that the quote is an exact copy of the stored page text.

- Fault: the text extraction glued two page blocks together (example: "5 ansAucune hausse d'impôts"). So 34 of the 45 G1 failures are real copies that failed the word-boundary rule.
- Fix (deviation 45): before the normal G1 test, give the stored text one space where a lower-case letter, a digit or `. ! ? : ; ) »` is directly followed by an upper-case letter or `«`. The frozen text and the extract do not change. Run it on the 45 failures only.
- Expected gain: 2 to 4 cells (4 cells lost their only statement through G1).
- Cost: no API money. Time: about 1 hour with tests.

### Step R2. Check every old v0.3.0 quote with the current gates

- Input: the 29 empty cells that had an exact quote in v0.3.0. The rule is the same for every candidate: each old quote in an empty cell gets this check.
- Procedure: polite fetch of the page (robots.txt), then the gates:
  - G1: the quote is an exact copy of the page text.
  - G4: the speaker is the candidate, with proof.
  - G5: the page answers, or an archive copy exists.
  - G7: the date is in the window from 2022-01-01.
- Then the blind coding by coder A (Batch API) and coder B (Gemini Helium High), and adjudication, as in P7 and P8.
- Expected gain: 12 to 20 cells. The old quotes are real quotes, but some pages changed or are outside the date window.
- Limit to record: the v0.3.0 quotes were chosen by hand. Candidates with more old quotes (glucksmann 7, zemmour 7, roussel 6) get more benefit from this step. Step R4 then gives every remaining cell one search, so the final chance per cell is equal.
- Cost: about 0.50 USD Anthropic API (coder A). Gemini quota for coder B and adjudication. Time: about 2 hours.

### Step R3. Fetch the blocked video captions again

- Input: the 1,207 videos with `A_wall`, for 7 candidates (lepen 246, lisnard 219, retailleau 208, melenchon 191, glucksmann 151, philippe 128, riner 64).
- Procedure: a slow, resumable caption fetch, about one request every 20 seconds. Stop at the first HTTP 429 (rate limit) and try again later. No bypass of the limit, no other access route.
- Then run the new caption texts through the main steps:
  - Hydrogen High reads the captions.
  - Hydrogen Medium does the speaker check and the screening.
  - Gate G11: Gemini on Vertex AI checks each selected clip for words and speaker.
  - Blind coding by coder A (Batch API) and coder B.
- Expected gain: 15 to 30 cells, mostly riner, philippe, glucksmann and lepen. This step has the largest uncertainty: YouTube can still block the download.
- Cost: about 1 to 2 USD Anthropic API, about 1 to 2 USD Vertex. Time: 7 to 12 hours of slow fetching (unattended), plus about 3 hours of processing.
- Before the full run, test 5 videos. If the test gets HTTP 429, skip R3 and record it.

### Step R4. Search every remaining empty cell once

- Input: every cell that is still empty after R1 to R3, for all 12 candidates. First the cells that were never searched (69 today), then a second search on the cells that the first supplement searched with no result (50 today).
- Procedure: the same as the first supplement (deviation 22 and its fixes):
  - One Helium High agent for each candidate folder, with the window from 2022-01-01.
  - A script check: polite fetch, G1 and date.
  - A speaker check.
  - Blind coding by coder A (Batch API) and coder B, then adjudication.
- This removes a limit of the first supplement: there, the chance to be searched was 100 % for lisnard and 29 % for riner. After R4, each empty cell has had at least one search.
- Expected gain: 20 to 35 cells. The first supplement filled 55 of 105 cells, but the remaining cells are harder.
- Cost: about 1 to 2 USD Anthropic API. About 8 to 15 million Gemini tokens. Time: about 3 to 4 hours.
- Timing: run R4 before the Gemini week resets (about 2026-12-22), while the quota routing says "prefer GEMINI".

### Step R5. Integrate as v0.3.4 and review

- Compute the values, write the seed and evidence files, and run all checks (`validate-all`, Python tests, web tests, typecheck, lint, build).
- Do the old/new comparison against v0.3.3: cells, coverage for each candidate, CHES distance (the distance to the expert survey), and the quiz questions that each candidate can answer.
- Build the v0.3.4 audit and the open-data bundle `data/exports/v0.3.4/`. Do not change the v0.3.3 claims data.
- Run an independent review (Opus 5.5 high subagent).
- Record each step in the run record, with inputs, hashes, models, counts, rejects, cost and gate results.
- Time: about 2 hours.

## 4. Totals

| Item | Estimate |
|---|---|
| Cells filled | 50 to 90 (target 400 to 420 of 480) |
| Anthropic API | 3 to 5 USD (58.44 of 100 USD spent so far) |
| Google Cloud (Vertex) | 1 to 2 USD (about 0.53 of 20 USD spent) |
| Gemini quota | 10 to 20 million tokens (40 % of the week left on 2026-12-20 19:00 UTC, reset in about 2 days) |
| Time | about 1 day elapsed; about 8 to 10 hours of active work |

## 5. Rules for this round

- Record deviation 45 with the rules of R1 to R4 before the first step runs.
- Models:
  - coder A: Opus 5.5 medium, Message Batches API;
  - coder B: Gemini Helium High;
  - adjudication: Neon Medium;
  - steps that Sonnet planned: Hydrogen Medium.
- The only Anthropic API calls are coder A batches.
- Do not change a value by hand. Do not change a gate after you see its result.
- Never invent a quote, URL, date or archive link. Report each gap.
- Do not change `data/processed/claims.json` or the veracity files.
- Do not push, tag, deploy or merge. Stop before the release.

## 6. Release order

- v0.3.3 (veracity fixes) and v0.3.4 (positions) are on the same branch.
- Owner decision 2026-12-21: release both together as v0.3.4. The changelog keeps the two entries.
- The release is prepared on the branch: `latest/audit_report.json` and the default in `cd.yml` are v0.3.4.
- No push, tag, merge or deploy before the owner reviews the local app. A push of a `v*` tag starts the deploy workflow.

## 7. What this plan does not solve

- Some candidates may have no public position on some questions. Then the cell stays empty, and this is correct.
- Riner has very few public statements. After R3 and R4 this candidate has 9 of 40 cells (8 after the source check of 2026-12-27), below the ranking rule (20 of 40).
- The quiz has only 40 questions. More questions is a quiz design change for a later version, not part of this round.

## 8. Decision needed

- Approved by the owner on 2026-12-20, with coder A through the API and no R0.
- Release order decided on 2026-12-21 (section 6). Still open: the owner's local review, then the release.
