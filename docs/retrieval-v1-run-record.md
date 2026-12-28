# Retrieval protocol v1 — run record (methods and results)

This file records each step of the run `fe-retrieval-v1-2026-12-19`: the inputs and their hashes,
the model and its settings, the counts, the rejected lines, the cost and the result.
It also records each gate (a stop rule fixed before the run) and each deviation (a change after the lock).
Each deviation has one row in [`retrieval-v1-deviations.md`](./retrieval-v1-deviations.md).
The protocol is [`retrieval-protocol-v1.md`](./retrieval-protocol-v1.md). The plan is
[`plans/retrieval-protocol-v1-plan.md`](./plans/retrieval-protocol-v1-plan.md).

## 0. Conventions

- **Run folder:** `data/runs/retrieval-v1/` (page texts are Git-ignored for copyright).
- **Work folder:** `~/.cache/tandem/french-elections-2026-12-17-2050/` (batch requests, answers, logs). Its path is `$R` below.
- **Hashes:** SHA-256 of the file. The run folder keeps the full hashes in `locks.json`. A short hash is the first 16 characters.
- **Batch:** an Anthropic Message Batch. Settings in `pipeline/src/french_elections/retrieval/batch.py`: effort `medium`, adaptive thinking, `max_tokens` 32,000. The prices are batch prices (Sonnet 5.5: 1 / 5 USD per million input / output tokens; Opus 5.5: 2 / 10). The cost comes from the `usage` fields of each answer.
- **Antigravity run:** one `agy` run through `~/.claude/skills/antigravity-swarm/scripts/agy_swarm.py`, `--no-swarm` unless stated. At most 2 runs at the same time. Gemini runs cost no money; they use the Gemini quota of the plan.
- **Time:** UTC.

## 1. Fixed parameters

| Parameter | Value |
|---|---|
| Run id and seed | `fe-retrieval-v1-2026-12-19` |
| T0 (reference date) | 2026-12-19 00:00 Paris |
| First domain (chosen by the seed) | `health` |
| Cells | 12 candidates × 40 items = 480 |
| `run.json` | Written 14 times on 2026-12-18 (deviations 3 to 16; the 7 writes up to 09:57:56 UTC are listed here). Seed, T0 and first domain never changed. Only script hashes changed. Last write 09:57:56 UTC, hash `ad2d87af6cc66d2f`. Old copies: `$R/run.json.first` to `$R/run.json.seventh`. |

## 2. Steps

### P1 — freeze of the sources (2026-12-18 01:15 to 09:03 UTC)

- **Method:** scripts only (no model). Polite access: `robots.txt`, a pause for each host, no bypass of a wall (HTTP 429, bot check). HTTP/2 since `27a8515`.
- **Output:** `documents.jsonl`, 18,370 rows, hash `807059d779e0258d` (locked). 2,954 rows taken; 2,917 distinct documents (a document can count for several candidates).

| Stream | Meaning | Rows | Taken | Main other codes |
|---|---|---|---|---|
| O | official pages of the candidate | 5,315 | 2,333 | `D_over_limit` (over the take limit) 2,264; `D_type` (wrong type) 437; `A_wall` (behind a wall) 174, all `melenchon2027.fr` |
| P | floor speeches (Assemblée nationale, Sénat) | 667 | 160 | `D_over_limit` 507 |
| W | press articles | 9,224 | 446 | `D_over_limit` 8,722; `D_out_of_window` (outside the date window) 54 |
| V | YouTube videos (≥ 600 s) | 3,164 | 15 | `A_wall` 1,489 (stream closed, deviation 6); `D_out_of_window` 1,304; `D_no_date` 264; `V_no_captions` 68 |

Taken documents for each candidate:

| Candidate | O | P | V | W | Total |
|---|---|---|---|---|---|
| attal | 300 | 40 | 8 | 40 | 388 |
| dupont-aignan | 300 | 0 | 0 | 20 | 320 |
| glucksmann | 145 | 40 | 2 | 40 | 227 |
| lepen | 46 (4 owner-assisted) | 40 | 2 | 40 | 128 |
| lisnard | 300 | 0 | 0 | 40 | 340 |
| melenchon | 265 | 0 | 1 | 40 | 306 |
| philippe | 237 | 0 | 0 | 40 | 277 |
| retailleau | 300 | 40 | 2 | 40 | 382 |
| riner | 15 | 0 | 0 | 34 | 49 |
| roussel | 298 | 0 | 0 | 39 | 337 |
| villepin | 114 | 0 | 0 | 34 | 148 |
| zemmour | 13 | 0 | 0 | 39 | 52 |

- **Gaps:** YouTube refused every caption download (HTTP 429) from 03:21 UTC. The owner chose not to wait: stream V was closed (`close-captions`, `captions_closed.json` hash `518f96350dfebc8e`, deviation 6). A later, separate video run adds the videos. Riner and zemmour have few official pages, so they depend most on videos.

### P2 — guest check of the videos (2026-12-18 ~09:50 UTC)

- **Question:** does the candidate speak as a guest in the video?
- **Input:** the 25 videos with stored captions (37 tasks: a video can count for several candidates). Title, description and the first 300 words of the captions.
- **Model:** Sonnet 5.5, batch `msgbatch_015j2PXFFAeZX8xWNefDZZMg`, requests hash `b0d2a4f5c88c0a41`. 41,781 input and 3,028 output tokens, 0.0569 USD.
- **First try:** batch `msgbatch_01PE9fWHA5hEDPdyAGEmsCsi` (0.0545 USD) gave fake tool calls and no valid line. Fix `7b2ce8a`: each batch request now says that it has no tools.
- **Output:** `guests.jsonl`, 25 decisions, hash `994607b125ba1469` (locked). 11 lines rejected as duplicates: the check keeps one decision for each video, not one for each candidate (known limit; the speaker check P4s then checks each passage).
- **Result:** 15 videos taken (attal 8, glucksmann 2, lepen 2, retailleau 2, melenchon 1).

### P3 — finding the passages

**Channel 1, patterns.** `find-patterns`: 2,524 passages (`passages_pattern.jsonl`, hash `e8d50866a9bff9de`).

**Channel 2, complete reading.** Each reader gets folders of about 60,000 words of masked documents (names replaced) and the 40 items. It writes extracts: mask key, item, exact words. A script keeps a line only if the words are in the masked text (at least 6 words).

| Read | Model | Batch or run | Folders | Input / output tokens | Cost | Extracts kept |
|---|---|---|---|---|---|---|
| Read 1 | Sonnet 5.5, medium | `msgbatch_016qaMi6VEtruxFTiTAQCjHS`, requests `fc3e7874109b1b07` | 71 | 5,371,232 / 109,003 | 5.9162 USD | 1,370 |
| Read 2 | Sonnet 5.5, medium | `msgbatch_01R5Rf35ZMcoKSHWKnM5RDyj`, requests `75ce43ac2669a38c` | 71 | 5,371,232 / 96,042 | 5.8514 USD | 1,910 with read 1 |
| Read 3 | `gemini-4-hydrogen-high` (D50) | Antigravity, `$R/P3/hfull/`, 2 runs at a time, 10:3x to 13:29 UTC | 71 | 13,924,715 Gemini tokens (last run of each folder) | 0 USD | 8,767 with reads 1 and 2 |

**Incident in read 3.** From 11:09 to 11:21 UTC, Antigravity refused the model name (`model gemini-4-hydrogen-high is not recognized`). 27 runs (folders 009 to 035) stopped with no output; folder 034 also gave an empty answer once. A retry driver (`$R/P3/hfull/retry.sh`) ran the 27 folders again from 12:29 UTC. Pass 2 found no missing folder. The answers of the stopped runs were empty, so no partial answer entered the data.

**Check of the reading lines** (`check-reading`, all three reads together, `$R/P3/all3.ans.jsonl`): 8,767 extracts kept (`extracts.jsonl`, hash `312119123189b3ae`). 75 lines rejected (`reading_rejected.jsonl`): 53 `too_short` (fewer than 6 words), 20 `not_exact_copy` (the words are not in the masked text), 2 `unknown_mask_key`.

**Union of the two channels.**

| | Before read 3 | After read 3 |
|---|---|---|
| Passages | 2,562 | 2,557 |
| Pattern only / pattern and reading / reading only | 1,658 / 854 / 50 | 1,125 / 1,311 / 121 |
| (passage, item) pairs | 7,289 | 8,249 |
| Median length / total words | 275 / 1,091,642 | 287 / 1,138,778 |
| Hash | `c85950912f434dbf` | `2c4ce041df478815` |

The number of passages falls because new extracts join near passages into one window. Copies before read 3: `$R/P3/union.before-hydrogen.jsonl`, `$R/P3/extracts.before-hydrogen.jsonl`.

### P3t — recall test (gate)

- **Gate (fixed before the run, protocol section 3.4):** a check reader of another model reads a seeded sample: 5 documents for each candidate (2 O, 2 V, 1 P or W). An extract of the check reader is found if a union passage in the same document, for the same item, covers at least half of its words. Pass: recall ≥ 0.90 in total and no candidate with 5 or more extracts below 0.75. Fail: read all documents again and test on other documents. Second fail: stop and ask the owner.
- **Check reader:** Opus 5.5, medium effort.

| Test | Documents | Batch | Cost | Opus extracts | Found | Recall | Result |
|---|---|---|---|---|---|---|---|
| Test 1 | 40 (`$R/P3/recall-docs.json`) | `msgbatch_01YPYKnBuVoHNqd9nV7oWXTE` | 0.7488 USD | 140 | 113 | 0.807 | fail |
| Test 1 after read 2 | same | — | — | 140 | 114 | 0.814 | fail |
| Test 2 | 38 others (`$R/P3/recall2-docs.json`) | `msgbatch_01XF4Sm5TBUHKrxsEn7XoiyC` | 0.2763 USD | 71 | 59 | 0.831 | fail |
| **Test 2 after read 3 (decides the gate)** | same 38 | — | — | 71 | 69 | **0.972** | **pass** (`recall2_hydrogen.json`, hash `1d4b4e83b9c1b230`) |
| Test 1 after read 3 (published, does not decide) | same 40 | — | — | 140 | 131 | 0.936 | fail: lepen 4 / 6 = 0.67 (`recall1_hydrogen.json`, hash `efd0744544e6fba0`) |

Test 2 after read 3, for each candidate: all 1.00, except villepin 2 / 3 and zemmour 0 / 1 (both below 5 extracts, so the candidate rule does not apply). Test 1 after read 3: attal 0.79, dupont-aignan 0.88, lepen 0.67, villepin 0.83, the others 0.98 to 1.00. The full read 3 finds fewer test-1 extracts (131) than the 5 Hydrogen test runs (137): the reader does not give the same answer twice.

Weak candidates in test 1: lepen 0.33 (6 extracts), villepin 0.50, dupont-aignan 0.65, attal 0.71.

**Diagnosis.** Each of the 28 missed extracts (6 to 48 words) is inside a long union passage (117 to 3,657 words) that has other items. So the Sonnet readers did not extract that sentence for that item: these are real misses.

**Owner decision (2026-12-18 ~10:30 UTC).** Test of Gemini Hydrogen High on the 5 folders of test 1 (5 Antigravity runs, 690,400 Gemini tokens, no money), scored with the same rule:

| Reader on test 1 | Found / 140 | Recall |
|---|---|---|
| Sonnet extracts alone (reads 1 and 2) | 37 | 0.26 |
| Union (patterns + Sonnet) | 114 | 0.81 |
| Hydrogen High alone | 132 | 0.94 |
| Union + Hydrogen High | 137 | 0.98 |

The owner chose Hydrogen High for the complete reading, always (D50, deviation 7). Test 1 chose the reader, so only test 2 decides the gate.

**Challenge of the check reader.** Neon High read 2 of the 5 test-1 folders (`recall-001`, `recall-002`, the first two by name; 18 documents; 398,383 Gemini tokens). Same task and same rule, each pair of readers:

| Reader | Extracts | Median length | Finds the extracts of Opus |
|---|---|---|---|
| Opus 5.5 (check reader) | 54 | 16 words | — |
| Neon High | 221 | 52 words | 53 / 54 |
| Hydrogen High | 198 | 38 words | 52 / 54 |
| Sonnet 5.5 (2 reads) | 37 | 15 words | 21 / 54 |

Opus finds only 18 of the 221 Neon extracts (77 with any overlap). So the Opus reference is narrow, and recall against it is higher than the true recall of every reader. The precision of the Gemini readers is not measured; the screening (P4a) judges each passage. The owner kept Opus as the only reference of the gate (2026-12-18). Script: `$R/P3/neon/score.py`.

### P4s — speaker check

- **Question:** is the candidate the speaker of the passage (streams V and W)?
- **Batch 1:** Sonnet 5.5, `msgbatch_01Vf1jkULGDdcyrtew5f1b7v`, 318 tasks, 0.4856 USD. 78 tasks missing in the answers, 5 bad proofs, 2 unknown passages.
- **Repeat:** `speaker-batches --only` (`fb9b7df`), `msgbatch_011bG8av2j6Wah1GNsoYtCSt`, 78 tasks, 0.1265 USD.
- **After read 3:** 525 passages of streams V and W have no duplicate; 422 have an answer from batch 1 or the repeat. The 103 others (new windows) went to batch `speaker2`: `msgbatch_01DanPBASP3Aj8XBEagLenjp`, requests hash `516922ca03a91610`, 158,940 / 20,945 tokens, 0.2637 USD. 101 of 103 got a line.
- **Check 2:** `check-speakers` on the four answer files together. 2 tasks had no line, and the first batch had 5 bad proofs. The lock of `speakers.jsonl` was removed (copy in `$R/P4/second-check/`), and the 7 tasks went to batch `speaker3`: `msgbatch_012oZ9K9F9Ng6DqN8z7XQ2Wv` (requests hash `b0c30151c6f1de20`), 9,487 / 627 tokens, 0.0126 USD.
- **Note:** the 5 bad-proof tasks already had a valid line from the repeat (`spk1`). The check keeps the first valid line of each passage, so the 5 new lines are rejected as `duplicate`. One of them disagrees: `p-bc3a2aa1d5a20d44` has `OK` in the repeat and `R1_not_candidate` in `speaker3`. The kept line is `OK`. So the speaker check is not fully stable between two runs of the same model.
- **Output:** `speakers.jsonl`, 2,385 lines, hash `4a514d1b624a1671` (locked): 2,032 lines of the script (streams O and P) and 353 lines of Sonnet. Levels: S1 300, S2 814, S3 813, none 458. Rejected lines (`speakers.rejected.jsonl`): 71 `unknown_passage` (old windows before read 3), 5 `bad_proof`, 5 `duplicate`.

### Dedupe

`dedupe` writes `passages.jsonl`: 2,557 passages, hash `87cf0530d57aaaad` (locked).

### P4a — screening, wave 1

- **Rule (protocol 4.4):** screen the first 24 passages of each cell. Screen the next 24 if a core clause has no statement from the 12 months before T0. Stop at 72 or when no passage is left.
- **Model:** Sonnet 5.5, medium effort, Batch API. Masked passages, batches of up to 160 passages of one domain, 12 candidates mixed in seeded order.

| Batch | Batch id | Pairs | Tasks | Requests | Input / output tokens | Cost | Note |
|---|---|---|---|---|---|---|---|
| `screen1` | `msgbatch_01TrxfFVTrybqaUbWYQAs1Ms` | 5,649 | 3,572 | 27 | 6,469,039 / 527,203 | 9.1051 USD | 5 requests stopped at `max_tokens`: 678 pairs without a line |
| `screen1r` | `msgbatch_012Uuaqqpatp1qFDHRjt4Xtc` | 678 | 429 | 6 | 782,714 / 83,119 | 1.1983 USD | 1 request stopped at `max_tokens` |
| `screen1s` | `msgbatch_01TeCxoUE6RMgw6K7dPe56zp` | 147 | 100 | 8 | 277,282 / 12,891 | 0.3417 USD | — |
| `screen1t` | `msgbatch_01UqeUdNH1EKE1iivzUPbQnN` | 3 | 3 | 2 | 33,410 / 302 | 0.0349 USD | — |

Before each lock, a dry run of the check (`dry_screen.py`, scratch output only) listed the pairs without a valid line. Deviation 9 gives the repeat rule.

- **Output:** `screening_w1.jsonl`, 5,647 lines, hash `2c099cb642b1b5cf` (locked). 2 pairs have no line (deviation 9).
- **Rejected lines (52):** 37 `extract_not_exact` (the extract is not in the masked passage), 10 `ok_needs_extract_and_clause`, 3 `unknown_passage_or_item`, 2 `missing`.
- **Codes:**

| Code | Meaning | Lines |
|---|---|---|
| `OK` | an own statement of the candidate on one or more clauses | 1,155 |
| `R2_off_clause` | no position on a clause of the item (for example, criticism of a government) | 2,996 |
| `R5_paraphrase` | a paraphrase by a journalist | 706 |
| `R3_context` | the context is too short to understand the direction | 590 |
| `R1_not_candidate` | a question or summary by the host, or the words of another person | 96 |
| `R6_not_own_position` | irony, joke, or a report of the opinion of another person | 41 |
| `R4_speaker_unclear` | the speaker is unclear | 32 |
| `R7_past_only` | a past action without a present position (kept as history) | 31 |

### P4a — screening, waves 2 and 3 (round 1)

- **Code fix before wave 2:** `a03d769` (deviation 8). `run.json` 9th file, lock time 2026-12-18 13:51:16 UTC.

| Wave | Batch ids | Pairs | Input / output tokens | Cost | Valid lines | OK |
|---|---|---|---|---|---|---|
| 2 (`screen2`) | `msgbatch_012hL56ffhrqV7m5FEDb8vHe` | 378 | 631,209 / 28,519 | 0.7738 USD | 378 | 61 |
| 3 (`screen3`, repeat `screen3r`) | `msgbatch_011DbXeQc1wmeqBLRr4HqEzQ`, `msgbatch_01RHP4FbpwK4FPb812u9dKsH` | 90 | 146,562 / 7,266 | 0.1829 USD | 90 | 18 |
| 4 | — | 0 | — | — | — | — |

