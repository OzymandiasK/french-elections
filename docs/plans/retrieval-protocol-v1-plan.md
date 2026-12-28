# Plan: retrieval protocol v1 (staffing and packages)

**Status:** stage 2, part A runs since 2026-12-17 (orchestrator Opus, high; second orchestrator `gemini-4-neon-high`). P5 runs (2026-12-18 15:10 UTC).
**Part A branch:** `claude/retrieval-part-a-be9d48`. **Part A run folder:** `~/.cache/tandem/french-elections-2026-12-17-2050`.
**Date:** 2026-12-17. **Branch:** `tandem/retrieval-protocol` (local, from `main` at `3188c49`).
**Run folder:** `~/.cache/tandem/french-elections-2026-12-17-1609`
**Protocol:** [`docs/retrieval-protocol-v1.md`](../retrieval-protocol-v1.md)

## 1. Goal

Find and select evidence for the 40 quiz positions of all 12 active candidates, with one procedure. Stage 1 makes the protocol. Stage 2 runs it, only after a yes of the owner.

### 1.1 Decisions of the owner (2026-12-17)

| Point | Decision |
|---|---|
| Start | Part A starts now, in a new session. Orchestrator: Opus, high. |
| Second orchestrator | `gemini-4-neon-high` replaces Carbon, also in P10. Coder B stays `gemini-4-hydrogen-high`. |
| Cells | All 480. The method must be deterministic (protocol, section 0.3). |
| The 8 items with the first cut | Accepted |
| `D49` | **Accepted** (2026-12-17). Write it in `decisions.md` with notes at `D15` and `D20`. Update `methodology.md` and the method page (FR, EN). This text goes live only together with the new positions. |
| `D37` | **Conditional** (2026-12-17). Test the captions before the lock (section 1.2). Pass: write the change of `D37` and go on. Fail, or too few references: stop and ask the owner with the numbers. |
| Anthropic Message Batches API | **Approved for part A** (2026-12-17). Use it for the Claude steps that need only their input: P3, P3t, P4s, P4a, P4b, P7A, P8. Subagents stay for steps with web, files or images. Gemini stays coder B. One small script. Lock each request and answer file. Count tokens and estimate first, run one small batch, compare. Stop and ask if part A would cost more than $100 (limit of the parent session). Access through the owner's `ant` sign-in (profile `default`, workspace "Default"), no key file; never print or copy a credential, never give it to an agent. Only public texts. Count the cost from the `usage` of each batch, because the Console mixes projects. Test batch (2 requests, 130 input tokens each): Sonnet 200 output tokens $0.0011, Opus 198 output tokens $0.0022. |
| Effort of the API steps | **Medium** (2026-12-17) for Sonnet 5.5 and Opus 5.5 in all batch steps (P3, P3t, P4s, P4a, P4b, P7A, P8), all through the Batches API (50% discount). Subagents on the Claude plan, the orchestrator and the Gemini models do not change. Stage 1 tested coder A at high, so it does not prove medium. Gates do not change. If a gate fails at medium, report to the owner before a change of effort. Decided before the lock and before any real batch. |
| Complete reader (P3) | **Always `gemini-4-hydrogen-high`** (D50, owner decision 2026-12-18). Sonnet at medium effort failed the recall test two times (0.81 and 0.83). On the first test, Hydrogen High alone gave 0.94 and the union with Hydrogen 0.98. Before the full read, Neon High challenges the Opus check reader on a sample of the recall documents. |
| The 8 items with the first cut | Accepted (repeated) |
| Table of party leaders | The owner checks the 12 lines before the lock. Owner answers of 2026-12-17: Zemmour is a candidate from 2026-09-17 (accepted). Hydrogen check of the 12 lines done: all candidacy dates now use the first clear public statement, confirmed on an opened page (Dupont-Aignan 2025-03-08, Glucksmann 2026-08-23, Retailleau 2026-02-12); party nominations are a separate role with no S3. Mélenchon's founder role no longer gives S3 (protocol 4.1). Villepin (owner, 2026-12-17, final): the Mélenchon rule applies; his founder role is information only, and La France humaniste texts are S3 only from 2026-11-20. Candidates under 2 % (owner, 2026-12-17): all 12 stay in the data, and Dupont-Aignan gets the same procedure, model runs included. The site gets a filter that hides candidates under 2 %, on by default (details wait for the owner; not built). Websites: the access check is dropped. Stream O must take the 2027 programmes (linked PDF files with hash) and report, for each candidate, if a 2027 programme exists; add villepin.fr, lisnard2027.fr, gabrielattal.fr, melenchon.fr and lafranceinsoumise.fr; keep mlafrance.fr rejected; rassemblementnational.fr is walled if a normal request fails, and files the owner saves by hand get the flag owner_assisted (package PRG). D37: open; the owner asks about the Gemini API, which reads public YouTube URLs but needs a key and paid calls (not approved). Gate G3 is fixed and tested again in the meantime (package G3). The codebook is not locked. |
| Five law lines with no source | The owner refused "owner checked". Open official pages (Sénat, Assemblée, Commission), correct the lines and fill `sources`. Mark a part with no source as "no source found".  Done on 2026-12-17 (`fd065e1`): all 40 lines have sources. Parts with no source: free choice of private schools (q-core-06 B), State steering of sectors (q-core-08 B, X), final 2025 PAC text and absence of binding targets (q-deep-08), absence of a quota (q-deep-18). |
| Versions | Free choice: `v0.3.1` for positions, `v0.3.2` for claims |
| Positions without a quote | Show the label "evidence under review" (built: commit `4d78779`) |

