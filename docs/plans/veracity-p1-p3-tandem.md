# Plan: veracity review P1 to P3 (tandem run, 2026-12-20)

Status: **running**. Orchestrator: Claude Opus 5.5 high (not Fable 5.2, owner choice). Second orchestrator: Gemini 4 Carbon High (ideas only).

## Where
- Integration branch: `claude/veracity-p1-p3-929aa2` (session worktree `.claude/worktrees/veracity-p1-p3-929aa2`), cut from `claude/retrieval-part-a-be9d48` at `2ff6d10` (v0.3.2 data).
- Run folder: `~/.cache/tandem/french-elections-2026-12-20-1235` (`$R`). Package worktrees: `$R/<ID>/french-elections`.
- Source of the task: `docs/project-log/veracity-review-2026-12-20.md` (main checkout, not in Git) and the folder `sources/veracity-review-2026-12-20/`. Extract for workers: `$R/review-faults.md`.
- No push, no tag, no deploy, no merge into `main`.

## Baseline (before any change, 2026-12-20 15:40 UTC)
- Pipeline: 962 passed, 1 failed (`test_repo_and_data_paths`: the worktree folder name, known). Ruff: pass. `validate-all`: 10 passed, 1 warning (q-deep-16, deviation 22 (owner exception for the deepen variance rule)).
- Web: 141 of 141 tests, lint, typecheck and build pass.

## Facts measured
- `claims.json`: 154 records, 1,157 citations, 984 unique URLs (227 PDF, 219 `doi.org`), 279 citations with a DOI.
- Tiers now: T1 28, T2 980, T3 102, T4 47. `archive_url` filled: 0. Empty `excerpt`: 182 (the prompt says about 150).
- Claim types: fiscal_legal_feasibility 67, empirical_fact 47, causal_policy 40, normative_value 0. The schema forbids an evaluation on a `normative_value` claim.
- The `Claim` validator needs a Tier 1-2 citation for `high` and a Tier 1-3 citation for `moderate`.
- The current tier code, run on URL, DOI and venue only, moves 187 stored Tier 2 citations to Tier 4 (178 are `doi.org`): it needs Crossref peer-review metadata.
- "Venue regex promotions": a press URL (publicsenat.fr, world-nuclear-news.org, euronews) gets Tier 2 or 3 because its venue string names "Cour des comptes", "HCFP" or "OECD".
- The web computes veracity at build time from `claims.json` (`web/src/lib/math.ts`). No interval exists. No 1-to-12 veracity order exists; lists follow the polls. Pilot rule: fewer than 8 scored claims (`coverage.ts`).
- Calibration: 28 benchmark claims (`data/calibration/benchmark_claims.json`). Framing: left and right versions of the same propositions (`data/blind/calibration_v2/`, Git-ignored, main checkout). The v0.2.0 audit used Gemini x Claude scores with no grounded citations.
- The review's fault list has 13 "should" claims (not 11) and about 30 named errors.