`merge-screening`: `screening.jsonl`, 6,115 lines, hash `b3fd48991c97820c`.

### P4b — second screening (round 1): gate failed

- **Gate (protocol 4.4, point 6):** two lines disagree if one is `OK` and the other is not. If the disagreement is above 5 % with at least 5 cases, in total, in a domain or for a candidate, screen this domain again for all 12 candidates with a corrected instruction.
- **Pairs (4.4, point 5):** a seeded 10 % of the accepted and of the rejected lines, and all rejected lines of the cells without a statement: 1,406 pairs (124 first `OK`, 1,282 first rejected).
- **Model:** Sonnet 5.5, medium effort (plan, staffing row P4b). It does not see the first result.
- **Batches:** `msgbatch_01VERg7zQAqHXi6zZ62CCHNA` (11 requests, 2,260,820 / 168,901 tokens, 3.1053 USD; 1 request stopped at `max_tokens`) and the repeat `msgbatch_01Y2ZYogYgphsV8vAwQb1UWc` (18 pairs, 0.0601 USD). `screening_2.jsonl`: 1,406 lines, hash `e48898a2097bcc57`.
- **Result:** 99 of 1,406 cases disagree: **7.04 %, fail**. Flagged: total; 6 domains (budget_debt, education, energy_climate, europe_foreign, immigration, security_justice); 9 candidates (attal, dupont-aignan, glucksmann, lepen, lisnard, melenchon, retailleau, roussel, zemmour). Highest: melenchon 12.1 %.

**Diagnosis.**

| Stream | Disagreements / cases | Rate |
|---|---|---|
| O (official pages of the candidate) | 91 / 1,154 | 7.9 % |
| P (floor speeches) | 3 / 76 | 3.9 % |
| V (videos) | 2 / 54 | 3.7 % |
| W (press) | 3 / 122 | 2.5 % |

Most changes of code: `R3_context`→`OK` 28, `R2_off_clause`→`OK` 30, `OK`→`R2_off_clause` 18, `R5_paraphrase`→`OK` 10, `OK`→`R3_context` 8. In a seeded sample of 14 disagreements, the typical case is a short programme line with a clear direction ("Baisse de la majorité pénale à 16 ans", "la primauté du droit Français sur le droit européen", "Un plan de 150 Mds€ d'économies"). The instruction defined `OK` by quoted words, so a screener could not decide if a programme line is the candidate's own words. The second type is a proposal that conflicts with the clause ("réautoriserons les importations de gaz russe" for a clause to leave fossil fuels), coded `R2_off_clause` by one screener.

**Action (deviation 10).** Corrected instruction `ebe4dc9`: 5 rules for the difficult cases (own texts without quotation marks, short lines with a direction, `R3`, positions against a clause, `R5`). The two examples in the rules come from the disagreement sample. `run.json` 10th file, lock time 2026-12-18 14:08:50 UTC (only the hash of `batches.py` and of the screener instruction changed). The round-1 files and their hashes are kept in `data/runs/retrieval-v1/round1/` (`round1/locks.json`). Round 2 screens all 8 domains again, with waves 1 to 3 and a new second screening (driver `$R/P4a/round2.sh`, log `$R/P4r2/round2.log`).

### P4a and P4b — round 2 (corrected instruction): gate failed again

Driver `$R/P4a/round2.sh`, 14:09 to 14:36 UTC, log `$R/P4r2/round2.log`. Sonnet 5.5, medium effort, the corrected instruction of `ebe4dc9`.

| Step | Batch ids (first, then repeats) | Pairs | Cost | Valid lines | File, hash |
|---|---|---|---|---|---|
| Wave 1 | `msgbatch_01VjdhtcnE3T7EUzZix1AnLv`, `…01YQ2mRb7Ldyx8zN6tN2bJtx`, `…01Ube9KWJhYrjQjRvmLZT6LK`, `…017hNwM6q7w15uh5eQXQZi9R` | 5,649 | 9.3181 USD | 5,648 (1 without a line after 3 repeats) | `screening_w1.jsonl`, `077fe341bf60ff27` |
| Wave 2 | `msgbatch_01U7B2KUoZFLftf6XFu4etpg`, `…013DxrfBczhVute9zDqKNfPh` | 239 | 0.5255 USD | 239 | `screening_w2.jsonl`, `24e573827265b41a` |
| Wave 3 | `msgbatch_01VtVjHJmBaH5FKLongxU1Ym` | 71 | 0.1470 USD | 71 | `screening_w3.jsonl`, `11ac45aaca7e0564` |
| Merge | — | — | — | 5,958 | `screening.jsonl`, `fb6b124b4629187c` |
| Second screening | `msgbatch_01KWGR2kdoDYpaiJKRmPt15P`, `…01JHx75tt6ovvWSNKBTLRrrb`, `…011SaMqe27qBKv9VRkMmQvb9` | 1,154 | 2.4434 USD | 1,154 | `screening_2.jsonl`, `bbbc9d33201f6623` |

Codes of round 2: `OK` 1,608 (27.0 %, round 1: 20.2 %), `R2_off_clause` 3,010, `R5_paraphrase` 751, `R3_context` 382, `R1_not_candidate` 128, `R6_not_own_position` 34, `R4_speaker_unclear` 27, `R7_past_only` 18.

**Result:** 81 of 1,154 cases disagree: **7.02 %, fail**. Flagged: total; 5 domains (budget_debt 12.3 %, economy_tax 5.5 %, education 8.8 %, europe_foreign 9.9 %, immigration 11.4 %); 8 candidates (highest melenchon 12.6 %, glucksmann 12.4 %, dupont-aignan 9.7 %). Below 5 %: energy_climate, health, security_justice; philippe, riner, villepin, zemmour.

| Stream | Round 1 | Round 2 |
|---|---|---|
| O (official pages) | 91 / 1,154 = 7.9 % | 78 / 932 = 8.4 % |
| P (floor speeches) | 3 / 76 = 3.9 % | 1 / 72 = 1.4 % |
| V (videos) | 2 / 54 = 3.7 % | 1 / 38 = 2.6 % |
| W (press) | 3 / 122 = 2.5 % | 1 / 112 = 0.9 % |

The correction removed most `R3_context` disagreements (`R3`→`OK` 28 → 11). The rest is now symmetric `R2_off_clause` against `OK` (26 and 26): whether a text of a candidate's own page takes a position on a clause. The direction of the change is also balanced (46 cases the second screener accepts, 35 the first). So the remaining disagreement is noise of the relevance judgment on official pages, not a one-sided bias. The protocol has no rule for a second failure: the run stops here for an owner decision (2026-12-18 14:40 UTC).

### P4b — full second screening of stream O and tie-break (deviation 12)

- **Code:** `b302626` (`full-second-pairs`, `tiebreak-pairs`, `resolve-screening`, `check-screening --name`). `run.json` 11th file, lock time 2026-12-18 14:40:58 UTC.
- **Full second screening:** every stream-O pair of `screening.jsonl` without a second line: 4,057 pairs, 2,698 tasks, 20 folders (`$R/P4g/ws`). Antigravity swarm, lead `gemini-4-neon-medium`, 20 workers `gemini-4-hydrogen-medium` (one for each folder), a verifier for completeness only. Conversation `509bd8fc-4dc7-4a72-b6f5-ee9da672cd05`, 517 s, 92,022 tokens counted for the lead (the worker tokens are not in the event log). No input file changed (`git status` of the workspace). 35 extracts were not exact; one Hydrogen Medium agent screened these 35 pairs again (4 folders, 173 s, 197,172 tokens).
- **Output:** `screening_2_full.jsonl`, 4,057 lines, hash `c56a863885f832a7` (locked). 35 lines rejected (`extract_not_exact`, first try).

| Second line | Stream | Disagree / cases (`OK` against not) | Rate |
|---|---|---|---|
| `screening_2.jsonl` (Sonnet, sample) | O | 78 / 932 | 8.4 % |
| `screening_2.jsonl` | P, V, W | 3 / 222 | 1.4 % |
| `screening_2_full.jsonl` (Hydrogen Medium) | O | 671 / 4,057 | 16.5 % |

Most changes of code between the first screener (Sonnet) and Hydrogen Medium: `OK`→`R2_off_clause` 232, `R2_off_clause`→`OK` 207, `OK`→`R1_not_candidate` 102, `R3_context`→`OK` 91, `OK`→`R5_paraphrase` 66. Two different models disagree twice as often as two runs of Sonnet.

- **Tie-break:** 752 pairs (all pairs with two lines that disagree), 620 tasks, 8 folders (`$R/P4g/tie`). Swarm, lead and 8 workers `gemini-4-neon-medium` (a Hydrogen worker would judge its own disagreement). Conversation `2b9edf2c-a22e-47d9-800e-7a26727ec404`, 522 s, 79,365 lead tokens. No input file changed. All 752 lines valid at the first try. `screening_3.jsonl`, hash `28665ad8f95b787e` (locked).
- **Resolution** (`resolve-screening`): `screening_resolved.jsonl`, 5,958 lines, hash `141947ca7b366601` (locked); report `screening_resolution.json`. 5,211 pairs have two lines; 752 disagree (14.4 %); the third screener agrees with the second line in 464 cases and with the first in 288. No pair lacks a third line. Lines kept by screener: Sonnet 5,535, Hydrogen Medium 423. `OK` lines: 1,608 before, 1,630 after.
- **Status of the screening gate:** the sample gate of protocol 4.4.6 failed twice (7.04 %, 7.02 %). After deviation 12, every stream-O pair and the 10 % sample of the other streams have two independent lines, and every disagreement has a third. The remaining error is the error of a majority of three, which this run does not measure.

### P5 — live queries

- `live-queries` on the resolved screening: 289 weak cells (a core clause without a statement, or only statements older than 12 months), 867 queries (`live_queries.json`, hash `ce9c5ba04247552b`, locked). L1 for each candidate: riner 37, zemmour 33, philippe 32, roussel 30, lepen 27, attal 24, dupont-aignan 24, glucksmann 24, lisnard 20, villepin 20, retailleau 12, melenchon 6.
- **Live searcher** (deviation 11, owner choice): 578 requests (L1 and L2), `$R/P5/live.req.jsonl`, hash `3861f8165d095193`. Sonnet 5.5, medium effort, tool `web_search_20250305`, `max_uses` 1, `allowed_domains` = the hosts of the query. Batch `msgbatch_011zQg68NEjuy8cHcBikvhxx`, sent 15:03 UTC, ended about 17:00 UTC.
- **Result:** 578 of 578 requests succeeded; 0 problems; 0 queries changed by the model. 8,185,416 input and 45,552 output tokens, 578 searches, 14.1932 USD. Results per query: 10 URLs for 537 queries, 5 to 9 URLs for the 41 others. 5,634 URLs in total for the 289 cells (`$R/P5/out/live_urls.json`).
- **Check** (`check-live-queries`): 578 lines kept, `queries_search.jsonl` locked (sha256 `61dbd60befe9bc3f`). 289 lines rejected as `missing`: these are the L3 queries (YouTube), not run because stream V is closed (deviation 6).
- **Fetch** (`freeze-live`): 17:05 to about 18:40 UTC. It opens the first 5 results of each query that are not in the list of documents (protocol 3.3). 1,852 pages opened; 711 taken (`OK`). Dropped: 825 out of the date window (`D_out_of_window`), 103 fetch errors (`A_error`), 73 without a date (`D_no_date`), 68 gone (`A_gone`), 66 refused by robots.txt (`A_robots`), 4 wrong type (`D_type`), 2 walls (`A_wall`). `documents_live.jsonl` locked (`76e13bc0e3ed`). Taken by candidate: attal 47, dupont-aignan 111, glucksmann 57, lepen 58, lisnard 88, melenchon 29, philippe 67, retailleau 30, riner 43, roussel 63, villepin 47, zemmour 71. The 711 rows hold 627 different pages: 84 pages came from two queries (the frozen corpus has the same case: 2,954 taken rows, 2,917 pages).

### Live branch (deviation 13)

- `live-branch`: `live/` with a copy of `run.json`, `live/documents.jsonl` (711 rows, locked `840179ec27cd`) and the texts.
- `find-patterns`: 1,176 pattern passages (1,064 different passage ids; the doubles come from the 84 repeated pages, as in the frozen corpus).
- `read-batches`: stopped by the clean check (a link with a space after `https://`). Fix and new `run.json`: deviation 15. Then 36 folders, 627 documents (`$R/PL/ws`).
- **Read** with `gemini-4-hydrogen-high` (D50, the complete reader), one agent for each folder, 2 at a time (`$R/agy_folders.sh`), about 18:45 to 19:55 UTC. 36 of 36 folders in the first pass; 7,157,595 Gemini tokens (sum of the 36 reports). Two runs (read-002, read-009) report a blocked `rg` command; their output is complete and no other file changed (`git status` of the workspace).
- `check-reading`: 4,712 extracts kept (`live/extracts.jsonl`), 0 rejected.
- `union`: 1,113 passages; pattern and reading 667, pattern only 412, reading only 34; 4,492 (passage, item) pairs.
- **Speaker check:** the first `check-speakers` gave 0 lines, because the code had no rule for stream L (deviation 16). After the fix: 376 tasks from L2 pages in 4 folders (`$R/PL/spk`), `gemini-4-hydrogen-medium`, one agent for each folder, 19:56 to 20:04 UTC, 829,466 Gemini tokens. 376 of 376 lines, 0 rejected. `live/speakers.jsonl` (locked): 1,028 lines, one for each passage id. Script (L1): S3 317, S2 266, none 69 (64 `R1_not_candidate`, 5 `R4_speaker_unclear`). Hydrogen Medium (L2): S1 102, none 274 (`R1_not_candidate`). As in the frozen corpus, no second checker repeats the rejections (protocol 4.4, point 1); this gap is the same for both.
- `dedupe`: `live/passages.jsonl`, 1,113 rows (1,028 passage ids; the frozen corpus has the same kind of repeated rows: 2,557 rows, 2,385 ids), locked `ee7ce663300e`.
- **Screening wave 1:** `screen-pairs --cells live_queries.json` keeps 2,068 (passage, item) pairs of the 289 weak cells; `screen-batches`: 14 folders, 1,455 tasks (`$R/PL/scr/w1`). Swarm with a `gemini-4-neon-medium` lead and `gemini-4-hydrogen-medium` workers (model rule of deviation 12), brief `$R/PL/scr/BRIEF_w1.md` (the brief of the full second screening, with the folder list changed). Conversation `dca49c93-0e85-45c5-82b6-407752225099`, 591 s, 244,897 lead tokens; 2,068 lines; no input file changed. Dry check: 8 extracts not exact; the 8 pairs went to one Hydrogen Medium agent (`$R/PL/scr/w1r`), all 8 valid. `live/screening_w1.jsonl` (locked): 2,068 lines; OK 345, R2_off_clause 1,064, R1_not_candidate 530, R5_paraphrase 72, R4_speaker_unclear 45, R3_context 5, R7_past_only 4, R6_not_own_position 3.
- **Wave 2:** 29 pairs, 5 folders, one Hydrogen Medium agent each; 0 rejected. `live/screening_w2.jsonl` (locked): OK 5, R2 20, R1 4. **Wave 3:** 0 pairs.
- `merge-screening`: `live/screening.jsonl`, 2,097 lines, locked `614d6eb3c361`.
- **Second screening** (protocol 4.4, point 5: 10 % of accepted and 10 % of rejected lines, and all rejected lines of cells without an accepted line): 876 pairs, 8 folders, 706 tasks (`$R/PL/scr/s2`). Swarm, Neon Medium lead and Hydrogen Medium workers, brief `$R/PL/scr/BRIEF_s2.md`. About 20:19 to 20:23 UTC (first written as "started 20:21"), conversation `bd64f056-6083-487f-b191-cddd46ccb736`, 216 s, 72,619 lead tokens. 876 of 876 lines valid; `live/screening_2.jsonl` locked. The first and the second screener are the same model, as in the frozen corpus (two independent Sonnet runs there).
- **Gate** (`screening-disagreement`): total 18 of 876 (2.05 %); flagged: domain europe_foreign 9.21 % (7 of 76), zemmour 7.48 % (8 of 107), lisnard 5.66 % (3 of 53). Gate failed: deviation 17.
- **Full second screening** (deviation 17): 1,221 pairs, 9 folders, 939 tasks (`$R/PL/scr/full`), same swarm set-up, brief `$R/PL/scr/BRIEF_full.md`. 20:23 to 20:30 UTC, conversation `5795ba6c-9762-4d72-b338-fa53964da6d7`, 417 s, 82,799 lead tokens. 1,221 of 1,221 lines valid; `live/screening_2_full.jsonl` locked. All 2,097 live pairs now have two lines; they disagree (`OK` against not) on 124 (5.91 %; stream O of the frozen corpus: 16.5 %).
- **Tie-break:** 124 pairs, 8 folders, 103 tasks (`$R/PL/scr/tie`), swarm with lead and workers `gemini-4-neon-medium`, brief `$R/PL/scr/TIE_BRIEF.md` (the brief of the main tie-break, same folder names). 20:31 to 20:35 UTC, conversation `956f3146-4bcc-4f22-97b9-6e30a3d07b83`, 252 s, 84,465 lead tokens. 124 of 124 lines valid; `live/screening_3.jsonl` locked.
- **Resolution:** `live/screening_resolved.jsonl`, 2,097 lines, locked `7296146cacd7`. The third screener agrees with the second line in 57 cases and with the first in 67. `OK` lines: 350 before (waves 1 and 2), 379 after. R2_off_clause 1,061, R1_not_candidate 526.
- **Preview, no data step:** `select` and `gates` ran on a copy of the run folder in the scratch folder, to time P6. `select` gave 852 of 1,704 statements before the gates. The `gates` preview was stopped before its end, so that only one fetcher calls each host.