### 1.2 Caption test for `D37` (rule written before any result)

1. **Sample.** About 60 passages with policy content from stream V, by seed: all 12 candidates where supply permits, all 5 channel groups.
2. **Reference.** A text that does not come from the automatic captions: human subtitles, the official report of the Assemblée or the Sénat for a filmed speech, or a published exact quote of the same interview. Report the candidates and groups without a reference.
3. **Measure.** Errors that change the meaning (negation, number, unit, direction verb, name), word errors, and wrong speaker decisions.
4. **Planted errors.** Put known errors of each type into copies of reference passages. Gate G3 must catch all of them.
5. **Pass.** At least 95% of the passages keep their meaning, at most 5% wrong speakers, and G3 catches all planted errors.
6. **Too few references.** Fewer than 30 passages with a reference, or fewer than 3 groups: stop and ask the owner.

**Result of 2026-12-17: too few references.** 54 passages by seed `fe-caption-test-2026-12-17`, 12 candidates, 5 groups. 17 have a reference (11 human subtitle tracks, 1 shortened track, 5 Sénat or Assemblée reports, 0 press quotes), from 3 groups. For information: meaning kept 16/17, wrong speakers 2/17, word error rate 0.105. G3 faults: no name check (0/11 planted name changes caught), 11/21 false rejections of reference texts. The owner decides. D37 does not change. Report: `~/.cache/tandem/french-elections-2026-12-17-2050/CAP/report.md`.

**G3 fixed on 2026-12-17 (`a366451`).** New rules: a name check (identity words in both directions, and capitalised words of the display text), direction pairs with prefixes (investir/désinvestir and others), and number normalisation ("3 000" = "3000", number words to digits). Negation words are unchanged. Planted-error test on the same 21 passages, caption as input (the real use): 62/62 caught (negation 21, number 18, unit 7, direction 5, name 11), 0/21 false rejections. Reference as input: 14/21 rejections of unchanged texts, mostly dropped "ne" or "plus" in speech and name spellings. This does not decide D37.

## 2. What the tests on 2026-12-17 showed

All tests wrote only to the run folder. They are test samples and not results.

| Question | Result | Effect on the plan |
|---|---|---|
| Can workers open sources? | Claude workers: web search with an exact domain filter, but no raw page. Antigravity workers: search summaries only, no page, no video. All have `curl` and `yt-dlp`. | Scripts retrieve. No retriever swarm. |
| Can we search the press? | 18 large press sites refuse our tools. The search tool accepts more sites of the right than of the left. | Stream W uses public sitemaps of 6 open hosts |
| How many videos exist? | From 70 (Riner) to 466 (Le Pen) videos of 600 s or more, on 21 channels, any date | 8 videos for each group and candidate |
| How many passages? | 59, 266 and 1,555 for 3 candidates on a part of the sources. With the limit of 24 for each cell: 59, 264 and 653. | About 8,000 passages to screen |
| Do fixed patterns find enough? | No. First version: 61% of 194 stored quotes. After one repair: 67% of the extracts of a complete reading of 33 documents. | A second channel reads all documents |
| How much is useful? | 3 of 52 screened passages qualify | Better cleaning, and a second screening of the empty cells |
| Do two coders agree? | See section 5 | Two families, clause codes, a script for the value |