## Decisions
- D-A (data order). One orchestrator script applies the data changes in this order, each with a record: (1) remove duplicate claims, (2) reclassify normative claims, (3) corrections, (4) dedup citations in a claim, (5) re-tier, (6) consensus cap, (7) archive fields and verbatim quotes, (8) excerpts. Then rebuild exports and the audit. Reason: re-tier and audit counts must see the final claim set.
- D-B (duplicates, P1-1). Keep the older record (`clm-2026-zemmour-b2-05`, `clm-2026-attal-b2-03`); remove the two `batch_004b` records. Removed records go to `data/processed/claims_removed.json` with the reason.
- D-C (normative, P1-2). Check each of the 13 propositions by hand. A claim whose scored proposition is a "should" statement becomes `normative_value`; its evaluation is removed (schema rule) and kept in `claims_removed.json` under the claim id.
- D-D (tiers, P1-4, P3-13). Explicit rules, no generic `*.gouv.fr` / `*.europa.eu` Tier 2 fallback (new deviation 36). Independent statistics, audit, judicial and scientific bodies stay Tier 2 by list. Ministry pages and press releases, parliament reports, questions and bills are Tier 3. Press hosts are Tier 4 and the venue text never promotes a press URL. IMF, FEDS, NBER working papers are Tier 3. Meta-analyses and systematic reviews with a DOI are Tier 1. For `fiscal_legal_feasibility` claims, primary legal texts and audited accounts are Tier 1. Crossref metadata of the 279 DOIs is cached in a committed file, so the re-tier is offline and replayable.
- D-E (consensus cap). After the re-tier, a claim keeps its consensus level only if the evidence allows it (high: a Tier 1-2 citation; moderate: a Tier 1-3 citation). Else it goes down one level by the methodology rule (high to moderate; moderate with Tier 4 only to insufficient_data). Count and list in the record.
- D-F (interval, P1-5). Percentile bootstrap, 10,000 resamples of the scored claims of each candidate, seed 20261220 (the review's method, so the review's numbers are a replay test). Written by the pipeline to `data/processed/veracity_summary.json`; the web reads it and never sorts by score.
- D-G (few claims). Fewer than 8 scored claims: the site shows the score with a "few claims" mark and a note that the interval is not reliable.
- D-H (band edge, P2-12). Bands are half-open on the real line: [0, 20), [20, 40), [40, 60), [60, 80), [80, 100]. This is what the code does now. A score less than 1 point from an edge gets the flag `near_band_edge`. Methodology text changes from integer bands to this rule.
- D-I (sensitivity, P2-12). Weight schemes of the review's `stats.py` (base, equal, strict, steep, mild, high-only). Scores, ranks and Spearman rho in `veracity_summary.json` and on the method page.
- D-J (excerpt, P1-7). `excerpt` is the coder's summary (method text says so). New field `verbatim_quote` holds exact source text only, filled by a machine match on the fetched page text. Passage check: overlap threshold above 0.25, and a PDF with no text fails.
- D-K (archive, P1-8). Wayback availability first; Save Page Now (at most 1 request each 5 s) when no copy; a gzip local copy with SHA-256 where Wayback refuses.
- D-L (calibration, P1-6). Re-score the 28 benchmark claims and the framing sets with the Stage 3 instruction that scored the v0.3.2 claims (`claims_v1/score.py`, before P2-9), by the same two families (Opus 5.5 subagents, `gemini-4-neon-xhigh` in Antigravity). Reason: the audit must measure the pipeline that made the published scores.
- D-M (frozen packet, P2-9). For future batches only. One masked, hashed packet per claim, one instruction for both families, cited ids must come from the packet. Cost estimate for a full re-score goes to the owner.
- D-N (version). Data and audit are v0.3.3.

## Packages
| ID | Result | Files it may change | Needs | Worker | Check | Status |
|---|---|---|---|---|---|---|
| S0 | Shared schema fields (Citation archive and verbatim fields, null pairs) | `schemas.py`, `test_schemas.py` | — | orchestrator | pytest | done `4132ea6` |
| A | Tier rules, claim-type tiers, DOI metadata cache, re-tier command, passage check | `citations.py`, new `citations_retier.py`, `tests/test_citations*.py`, `data/processed/doi_metadata.json` | S0 | Opus subagent | pytest, ruff, before/after table | merged (`5466e26`, `a16a73d`); `retier` registered |
| B | Archive and fetch command, verbatim matcher, re-check of the 34 | new `citation_archive.py`, `tests/test_citation_archive.py` | S0 | Sonnet subagent | pytest on fakes, 10-URL live sample | merged (`3170f78`, `57da7f0`); `archive` registered; run done in 3 shards, applied `27e2c9b`: 883 of 1,127 citations archived |
| C | Interval, balanced view, sensitivity, band edge, timeline citation filter, summary file, null pairs in the audit | `veracity.py`, new `veracity_summary.py`, `audits.py`, `release_exports.py`, their tests | S0 | Opus subagent | pytest, replay of the review numbers | merged `63ed233` (+ fixes `5e2f594`): replay exact, 14 of 66 pairs separable |
| D | Should gate, meaning-based duplicate check, stratified sampler, frozen packet, null pairs in reconcile | `claims_v1/*.py`, `tests/test_claims_v1_*.py` | S0 | Opus subagent | pytest | merged; third duplicate (Le Pen) added |
| E | Web display of interval, count, bands, few claims, balanced view, sensitivity table | `web/src/**` except compass annotations, `web/messages/*` except `quiz.likert`, `web/tests/*` | C interface | Sonnet subagent | npm test, lint, typecheck, build, browser | merged (`ea9adfe`); 164 of 164 web tests |
| F | Corrections, the 34 re-checks, empty excerpts, verbatim quotes | patch files in `$R/F/` only | B fetch run | Sonnet subagents | orchestrator applies | applied (106 patches, commit `3fe6142`); 20 search-only patches not applied |
| G | Gold standard protocol and seeded sample script | new `docs/gold-standard-protocol.md`, new `pipeline/scripts/gold_sample.py` | — | Antigravity single (claude-sonnet-5-5-medium) | script runs | merged `3975c74` |
| CAL | Calibration and framing re-scoring | `$R/CAL/` | — | orchestrator + Opus subagents + Neon in Antigravity | audit run | done: 84 + 84 lines, 0 rejects; audit-v0.3.3 `02e4481` (calibration and framing still fail) |
| ORCH | Data script, CLI registration, config, docs, deviations, run record, changelog, exports, audit | `cli.py`, `config.py`, `data/**`, `docs/**` | all | orchestrator | all checks | done: data steps 1 to 12, bundle v0.3.3 and audit; Opus review fixes `a5816f3`, `184a43b`; Carbon review fixes `7dcda77`; all checks pass; waits for the owner (no push) |