### P6 — selection, gates and video check

- **Gates** (`gates`, from `pipeline/`): 20:35 to 22:00 UTC. The gates are G1 (exact copy), G2 and G3 (captions, video only), G4 (speaker level S1, S2 or S3 with proof), G5 (the URL answers, or an archive copy), G6 (Wayback copy), G7 (date in the window) and G9 (identity mask). The network gates (G5, G6, the Wayback part of G7) run only after the other gates pass. A statement that fails is replaced by the next one of its clause (protocol 4.5).
- 2,088 statements (main and live) in `selection.jsonl` (locked `59caab2d8755`): 920 selected (top2 875, oldest 45); not selected 894; failed G4 224 rows; failed G1 50 rows. 1,003 statements checked, 5,684 rows in `gates.jsonl` (locked `4d8b78fe5cc6`).
- Results by gate: G1 958 pass, 45 fail; G4 820 pass, 183 fail; G7 and G9 1,003 pass; G2 and G3 61 pass; G5 775 pass; G6 539 pass, 236 "no archive copy" (G6 alone does not reject: G5 passed for all 775).
- **G4 failures are the speaker check at work, not a fault.** By source: lafrancehumaniste.fr 89 (owner decision of 2026-12-17: La France humaniste texts are S3 only from the candidacy date, 2026-11-20), live L1 39, video 39, live L2 11, other 5.
- **G1 failures: a known limit.** 34 of the 45 failures are a plain copy of the stored text. They fail the word-boundary rule because the text extraction glued two page blocks together (example: "5 ansAucune hausse d'impôts"). 27 of the 45 are on attalpresident.fr. The gate was not changed after the run. Effect: 2 cells lost their only statement (attal|q-deep-07, zemmour|q-deep-11); the other failures were replaced by the next statement.
- Cells: 337 cells have at least one statement; 320 have a selected statement after the gates. The 17 cells without one: 13 by G4 only, 2 by G1 only, 2 by G4 and G1.
- **Video check G11** (D37: `gemini-3.8-flash` on Vertex AI, project `french-elections-video`, global endpoint, checks each published clip from t0−15 s to t1+15 s for words and speaker). `video-tasks`: 22 clips (`video_tasks.jsonl`, locked `8053e7a630b6`). `video-ask --limit-usd 20 --yes`: 22:01:52 to 22:07:48 UTC, 22 of 22 answers (HTTP 200), cost count 0.3997 USD. `video-check`: `video_checks.jsonl` (locked `ee8426700d9e`): 13 verified; 9 not verified (8 speaker: the clip shows another speaker, for example Édouard Philippe for a Retailleau quote; 1 misquote). The 9 statements are dropped from the packets. 6 verified clips have the speaker "unknown" (no name on screen); the judge accepts them on the words.
- `packets`: 318 masked packets in `packets/`, 762 statements in `packet_index.jsonl` (locked `22fe40b966f0`).

### P7 — coding (deviation 14 staffing)

- `coder-batches --coder A` and `--coder B`: 7 folders each, 318 packets, 1,957 lines expected (one line for each statement and clause). Old values for the comparison: `$R/P7/old_values.json` (480 cells from `data/seeds/candidate_stances_seed.json` at `e5fb8e9`; 418 values, 62 null; sha256 `f3d0049c056f3b7f`).
- **Coder A** (`claude-opus-5-5`, effort medium, Message Batches API):
  - Batch `msgbatch_0175D9muPFu9eQCYWbZ7KqDi`, 22:08:47 to 22:11:55 UTC: 7 of 7 succeeded, 157,793 input and 136,421 output tokens, 1.6798 USD. 18 lines were missing (folder 002: 6, folder 003: 12).
  - Re-run of folders 002 and 003, batch `msgbatch_01CcCVMdFeqaQc2MZz3e3oX8` (ends 22:16:49 UTC): 53,087 input and 40,604 output tokens, 0.5122 USD. Folder 002 is complete (314 of 314) and replaces the first answer. Folder 003 is again incomplete (259 of 315). On the 256 lines that both runs of folder 003 share, the code is the same in 240 (93.8 %).
  - Folder 003 keeps the first run (303 of 315). 3 missing lines come from the re-run. The 2 packets with the last 9 missing lines went alone in batch `msgbatch_01PjSRomUH9q1vCBEaZNsWmr` (1,320 input, 1,072 output tokens, 0.0134 USD): 9 of 9 lines.
  - Format repair (`$R/P7/fill_null_reason.py`): the instruction asks a reason only for a code that is not `null`. Coder A left out the reason, or wrote `null`, on 1,107 `null` lines. The script sets `"reason": ""` on those lines only. No code changes.
  - `coding_a.jsonl` locked `39b9b581a9a4`, name `coder-a:claude-opus-5-5:medium`.
- **Coder B** (`gemini-helium-high`, one Antigravity agent for each folder, 2 at a time, `$R/agy_folders.sh` with a new kind `code` that writes `codes.jsonl`): 22:09:15 to 22:17:46 UTC, 7 of 7 folders in the first pass, each with the expected number of lines; 831,962 Gemini tokens (sum of the 7 reports); the workspace shows no other changed file. The same format script filled 0 lines. `coding_b.jsonl` locked `9200c352d405`, name `coder-b:gemini-helium-high`. No pre-test of Helium (owner, 2026-12-18).
- **Agreement gate** (`agreement`; stop if alpha or kappa is below 0.67): alpha 0.9726, kappa 0.8268, AC1 0.9864, raw agreement 0.9874 on 318 cells; 304 cells with a value from both coders; 0 cells with opposite signs; mean difference A − B −0.0197. Gate: go.

### P8 — adjudication, values, evidence, replay and reports

- `adjudication-batch`: 94 cases (clauses where the two coders differ, and contradictions). Adjudicator `gemini-4-neon-medium` (deviation 14), one Antigravity agent, workspace `$R/P8/ws` (git). 22:18:47 to 22:24:35 UTC, 345 s, 165,885 Gemini tokens; 94 of 94 lines; the workspace shows no other changed file. `check-adjudication --adjudicator gemini-4-neon-medium`: `adjudication.jsonl` locked `f6629c8d34d4`.
- `values` (480 cells): 306 with a value; 174 `null`: `null_access` 102, `null_searched` 67, `null_off_clause` 5. Protocol table 6.5: `null_searched` = the full procedure ran and no statement qualified; `null_access` = more than half of the candidate's documents in one stream failed for technical reasons; `null_off_clause` = statements exist but none speaks about a core clause.
- `null_access` comes only from stream V (video). The video stream was closed early (deviation 6) and the captions not fetched have the code `A_wall`. More than half of the videos have `A_wall` for 7 candidates: glucksmann 151 of 219, lepen 246 of 444, lisnard 219 of 274, melenchon 191 of 329, philippe 128 of 239, retailleau 208 of 336, riner 64 of 70. The label `null_access` changes no value; it says why a cell is empty.
- Values by candidate (value / null): attal 26/14, dupont-aignan 30/10, glucksmann 25/15, lepen 23/17, lisnard 34/6, melenchon 40/0, philippe 19/21, retailleau 31/9, riner 6/34, roussel 24/16, villepin 24/16, zemmour 24/16.
- `evidence`: `evidence.json` locked `b80926602347` (480 cells). `replay` (computes `evidence.json` twice from the locked files; exit 1 if the bytes differ): exit 0, same SHA-256.
- `reports --old $R/P7/old_values.json`: `comparison.jsonl` (sha256 `8a3a100f7d8a`), `owner_list.json` (58 masked cells, `05c2e8e4a2c2`), `bias.json` (`15eab07b367d`).
- **Old/new comparison** (480 cells, protocol 6.7): same 211; half point 111; sign change 40; value to `null` 115 (`null_access` 65, `null_searched` 46, `null_off_clause` 4); `null` to value 3. Sign changes by candidate: villepin 11, attal 5, retailleau 5, lisnard 4, philippe 4, dupont-aignan 3, zemmour 3, glucksmann 2, roussel 2, lepen 1, melenchon 0, riner 0.
- **Effort by candidate** (documents / passages / screened pairs / statements): attal 435/1,103/750/156; dupont-aignan 431/1,774/1,125/391; glucksmann 284/669/355/96; lepen 186/981/567/133; lisnard 428/1,595/962/143; melenchon 335/2,155/1,075/404; philippe 344/673/551/49; retailleau 412/1,044/713/218; riner 92/149/123/8; roussel 400/820/597/134; villepin 195/944/721/153; zemmour 123/746/516/124.
- Statements from campaign sites only (S2, no S1): 144 of 306 valued cells (47.1 %).
- **Agreement by group** (protocol 6.6, point 6; plan risk row "Kappa can fail by prevalence": the gate does not change, a failure stops and goes to the owner). Below 0.67: domain budget_debt (kappa 0.656, alpha 0.941, AC1 0.975, raw 0.977, 43 cells) and domain energy_climate (kappa −0.027, alpha 0.974, AC1 0.945, raw 0.947, 38 cells); candidates attal (kappa 0.649), lisnard (0.000) and retailleau (−0.032), each with alpha above 0.97 and raw agreement above 0.93. Warning band (0.67 to 0.80): domain health (kappa 0.780). In each case almost all cells have a value from both coders, so 1 or 2 "value against `null`" cells move kappa a lot. P9 waited for the owner (decisions below).

### Owner decisions after P8 (2026-12-18, about 22:25 UTC)

- Agreement by domain: accept the codes; publish kappa, alpha, AC1 and raw agreement (deviation 19).
- Owner list (58 cells): "skip them for now"; the cells stay open and are marked in `stance_evidence.json` (deviation 20).
- Part B Q4, Q5, Q6 run as Opus Claude Code subagents (deviation 21).

### P9 — integration as v0.3.1

- New command `fe-pipeline stance-release write` (`pipeline/src/french_elections/stance_release.py`, commit `b49996e`, 17 tests). It reads the locked `evidence.json`, writes `data/seeds/candidate_stances_seed.json` and `data/seeds/stance_evidence.json`, and changes no value. Rationales are fixed texts from the value reason and the date and level of the quote. Quotes get French micro-typography (spaces only). The module is outside `retrieval/`, so the replay hashes stay the same (`replay` exit 0 after the change).
- Check of the method: on the old seed, the module gives back the v0.3.0 coordinate preview, the CHES summary and the item variances exactly (test).
- Result (commit `e5c7131`): 306 values, 174 `null`, 170 different source URLs, 58 cells marked "owner review open". The seed layout is the same as before (indent 2, UTF-8).
- Compass: for the 9 candidates with a CHES benchmark, the mean distance to CHES falls from 0.3225 to 0.1989; Pearson r economic 0.943 (was 0.965), GAL-TAN 0.982 (was 0.962).
- Spread of the values: ±1 falls from 252 to 105 cells and ±0.5 rises from 142 to 188 cells; `null` rises from 62 to 174.
- Method texts: branch `tandem/retrieval-a-P9T` merged (`b1d255c`).
- Checks: Python 881 passed, 5 failed: `test_repo_and_data_paths` (worktree folder name, known); `test_validate_all_real_data_tree_passes` and `test_real_40_40_seed_deepen_variance_ordering_and_live_l1_updates` (3 deepen items below the variance rule 0.15: q-deep-14 0.000, q-deep-16 0.035, q-deep-23 0.102); `test_each_documented_candidate_is_first_on_own_answers` and the web test of the same rule (Philippe has 19 of 40 values, below the ranking rule of half the items, so he is not ranked); `test_shared_parity_fixture_is_current` (the fixture follows the seed). Ruff clean. Web: typecheck and lint pass, build passes (`web/node_modules` is a link to the main checkout, same lock file).
- Owner decision on the failed checks: ship, and run the supplement search (deviation 22).

### Supplement search (deviation 22)

- Sample: 105 cells (at most 10 `null` cells for each candidate; melenchon has none; lisnard 6, retailleau 9). It reaches q-deep-14 for 10 candidates, q-deep-23 for 3 and q-core-15 for 2. Tools: `pipeline/src/french_elections/stance_supplement.py` (commit `841a23f`, 6 tests); runner `$R/SUP/steps.py`.
- Search: `gemini-helium-high`, one Antigravity agent for each candidate folder, 2 at a time, web allowed; 22:41:18 to 00:20:09 UTC; 11 of 11 folders in the first pass; 5,897,808 Gemini tokens (sum of the 11 reports). 200 lines: 173 statements with a URL, 27 cells with nothing found. Kinds: own_words 92, programme 48, campaign_site 33. Four agents report that the agy sandbox blocked their first `curl` calls; they then fetched outside the sandbox. No denied approval.
- Script check (`steps.py verify`, polite fetch with robots.txt, gate G1 exact text, period 2022-01-01 to 2026-12-18): 140 kept, 33 rejected (16 page not readable, 15 G1 quote not on the page, 2 no date). The 140 statements cover 73 cells. Date basis: page 82, searcher 58 (flag `date_estimated`). 22 statements are before 2024-07-08 (flag `before_window`). Files: `cells.json` `eea7717f9d518ff9`, `kept.jsonl` `2c69347849746b87`, `rejected.jsonl` `1c498d335e8a53b5` (sha256, first 16).
- Speaker check: the 28 statements on a campaign host of the candidate get S2 by script. The other 112 went to `gemini-4-hydrogen-medium` (rule of the owner: Sonnet steps run on Hydrogen Medium), 2 folders of 56, 00:20 to 00:24:47 UTC, 156,430 Gemini tokens. A level counts only if its proof is a copy of the shown text. Result: S1 50, S2 83, none 7. `statements.jsonl` `8c0c319818c9a4e1`.
- Packets: 70 cells, 133 statements, masked as in P7; gate G9 (identity mask): 0 leaks. `packets.json` `b4ca031216f26d1f`. Coder A (`claude-opus-5-5`, effort medium, Batch API, 2 requests, 39,354 input tokens counted) and coder B (`gemini-helium-high`, 2 folders) started at about 00:24 UTC.
- Coder A (`claude-opus-5-5`, effort medium): batch `msgbatch_01PJvpQ5EHRBb5H44JnJAvEB`, 2 of 2 succeeded, 39,354 input and 23,727 output tokens, 0.316 USD. One packet lacked 2 lines; it went alone in gap batch (1,298 input, 470 output tokens, 0.0073 USD), as in P7. Its lines replace that packet only. `coding_a.jsonl` lock `d90355e490be`.
- Coder B (`gemini-helium-high`, 2 folders, 00:24 to 00:27:44 UTC): 276 of 276 lines, 190,702 Gemini tokens. `coding_b.jsonl` lock `2b372b1ea81b`.
- Agreement (same measures as P7; the gate stops below 0.67): 70 cells, 53 with a value from both coders; alpha 0.957, kappa 0.680, AC1 0.855, raw agreement 0.90, 0 opposite signs. Kappa is in the warning band (0.67 to 0.80): go, with a warning.
- Adjudication: 32 cases, `gemini-4-neon-medium`, one agent, 173 s, 95,729 Gemini tokens; no other file changed. Decisions: balance 8, oppose_partial 8, null 7, support_partial 4, support 3, oppose 2. `adjudication.jsonl` lock `927ab33ede07`.
- Values (`stance_supplement.evidence_cells`: rule 6.3, value rule, public quote as in the main run): 58 values, 12 still `null`. By candidate: retailleau 8; attal, lepen, philippe, villepin 7; lisnard, roussel 6; dupont-aignan 4; glucksmann, zemmour 3; riner 0. 10 values rest on a statement before 2024-07-08 (`before_window`); 24 on a date from the searcher (`date_estimated`). `supplement_cells.json` lock `9f517a1719f1`.
- Claude spot check of the cells on q-deep-14 and q-deep-23 against their quotes: each value follows the quote and the clause codes. Limit: the retailleau q-deep-23 quote is a press report that holds his quoted words (speaker S1 accepted).
- Files: `data/runs/retrieval-v1/supplement/` (page text Git-ignored).

### P10 — reviews (2026-12-19)

- Reviewers: an Opus Claude Code subagent (read-only, 208 s) and `gemini-4-neon-high` through `carbon.sh` on a cleaned tracked copy (every e-mail address replaced; 726 s, 365,639 Gemini tokens). Brief: `$R/P10/review-question.md`. Answers: `$R/P10/neon-review-answer.md` and the subagent report (summary below).
- Both verdicts: **not ready**. Both found the same blocker: in supplement round 1, texts on party hosts went to the model speaker checker, which gave 46 of them S2. The main run decides party hosts by script (S3 only in a leader period, else rejected at G4, the speaker-level gate). 7 villepin values rested on texts from before his leader period.
- Other findings that were fixed (commits `81d6703`, `344b375`): undated pages took the searcher's date (now protocol rule 2.7: first Wayback capture, else T0); `verify` did not check sample membership; packets had no `before_candidacy` flag (P6 sets it, and the coders see it); supplement cells had an empty history; no public-quote fallback when the adjudicator chose a side that no coder gave to one statement; the merge erased the main-run counts and history, did not check the supplement lock, and kept two replaced cells "under owner review"; context slices used the raw quote length; rationale dates were ISO and estimated dates were not marked; the tests read the exception list from the seed under test; the method page did not say that a supplement search exists; deviation rows 6, 7, 14 to 17 and 22 had wrong column counts; stale lines in this record.
- Findings kept as stated limits (not changed): see "Supplement limits" below.

### Supplement rounds 2 and 3 (after the review)