## 3. Comparison of the splits

| Split | Bias | Duplicates | Context of one worker | Cost | Decision |
|---|---|---|---|---|---|
| By candidate (12 workers) | High. One worker knows one person, sees 40 answers in a row and builds a picture of a family. Strict and generous workers look like differences between candidates. | Low | About 670 passages, 280,000 tokens | 1.0 | Rejected |
| By political family (4 workers, used in `v0.2.0`) | Highest. 53 of the 62 missing quotes in `deepen_pool` came from one of the 4 workers. | Low | 700,000 tokens, not possible in one context | 1.0 | Rejected |
| By type of source (4 workers) | Medium. One worker sees only party texts, and another only interviews. | High. The same sentence is in a video and in a press page. | Very unequal | 1.2 | Rejected for agents. Used for the scripts, where it has no cost. |
| **By policy domain, in mixed batches** | Low. One worker uses one measure for all 12 candidates. A strict worker is strict for all. | Low after the script | 160 passages, about 70,000 tokens | 1.0 | **Chosen** for screening and live queries. The complete reading uses mixed batches of documents. |
| By item (40 workers) | Lowest | High. One passage is often relevant for 2 or 3 items. | Small | 1.3 | Rejected: more cost, and no better test result |

**Why 0 retriever agents.** Carbon first proposed 8 live retrievers. A third person cannot repeat the choices of an agent, and the tools give unequal access. A script gives the same result each time. Agents search only in the weak cells, with 3 fixed queries. Agents read the frozen documents, and they do not choose them.

## 4. Staffing

**Limits.** At most 6 Claude subagents and 2 Antigravity runs at the same time. The routing says "prefer CLAUDE". So Claude does all the work that does not need a second model family.

**PM.** There is one orchestrator, and no PM layer below. The batches are equal and independent, and scripts check them. A PM between them costs tokens, adds a summary that can change a result, and sees the names. An Antigravity lead has the same problem: it can change the codes of its workers. So the Gemini coders run as single agents without a lead.

### 4.1 Stage 1 (done)

| Package | Role | Agents | Model, effort | Type | Sees | Must not see | Output | Check |
|---|---|---:|---|---|---|---|---|---|
| S1-A | Orchestrator | 1 | Fable 5.2, high | Main session | All docs, seeds, code | Vault files | Protocol, codebook, plan | Review |
| S1-B | Second planner | 1 | Gemini 4 Carbon, high | `carbon.sh` | Tracked copy without contact data | Ignored files | Answers of the rounds | Facts checked in the code |
| S1-C | Document reader | 1 | Sonnet, high | Claude subagent | Docs | Vault files | Summary | Spot check |
| S1-D | Tool testers | 3 | Sonnet 5.5 medium, Hydrogen high, Neon medium | Antigravity single | Tool test | Corpus | Reports | Compared with `curl` |
| S1-E | Test screener and test reader | 2 | Sonnet, high | Claude subagent | 52 passages; 33 documents | Old values, patterns | `screen_out.jsonl`, `FOUND.jsonl` | Extracts are exact |
| S1-H | Blind cutter of the items | 1 | Opus, high | Claude subagent | The 40 statements | All other files | `CUT.json` | Compared with the first cut |
| S1-F | Test coders | 4 | Opus, Sonnet (Claude); Neon xhigh, Hydrogen high (Gemini) | 2 subagents, 2 singles | 30 masked quotes | Key, old values | `RESULT.json` | Agreement script |
| S1-G | Reviewer | 1 | Opus, high | Claude subagent | Task, protocol, plan | Opinion of the orchestrator | List of loopholes | Each one tested |

### 4.2 Stage 2, part A: positions (after the first yes)