## Carbon
- Round 1 (conversation `93b14cb8-ba59-47aa-80f9-2c536dbe3237`, 729 s): answered 2026-12-20 15:48 UTC. No round 2: no open disagreement.
- Adopted: 13 claims (not 4) have no cross-model pair (12 null against number, 1 null against null): backfill all 13. Root cause of working papers at Tier 2: the peer-review check runs before the Tier 3 lists, and book chapters count as peer-reviewed. Raw page copies are not committed (copyright): hash and Git-ignored path only. The frozen packet comes from a separate retriever role, not from the scorers. The web already has a pilot badge (N < 8), claim counts and bands: only the interval is new. Interval only for the headline (no lens filter). 218 citations have no passage text (182 null, 36 equal to the title). Four band edges (19.5, 39.5, 59.5, 79.5). Tests pin 154 claims, 1,157 citations, 141 pairs and `overall_passed` false.
- Final review round (`review`, 12,077 s): first fault = the compass cut claims at the polling date at the latest stop (confirmed, fixed). Also confirmed and fixed: gate disclosures (already found by Opus), web schema parity, pool should-gate, claim type in `citations verify`. No disagreement.
- Different from Carbon, with reason: ministry press releases go to Tier 4 (Carbon) but written questions stay Tier 3 (mine): a question has a minister's answer, which is an official statement. Archiver in its own module (mine), not in `citations.py`: two packages must not change one file.

## Change log
- 2026-12-20 15:40 UTC: plan written; S0 committed.
- 2026-12-20 15:55 UTC: Carbon round 1 adopted; packages A, B, C, D (Claude subagents) and G (Antigravity) started.
- 2026-12-20 16:05 UTC: G and C merged; schema fields for interval and null pairs; support-band alpha made nominal; pair backfill extract (13 pairs); E started.

- 2026-12-20 16:25 UTC: B, D, A and E merged. P3-14 config and decisions sync committed. Dry run of the data steps without F: 151 claims, 1,127 citations, tiers T1 85, T2 528, T3 479, T4 35.
- 2026-12-20 16:55 UTC: F applied; data steps 1 to 7 committed (`3fe6142`): 151 claims, 138 evaluated, 129 scored, tiers T1 85, T2 531, T3 476, T4 35; 17 of 66 pairs separable. Archive run split into 3 host shards (15 s SPN gap each, so at most 1 SPN request each 5 s in total). P2-9 cost estimate in `docs/plans/rescore-cost-estimate-v0.3.3.md`.
- 2026-12-20 18:39 UTC: archive applied, 50 excerpts filled, recheck of 34 (`27e2c9b`); audit-v0.3.3 and bundle `data/exports/v0.3.3/` (`02e4481`); run record and deviation results (`ed945b2`); browser re-check (FR/EN, light/dark, desktop/mobile, masked): pass. Final Opus review and Carbon review started.
- 2026-12-20 19:06 UTC: Opus review: 3 faults fixed (`a5816f3`: tier rules, stance-safe merge with replay of steps 4 to 11, gate disclosures; 1,129 citations, scores unchanged). Carbon review: 4 more fixed (`7dcda77`). Package worktrees A to G removed. Branch ready for the owner; nothing pushed.