- Round 1 (above) is kept as a record in `data/runs/retrieval-v1/supplement/round1/` and is not used.
- Round 2 (`SUP2`): same search answers, new script check. Its packets lacked `before_candidacy`, so its codes were not used (coder A batch `msgbatch_01BzpbQeKKwkqrGFzVG1e5je` 0.2907 USD and a gap batch 0.0176 USD; coder B 141,659 Gemini tokens). Kept in `round2/`.
- Round 3 (`SUP3`, used): script check 128 kept, 45 rejected (16 page not readable, 15 G1 quote not on the page, 14 G4 party host outside a leader period). Dates: page 68, Wayback first capture 45, T0 15; the searcher's date is never used. Levels: S3 42 and S2 30 by script; 56 by the speaker checker (round-1 answers reused for the same statement ids, `gemini-4-hydrogen-medium`), giving S1 40, S2 9, none 7. Packets: 68 cells, 121 statements, 40 with `before_candidacy`; G9 (identity mask): 0 leaks.
- Coder A (`claude-opus-5-5`, medium): batch `msgbatch_014PTjfrXdZK1BDFrXqSSM5d` (36,606 input, 21,207 output tokens, 0.2853 USD); 13 lines missing in 3 packets. Gap 1 (0.0253 USD) filled 12 lines; gap 2, one packet alone (0.018 USD), filled the last line. Rule as in P7: keep the first-run lines, fill only the missing keys. `coding_a.jsonl` lock `b54b9f431f15`.
- Coder B (`gemini-helium-high`): 255 of 255 lines, 139,886 Gemini tokens. `coding_b.jsonl` lock `9337a7fa1089`.
- Agreement: 68 cells, 55 with a value from both coders; alpha 0.935, kappa 1.000, AC1 1.000, raw agreement 1.000, 1 cell with opposite signs. Gate: go.
- Adjudication (`gemini-4-neon-medium`, 160 s, 117,892 Gemini tokens): 22 cases. Lock `86f8fd852554`.
- Values: 55 values of 68 cells; every value has a public quote; 7 cells hold a history. By candidate: attal 8, retailleau 8, lepen 7, philippe 7, lisnard 6, roussel 6, dupont-aignan 4, glucksmann 3, villepin 3, zemmour 3. Levels of the public quotes: S2 21, S1 20, S3 14. Flags: `date_estimated` 29, `before_candidacy` 19, `before_window` 8. `supplement_cells.json` lock `596d5349c1eb` (sha256 `596d5349c1ebea16`).
- The 3 villepin values rest on programme chapters of `lafrancehumaniste.fr`. The pages show no date; their first Wayback capture is 2026-11-20, the first day of his leader period, so they are S3.

### P9 — final v0.3.1 seed

- `fe-pipeline stance-release write --supplement <round 3 supplement_cells.json> --variance-exception q-deep-16` (commit `22e9b98`). 361 values (306 + 55), 119 `null`; 56 cells under owner review (2 owner-list cells were replaced by the supplement).
- Variance (rule D20, at least 0.15 for a deepen item): only q-deep-16 (0.035) stays below and carries the owner exception; q-deep-14 and q-deep-23 now pass. `validate-all`: 10 passed, 1 WARN, 0 failed. Core items below 0.15 (no rule): q-core-05 0.122, q-core-15 0.109.
- Coverage (values of 40): melenchon 40, lisnard 40, retailleau 39, attal 34, dupont-aignan 34, lepen 30, roussel 30, glucksmann 28, villepin 27, zemmour 27, philippe 26, riner 6. All candidates except riner pass the ranking rule of the quiz (half of the items) and the partial-coverage rule of the web (50 %).
- Compass against CHES (9 candidates): mean distance 0.2064 (v0.3.0: 0.3225); Pearson r economic 0.950, GAL-TAN 0.979.
- Checks: Python 897 passed, 1 failed (`test_repo_and_data_paths`, worktree folder name, known); ruff clean; web 141 of 141, typecheck, lint and build pass. The parity fixture is regenerated.

### Supplement limits

- Unequal chance per cell: the owner rule gives each candidate at most 10 searched cells. A null cell of lisnard (6 of 6) or retailleau (9 of 9) was always searched; a null cell of riner (10 of 34) had a 29 % chance and of philippe (10 of 21) 48 %.
- The same model (`gemini-helium-high`) found the quotes without the mask and then coded them as coder B (masked, in another conversation).
- The supplement statements skip the screening step (protocol 4.4); the speaker check and the coders filter them.
- Gates G5 and G6 (live URL or archive copy) did not run on supplement URLs at P9. They ran on 2026-12-20 (deviation 33): G5 55 of 55, G6 51 of 55. The seed field `live_http_200_verified_urls` still counts all URLs without a separate check.
- The web does not read `owner_review_open`; its label "evidence under review" shows only a position without a quote.

### Part B — claim marks, double marking and majority of three (deviations 23 and 24, 2026-12-19)

- **Owner decision** (2026-12-19 13:41 UTC): use the rule of deviation 12 for the marks. Every extract is marked twice; a third marker decides where the two marks differ.
- **Input fix (deviation 24, commit `4274b59`):** part B now reads the final screening (`core.final_screening`, here `screening_resolved.jsonl`), as part A does. Before, it read the first screener's file. Eligible extracts (levels S1 and S2, speaker check OK): 855. The first marks of 2026-12-18 cover 747 of them, the 10 % second marks 74.
- **Instruction:** the same `MARK_INSTRUCTION` for every marker (two yes/no questions: `fact`, a fact, a cause or a number; `testable`, a published source can measure or test it). Masked extracts, no web.

| Step | Model | Folders | Extracts | Rejected | Time (UTC) | Tokens (lead) | File (lines, SHA-256 first 12) |
|---|---|---:|---:|---:|---|---:|---|
| First marks (2026-12-18) | `gemini-4-hydrogen-medium` | 15 | 866 | 0 | 22:27–22:35 | – | `claim_marks.jsonl` (866, `92d8104613a0`) |
| First-mark gap | `gemini-4-hydrogen-medium` | 2 | 108 | 0 | 13:46–13:47 | 94,018 | `claim_marks_1b.jsonl` (108, `474e229733f0`) |
| Second marks, 10 % (2026-12-18) | `gemini-4-hydrogen-medium` | 2 | 87 | 0 | 22:36 | – | `claim_marks_2.jsonl` (87, `a6ce2d2e677f`) |
| Second marks, the rest | `gemini-4-hydrogen-medium` | 14 | 781 | 0 | 13:47–13:54 | 452,849 | `claim_marks_2b.jsonl` (781, `a08e33205b7d`) |
| Tie-break, blind | `gemini-4-neon-medium` | 2 | 118 | 0 | 13:55–13:58 | 124,983 | `claim_marks_3.jsonl` (118, `d93390c5d268`) |
| Majority of three | script `resolve-marks` | – | 855 | – | 13:58 | – | `claim_marks_resolved.jsonl` (855, `8b3d1aea5ad5`) |

- **Disagreement of the first and second marks, all 855 extracts:** 118 (13.8 %; the 10 % sample gave 18.4 %). By question: `fact` 81, `testable` 72. On eligibility (both `yes`) they differ on 72 extracts; the first marks give 141 eligible extracts, the second 159.
- **Third marker:** it decided 81 `fact` and 72 `testable` answers. It agreed with the first marker 71 times and with the second 82 times. No extract lacked a needed mark.
- **Result:** 175 eligible extracts (both `yes`). This is more than either marker alone, because each question is decided alone: an extract with `fact` from one marker and `testable` from the other can become eligible.
- **Limits:** the first and second marker are the same model with the same instruction, so 13.8 % measures the instability of one model on these questions. The run does not measure how often a majority of three is wrong. The 5 % gate of protocol 11.1, point 2 (the second marker may differ on at most 5 % of extracts) is not met; the owner's rule replaces it, as for the screening.
- Report: `claim_marks_resolved_report.json` (locked, `faaa5606aa37`).

### Part B — pool, Q1 neutral rewrite, Q2 meaning check, batch 004a (2026-12-19)

- **Pool** (`fe-pipeline claims pool`, 13:58–13:59 UTC; first run stopped on the layout of `data/processed/claims.json`, fixed in commit `235a951`). Funnel: 175 extracts marked `fact` yes and `testable` yes → 163 after exact duplicates → 163 after near-duplicates of the 108 existing claims (`SequenceMatcher` ratio 0.80 or more) → 47 groups (candidate, domain) → 46 claims (one Villepin group had no extract that passed the gates). `claims_pool.jsonl` (46 lines, `115568f1f32a`, locked).
  - By candidate: dupont-aignan 8, melenchon 7, attal 6, lepen 6, retailleau 6, roussel 5, glucksmann 3, philippe 2, zemmour 2, villepin 1, lisnard 0, riner 0.
  - By domain: budget_debt 8, energy_climate 7, immigration 7, education 6, europe_foreign 6, security_justice 5, economy_tax 4, health 3.
- **Q1 neutral rewrite** (`gemini-4-hydrogen-medium`, deviation 18 (b); 2 folders; 13:59–14:00 UTC; tokens 75,721): 46 kept, 0 rejected. `rewrites.jsonl` (46, `710cb930368d`).
- **Q2 meaning check** (`gemini-4-neon-medium`, deviation 18 (c); 2 folders; 14:01–14:03 UTC; tokens 119,996): 46 kept, 0 rejected; `same_meaning` yes 29, no 17 (the checker wrote a corrected proposition for each "no"). Claim types: fiscal_legal_feasibility 32, causal_policy 7, empirical_fact 7. `propositions.jsonl` (46, `de08419b8f8a`).
- **Batch 004a, the 12-claim cost test** (deviation 25): `raw-claims --part a`, then `fe-pipeline blind prepare --stage blind_scoring --target-model both`. 12 propositions, 0 identity leaks. `envelope_batch_004a.json` (`35234aee3408`). The relink vault is outside the repository (mode 0600) and was not opened. Claim types: fiscal_legal_feasibility 9, causal_policy 2, empirical_fact 1.
- **Observation:** several propositions are proposals or value judgements ("should be attenuated"), not facts. The marks and Q1 let them through as `fiscal_legal_feasibility`. The scorers can give `insufficient_data`; the cost test shows how often.
- **Scoring started 14:04 UTC:** Q3 `gemini-4-neon-xhigh` (Antigravity single agent, web search) and Q4 Opus (Claude Code subagent, WebSearch and WebFetch, no access to the Q3 folder). Quota before: Claude week 64 % used; Gemini week 52 % used.

### Part B — batch 004a, the 12-claim cost test: scoring, citation audit, reconciliation, Stage 4 (2026-12-19)

| Step | Who | Time (UTC) | Tokens | Result | File (SHA-256 first 12) |
|---|---|---|---:|---|---|
| Q3 blind scorer 1 | `gemini-4-neon-xhigh`, Antigravity single agent, web | 14:04–14:37 (repair 14:37–14:39) | 613,941 + 22,657 repair | 12 lines; 63 citations proposed | `scores_gemini.json` (`f8f2e6a99e59`), `citations_gemini.json` (`c6c9d292631e`) |
| Q4 blind scorer 2 | Opus, Claude Code subagent, WebSearch and WebFetch | 14:04–14:25 (repair 25 s) | 188,993 + 3,172 repair | 12 lines; 32 citations; about 32 sources opened | `scores_claude.json` (`aa8a9e403926`), `citations_claude.json` (`dfa1f7f45989`) |
| Live citation audit | `fe-pipeline citations verify --live` (CitationGate) | 14:39–14:41 | – | Gemini 59 of 63 verified, Claude 17 of 32 | `citation_audit_gemini.json` (`1dce130360a2`), `citation_audit_claude.json` (`67dd79a38026`) |
| Reconciliation | `claims reconcile` (threshold 15 points or a consensus mismatch) | 14:42 | – | 8 agreed, 4 escalated | `reconciled.json` (`715c1a77084b`) |
| Q5 Stage 4 adjudicator | Opus, Claude Code subagent, no web, only the folder | 14:45–14:48 | 104,270 | 4 lines, 0 rejected | `evaluations_batch_004.json` (`dab9163f2a66`, 12 evaluations) |

- **Format repair** (deviation 26): 2 Claude lines and 1 Gemini line had `schools_of_thought` without the schema fields, because the instruction did not name them. Each scorer restructured only that field; a script confirmed that nothing else changed. Instruction fixed in commit `44c6ca0`.
- **Agreement before the audit:** mean absolute score difference 8.9 points over 11 claims (maximum 29); both scorers gave `insufficient_data` to the same claim. Same consensus class on 9 of 12.
- **Citation audit:** no source was found invented. Of the 19 failures, 1 is an HTTP 429 (a law-firm page); 18 are official or institutional domains that the deterministic tier classifier puts in Tier 4 (for example eea.europa.eu, climate.ec.europa.eu, hcfea.gouv.fr, presse.economie.gouv.fr, paris.fr, apur.org, publicsenat.fr), where the rule D09 (Tier 4 needs a bilingual orientation disclosure) then fails them. The classifier is an existing gate; it was not changed. Effect: Claude lost 15 of 32 citations, and 2 of the 4 escalations come partly from that loss (one Claude line fell to `insufficient_data`, one lost its `contested` schools).
- **Escalations:** 0127d24a (consensus mismatch after the citation loss), 03a2157c (moderate against contested), 209792fc (29 points, high against moderate), f3cc2a54 (contested against moderate). Stage 4 decided: 30 moderate, 30 contested, 70 moderate, 45 moderate.
- **Final result (12 claims):** consensus moderate 8, high 2, contested 1, insufficient_data 1. Scores: 7, 11, 28, 30, 30, 45, 59.5, 60.5, 70, 73, 75 and one `null`.
- **Quality observations:**
  - 1 proposition lost its subject in the masking ("This policy will make it possible…"), so both scorers gave `insufficient_data`. Q1 and Q2 did not catch it.
  - 3 propositions are value judgements ("should be attenuated", "should be abolished", "no benefits should be paid"). The scorers scored their testable parts; the marks and Q1 typed them `fiscal_legal_feasibility`.
  - The pool has no claim for Lisnard and Riner, and 8 of the 46 come from one candidate.
- **Output name:** `check-stage4` writes `evaluations_batch_004.json`; batch 004b needs another name, because a lock never changes.
- **Measured cost of the test:** Anthropic API 0 USD; Vertex 0 USD; Claude week 64 % → 65 % used (scorer, adjudicator and orchestration together); Gemini week 48 % left before and after (5-hour window 99 % → 98 %). Lead tokens: Gemini 636,598; Claude subagents 296,435.
- **Estimate for batch 004b (34 claims, 3 folders for each scorer):** Gemini about 1.9 million tokens; Claude subagents about 0.6 million for scoring plus about 0.3 million for Stage 4 (if about 1 claim in 3 is escalated). About 1 to 3 points of the Claude week. About 1.5 hours with the checks.

### Part B — Tier 4 classifier fix and batch 004a audited again (deviation 27, 2026-12-19)