| Package | Role | Agent runs | Parallel | Model, effort | Type | Sees | Must not see | Output | Check | Claude quota |
|---|---|---:|---:|---|---|---|---|---|---|---:|
| P0a | Tool builder: freeze and cleaning | 1 | 2 | Sonnet, high | Subagent | Protocol, frame, `ingestion/` | Claims, vaults | Scripts, tests | `pytest`, `ruff` | 0.1% |
| P0b | Tool builder: find, select, mask, gates, log, value | 1 | 2 | Sonnet, high | Subagent | Protocol, codebook, schemas | Claims, vaults | Scripts, tests | `pytest`, `ruff` | 0.1% |
| P0c | Fact tables: law in force for each item, party leaders with dates, identity words for the mask | 1 | 2 | Opus, high | Subagent | Codebook, web | Seed values | 3 tables with sources | P0d | 0.1% |
| P0d | Checker of P0c and reviewer of the scripts | 2 | 2 | Opus, high (scripts); Sonnet, high (tables) | Subagent | P0a, P0b, P0c | Seed values | Findings | Tested | 0.1% |
| P1 | Freeze | 0 | – | Scripts | – | Frame | – | `documents.jsonl` | Hash, counts | 0 |
| P2 | Guest checker | 2 | 2 | Sonnet, high | Subagent | Titles, first captions, banners | Seeds, quiz items | Guest list | 10% repeated | 0.1% |
| P3 | Complete reader | 71 | 2 | `gemini-4-hydrogen-high` (D50, owner decision 2026-12-18: always Hydrogen for this task) | Antigravity single (`agy --no-swarm`) | 60,000 words of masked documents, 40 statements | Names, patterns, seeds | Extracts | Exact copy by script | about 1% of Gemini |
| P3t | Recall reader | 2 | 2 | Opus, high | Subagent | 30 masked documents | Results of P3, patterns | Extracts | Recall ≥ 0.90 | 0.1% |
| P4s | Speaker checker | 8 (+1 second checker) | 4 | Sonnet, high | Subagent | 400 passages of V and W with names | Quiz items, seeds | `speakers.jsonl` | 10% of rejections repeated (protocol 4.4) | 0.1% |
| P4a | Screener | 50 | 6 | Sonnet, high | Subagent | 160 masked passages of one domain | Names, seeds, other batches | `screening.jsonl` | Exact copy by script | 0.8% |
| P4b | Second screener | 15 | 6 | Sonnet, high | Subagent | 10% of both results, all rejects of the empty cells | Names, first result | Second result | Difference ≤ 5% | 0.2% |
| P5 | Live searcher (retriever) | 8 | 4 | Sonnet, high | Subagent | Weak cells of one domain, fixed queries | Seeds, old values | `queries.jsonl`, pages | Query text equal by script | 0.5% |
| P6 | Quote verifier | 2 | 2 | Sonnet, high | Subagent | Selected statements, captions | Codes | Gate result | Gates G1 to G10 | 0.1% |
| P7A | Coder A | 8 | 4 | `claude-opus-5-5`, medium (deviation 14) | Batch API | Masked packets, codebook | Names, seeds, docs, coder B | `coding_a` | Schema, hash | 0.1% |
| P7B | Coder B | 8 | 2 | `gemini-helium-high` (deviation 14) | Antigravity single | The same packets, other order | The same as P7A, coder A | `coding_b` | Schema, hash | 0.3% of Gemini |
| P8 | Adjudicator | 1 | 1 | `gemini-4-neon-medium` (deviation 14) | Antigravity single | Packets with a difference, both reasons | Names, names of the coders | `adjudication` | Schema | <0.1% |
| P9 | Integrator | 1 | 1 | Sonnet, high | Subagent | Locked values, seeds, tests | May not change a value | Seed, evidence file, comparison | All project checks | 0.1% |
| P10 | Final reviewers | 2 | 2 | Opus, high; Neon, high | Subagent; `carbon.sh` with `TANDEM_CARBON_MODEL` | Diff, logs | Opinion of the orchestrator | Findings | Tested | 0.1% |
| – | Orchestrator | 1 | 1 | Opus, high | Main session | All except vaults | Vaults before the lock | Plan, log, report | Owner | Not measured |

**Total:** about 174 short agent runs, 2 to 6 at a time. No swarm.

**Why these numbers**
- 62 readers: 12 candidates × about 350,000 words, divided into batches of 60,000 to 70,000 words. The test reader needed 4 minutes for 43,400 words, and all its extracts were exact.
- 50 screeners: 8,000 passages divided by 160. The test screener read 52 passages in 156 seconds. A larger batch fills the context and makes the last decisions weaker.
- 15 second screeners: 10% of both results and all rejects of the cells without a statement, about 30% of the passages.
- 8 live searchers: 1 for each domain, about 24 to 36 cells and 70 to 110 queries each.
- 8 runs for each coder: about 1,000 statements divided by 125. Each run has all domains and all candidates in a seeded order.
- 1 adjudicator: about 15% of the cells. One agent gives one measure.

**Why these models**
- Sonnet does the many similar runs. In the coding test it was equal to Opus.
- Gemini Hydrogen is coder B, because two coders of one family can share one error. It was equal to the larger Neon model, and it needed 102 seconds against 8 minutes.
- Opus decides the differences, because it is neither coder A nor coder B. It also does the recall test, because a reader must not test itself.

### 4.3 Stage 2, part B: new claims (after a second yes)

| Package | Role | Agent runs | Parallel | Model, effort | Type | Sees | Must not see | Output | Check |
|---|---|---:|---:|---|---|---|---|---|---|
| Q1 | Neutral rewriter | 1 | 1 | Sonnet, high | Subagent | Selected extracts | Scores | Propositions | Q2 |
| Q2 | Meaning checker | 1 | 1 | Opus, high | Subagent | Extracts, propositions | Scores | Corrections | – |
| Q3 | Blind scorer 1 | 4 | 2 | `gemini-4-neon-xhigh` | Antigravity single | Envelope, citation packet | Names, seeds, vault, `claims.json`, runs | Gemini scores | `CitationGate` |
| Q4 | Blind scorer 2 | 4 | 4 | Opus, high | Subagent | The same envelope and packet | The same, and the Gemini scores | Claude scores | `CitationGate` |
| Q5 | Stage 4 adjudicator | 2 | 2 | Opus, high | Subagent | Claims with a large difference | Names, vault | Final scores | Schema |
| Q6 | Reviewer | 1 | 1 | Opus, high | Subagent | Diff | Opinion of the orchestrator | Findings | Tested |

The number of scorers comes from at most 108 claims (12 waiting, up to 96 new) divided by 27. Score the first 12 claims as a test of the cost. We have no measured cost for the old batches, so part B has no estimate yet.

## 5. Test of the coder models

30 masked quotes, the same instruction, four coders. No coder saw a name or an old value. The test used the first cut of the clauses.

| Pair | Same on value or `null` | Kappa | Both gave a value | Same value | Opposite sign | Alpha |
|---|---:|---:|---:|---:|---:|---:|
| Opus and Neon xhigh | 29 of 30 | 0.92 | 21 | 19 | 0 | 0.97 |
| Opus and Sonnet | 29 of 30 | 0.92 | 21 | 19 | 0 | 0.97 |
| Opus and Hydrogen high | 28 of 30 | 0.84 | 20 | 18 | 0 | 0.97 |
| **Sonnet and Hydrogen high (chosen)** | 29 of 30 | 0.92 | 20 | 16 | 0 | 0.94 |
| Old value and each coder | 20 to 22 of 30 | – | 20 to 22 | 11 to 13 | 2 | 0.81 to 0.86 |

The last line shows the difference between the stored value and the stored quote. The test is small, and each unit had only one short quote. So it shows that the method can work. It does not prove the agreement of stage 2. The gates of the protocol decide.

## 6. Cost and duration of part A

| Item | Estimate | Basis |
|---|---|---|
| Claude plan | About 3.5% of one week, without the orchestrator. Plan up to 10%. | Token model in `pilot/cost.py`: 1% is about 21.7 million weighted tokens. The factor of 3 covers repairs and errors of the model. |
| Gemini plan | 0.3% to 1% | 1% is about 9.3 million weighted tokens |
| Antigravity `3p` | 0 | Not needed |
| Paid API | 0 | – |
| Freeze | 2 to 3 hours | 300 pages × 2 s for each site, about 1,000 videos × 3 s, tested speeds |
| Complete reading | About 1.5 hours | 62 runs, 6 at a time, 6 to 8 minutes each |
| Speaker check and screening | About 2 hours | 73 runs, 4 to 6 at a time, 8 to 10 minutes each |
| Coding | Less than 1 hour | 8 runs for each coder. Hydrogen needed 102 seconds for 30 units. |
| Complete part A | 1 to 2 working days with the owner's checks | Sum, plus tools, live queries and review |