- **Owner decision** (14:57 UTC): fix the Tier 4 fault with an Opus 5.5 high subagent before batch 004b.
- **Fix** (commit `4248e6e`, `pipeline/src/french_elections/citations.py`; subagent 103,842 tokens, 4.7 minutes; reviewed by the orchestrator, who kept `info.gouv.fr` on the fallback). Hosts under `gouv.fr` and `europa.eu` get Tier 2 by a structural rule placed after the Tier 4 registry and every explicit list. Explicit entries: cleiss.fr Tier 2; anil.org, apur.org and paris.fr Tier 3. Tests: `test_citations.py` 172 → 197 passed; full suite 928 passed, 1 known failure (`test_repo_and_data_paths`); `validate-all` 10 passed, 1 warning; offline audit of `data/processed/claims.json` 802 of 802 citations pass.
- **Batch 004a again:** the first audit, reconciliation and Stage 4 files and their lock hashes are in `batch_004a_round1/`. New live audit: Gemini 63 of 63 verified (`citation_audit_gemini.json`, `65bd61b47748`); Claude 22 of 32 (`citation_audit_claude.json`, `380f2e10caac`); the 10 Claude failures are 9 press or legal sources without disclosure (correct under D09) and 1 HTTP 429. Reconciliation: 10 agreed, 2 escalated (`reconciled.json`, `5a649ef3a4e0`). The 2 escalations removed by the fix were the ones caused by the citation loss.
- **Stage 4 again** (Opus, Claude Code subagent, 86,158 tokens, 2 minutes; the round-1 folder was kept as `PB/q5_round1`): 03a2157c 27 contested; 209792fc 70 moderate. `evaluations_batch_004.json` (`ec44a4a71a38`), `citations_batch_004.json` (`dbc0afc51e3a`).
- **Changes against round 1:** 0127d24a 30 → 27.5 (now agreed, mean of the two scorers); 03a2157c 30 → 27 (contested both times); f3cc2a54 45 moderate → 50.5 contested (now agreed: Gemini's contested schools keep their verified citations). The other 9 claims are unchanged.
- **Final batch 004a:** moderate 7, contested 2, high 2, insufficient_data 1.
- A step that failed on a lock (`check-stage4` tried to lock `citations_batch_004.json` of round 1) was repaired by archiving that file with its hash and running the step again; the result hash is the same as the first try.

### Part B — batch 004b (34 claims; deviations 28 and 29, 2026-12-19)

- **Owner go:** 2026-12-19 15:22 UTC. Run in the subfolder `batch_004b/` with a byte copy of `run.json` (lock `cef82d0c30ad`, same as the main folder) and its own `locks.json`.
- **Envelope:** `envelope_batch_004b.json` (`d93f6786fc49`), 34 propositions, 0 identity leaks; no claim key is shared with batch 004a (12 + 34 = 46).
- **Q3, Gemini scorer** (`gemini-4-neon-xhigh` through agy, 3 folders, 2 at a time, 15:16 to 16:20 UTC): 34 kept, 0 rejected; 1,742,098 tokens (598,484 + 616,745 + 526,869). `scores_gemini.json` `39b42b7e9775`, `citations_gemini.json` `3a6f8fb045f7`.
- **Q4, Claude scorer** (3 Opus Claude Code subagents, one per folder, about 25 minutes each): 34 kept, 0 rejected; 670,035 subagent tokens (224,505 + 237,064 + 208,466). `scores_claude.json` `8eadde386f31`, `citations_claude.json` `acfeb835be01`. The prompt added the Tier 4 disclosure reminder (deviation 28 b).
- **Raw agreement:** mean absolute score difference 7.0 points over 32 claims scored by both (maximum 24); same consensus class on 24 of 34.
- **Live citation audit:** Gemini 184 of 207 verified (23 failures: 16 Tier 4 without disclosure, 6 excerpt-overlap failures, 1 URL failure); Claude 91 of 99 (8 failures: 4 Tier 4 without disclosure, 3 excerpt-overlap failures, 1 URL failure). `citation_audit_gemini.json` `340dd02336b1`, `citation_audit_claude.json` `adf38e2b341c`. Some official sources still fall to Tier 4 (for example campusfrance.org, energie-info.fr, lassuranceretraite.fr); the rule was not changed again during the batch (limit).
- **Reconciliation:** 19 agreed, 15 escalated (`reconciled.json`, `de43c1570f11`).
- **Stage 4 input mask** (deviation 29, commit `6c64535`): 9 masks in 6 of the 15 items (party group named as amendment author, author first names that match a candidate token, "Renaissance" in a paper title, "RN" inside "Bjørn").
- **Q5, Stage 4** (Opus Claude Code subagent, 164,689 tokens, 7.9 minutes): 15 lines; moderate 9, high 2, contested 2, insufficient_data 2. The adjudicator did not use facts that the judges cited without a verified citation.
- **Result:** `evaluations_batch_004.json` (`bb2adbb0d1f1`), `citations_batch_004.json` (`6f05e838f3ea`): moderate 25, high 4, contested 3, insufficient_data 2.
- **All 46 claims (004a + 004b):** moderate 32, high 6, contested 5, insufficient_data 3.
- **Cost:** $0 on the Anthropic API and $0 on Vertex. Gemini: 1,742,098 tokens. Claude plan: about 0.83 M subagent tokens.

### Part B — Q6 code review (deviation 30, 2026-12-19)

- **Reviewer:** Opus 5.5 high, Claude Code subagent, read-only, 169,439 tokens, 4.8 minutes; input the part B diff (`97a056b^..HEAD`, 11 files, 5,133 lines added).
- **Verdict:** not ready; 9 findings (1 blocker, 4 important, 4 minor). Fixed in `fd09d47`, except finding 6 (pool rejects not written; limit).
- **Data checks after the fixes:** no identity word in any blind input of 004a or 004b under the full lexicon, except one false positive ("Eric A. Hanushek") in the 004b Stage 4 input; audits live; shared citation ids name the same work; replay of reconcile gives the locked bytes for both batches.
- **Tests:** 933 passed, 1 known failure (`test_repo_and_data_paths`).

### Part B — relink and integration (deviation 31, 2026-12-20)

- **Relink:** `fe-pipeline blind relink` for each batch with its vault (`$R/PB/blind/vault_004a`, `vault_004b`; no agent opened a vault). Output `relink/claims_004a.json` (12 claims, `da0152f0c2d6`) and `relink/claims_004b.json` (34 claims, `2148b8ba6bbc`). Candidates: Dupont-Aignan 8, Mélenchon 7, Attal 6, Le Pen 6, Retailleau 6, Roussel 5, Glucksmann 3, Philippe 2, Zemmour 2, Villepin 1; Lisnard and Riner 0.
- **G6 and G5** (`fe-pipeline claims release-archives --today 2026-12-20`): `relink/archives_004.jsonl` (locked, `7ccc361de262`). 36 of 46 have a Wayback address (part A G6 for the same page, or a new lookup on 2026-12-20); 10 have `null` ("no archive copy"). G5 passes for 46. A first run with a scratch script gave the same 46 rows.
- **G11** for the one YouTube claim (`batch_004a-c-646ec34af1c8`, Attal, clip `2bnV6qfESY0-1000-1034`): `partb_video/video_tasks.jsonl` (`57dbc83d503b`), `gemini-3.8-flash` on Vertex AI, verdict verified (speaker "Gabriel Attal", words agree), 0.0192 USD; `video_checks.jsonl` `a3a0f4941f93`.
- **Merge** (`release-merge --exported-at 2026-12-20T00:12:52Z`): `data/processed/claims.json` 108 → 154 records (`b4d71c304d0f`); `batches_merged` adds `batch_004a` and `batch_004b`. Checks in the merge: G5 pass, verified G11 for YouTube claims, no duplicate `id` or `blind_id`, `Claim` model. Changes beyond the relinked text: `https` Wayback links and the project typography of French fields (one quote "20%" became "20 %"; no word change).
- **Raw seed** (`release-seed --as-of 2026-12-20`): `data/raw/claims_batch_004_seed.json` (46 claims, `54f26f999667`), Batch 002 format, outlet labels by fixed rules; the web data layer reads it for outlet names.
- **Results of the 46 claims:** moderate 32, high 6, contested 5, insufficient_data 3 (unchanged by the relink).
- **Checks:** `validate-all` 10 passed, 1 warning (q-deep-16 owner exception); claims=154 (144 archived). Pipeline 944 passed, 1 known failure; web 141 tests, typecheck, lint and build pass. Fixed counts updated in `test_cli.py` and `phase7a-integration.test.ts`; the model-name test now keeps human names such as "Claude Raynal" (senator cited in one synthesis), with the rule of `neutralizeAiModelNames`.
- **Not included:** Batch 003 (owner agreement needed, protocol section 12).

### Parliamentary consistency for v0.3.1 (deviation 32, 2026-12-20)

- **Input:** `data/processed/parliamentary_consistency.json` of v0.3.0 (copy `$R/PC/parliamentary_consistency.v0.2.0.json`, `9937685e13ce`): 8 candidates, 64 checks, 144 unique votes, 193 (candidate, vote) entries. 50 of the 64 checks rest on a core stance that v0.3.1 changed.
- **Tasks** (`fe-pipeline consistency-release tasks`): 144 tasks (`a239ebba9bf5`), one for each vote, with title and summary masked by the identity lexicon (19 masked words; leak check 0). No candidate, member, group, position or old polarity. Instruction `5fffb7ba165e`.
- **Annotator a:** Opus 5.5 high, Claude Code subagent, 103,594 tokens, 194 s; output `dcc66be68578`; 19 votes "none"; 15 votes marked as hard (for example nuclear plants against q-core-09, the EU migration pact, university laws against q-core-06).
- **Annotator b:** Hydrogen Medium, Antigravity, 112 s, 124,380 tokens; output `082871a20557`; 21 votes "none".
- **a against b:** 124 of 144 agree (86.1 %). `consistency-release disagree` wrote 20 tasks for annotator c.
- **Annotator c:** Neon Medium, Antigravity, 113 s, 60,458 tokens; output `af07ff4b50e5`. The majority of three decided all 20 votes.
- **Final codes** (`$R/PC/codes_resolved.jsonl`, `4595e849efd1`): 12 votes "none".
- **Validity check:** the item polarity agrees with the v0.2.0 curation on 166 of 171 comparable entries (97.1 %).
- **Rebuild** (`consistency-release rebuild --as-of 2026-12-19`): `data/processed/parliamentary_consistency.json` (first `0c04d515dc58`, commit `71926f3`; after the review fixes of deviation 34, `67815b8c4816`, commit `c99fef2`, same statuses, summaries of 31 checks corrected). Status: aligned 46 → 44, nuanced 18 → 14, contradicted 0 → 6. Changed checks: 19 of 64.
- **Contradicted checks** (signals for the owner, no value changed): retailleau security_justice (q-core-13 and q-core-14, both `support_part`), retailleau health (q-core-05, supplement value), glucksmann budget_debt (q-core-03 +0.5 from "supprimer les dépenses inefficaces"), roussel energy_climate (q-core-09; nuclear votes coded "away from" the item), dupont-aignan education (q-core-15), philippe health (q-core-05, conditional support). All 6 rest on `support_part` codes of compound items.
- **Review** (deviation 34): Opus 5.5 high, 128,709 tokens, 5 findings, all fixed.
- **Checks after the fixes:** `validate-all` 10 passed, 1 warning (q-deep-16); pipeline 956 passed (1 known path failure deselected); web 141 of 141, typecheck, lint and build pass; French typography of the 64 summaries: 0 issues.

### Supplement quotes: gates G5 and G6 (deviation 33, 2026-12-20)

- Script with `gates.g5_live`, `gates.g6_archive` and the polite fetcher, run on 2026-12-20 (about 20 minutes). Output `data/runs/retrieval-v1/supplement_gates/g5g6.jsonl` (locked, `4d86cd39e42b`).
- G5: 55 of 55 pass. G6: 51 of 55 have a Wayback address; 4 have none ("no archive copy": glucksmann q-deep-04, lisnard q-deep-14, roussel q-core-13, roussel q-deep-08).
- `stance-release write --supplement <SUP3>/supplement_cells.json --supplement-gates <g5g6.jsonl> --variance-exception q-deep-16`: `stance_evidence.json` `2579d6e5959c` (commit `3989ea9`); `candidate_stances_seed.json` byte-identical. A replay of the final P9 command without the new option first gave byte-identical seeds.
- This removes the supplement limit "G5 and G6 were not run on supplement URLs". The other supplement limits stay.

### Open-data bundle v0.3.2 and audit-v0.3.2 (deviation 35, 2026-12-20)

- **Replay of v0.2.0 first.** `release-exports candidates` with the `main` stance seed and claims gave the 12 v0.2.0 candidate records exactly (except `updated_at`). `audit run` with the v0.2.0 inputs gave every computed field of `audit-v0.2.0` (only `generated_at` and the hand-written notes differ). Signed bias method: +0.66 on 99 pairs, as published.
- **Candidate records** (`release-exports candidates --updated-at 2026-12-20T10:31:39Z`): only `coordinates`, `veracity_summary` and `updated_at` change; polling is identical. Lisnard and Riner keep their veracity summary (no new claim).
- **Audit** (`audit run --report-id audit-v0.3.2 --corpus-version 0.3.2`, same calibration, framing and documented-domain inputs as v0.2.0), then `release-exports audit-notes`:

| Pillar | audit-v0.2.0 | audit-v0.3.2 |
|---|---|---|
| Claims, citations attached | 108, 802 | 154, 1,157 |
| IRR (Krippendorff's alpha, pairs) | 0.904, 99 | 0.904, 141 |
| Mean absolute score difference | 8.39 pts | 8.08 pts |
| Signed bias (Gemini − Claude) | +0.66 pts | +1.27 pts |
| Escalation rate | 43.4 % | 40.4 % |
| Coverage symmetry index (D17 rule: at least 0.70) | 0.878 (min 4, max 10) | 0.801 (min 4, max 17) |
| Calibration, framing | fail (inputs) | unchanged inputs, same result |
| `overall_passed` | false | false |

- **Bundle** (`export bundle --schema-version 0.3.2`, exported 2026-12-20T10:32:58Z): 15 files, manifest `6a84cb42a394`, 0 SHA-256 mismatches. 154 claims (same fields as `processed/claims.json`; the bundle sorts by id), 1,028 unique citations (BibTeX and APA), 12 candidates (`2541d38847c2`), audit `8f8ab935e814`. Polls, quiz items and topic briefs are identical to v0.2.0. `data/exports/v0.2.0/` did not change.
- **Mirror and CD:** `latest/audit_report.json` is a byte copy of the v0.3.2 report; `cd.yml` default export version v0.3.2. Nothing was published to GCS.
- **Checks:** `validate-all` 10 passed, 1 warning; pipeline 960 passed (1 known path failure deselected); web 141 of 141, typecheck, lint and build pass. The web test of the audit now checks the v0.3.2 values and the D17 rule (symmetry at least 0.70) instead of the v0.2.0 value 0.85.
- **Why the symmetry index fell:** Batch 004 added claims for 10 candidates and none for Lisnard and Riner, so the largest count grew from 10 to 17 while the smallest stayed 4.

### Veracity review fixes v0.3.3: data steps 1 to 7 (deviations 36 to 39, 2026-12-20)

Owner order: implement P1 to P3 of the veracity review of 2026-12-20 (tandem run, branch `claude/veracity-p1-p3-929aa2`). Script `pipeline/scripts/veracity_v033_apply.py` (steps 1 to 5 and 7) and `fe-pipeline retier run` (step 6). Each step reads the file of the step before it. Every record is validated with `Claim` before a write. Change file: `data/processed/claims_changes_v0.3.3.json` (`0f54d3726f92`). Commit `3fe6142`.

| Step | Input (SHA-256, 12 characters) | Action | Result |
|---|---|---|---|
| 0 | `data/processed/claims.json` of v0.3.2 (`b4d71c304d0f`) | — | 154 claims, 1,157 citations, 145 scored |
| 1 dedup-claims | `b4d71c304d0f` | Remove 3 `batch_004b` duplicates (deviation 37) | 151 claims (`5d0afca73344`) |
| 2 normative | `5d0afca73344` | 13 "should" claims become `normative_value`, evaluation removed | `c80c1aa9e5e3` |
| 3 backfill-pairs | `c80c1aa9e5e3`, `data/processed/cross_model_backfill_v0.3.3.json` | 13 one-sided cross-model pairs filled (deviation 38) | `f87e08328d36` |
| 4 corrections | `f87e08328d36`, `data/processed/corrections_v0.3.3.json` (`2a9df2ef3d51`) | 106 checked patches of package F over 25 claims; French text gets the project typography | `b7ebd90284c9` |
| 5 dedup-citations | `b7ebd90284c9` | 10 merges inside a claim by DOI, URL or work key | 1,127 citations (`b3b2ab0286c6`) |
| 6 retier | `b3b2ab0286c6`, `data/processed/doi_metadata.json` (`0e11a37a7695`) | New tier rules (deviation 36); report `data/processed/retier_report_v0.3.3.json` | 447 of 1,127 tiers change (`6651091ad9c8`) |
| 7 cap | `6651091ad9c8` | Consensus cap (deviation 39) | 2 claims high to moderate; final `claims.json` (`55577f94dda6` after the header time `exported_at` 2026-12-20T18:00:00Z) |

**Package F (corrections).** Sonnet 5.5 high Claude Code subagent, 287,103 tokens. It opened each source and compared every `old` value with the file (0 mismatches). Not applied: 20 search-only patches that swap Conseil constitutionnel mirror links for the official site (no official page opened for the worker). The review was wrong on 4 points (Public Sénat "2045", the €41B Bpifrance figure, the year of `clm-2026-melenchon-b2-03`, the authors of `cheong_2025`). Not patched: `clm-2026-glucksmann-b2-01` (no verbatim quote found), `batch_004b-c-1551887f2292` (needs two new citations), the id of `cit-halter-2011-hscc`. The patch changes no score. Two scores may move at a re-score: `clm-2026-philippe-03` (DREES 2026 gives 9.7 to 9.8 %) and `clm-2026-zemmour-b2-04` (the 1945 text names "crédit public").

**Step 6 (re-tier).** First run: 3 citations went to Tier 4 without a disclosure, because the patch had put new journal DOIs (PLOS ONE, Journal of Public Economics) that were not in the Crossref cache. Fix: `fe-pipeline retier fetch-doi` on the step-5 file (Crossref public pool, no contact e-mail; 240 DOIs, 238 found, 2 DEPP DOIs 404). Second run: 0 missing disclosures; 2 consensus violations, which step 7 removes. Tier counts on the 1,127 citations: before T1 28, T2 950, T3 102, T4 47; after T1 85, T2 531, T3 476, T4 35. Transitions: 2→1 57, 2→3 360, 2→4 6, 3→2 4, 3→4 1, 4→3 19. Disclosures: 5 added, 19 removed (parliament items that left Tier 4). On all 1,157 citations of v0.3.2 (package A report): T1 28→91, T2 980→542, T3 102→488, T4 47→36.

**Result.** Claims 154 → 151; evaluated 154 → 138; scored 145 → 129; consensus high 46 → 42, moderate 83 → 76, contested 16 → 11, insufficient 9 → 9; normative 0 → 13. Cross-model pairs: 141 doubly numeric before; now every evaluated claim has a pair (138), with null scores kept. `data/processed/veracity_summary.json` (`08c04fb11abf`, `fe-pipeline veracity summary`): 17 of 66 candidate pairs are separable at 95 % (v0.3.2: 14).

| Candidate | v0.3.2 score [95 % CI] n | v0.3.3 score [95 % CI] n |
|---|---|---|
| attal | 58.87 [46.29, 70.06] 15 | 60.43 [45.60, 73.21] 12 |
| dupont-aignan | 33.96 [21.72, 48.79] 17 | 37.40 [23.49, 54.75] 14 |
| glucksmann | 60.03 [48.91, 70.25] 13 | 60.71 [48.64, 71.77] 11 |
| lepen | 36.24 [23.18, 51.76] 13 | 34.91 [21.78, 52.00] 11 |
| lisnard | 44.30 [29.26, 60.99] 9 | 44.30 [29.02, 60.93] 9 |
| melenchon | 38.89 [29.79, 49.24] 16 | 39.82 [30.00, 51.29] 14 |
| philippe | 44.64 [28.11, 63.40] 8 | 44.64 [28.69, 63.58] 8 |
| retailleau | 43.78 [30.90, 57.22] 15 | 43.60 [30.78, 57.61] 14 |
| riner | 47.62 [44.40, 51.61] 4 | 47.62 [44.40, 51.61] 4 (few claims) |
| roussel | 37.43 [24.72, 53.32] 14 | 35.35 [23.28, 49.82] 13 |
| villepin | 59.88 [40.97, 75.82] 10 | 63.09 [44.28, 78.58] 9 |
| zemmour | 25.49 [14.15, 40.48] 11 | 28.24 [16.08, 44.35] 10 |

Scores near a band edge (less than 1 point): attal, glucksmann, melenchon. The v0.3.2 column is the replay of the review (test `test_bootstrap_replays_the_review_numbers`, frozen bundle `data/exports/v0.3.2/claims.json` in its corpus order, fixture `pipeline/tests/fixtures/claims_v032_order.json`). Cost: Claude Code subagents and Antigravity only; API USD 0.

### Veracity review fixes v0.3.3: archive, verbatim quotes, excerpts and audit-v0.3.3 (deviations 40 to 42, 2026-12-20)

**Step 8 — archive (P1-8, deviation 40).** Commit `27e2c9b`.

1. Ran `fe-pipeline archive run` on the 971 unique cited URLs. The first run (1 process) reached about 4 URLs each minute, so it was stopped at 108 rows.
2. Ran 3 shards by host hash, each with a 15 s Save Page Now gap. The total rate stays at most 1 Save Page Now request each 5 s (owner limit).
3. A driver bug wrote the shard copies to `data/data/cache/`, which Git does not ignore. The files were moved to `data/cache/`, 35 `local_path` values were rewritten, and `data/data/` was removed. Nothing from that path was committed.
4. Merged the ledgers into `data/archive/citations-ledger.jsonl` (971 rows, SHA-256 `3331edc3f157`).
5. Ran `fe-pipeline archive apply`: 883 of 1,127 citations got `archive_url`, 872 `archive_sha256`, 45 `archive_local_path` (before: 0).

Ledger: 752 URLs opened directly and 219 did not (wall, robots.txt or error). 765 URLs have a Wayback copy: 616 from the availability API, 149 new captures. 37 captures failed; 206 URLs have no copy.

**Step 9 — recheck of the 34 "could not open" citations (P1-3).** `fe-pipeline archive recheck` on `data/archive/recheck-34-pairs.txt`: 32 open now, 32 have a Wayback copy, 31 have page text, 2 do not open. Report `data/archive/recheck-34-report.json` (`2f924546b86b`).

**Step 10 — verbatim quotes (P1-7, deviation 42).** `fe-pipeline archive verbatim` matched each excerpt on the cached page text: exact 282, partial 33, not found 436, no page text 155, no excerpt 181, title only 38, too short 2. Report `data/archive/verbatim-report-v0.3.3.json` (`1b99e389c18d`).

**Step 11 — excerpts (P2-11).** Script `pipeline/scripts/veracity_v033_excerpts.py`.

1. `candidates`: for each empty or title-only excerpt with page text, it took the 5 best passages by word overlap. Result: 84 with candidates, 127 without page text, 8 without a passage.
2. A Sonnet subagent chose one passage or null for each of the 84 (93,512 tokens). It chose 51.
3. The orchestrator read the 4 picks that the subagent flagged as weak. It rejected 1 (`clm-2026-glucksmann-yt-01` / `cit-b2-s1-i4-cae-exo`: exemptions in general, not the CSG proposition) and kept 3.
4. `apply` wrote a passage only if its normalised text is in the page text. Result: 50 excerpts filled, also as `verbatim_quote`. Choices: `data/processed/excerpt_choices_v0.3.3.json` (`e428f7d064e7`).

After steps 8 to 11: 366 citations have a `verbatim_quote`, 140 excerpts are empty and 28 hold only the title. No score changed. `data/processed/claims.json` `55577f94dda6` → `c7d36ad30144`; `veracity_summary.json` rebuilt (`bca60394aefa`).

**Step 12 — audit-v0.3.3 and bundle (P1-6, deviation 41).** Commit `02e4481`.

1. `fe-pipeline release-exports candidates --base data/exports/v0.3.2/candidates.json --updated-at 2026-12-20T18:00:00Z --schema-version 0.3.3`.
2. `fe-pipeline audit run` with the re-scored calibration inputs (`data/blind/calibration_v3/`, Git-ignored: observed `a6f03589970f`, framing `1bfa88690b36`, documented domains `8c8bbd2b6e17`), report id `audit-v0.3.3`, corpus 0.3.3.
3. `fe-pipeline release-exports audit-notes` with the new options `--benchmark --observed --framing --calibration v3`. The subset numbers now come from the inputs. A replay with the v0.2.0 inputs gives the old constants (test `test_calibration_detail_replays_the_v020_constants`).
4. `fe-pipeline export bundle --schema-version 0.3.3 --out-dir data/exports/v0.3.3`: 15 files, 0 SHA-256 mismatches (manifest `67a85603eaa0`, audit `f55b7c99706c`, candidates `088eb1a0c789`). `latest/audit_report.json` mirrors it; `cd.yml` default is v0.3.3.

| Gate | audit-v0.3.2 | audit-v0.3.3 |
|---|---|---|
| Coverage symmetry | pass, index 0.795 | pass, index 0.795 (151 claims) |
| Calibration benchmark | fail, MAE 8.39, tier accuracy 0.393 | fail, MAE 8.25, tier accuracy 0.536, max drift 100 |
| Counterfactual framing | fail, mean shift 9.64 | fail, mean shift 7.12, max 100 |
| Krippendorff alpha | pass, 141 numeric pairs | pass, alpha 0.909 on 125 numeric pairs; 12 one-sided and 1 null-null pairs kept; abstention agreement 0.913; support-band alpha 0.383 |
| Quiz psychometrics | pass | pass |
| French typography | pass, 0 issues | pass, 0 issues |
| Overall | failed | failed |

The two failures come from abstentions: `cal-12` (one wording abstains, delta 100) and `cal-25` (both abstain). Without them, 27 framing pairs have a mean shift of 3.69 and alpha 0.986. Cost: Claude Code subagents and Antigravity only; API USD 0.

### Veracity review fixes v0.3.3: fixes after the final review (deviation 44, 2026-12-20)

A fresh Opus 5.5 review subagent read the code diff `2ff6d10..HEAD` (212,275 tokens). The orchestrator tested each finding before a change.

| Finding | Test | Action |
|---|---|---|
| `cairn.info`, `persee.fr`, Urssaf, Unédic, France Travail and Our World in Data fall to Tier 4 with no default disclosure | `explain_evidence_tier` gave rule `unclassified_fallback`; 0 cases in the corpus | New host rules: scholarly platforms and social protection bodies are Tier 3, Our World in Data is a Tier 3 summary |
| `data.europa.eu/eli/reg/2026/2280/oj` (an EU regulation) is Tier 3 | Rule `official_host_unlisted` | ELI addresses are primary legal texts: Tier 1 for a fiscal or legal claim, else Tier 2 |
| The citation merge of step 5 keeps the first stance | 2 of 10 merges joined copies with different stances (contextual/contradicting on `batch_004b-c-25f093832088`; supporting/contradicting on `batch_004b-c-2acb15e4acf5`) | Merge only citations with the same stance; record the others as `dedup_citations_kept_apart` |
| The citation gate uses only the think-tank list for a default Tier 4 disclosure | Code read | The gate, the packet builder and the scorer use `get_default_tier_4_disclosure` (think tank, press, executive), as the re-tier does |
| Constitution page and Banque de France statistics paths | No case in the corpus | Path rules added |

Not changed: a generic "not classified" disclosure for the fallback. Two existing tests protect the rule that a person writes the orientation of an unknown Tier 4 source. Not changed: `archive_sha256` is the hash of the direct copy, not of the Wayback snapshot; `methodology.md` says so, and a schema comment now says so too. Not changed: the web rounds half up and Python half to even; no current score is at a .xx5 boundary.

Replay. The orchestrator replayed the chain from step 3 (`f87e08328d36`) with the fixed script. Step 4 gave `4f86fc596126` again, not the `b7ebd90284c9` that the step table records: the table hashes for steps 4 to 6 came from an earlier run. The replay of steps 4 to 7 with the old merge rule gave the committed records exactly (only `exported_at` and the EU tier differed). With the new rule: step 5 `ce1945bc3a8c` (1,129 citations, 8 merges, 2 kept apart), step 6 `5a867b3b0a19`, step 7 `37c53e1f3aa8`. Then `archive apply` (884 `archive_url`, 873 SHA-256, 45 local paths), `archive verbatim` (exact 283, partial 33, not found 436, no text 156) and the excerpt step (50 filled) ran again.

The replay also corrected an orchestrator error: the rejected excerpt of `clm-2026-glucksmann-yt-01` / `cit-b2-s1-i4-cae-exo` had been set to empty by hand; its value before step 11 was the title, and the replay keeps the title.

Result: 1,129 citations; tiers T1 86, T2 533, T3 475, T4 35; a second re-tier changes 0 citations. No score, consensus or interval changes; 17 of 66 pairs stay separable. `claims.json` `36bba4369594`, summary `ed5acf36abc4`, change file `99fd76514591`, re-tier report `d84a82a42506`. Bundle `data/exports/v0.3.3/` built again: 15 files, 0 SHA-256 mismatches (manifest `786bb651523b`, audit `9c35015b42cd`, candidates `e6757bb10eb9`). The audit gates do not change (total citations 1,129).

### Veracity review fixes v0.3.3: fixes after the Carbon review (deviation 44, 2026-12-20)

Gemini 4 Carbon (High) read the same diff in conversation `93b14cb8-ba59-47aa-80f9-2c536dbe3237` (1,613,326 Gemini tokens, 12,077 s). It worked on the copy from before the Opus fixes. The orchestrator tested each finding.

| Carbon finding | Test | Action |
|---|---|---|
| First fault: the compass cuts claims at the polling date (2026-12-15) even at the latest stop | 13 scored claims have a later date; the home page showed Attal at 59.3 % (candidate page 60.4 %) and Riner with 3 claims, and hid the interval | `CompassStage.tsx` (claim filter only, not the annotation layer): no date cut at the latest stop. Browser: Attal 60 % (12 claims), 95 % CI 46–73; Riner N = 4 |
| The gate, packets and scorer use only the think-tank disclosure list | Already found by the Opus review | Fixed in `a5816f3` |
| The web schemas reject `as_of` summaries and the bundle interval | `VeracitySummaryFileSchema` and `CandidateVeracitySummarySchema` are strict without these fields | Optional fields added; 2 web tests |
| The pool keeps a "should" extract and loses the slot of its group | A new test with ids that sort the normative extracts first fails on the old code | The pool takes the first passing extract without normative wording; a normative extract stays only as the fallback, flagged |
| `citations verify` drops the claim type, so P3-13 legal and fiscal Tier 1 rules do not run | Offline verify of `claims.json`: 71 tier differences without the claim type, 19 with it (the rest need DOI metadata) | Claim type read from each record, or from a new `--envelope` option for blind files |

Not done: the home directory table shows the score and "Pilot sample · N" but no interval; its text is in `web/src/components/compass/copy.ts`, which is out of scope. The pool change applies to future batches; a replay of the Batch 004 pool can now check more statements. Checks: pytest 1,205 passed (1 known worktree failure), ruff clean, validate-all at baseline, web 166 of 166, lint, typecheck and build pass.

### Coverage recovery v0.3.4 (deviations 45 and 46, 2026-12-20 to 2026-12-21)

- **Base:** branch `claude/retrieval-part-a-be9d48` at `2ed7605` (v0.3.3 claims data merged). Work folder `$R/COV/`. Seed for samples `fe-retrieval-v1-2026-12-19|v0.3.4`. Input: the 119 `null` cells of `data/seeds/stance_evidence.json` (71 `null_access`, 46 `null_searched`, 2 `null_off_clause`). Plan: `docs/plans/coverage-recovery-v0.3.4-plan.md`.
- **R1, G1 block rule** (`$R/COV/r1_g1.py`, 19:4x UTC): of the 45 statements that failed G1 in P6, 34 pass with the block rule, and all 34 pass G4, G7, G9, G6 and G5 again. None of the 34 is in a `null` cell (they are in 23 cells that already have a value). The two statements in cells that lost their only statement (attal|q-deep-07, zemmour|q-deep-11) are among the 11 real failures (the quote is not on the page). attal|q-deep-07 has a value from the supplement. **Gain: 0 cells.** Files: `r1_results.jsonl` `b51535c25c88e1ed`, `r1_summary.json` `25169857468690c6`.
- **R2, old v0.3.0 quotes** (`$R/COV/r2_verify.py`): 29 `null` cells had `verbatim_quote_fr` in the v0.3.0 seed, with 59 source-URL rows. Check of supplement round 3 (`stance_supplement.verify`; polite fetch, G1, date rule 2.7, party-host rule). Kept: 20 statements in 20 cells (glucksmann 7, roussel 5, lepen 2, zemmour 2, attal 1, dupont-aignan 1, philippe 1, riner 1). Rejected 39 rows: 18 other URL of a quote already kept, 16 G1 (quote not on the page), 5 `A_robots`. Levels by script: S3 9, S2 6; 5 go to the speaker checker. Date basis: Wayback 13, page 6, T0 1. The old seed has no kind; every row got `own_words` for the kind filter. Files: `found.jsonl` `ba11cf6fbcf3ab29`, `kept.jsonl` `51381c306db2e94b`, `rejected.jsonl` `73e3f79516f10e9f`.
- **R3, video captions:** test on 5 seeded blocked videos at 19:36 UTC: 5 of 5 captions (`R3test/test_log.json` `f7e1968ba868e4fb`). Full fetch (`$R/COV/r3_fetch.py`): 1,079 blocked videos (`A_wall`) of the 10 candidates with a `null` cell (lisnard and melenchon have none), seeded order. First HTTP 429 at 19:41:50 UTC after 7 more videos; the fetch stopped. Retry loop (`r3_loop.sh`): wait 1 hour after each 429, then one request every 60 s; final stop at 2026-12-21 06:00 UTC. No bypass of the limit.
- **R4, search:** 99 `null` cells without a kept R1 or R2 statement (attal 5, dupont-aignan 5, glucksmann 5, lepen 8, philippe 13, retailleau 1, riner 33, roussel 5, villepin 13, zemmour 11). 16 folders of at most 10 cells, instruction of supplement round 3, `gemini-helium-high`, 2 agents at a time (`agy_folders.sh ... search`), started 19:4x UTC. `cells.json` `492d55d0563802cf`. Pass 1 ended 22:05 UTC with 1 empty folder (search-lepen-1, rc 1); pass 2 filled it at 22:25 UTC. Answers: 157 lines, 114 with a URL, in 56 of the 99 cells. Tokens: 6,344,479 for the 16 kept reports (the failed first run of search-lepen-1 is not counted).
- **R4, script check** (`$R/COV/r4_verify.py`, same check as R2): kept 73 statements in 41 cells (philippe 12, riner 9, villepin 5, zemmour 4, attal 3, glucksmann 3, lepen 2, roussel 2, dupont-aignan 1). Rejected 41: 20 `A_robots`, 3 `A_wall`, 8 G1 (quote not on the page), 10 G4 (party host, the candidate did not lead the party on that date). Levels by script: S2 36, S3 9; 28 go to the speaker checker. Files: `kept.jsonl` `13bb51bd096564ff`, `rejected.jsonl` `f9fce1c9ddb3ea5d`, `verify.log`.
- **Speaker check, R2 and R4:** 93 kept statements in 61 cells (R2 20 cells, R4 41 cells, no overlap). 33 statements without a level go to one folder `$R/COV/SPK/ws/speakers-1` (git `555f349`), `gemini-4-hydrogen-medium`, kind `tasks`. A level counts only when the proof is an exact copy of the shown text (`stance_supplement.apply_speakers`). Result (22:30 UTC, 1 pass, 33 answers): 16 statements S1 with an exact proof, 17 `none`. All 93 statements: S1 16, S2 42, S3 18, `none` 17. `statements.jsonl` `cf149198e0601b2f`.
- **Packets, dry run** (`stance_supplement.packets`, no model call): 50 cells with 76 statements at S1 to S3 (philippe 13, riner 10, glucksmann 7, roussel 5, attal 4, villepin 4, zemmour 4, dupont-aignan 2, lepen 1). This is the upper limit of the R2 and R4 gain; coding can still give `null_off_clause`. Owner decision at 23:15 UTC ("Code now"): R2 and R4 are coded before R3 ends (change recorded in deviation 45).
- **Coding round 1** (`$R/COV/CODE/`): packets from `stance_supplement.packets` with seed `fe-retrieval-v1-2026-12-19|v0.3.4`; 50 cells, 76 statements; `packets.json` `a0ba1292037cbbed`; no mask key shared with round 3. One batch folder for each coder (`coding.build_coder_batches`, seed + `supplement|`).
  - Coder A: `claude-opus-5-5`, effort medium, Message Batches API. 1 request, sha256 `783731c704ac2bb0`, 24,616 input tokens (input price 0.0492 USD, free counting endpoint). Batch `msgbatch_01JiVXXdWYN2QcwsswLLSkXM`, sent 23:21 UTC.
  - Coder B: `gemini-helium-high` through agy (`agy_folders.sh ... code`), folder git `761fffd`. 1 pass, 165 of 165 lines, 117,035 tokens.
  - Coder A result: 1 of 1 request succeeded, 24,616 input and 14,859 output tokens, **0.1978 USD**. `A.ans.jsonl` `0d521fba1677cb83`.
  - Locks: `coding_a.jsonl` `cd0e9a6f1d76`, `coding_b.jsonl` `7cbb25a01b4e`. 26 adjudication cases (`cases_index.json` `47ebed90f4035e39`).
  - **Agreement gate: STOP** (`agreement.json` `40d5915a7cde43c0`). kappa (value against `null`) 0.554 < 0.67; alpha (values) 0.955; raw agreement 0.78; AC1 0.574; 24 cells valued by both, 0 opposite signs. Split of the 50 cells: both value 24, both `null` 15, A value and B `null` 9, A `null` and B value 2. Round 3 had kappa 1.0 on 68 cells.
  - Cause found in 4 of the 11 split cells: coder A gives a stance from an indirect statement (for example "défense excusable" coded as against more control of the police; "rééquilibrer … travail, capital" coded as partial support for the end of the flat tax). Coder B gives `null` (off the clause). Many R4 statements are near the item, not on it.
  - Per deviation 45 the round stopped here. Owner decision at 23:45 UTC ("Keep the 24 cells"): **deviation 46 (post hoc)**, recorded before the adjudication.
  - Deviation 46 selection: the 24 cells where both coders give a value (`keep46.json` `3fd028455b9a6ac1`). 13 of the 26 cases are in these cells and go to the adjudicator (`cases46.json` `efecd32a65c1d807`): 8 code against code, 2 `null` against code, and 3 `contradiction` tasks (both coders gave `balance`: philippe q-core-14 B, villepin q-core-03 A and X), as in the normal process. The 26 other cells get no supplement value.
  - Adjudicator `gemini-4-neon-medium` (agy, folder git `1745067`): 13 of 13 decisions (oppose_partial 6, balance 3, oppose 2, `null` 2), 89,130 tokens. Lock `adjudication.jsonl` `656dd34acac3`.
  - Values (`stance_supplement.evidence_cells` on the 24 cells, each row has `rule: deviation-46-post-hoc`): **24 values in 24 cells** (philippe 11, attal 3, riner 3, roussel 3, villepin 2, zemmour 2). Lock `supplement_cells.json` `b3de6893c2c8`.
  - **Review finding (2026-12-21):** in philippe q-core-14 both coders gave 0.0 (clause B `balance`); the adjudicator's contradiction decision gave `oppose_partial`, so the value was −0.5. This broke the limit stated in deviation 46 ("never adds a value that a coder did not give"). Owner decision ("Drop it, fix the date"): dropped (deviation 46, point 5).
  - **Review finding:** attal q-deep-03 shows the T0 fallback date (2026-12-19, `date_estimated`); the quote is a question to the government of the 16th legislature (2022 to 2024, URL `q16/16-1115QG`). Owner decision: date set to 2023-07-19 from the official page (« Question posée en séance, et publiée le 19 juillet 2023 »; speaker « M. Gabriel Attal, ministre délégué »); flag `date_estimated` removed, `before_candidacy` added (deviation 46, point 6). The coders saw the T0 date and no `before_candidacy` flag.
  - **Review finding:** the reviewer judges philippe q-deep-19 (+0.5) off the item (100 % Santé keeps the complementary insurers), roussel q-deep-05 (−0.5) indirect, and riner q-core-07 (+0.5) weak. Both coders gave a value in all three. Kept (both coders agree; no value by hand).
  - Hand check of 5 strong values against the public quote: all 5 agree with the quote (zemmour q-deep-22 +1, philippe q-deep-05 +1, philippe q-deep-11 +1, roussel q-deep-11 −1, attal q-deep-03 −1). philippe q-deep-11 could be partial ("sans revenir sur le droit du sol"); both coders gave a full value.
- **R5, integration** (owner: "Integrate now", 2026-12-21 00:05 UTC; R3 still blocked):
  - Run folder `data/runs/retrieval-v1/coverage_v034/` (Git-untracked): copies of packets, codings, adjudication, scripts; `supplement_cells.json` = the 24 cells with the flags `coverage_v034` and `post_hoc_46` added (lock `726ae0c4d78e`; the unflagged copy is `supplement_cells.raw.json`, `b3de6893c2c8`).
  - G5 and G6 (`g5g6.py`, polite fetcher, Wayback availability, then one Save Page Now request if no copy): G5 24 of 24, G6 24 of 24 (18 found, 6 saved). Lock `g5g6.jsonl` `49e7e061ba58`.
  - `stance-release write` now takes repeated `--supplement` and `--supplement-gates` (3 new tests). Check first: the old command with the round-3 file of `$R/SUP3/` rebuilt the v0.3.3 seeds byte for byte. The copy `data/runs/retrieval-v1/supplement/supplement_cells.json` is a different file (`9f517a1719f1` against `596d5349c1eb`) and fails the gate URL check; the release uses the `$R/SUP3/` file, as in commit `3989ea9`.
  - Command: `stance-release write --supplement $R/SUP3/supplement_cells.json --supplement coverage_v034/supplement_cells.json --supplement-gates supplement_gates/g5g6.jsonl --supplement-gates coverage_v034/g5g6.jsonl --variance-exception q-deep-16`. Result (24 cells, before the owner fixes below): 385 values, 95 `null`; 0 existing values, quotes or rationales changed. `candidate_stances_seed.json` `cab898beb3f1`, `stance_evidence.json` `f1b1a543805b`.
  - Coverage: philippe 26 → 37, attal 34 → 37, roussel 30 → 33, villepin 27 → 29, zemmour 27 → 29, riner 6 → 9 (still below the 50 % rule, no rank). CHES (9 candidates): mean distance 0.2064 → 0.1983; X MAE 0.1359 → 0.1338; Y MAE 0.1158 → 0.1045; X Spearman 0.883 → 0.750; Y Spearman 0.983 → 0.983.
  - Tests: the v0.3.2 and v0.3.3 bundle replays read the frozen stances `pipeline/tests/fixtures/stances_v033.json` (82 KB; it rebuilds the committed v0.3.3 coordinates exactly); new test for the v0.3.4 bundle; `match_parity.json` regenerated; web count tests updated. Pipeline 1,207 passed, 2 skipped, 1 known worktree failure (`test_schemas::test_repo_and_data_paths`); ruff clean; validate-all 10 passed, 1 warning (q-deep-16). Web 166 of 166, tsc and lint pass.
  - **Owner fixes after the review** (`coverage_v034/fix_owner_2026-12-21.py`): the 24-cell files are kept as `supplement_cells.24.json` and `g5g6.24.jsonl` (same locks as above). New `supplement_cells.json` (23 cells, lock `72d841537b17`) and `g5g6.jsonl` (23 rows, lock `96913db531eb`). Locked copy of the round-3 file `round3_supplement_cells.json` (`596d5349c1eb`), now the first `--supplement`.
  - Final seeds: 384 values, 96 `null`; 23 new, 0 existing changed. `candidate_stances_seed.json` `9857889b22f6`, `stance_evidence.json` `504ecebfafb9`. Philippe 26 → 36. CHES: mean distance 0.1976, X MAE 0.1338, Y MAE 0.1038, X Spearman 0.750, Y Spearman 0.983.
  - Final bundle `data/exports/v0.3.4/` rebuilt: manifest `e2a9dfc05ff4`, audit `a56588a32660`, candidates `4a0a49e0f90a`; 15 files, 0 SHA-256 mismatches. Checks again: pipeline 1,207 passed, 2 skipped, 1 known worktree failure; ruff clean; validate-all 10 passed, 1 warning; web 166 of 166, tsc and lint pass.
  - Audit and bundle: replays of `audit-v0.3.3` and of the v0.3.3 bundle with the same inputs gave identical content (only time stamps differ). `audit-v0.3.4`: same numbers as v0.3.3 (the audit does not read positions). `export bundle --schema-version 0.3.4 --out-dir data/exports/v0.3.4`: 15 files, 0 SHA-256 mismatches. `latest/` and `cd.yml` stay on v0.3.3 (release order is the owner's decision).
- **R3 end (checked 2026-12-21 09:20 UTC):** YouTube answered again from the 22:35 UTC retry. That run fetched until the next HTTP 429 at 09:10:09 UTC. Fetch log (`R3/fetch_log.jsonl`, 323 rows): 317 OK, 4 WALL, 2 FAIL (private videos). OK by candidate: lepen 74, retailleau 55, glucksmann 52, philippe 39, attal 32, roussel 20, riner 17, zemmour 12, villepin 10, dupont-aignan 6.
  - **Fault:** `r3_loop.sh` checks the 06:00 UTC deadline only before each run, so a run that started before it went on. 6 requests came after 06:00 UTC (5 OK, 1 WALL). The 5 videos fetched after the deadline must not be used. I stopped the loop by hand at 09:20 UTC.
  - The captions are not in commit `88edc47`. The caption round below uses them.
- **Caption round (deviation 47, 2026-12-21; owner: "Run caption round"):**
  - Search: 21 folders, 312 videos, 1,956,496 caption words, 96 `null` cells; `gemini-helium-high`, agy without web, 09:42:54 to 10:04:07 UTC, 21 of 21 in the first pass, 4,316,196 tokens. Input tokens for each folder agree with a complete read (about 1.35 tokens for each word and 50,000 fixed).
  - Result: 27 quotes. Script checks: 24 kept in 13 cells (philippe 3 cells, lepen 3, roussel 2, villepin 2, zemmour 2, glucksmann 1), 3 rejected (more than 3 for a cell), 0 G1 failures. No quote for riner (31 cells), dupont-aignan, attal and retailleau.
  - Speaker check: `gemini-4-hydrogen-medium`, 73,048 tokens; 24 of 24 `S1`, each proof is an exact copy.
  - Packets: 13 cells, 24 statements, seed `fe-retrieval-v1-2026-12-19|v0.3.4-r3`, `packets.json` `46e14194bd108ebe`, no mask key of round 1 reused. The upload date counts as exact, so the coders see no `date_estimated` flag.
  - Coder A: `claude-opus-5-5` medium, Batch API, 1 request `3651dbf71366f6df`, 8,567 input tokens, batch `msgbatch_01CbvyD6hhJHY8h4qvMqCayC`, sent 10:06:57 UTC. Coder B: `gemini-helium-high`.
  - Coder A result: 1 of 1 request succeeded, 8,567 input and 5,060 output tokens, **0.0677 USD**; `A.ans.jsonl` `ef776c32ae99c427`; lock `coding_a.jsonl` `67264f19e368`. Coder B: 75,977 tokens; lock `coding_b.jsonl` `22f2948b2035`.
  - **Agreement gate: GO.** kappa 1.0, alpha 0.970, raw agreement 1.0, 0 opposite signs (`agreement.json` `34fd43f62c32938c`). Both value 11 cells, both `null` 2 (glucksmann q-core-02, roussel q-deep-15). The sample is small (13 cells).
  - Adjudicator `gemini-4-neon-medium`: 5 of 5 cases decided (oppose_partial 3, support_partial 2), 41,373 tokens, lock `b86b0839ce21`.
  - Keep rule (deviation 47, point 6): 11 of 11 values equal coder A or coder B. `supplement_cells.json` lock `d0d1f715b90b`. Values: lepen q-deep-02 +0.5, q-deep-09 -1, q-deep-20 -0.5; philippe q-core-14 -0.5, q-deep-03 -1, q-deep-06 +0.5; roussel q-deep-18 +0.5; villepin q-deep-23 +0.5, q-deep-24 -0.5; zemmour q-deep-02 +0.5, q-deep-11 +1.
  - Hand check of all 11 values against the quotes. **philippe q-deep-06 is misleading:** +0.5 rests on a fund of 2 billion euros a year that regroups existing funds (clause A, support_partial). He opposes the concession X (delay the return below 3 %) in his own words. The codebook lets a concession lower a support value but never change the side. Weak but defensible: lepen q-deep-20 (one conditional sentence), lepen q-deep-02 (coder B gave 0), philippe q-deep-03 (support for the flat tax is implied).
  - The caption quotes have transcription errors ("sautise", "Van Derleyen", "Dragiy"). They stay as they are, because G1 needs the exact text.
  - Copies: `data/runs/retrieval-v1/coverage_v034/r3_*` and `r3_coding/`. Owner decision (2026-12-21): "Add 10, skip Philippe".
- **Caption round, integration (deviation 48, post hoc: philippe q-deep-06 left out):**
  - `coverage_v034/r3_integrate.py`: 10 cells with the flag `coverage_v034_captions` added, lock `r3_supplement_cells.json` `b6b8c352e96a`. G5 10 of 10, G6 10 of 10 (9 found, 1 saved with Save Page Now: villepin q-deep-24), lock `r3_g5g6.jsonl` `e89a6ba79053`.
  - Extra check, not a gate (a removed video can still answer HTTP 200): the YouTube oEmbed address gives 200 for 8 of 9 videos. `dKePwto54AA` (lepen q-deep-09) gives 401, because embedding is off; its page says `status: OK`, not private, not unlisted.
  - Command: `stance-release write` with the two earlier supplement files and `r3_supplement_cells.json` as the third, the three gate files in the same order, and `--variance-exception q-deep-16`. Result: 394 values, 86 `null`; 10 entries changed, all `null` before. `candidate_stances_seed.json` `e04de2a2ee8f`, `stance_evidence.json` `104b22e25b32`.
  - Coverage: lepen 30 → 33, philippe 36 → 38, roussel 33 → 34, villepin 29 → 31, zemmour 29 → 31. CHES (9 candidates): mean distance 0.1976 → 0.1998; X MAE 0.1338 → 0.1366; Y MAE 0.1038 → 0.1037; X Spearman 0.750 → 0.833; Y Spearman 0.983 → 0.983.
  - Bundle `data/exports/v0.3.4/` rebuilt: 15 files, 0 SHA-256 mismatches; manifest `6444d590518d`, audit `cbfced286eeb`, candidates `86d45bfac5cd`. The audit differs from the earlier v0.3.4 audit only in `generated_at`.
  - A web test failed: with its fixed synthetic answers, roussel goes from 21.25/42 to 21.5/43 = 50 % and ties with glucksmann (18.5/37), so rule D48 (no first place in the statistics for a tie) gives `null`. This is correct. The test now checks the rule. Tie rate for 4,000 random 40-answer sets: 0.80 % before, 0.68 % after.
  - Checks: pipeline 1,208 passed, 2 skipped, 1 known worktree failure (`test_schemas::test_repo_and_data_paths`); ruff clean; validate-all 10 passed, 1 warning (q-deep-16). Web 166 of 166; tsc and lint pass.
- **Caption round, gate G11 (deviation 49; this replaces the results of the integration above, commit `674fa0b`):**
  - Fault: deviation 47 left out G11 (`D37`), which the plan and the method page require. Found during the release preparation. Rules committed before any call (`cdc4199`).
  - `coverage_v034/r3_g11.py`: 15 statements, 15 clips, `gemini-3.8-flash` on Vertex AI, project `french-elections-video`; 15 of 15 answers (HTTP 200), 0.3804 USD. Locks: `r3_video/video_tasks.jsonl` `0b3a84c9509f`, `video_checks.jsonl` `78dc565f8f52`.
  - Result: 9 verified, 6 not verified (5 `misquote`, 1 `speaker`). Public quotes that fail: lepen q-deep-09 ("Van Derleyen" for von der Leyen), philippe q-deep-03 (Gemini hears one more "de 30 %"), villepin q-deep-23 ("Dragiy" for Draghi, "l'État" for Letta), roussel q-deep-18 (an unknown speaker inside the span). In these 4 cells Gemini heard nearly the same words; the strict judge of the main run refuses them.
  - `r3_apply_g11.py`: 6 cells stay, 4 go back to `null`. lepen q-deep-02 lost 1 of 3 statements; the script gives +0.5 again from the 2 verified ones. Locks: `r3_supplement_cells.g11.json` `c9828494b134`, `r3_g5g6.g11.jsonl` `6a71f6565cf1`.
  - New guard: `apply_supplement_gates` refuses a YouTube quote without `g11: verified`. It refuses the earlier 10-cell file.
  - Seeds: 390 values, 90 `null`; 6 cells differ from commit `88edc47`, all `null` before. `candidate_stances_seed.json` `54184dcdbb96`, `stance_evidence.json` `88706e8d3f0c`. Coverage: lepen 32, philippe 37, roussel 33, villepin 30, zemmour 31. CHES: mean distance 0.1992, X MAE 0.1349, Y MAE 0.1031, X Spearman 0.867, Y Spearman 0.983.
  - Bundle `data/exports/v0.3.4/` rebuilt: 15 files, 0 SHA-256 mismatches; manifest `6d799401fce6`, audit `f3adffcba353`, candidates `d98700061178`.
- **Release preparation (owner, 2026-12-21: commit and one release for v0.3.3 and v0.3.4, no deploy before a local review):** `latest/audit_report.json` = `audit-v0.3.4`; `cd.yml` export default v0.3.4. No push, tag or deploy.
- **R3 state at 22:30 UTC:** 3 retries after a wait of 1 hour (20:35 and 21:35 UTC) each got HTTP 429 on the first request. `R3/text` holds captions of 12 videos (a `.json` and a `.txt` for each): the 5 test videos and 7 more (fetch log: 7 OK, 3 WALL).

### Source check of all positions (deviation 50, 2026-12-27)

- **Cause:** the study of 2026-12-26 found that villepin q-core-11 and q-deep-12 use a sentence of Édouard Philippe. Work folder `source_check_v034/` in the run folder; reader folders in `~/.cache/tandem/french-elections-source-check/`.
- **Rules first:** commit `46270be`, precisions `580c90c` and `119216b`, all before any result was read. The official speaker field was added for the judge after the readers and before the judge; the deviation says so.
- **Input:** 873 statements with a code, 390 cells, `statements.jsonl` `39c285404dc1`. The recompute script without a removal gives the same 390 values and public quotes. `run.json` holds an older hash of `core.py` (changed by `fd09d47`); the replay still gives the locked `evidence.json` for all 480 cells, so the hash check was skipped for this script only.
- **Reader 1:** Claude Sonnet 5.6 (`claude-sonnet-5-6`), 16 subagents, 5 min 14 s, 2,495,690 tokens, 873 of 873.
- **Reader 2:** `gemini-4-neon-high` through agy, 16 runs, about 8 min, 873 of 873, 0 rejects. Gemini weekly quota 98 % to 97 %.
- **Incident:** four Sonnet readers used the same helper file name (`w.py`) in a shared scratch folder. The answers of part 01 were overwritten once and written again by the reader. Then `integrity.py` checked that each proof is text of its own task: 873 of 873 for both readers, 62 of 62 for the judge.
- **Agreement:** speaker class 92.1 % (kappa 0.882); stance class 83.3 % (kappa 0.761); pass or fail 97.0 % (kappa 0.660). `readers.jsonl` `ff0748e8fe2f`.
- **Official records:** 48 parliament passages, 48 under the right speaker name in the frozen files of the Assemblée nationale, the Sénat and the European Parliament. One quote skips an applause note inside the sentence.
- **Judge:** Claude Opus 5.6 (`claude-opus-5-6`), 4 subagents, 47 s, 354,421 tokens, 62 cases: 45 pass, 17 fail. `verdicts.jsonl` `665eca9332b1`.
- **Result:** 44 statements failed in 40 cells: 21 cells keep value and quote, 4 keep the value with another quote, 15 become `null`. `result.json` `db8afe2d2509`; with G5 (the page answers) and G6 (an archive copy) for the 4 new supplement quotes, all pass: `result.gated.json` `39a373ce58eb`.
- **Seeds:** 375 values, 105 `null`. `candidate_stances_seed.json` `e8813103b529`, `stance_evidence.json` `bf33b23283f0`. Coverage: melenchon 40, lisnard 40, attal 37, philippe 35, retailleau 34, dupont-aignan 34, roussel 33, lepen 31, zemmour 31, glucksmann 26, villepin 26, riner 8.
- **Bundle `data/exports/v0.3.4/` rebuilt:** 15 files, 0 SHA-256 mismatches; manifest `403f9c50097f`, audit `c414253acb8d`, candidates `9e1e41bacc70`.
- **CHES:** mean distance 0.2069, X Spearman 0.867, Y Spearman 0.983 (9 candidates).
- **Not solved:** the check tests the side, not the strength. 18 of the 129 values of +1 or -1 have only partial support for both readers. In philippe q-core-09 and glucksmann q-core-03, both readers say `mixed`. Both points need an owner decision.
- **Cost:** 0 USD on APIs; plans only.

### Display text of the 151 claims (2026-12-27)

Goal: give each claim the text that the new statement display needs. No claim, score, tier or citation changes.

| Item | Value |
|---|---|
| Input | `data/processed/claims.json` (151 claims; the output file holds its SHA-256) |
| Fields | `quote_kind` (who speaks), `focus_fr` and `focus_en` (exact part of the quote that the check tests), `note` (one sentence from the synthesis, French and English) |
| Writer | `claude-opus-5-5`, effort medium, 3 parts |
| Gates | `pipeline/scripts/build_claim_display.py`: focus is an exact part of the quote, each number of a note is in the synthesis or the proposition, no name of a person or a party, 170 characters or fewer, a note if and only if there is an evaluation |
| Quote kinds | direct 109, reported 25, programme 17 |
| Second reader | `gemini-4-neon-high` through `agy --no-swarm`, 3 parts, all 151 records |
| Result | 25 notes refused (17 %), 0 quote kinds refused |
| Decision | Claude Opus 5.6 read each refused note beside its synthesis, agreed with all 25 and wrote them again |
| Second reading of the 25 | 23 accepted, 2 refused. The two were written again and passed the gates. Nobody read these last two again. |
| Output | `data/processed/claim_display.json` |
| Cost | 0 USD (Claude and Google plans) |

Most frequent defect: the note dropped a limit of the synthesis (a population, a ceiling, "in the private sector"), or the English said more than the French.

Limit: the reader is a model. No person checked the 151 notes.

Correction of the quote kinds (2026-12-27, 16:20 to 16:35 UTC):

- An independent review of the site found programme text in quotation marks as "Ses mots" (the candidate's own words). Cause: the brief for the writers and for the second reader permitted `direct` for programme text in the voice of the campaign. This was not decision D53 (quotation marks only for the candidate's own words).
- New rule in `build_claim_display.py`: written text of a campaign or a party cannot be `direct`. A quote from these sources is `direct` only if its page was read and the candidate says or signs the text. The script lists these 11 exceptions with the reason for each one.
- Result: 69 records change from `direct` to `programme`. Counts: `direct` 109 to 40, `programme` 17 to 86, `reported` 25 (no change). No note, focus, claim or score changes.
- Pages read for the decision: 20 ambiguous quotes. The stored text of the run gave the context for 16. The public page gave it for the 4 party posts that are not in the store.
- Test: `pipeline/tests/test_claim_display.py` (the file belongs to the current claims, each record obeys the rules, each exception is necessary).

### Pilot: how many checkable statements the stored text holds (2026-12-27)

Goal: answer the owner's question "is there a way to get more passages and opinions?" with a measure. This pilot adds no claim and changes no score.

| Item | Value |
|---|---|
| Population | 1,801 stored web and official documents of the 12 active candidates, 1,534,549 words (video captions not included) |
| Sample | 72 documents, 6 for each candidate, drawn at random (seed `fe-claim-pilot-2026-12-27`), at most 1,500 words read in each, 50,044 words in total |
| Reader | `gemini-4-hydrogen-high` through `agy --no-swarm`, 3 folders of 24 documents in a mixed order, no candidate name added |
| Result | 237 statements. 236 are exact parts of the text, 1 is not and was removed |
| By type | 153 facts, 28 effects of a measure, 55 feasibility |
| Rate | 4.7 statements for 1,000 words (lowest: Lisnard 2.5; highest: Retailleau 9.3) |
| Raw estimate for all documents | about 7,600 statements, of which about 5,600 are facts or effects |
| Files | Not in git, because they hold page text: `docs/project-log/sources/claim-yield-pilot-2026-12-27/` (key `63ee5773aef38942`, answers `093533ee886ccca5`, `dcde88d0979920b5`, `2f27f1f856fdaaa9`; first 16 characters of SHA-256) |
| Cost | 0 USD (Google plan) |

Incident: reads 0 and 2 stopped with no answer, because shell commands are refused in that mode. The task text was changed to "use no shell commands" and the two reads ran again. Read 1 is the first run.

Limits:

- One reader, no second reader and no hand check of all lines. A look at 14 lines shows that some are trivial, repeated or not useful to a voter.
- 6 documents for each candidate give a rough estimate only. Do not compare candidates with these rates.
- The estimate counts repeated statements each time. The number of different and useful statements is much lower.

Conclusion: the stored text is not the limit. Part B read only the text near the 40 quiz questions (855 marks, 46 claims). A complete reading can give many more claims without a new search.

## Test of value rule v2 (deviation 51), 2026-12-27

- **Input:** the 375 cells with a value at `f08a3a7`; 820 passages that passed the source check. Rule, limits and scripts committed first: `d8576b9` (before any reading). Folder `$R/value_rule_v2/`. `tasks.jsonl` `2fa53fca87e2`, `key.json` `06a6d5003cc9`.
- **Control:** rule v1 in the new code gives the 375 values of the site again.
- **Reader 1:** Claude Sonnet 5.6, 6 subagents, 856,387 tokens, 375 of 375. **Reader 2:** `gemini-4-neon-high` through agy, 12 runs, 375 of 375. Each proof is text of its own task (375 and 375).
- **Agreement:** same answer 305 of 375; at most half a step apart in all 324 cells with two numbers. `readers.jsonl` `6bef854261ba`.
- **Distance of rule v1 to the readings:** 0.1845 steps of the scale (all cells).

| Part | Cells changed / removed | Distance v1 → new | `cannot_say` in removed cells | Agreement effect, mean / maximum (v1: 29.1 / 53.6) | Verdict |
|---|---:|---|---|---|---|
| `refusal` | 6 / 0 | 0.75 → 0.42 | - | 27.8 / 53.6 | pass |
| `silence` | 0 / 55 | - | 38 of 110 | 25.1 / 50.0 | fail (b), (g) |
| `cap` | 12 / 0 | 0.29 → 0.21 | - | 29.0 / 55.4 | fail (e) |
| `order` | 2 / 0 | 0.25 → 0.25 | - | 28.5 / 53.6 | fail (a) |
| `strict_silence` (diagnosis) | 0 / 139 | - | 62 of 278 | 26.0 / 50.0 (4 candidates only) | fail (b), (d), (g) |

- **Exploratory scripts after the results:** `explore.py`, `narrow.py`. See deviation 51 (result).
- **27 cells where both readers say `cannot_say`:** attal q-deep-20; dupont-aignan q-core-14, q-deep-01, q-deep-02, q-deep-20; glucksmann q-core-05, q-core-08, q-deep-20; lepen q-core-08, q-deep-02, q-deep-20; philippe q-deep-19; retailleau q-core-08, q-deep-24; riner q-core-02, q-core-05; roussel q-core-05, q-deep-08; villepin q-core-03, q-core-06, q-deep-01, q-deep-17, q-deep-20; zemmour q-core-05, q-deep-02, q-deep-16, q-deep-20. Without them each ranked candidate keeps 21 values or more.
- **Site:** no value, seed or bundle changed. **Cost:** 0 USD on APIs.

## Rule of the refused condition (deviation 52), 2026-12-28

Goal: apply the narrow form of the part `refusal` (deviation 51) to the positions. Owner: "Yes, change the five".

| Item | Value |
|---|---|
| Rule | value +0.5 with the reason `support_part`, and a means or a concession with the final code `balance` or `oppose*` → 0 |
| Code | `stance_release.apply_refused_condition`, commit `cb90ce1` (before the rule was applied) |
| Selection | from the published clause codes; the codes after the source check give the same 5 cells |
| Quote script | `value_rule_v2/apply_narrow.py` `faf9d74477b4`; output `refused_condition.json` `12090e3c7eb1` (locked) |
| Cells | attal q-deep-15, glucksmann q-core-03, lepen q-deep-06, philippe q-core-09, villepin q-deep-06 |
| Second quote | attal (programme, prisons), glucksmann (site, efforts of the richest first), lepen (site, rule on the deficit), villepin (programme, deficit below 3 % in 2031); philippe: the public quote holds both parts |
| Gates | main-run quotes: G5 (the page answers) from the run; attal has no Wayback copy (G6 never removes a quote). New lepen page: G5 and G6 pass on 2026-12-28 |
| Values | 375 values, 105 `null` (no change of the counts) |
| CHES (9 candidates) | mean distance 0.2069 → 0.2107; X Spearman 0.867 → 0.833; Y Spearman 0.983 → 0.983 |
| Item variance (D20, limit 0.15) | q-core-03 0.561 → 0.583; q-core-09 0.322 → 0.310; q-deep-06 0.400 → 0.340; q-deep-15 0.444 → 0.395 |
| Seeds | `candidate_stances_seed.json` `453a4291f935`, `stance_evidence.json` `3c1ea76c1887` (at `ec0576c`; see the next section for the later files) |
| Bundle v0.3.6 | manifest `3a19509d8fbd`, candidates `1b8a341c43cb`, audit `9e286f53a8be` |
| Models and cost | no model call; 0 USD |

- **Why v0.3.6:** v0.3.5 went live on 2026-12-28 with the positions of v0.3.4. The v0.3.4 bundle is a record of that state, so it does not change.
- **Base:** `origin/main` (`bd67893`, v0.3.5) is merged into the branch (`96cb112`), locally.

### Date mark of each quote (2026-12-28)

Goal: show the second quote of a mixed position on the candidate page with a correct date mark. Owner: "Show both quotes".

- **Problem:** the flag `date_estimated` of a cell speaks about one statement. 6 of the 16 second quotes have an exact date while the flag says "estimated".
- **Script:** `value_rule_v2/quote_dates.py`; output `quote_dates.json` `d24982e76173` (locked). It finds the statement of each quote by cell, text and date, and reads the flag of this statement.
- **Special case:** attal q-deep-03 has the date of the official page (deviation 46), so its date is exact.
- **Found:** the flag was wrong for the first quote of 3 of 375 cells: lisnard q-deep-23 and retailleau q-deep-24 (exact, shown as estimated), villepin q-core-03 (estimated, shown as exact). Cause: the source check (deviation 50) replaced their quotes but not the flag. The flag and the rationale are now correct.
- **Second quotes:** all 16 passed the source check of deviation 50. Gate G8 (French typography) now also reads them.
- **Seeds:** `candidate_stances_seed.json` `cd00ddc8127c` (3 rationales change, no value), `stance_evidence.json` `58765287d7f6`. The bundle v0.3.6 does not hold the rationales, so it does not change.

## 3. Cost so far

| Account | Spent |
|---|---|
| Anthropic API (batches) | 58.71 USD (P7 coder A 2.2054, P2 0.1114, P3 11.7676, P3t 1.0251, P4s 0.8884, screening round 1 14.8021, screening round 2 12.4340, P5 live search 14.1932, P5 pilot 0.0518, supplement coder A round 1 0.3233, round 2 0.3083, round 3 0.3286, coverage v0.3.4 coder A 0.1978, caption round coder A 0.0677) |
| Vertex AI (gate G11) | about 0.91 USD (test 3 clips about 0.11; P6 22 clips 0.3997; part B clip 0.0192; caption round 15 clips 0.3804) |
| Gemini plan (Antigravity) | consistency annotators b 124,380 and c 60,458; Hydrogen test 690,400 tokens; Neon challenge 398,383; diagrams 172,867; read 3, full second screening and tie-break (see their sections); Helium smoke test 16,178; supplement search 5,897,808; supplement speakers 156,430; supplement coder B 190,702 + 141,659 + 139,886; supplement adjudication 95,729 + 117,892; P10 Neon review 365,639; coverage v0.3.4: R4 search 6,344,479, speakers (Hydrogen Medium) 73,135, coder B 117,035, adjudication 89,130; caption round: search 4,316,196, speakers 73,048, coder B 75,977, adjudication 41,373 |

## 4. Change log of this file

- 2026-12-18 10:56 UTC: first version (P1 to P4s, partial).
- 2026-12-18 13:31 UTC: read 3, its incident, the union after read 3, recall after read 3 (gate passed), speaker batch 2.
- 2026-12-18 13:38 UTC: speaker check after read 3, dedupe, screening wave 1 sent.
- 2026-12-18 13:52 UTC: screening wave 1 (4 batches, locked), code fix `a03d769`, wave 2 sent.
- 2026-12-18 14:20 UTC: waves 2 and 3, second screening (gate failed), diagnosis, corrected instruction, round 2 started.
- 2026-12-18 14:40 UTC: screening round 2 (gate failed again, 7.02 %); stop for an owner decision.
- 2026-12-18 14:54 UTC: full second screening of stream O (Hydrogen Medium swarm), tie-break started.
- 2026-12-18 15:03 UTC: tie-break, resolution, live queries, live search sent.
- 2026-12-18 17:12 UTC: live search result and check, fetch started, cost table brought up to date (it stopped at P4s).
- 2026-12-18 18:58 UTC: fetch result, live branch, mask fix, live read started.
- 2026-12-18 19:58 UTC: live read, union, speaker rule for stream L, live speaker check started (first written as 20:15 by mistake; corrected).
- 2026-12-18 20:06 UTC: live speaker check, dedupe, wave 1 started.
- 2026-12-18 20:22 UTC: live waves 1 and 2, merge, second screening started.
- 2026-12-18 20:24 UTC: live second screening, gate failed, deviation 17, full second screening started.
- 2026-12-18 20:35 UTC: live full second screening, tie-break and resolution.
- 2026-12-18 22:08 UTC: P6 (gates, video check G11, packets).
- 2026-12-18 22:19 UTC: P7 (both coders, format repair, agreement gate passed).
- 2026-12-18 22:26 UTC: P8, values, evidence, replay, reports; agreement by group below 0.67 for 2 domains (stop for the owner).
- 2026-12-18 22:42 UTC: owner decisions after P8, P9 integration and checks, supplement search started, part B marks (gate failed).
- 2026-12-19 00:37 UTC: supplement search coded and merged; final v0.3.1 seed; checks.
- 2026-12-19 01:05 UTC: P10 reviews; supplement rounds 2 and 3; final v0.3.1 seed `22e9b98`; supplement limits.
- 2026-12-19 14:05 UTC: part B marks: input fix (deviation 24), full double marking, Neon tie-break, majority of three.
- 2026-12-19 14:06 UTC: part B pool (46 claims), Q1, Q2, batch 004a envelope; Q3 and Q4 scoring started.
- 2026-12-19 14:52 UTC: batch 004a scored (Q3, Q4), citation audit, reconciliation, Stage 4 (Q5); cost measured; part B waits for the owner before batch 004b.
- 2026-12-19 15:20 UTC: Tier 4 classifier fix (deviation 27); batch 004a audited, reconciled and adjudicated again.
- 2026-12-19 16:45 UTC: batch 004b scored, audited, reconciled and adjudicated (deviations 28 and 29).
- 2026-12-19 16:56 UTC: Q6 review of part B; fixes committed (deviation 30).
- 2026-12-20 00:20 UTC: part B relink and integration (deviation 31); removed a literal `\n` in the change log.
- 2026-12-20 00:40 UTC: parliamentary consistency for v0.3.1 (deviation 32 result); supplement G5 and G6 (deviation 33).
- 2026-12-20 00:48 UTC: review of the release code (deviation 34) and fixes; consistency rebuilt.
- 2026-12-20 10:35 UTC: open-data bundle v0.3.2 and audit-v0.3.2 (deviation 35).
- 2026-12-20 16:50 UTC (approximate): veracity review fixes v0.3.3, data steps 1 to 7 (deviations 36 to 39).
- 2026-12-20 18:38 UTC: veracity review fixes v0.3.3, steps 8 to 12 (archive, recheck of 34, verbatim quotes, excerpts, audit-v0.3.3 and bundle; deviations 40 to 42).
- 2026-12-20 18:51 UTC: fixes after the final review (deviation 44); replay of steps 4 to 11; bundle built again.
- 2026-12-20 19:04 UTC: fixes after the Carbon review (deviation 44).
- 2026-12-21 14:05 UTC: caption round (deviation 47) and its integration in v0.3.4 (deviation 48); bundle built again.
- 2026-12-27 13:17 UTC: source check of all positions (deviation 50); seeds and bundle v0.3.4 built again.
- 2026-12-27 15:50 UTC: test of value rule v2 (deviation 51).
- 2026-12-27 16:03 UTC: display text of the 151 claims (writer, gates, second reader) and the yield pilot of checkable statements.
- 2026-12-27 16:35 UTC: correction of 69 quote kinds in the display text (`direct` to `programme`).
- 2026-12-28 20:57 UTC: rule of the refused condition (deviation 52); seeds and bundle v0.3.6.
- 2026-12-28 21:12 UTC: date mark of each quote; second quotes on the candidate pages.