On 2026-12-17 the Claude week was 43% used, and the Fable limit 71%. Both reset on 2026-12-20 at 12:00 UTC. Other sessions use the same plan. So start part A after the reset, or use Opus as the orchestrator.

## 7. Order and stops

1. P0a, P0b and P0c run together. P0d checks them.
2. Lock the codebook, the frame and the tables. Write T0.
3. P1, P2, then P3 and P3t. **Stop** if recall fails two times.
4. P4s, P4a, P4b, P5, P6. Publish the table of effort for each candidate to the owner.
5. P7A and P7B together. Lock. Compute the agreement. **Stop** if alpha or kappa is below 0.67.
6. P8, then the masked owner list.
7. P9 and P10. **Stop** before push, tag or deployment. These need a yes.

## 8. Carbon and Claude

Three rounds. Carbon worked first without my draft. The answers are in the run folder (`round1-answer.md` to `round3-answer.md`).

| Point | Carbon | Claude | Choice and reason |
|---|---|---|---|
| Retrieval | 8 live retrievers, 8 queries for each cell | Scripts on a frozen corpus | Scripts. The access test decided: the search tools refuse most press sites. Carbon agreed in round 2. |
| Find | Patterns need a recall test on the 194 stored quotes | Patterns only | Carbon was right: 61%. Added the complete reading. |
| Statements for the coders | One canonical statement | All good statements to a limit | A packet. Carbon agreed in round 2. |
| Window | From 2025, with a fallback to 2022 | From 2024-07-08 | One window. The fallback brings back positions that a candidate left. |
| Words before a candidacy | Leave out | Count with a flag | Flag. The rule is equal for all 12. |
| New claims | By type and interest | Seeded order | Seeded order, with Carbon's yes or no question. Carbon agreed. |
| Coders | Sonnet and Hydrogen, Opus decides | Opus and Neon | Carbon's choice. The test gave the same agreement for less quota. |
| Version | `v0.5.0` | `v0.3.1` | `v0.3.1`. Carbon thought that `v0.3.0` was not live. It is live. |
| Last round: dates of undated pages, a deadlock in the stopping rule, owner check not masked, party leaders, speaker rejects | 5 faults | – | All 5 repaired. They were not sent back for a fourth round. |

### 8.1 Part A, Neon round 1 (2026-12-17)

Neon High read the protocol, the file formats and the 5 builder briefs. Answer: `~/.cache/tandem/french-elections-2026-12-17-2050/neon1-answer.md`. Each point was checked in the files before use.

| Point of Neon | Decision | Reason |
|---|---|---|
| G8 would reject almost all raw quotes (no narrow no-break space) | G8 checks the display text after `format_french_typography`. G10 moves to the seed file. | G8 and G10 test publication, not evidence |
| The mask hides fewer words than G9 checks | One lexicon: `DEFAULT_IDENTITY_TOKENS` plus all identity words of all 12 | Else G9 rejects every text that names Macron or a party |
| S2/S3 cannot come from a flat host list | Host roles in the frame; S3 only inside the dates of the leader table | Protocol 4.1 needs the date |
| Duplicates chosen before the speaker check | Cross-document duplicates are removed after the speaker check, with real levels | A provisional level can drop an S1 quote |
| No link from statement number to statement | Locked `packet_index.jsonl`, checked by the replay | The replay could join a code to the wrong statement |
| Wayback date needs the extract | Freeze stores the first capture of the URL. Gate G7 checks the extract; if absent, the date becomes T0. | Keeps protocol 2.7 without a circle |
| 5 patterns match inside longer words | Word boundaries added (`4ddfb2d`). No branch removed. | Measured: `normes?` matched `enorme` 41 times in 347 test documents |
| Channel 2 batches of 60,000 words lose recall | 25,000 words | A limit may change before the freeze (protocol 15). Same cost per token with the Batches API. |
| Kappa can fail by prevalence | Gate unchanged. Report raw agreement and Gwet's AC1 next to kappa. A failure stops and goes to the owner. | Gates do not change during the run |
| Drop stream P, Wayback and the banners to stay small | Kept | The owner approved the protocol. The first slice measures if they change a value. |
| Replay passes while upstream model steps are not repeatable | Replay checks all hashes of `run.json`, the model ids and the prompt hashes. Reports say that reading and coding are not deterministic. | Owner's demand |
| Plan said 5% repeat for P2 and P4s; protocol says 10% | Protocol wins: 10% | Protocol is binding |

## 9. Review findings

A fresh Opus reviewer read the first draft and found 20 loopholes: 18 confirmed and 2 plausible. The repairs are in the protocol.

| Nr | Finding | Repair |
|---|---|---|
| 1 | Clauses that are not core could change the sign (+0.5 for a person who opposes the main demand) | Only core clauses set the side. 15 test cases pass. |
| 2 | The author of the clauses knew old values | Blind cut by a new agent, used for 32 items. 8 exceptions with reasons for the owner. |
| 3 | The screener saw names and nobody checked its accepted passages | Masked screening. Separate speaker check. Second screening of both results. |
| 4 | One weak statement stopped the search | The search continues until each core clause has a statement, or to the limit |
| 5 | Patterns missed words and matched others | Patterns repaired, generic words removed, complete reading added |
| 6 | A page without a date was always the newest | Date from the sitemap or the first archive copy |
| 7 | The rule for several statements was not clear | New section 6.3 |
| 8 | The gate for the agreement was not defined | New section 6.6 |
| 9, 10 | The packet limit and the public quote could not work | New section 5 |
| 11, 12, 13 | Excluded host in a query, missing inputs, live results after the lock | Frame file, fact tables, second locked list |
| 14 | The operator could choose T0 | T0 is the day after the lock |
| 15 | The owner checked only changes from the old values | Random 5% added. The owner cannot write a value. |
| 16 | Means and concessions lower only support | Reason written. 6 items with polarity +1 and 5 with −1. |
| 17, 18 | Gates for videos and two normalisations | One function, one archive rule |
| 19, 20 | Two false sentences, missing conflicts with `D15`, `D20` and `architecture.md` | Corrected |

## 10. Status

| Package | Status |
|---|---|
| Stage 1 | Complete, approved |
| P0 | Done. Scripts P0a, P0b1, P0b2, P0e, P0f, G3, PRG and VID merged. |
| Label "evidence under review" | Done on the branch (`4d78779`). Checked in light, dark, mobile and masked mode. Not deployed. |
| `D37` (owner rule for video quotes) | Decided 2026-12-18: captions find the passages; gate G11 (Gemini 3.8 Flash on Vertex AI watches each published clip) checks words and speaker. No face or voice recognition: the name must come from a banner or words, or the turn must be the single interviewee of a guest video. Live test: 3 clips, 0.11 USD. |
| Lock | `run.json` written 12 times; the last at 2026-12-18 15:07 UTC (deviations 3 to 13 in `docs/retrieval-v1-deviations.md`). Seed `fe-retrieval-v1-2026-12-19`, T0 2026-12-19 00:00 Paris and first domain `health` (chosen by the seed) did not change. Only script hashes changed. |
| Fixes during P1 | FIX1 (Sonnet): a `<meta>` tag without a name, a short Sénat ZIP answer, owner text files. Orchestrator fix `27a8515`: HTTP/2 for polite fetches. Orchestrator change `beb505f`: guest check in selection order (deviation 5). |
| P1 (freeze) | Done. O 2,333 taken pages (4 owner-assisted RN files), P 160 speeches (4 candidates), W 12 of 12 candidates. V closed at 03:21 UTC after HTTP 429 (deviation 6): only videos with stored captions stay. Run record: `docs/retrieval-v1-run-record.md`. |
| P2 (guest check) | Done for the stored captions (deviation 6). |
| P3 (find) | Done. Patterns, Sonnet read, Hydrogen High complete read of 71 folders (D50, Hydrogen High is always the complete reader). Recall test 2 passes (0.97); test 1 is published (0.94, fails on lepen). The Neon challenge shows that the Opus reference is narrow (deviation 7). |
| P4 (speaker check, dedupe, screening) | Done. Screening gate (at most 5 % disagreement in the second screening) failed twice (7.04 %, 7.02 %). Owner choice: full double screening of stream O by a Hydrogen Medium swarm, Neon Medium tie-break, majority of three (deviation 12). `screening_resolved.jsonl` locked. |
| Model rule (owner, 2026-12-18) | No Opus through the API. Steps planned for Sonnet run on `gemini-4-hydrogen-medium`, steps planned for Opus on `gemini-4-neon-medium`, through Antigravity; complex steps as a swarm (Neon lead, Hydrogen workers). Exceptions: coder A is `claude-opus-5-5` at medium effort; the live search uses the API web search with Sonnet (deviation 11). |
| P5 (live search) | Done. 289 weak cells, 867 queries (L3 not run, stream V closed). 578 searches, 711 live documents taken, run through the same steps in `live/` (deviations 13, 15, 16, 17). |
| P6 (gates, video check, packets) | Done. 920 statements selected; 320 of 337 cells keep a statement. G11 (Gemini 3.8 Flash on Vertex AI checks each clip): 13 of 22 verified, 0.40 USD. 318 packets. |
| P7 (coding) | Done. Coder A `claude-opus-5-5` medium (Batch API), coder B `gemini-helium-high` (Antigravity). Agreement on the total: alpha 0.973, kappa 0.827 (go). |
| P8 (adjudication, values) | Done. Neon Medium, 94 cases. 306 values, 174 `null`. `evidence.json` locked; replay gives the same bytes. Comparison with v0.3.0: 211 same, 111 half point, 40 sign, 115 to `null`, 3 new values. |
| Owner decisions before P9 | Taken 2026-12-18: accept the domain agreement and publish AC1 (deviation 19); owner list skipped for now, cells marked open (deviation 20). |
| P9 (integration v0.3.1) | Seeds written (`e5c7131`) by `fe-pipeline stance-release write`. Checks: 3 deepen items below the variance rule, Philippe below the ranking rule. Owner: ship, and run a supplement search (deviation 22). |
| Supplement search | Done 2026-12-19 in 3 rounds (round 3 after the P10 review fixes): 105 cells searched, 128 statements kept, 68 cells coded, 55 new values. |
| P10 | Done 2026-12-19: both reviews said "not ready" (party-host rule); fixed, re-run, final seed `22e9b98` (361 values; owner exception q-deep-16). Branch ready for the owner's merge as v0.3.1. Stop: no push, tag or deploy without the owner. |
| Q1 to Q6 (part B) | Approved by the owner on 2026-12-18 01:30 UTC. Tools merged (`97a056b`). Started 2026-12-18 22:27 UTC with the claim marks (first written as 22:45 by mistake); staffing in deviations 18 and 21. The marks gate failed (18.4 %, deviation 23); owner rule 2026-12-19: every extract marked twice, majority of three (13.8 % disagreement on 855 extracts). Input fixed to the final screening (deviation 24). Pool 46 claims; Q1 and Q2 done. Batch 004a (the 12-claim cost test, deviation 25) scored, audited, reconciled and adjudicated on 2026-12-19 (deviation 26). Tier 4 classifier fixed and batch 004a audited again (deviation 27). Batch 004b done (deviations 28, 29): all 46 claims evaluated (moderate 32, high 6, contested 5, insufficient_data 3). Q6 review done, fixes in `fd09d47` (deviation 30). Relink and integration done 2026-12-20 (deviation 31): `processed/claims.json` 108 → 154, 36 of 46 archived, G11 verified for the one video claim (code `65a6c49`, data `ee1f4ab`). Batch 003 waits for the owner (protocol section 12). |
| Parliamentary consistency (v0.3.1) | Done 2026-12-20 (deviation 32: method fixed first, then result). 144 votes coded blind by Opus 5.5 high and Hydrogen Medium (124 agree); Neon Medium and the majority of three decided the other 20. Validity against v0.2.0: 97.1 %. Status aligned 44, nuanced 14, contradicted 6 (signals for the owner; all rest on `support_part` codes). Code `477c6a8`, data `71926f3`. |
| Supplement gates | Done 2026-12-20 (deviation 33): G5 55 of 55, G6 51 of 55; archives written into `stance_evidence.json` (`3989ea9`); seed unchanged. |
| Release review | Done 2026-12-20 (deviation 34): Opus 5.5 high, 5 findings fixed in `c99fef2`; all checks pass. |
| Exports | Done 2026-12-20 (deviation 35): `data/exports/v0.3.2` (15 files, manifest verified), `audit-v0.3.2`, `latest` mirror, `cd.yml` default v0.3.2 (`e8587a6`, `5837c43`). Not published. |
| Next | Owner decisions: merge v0.3.1 and v0.3.2, Batch 003, the 56 owner-list cells and the 6 contradicted checks, claim dates; then publication by the owner (CD run with `publish_exports=true`). |
