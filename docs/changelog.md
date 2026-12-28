# Changelog

All notable project milestones, methodology revisions, and architectural updates for **France 2027 — Bas les masques** are documented here.

---

## [v0.3.6] — candidate, not deployed (branch `claude/retrieval-part-a-be9d48`, waits for the owner's local review)

### Changed — positions (deviation 52)
- Five positions go from +0.5 to 0, because the candidate supports the demand only in part and refuses the condition of the statement: attal q-deep-15, glucksmann q-core-03, lepen q-deep-06, philippe q-core-09, villepin q-deep-06. The totals stay at 375 values and 105 `null`.
- The rule was tested with two blind readers (deviation 51). Its narrow form was set after the results. The owner accepted it on 2026-12-28.
- The page that refuses the condition is now the second source of four of these positions. For Philippe, one quote holds both parts.
- CHES check: mean distance 0.207 → 0.211, economic rank correlation 0.87 → 0.83, GAL-TAN 0.98 (no change). Le Pen gets nearer to the CHES reference; Attal, Glucksmann and Philippe get farther.

### Added — both sides of a mixed position on the candidate pages
- Each of the 22 "Partagé" positions (value 0) has one sentence that gives the reason: a refused condition (5), one part supported and another rejected (10), or a middle position (7).
- 16 of them show the second quote with its own source, date and archive link. Mode Masqué keeps the reason and hides the quotes.

### Fixed — date marks of three quotes
- The source check (deviation 50) changed the public quote of some positions, but not the mark "estimated date". lisnard q-deep-23 and retailleau q-deep-24 have an exact date; villepin q-core-03 has an estimated date. Each quote now has its own mark. No value, quote or date changes.

### Added — data and tools
- `stance-release write --quote-dates` writes the field `date_estimated` on each quote of `stance_evidence.json`. The second quotes also get `display_text` (French spaces and guillemets).
- `stance-release write --refused-condition` applies the rule. It finds the cells itself; the file gives only the quotes of the refusal.
- Open-data bundle `data/exports/v0.3.6/` with `audit-v0.3.6` (the same numbers as `audit-v0.3.4`; the audit does not read the positions). `latest/audit_report.json` mirrors it, and the deploy default in `cd.yml` is v0.3.6. Not published.

## [v0.3.5] — verification first (2026-12-28)

This is the first public release after v0.3.0.1. It also brings v0.3.1 to v0.3.4, which had no release of their own.

The site now says first what it does: it checks statements against official figures, studies and the law. Plan [`docs/plans/veracity-home-redesign.md`](plans/veracity-home-redesign.md); decisions D51 to D54 in [`docs/decisions.md`](decisions.md). No claim, score, tier or position changes.

### Changed — home page
- The home page opens with one question ("Présidentielle 2027 : qui dit vrai ?") and one checked statement with its answer. The reader can ask for another statement, one from each candidate in turn, and give a view before the answer (D51).
- One field shows all scored statements from "contradicted" to "confirmed". Then come the subjects and the candidates in alphabetical order.
- The compass moves to `/boussole`.

### Added — statements
- One question and five answers in words: Oui, Plutôt oui, En partie, Plutôt non, Non. A second word gives the strength of the evidence (D52).
- `/verifications` lists the 138 checked statements with filters in the address. The 13 value choices have no verdict, so the list leaves them out and links to them.
- `/verifications/[slug]` is one page for each statement: evidence, arguments for and against, how the answer was decided, sources. Old claim links redirect.
- `data/processed/claim_display.json` holds one short reason in French and English for each of the 151 claims, and the type of each quote. `pipeline/scripts/build_claim_display.py` makes and checks this file.
- Quotation marks appear only around words that the candidate says or signs (D53): 40 of 151 quotes. 86 quotes are text of the campaign or the party, 25 are reports of the press.

### Changed — candidate, subject and method pages
- Candidate pages show the checked statements first, then the positions with their quotes and sources. `/candidats` lists all candidates and says that the counts are not a ranking (D54).
- Subject pages use the same rows. The method page explains how to read an answer.

### Fixed
- The statement page says that YouTube receives the IP address of the reader when the video loads. It does not say "no cookie". This follows the privacy text of v0.3.0.1, which is merged into this branch.

### Removed
- The video facade component of the candidate pages. The statement page loads a video only when the reader asks.

## [v0.3.4] — no separate release, part of v0.3.5

Owner decision 2026-12-21: v0.3.3 and v0.3.4 go out together as v0.3.4. The live site is on v0.3.0, so this release also brings v0.3.1 and v0.3.2.

Coverage recovery of the candidate positions (plan [`docs/plans/coverage-recovery-v0.3.4-plan.md`](plans/coverage-recovery-v0.3.4-plan.md); deviations 45 to 49 in [`docs/retrieval-v1-deviations.md`](retrieval-v1-deviations.md); run record section "Coverage recovery v0.3.4"). Claims and veracity scores do not change.

### Changed — positions (deviations 45 to 49)
- 29 of the 119 empty cells get a value: 390 values, 90 `null` (before 361 and 119). No existing value changes. 23 come from old quotes and a new search (deviations 45 and 46), 6 from video captions (deviations 47 to 49).
- By candidate: Philippe 26 → 37 of 40, Attal 34 → 37, Roussel 30 → 33, Villepin 27 → 30, Zemmour 27 → 31, Le Pen 30 → 32, Riner 6 → 9 (Riner stays below the 50 % coverage rule and has no rank).
- Sources of the 23 values: 20 old v0.3.0 quotes checked again (R2) and a new Helium High search of 99 cells (R4). R1 (glued page text) gave 0 cells; R3 (YouTube captions) was blocked by HTTP 429 at first; see the caption round.
- The first coding round failed the agreement gate (kappa 0.554 < 0.67; alpha 0.955). Deviation 46, set after the gate result: only the 24 cells that both coders valued are kept; the 26 other cells stay empty. After an independent review, the owner also dropped the one cell whose final value matched neither coder (philippe q-core-14), so 23 values remain. Each new rationale names this rule.
- All 23 quotes pass G5 (the page answers) and G6 (a Wayback copy; 6 saved with Save Page Now). The date of attal q-deep-03 comes from the official Assemblée page (19 July 2023), not the T0 fallback.
- Caption round (R3): Gemini Helium High searched the captions of 312 videos for the 96 cells that were still empty. The rules were fixed before any model call (deviation 47). 24 quotes in 13 cells; the agreement gate passed (kappa 1.0, alpha 0.970, small sample). 11 values passed the keep rule. The owner left out philippe q-deep-06 after the hand check, because its value misleads (deviation 48, post hoc). Gate G11 (Gemini on Vertex AI confirms the words and the speaker of each video quote, 0.38 USD) then removed 4 of the 10 other values: 3 quotes have a caption error in a name or a key word, and 1 has an unknown second speaker (deviation 49; deviation 47 had left G11 out by mistake). The 6 remaining quotes pass G5, G6 and G11. They keep small caption errors, and each rationale says so.
- CHES check: mean distance 0.206 → 0.199, GAL-TAN error 0.116 → 0.103, economic rank correlation 0.88 → 0.87.

### Changed — source check of all positions (deviation 50, 2026-12-27)
- Claude Sonnet 5.6 and Gemini Neon High read all 873 statements behind the 390 values again, with their page context and without our values. Claude Opus 5.6 decided 62 split or unclear cases. 44 statements failed: 3 have another speaker, 1 has an unknown speaker, 34 are not about the quiz statement, 6 go the other way.
- 15 positions become empty, so v0.3.4 has 375 values and 105 `null`: glucksmann q-deep-14 and q-deep-19; lepen q-deep-03; philippe q-deep-10 and q-deep-24; retailleau q-core-10, q-core-13, q-core-14, q-deep-04 and q-deep-23; riner q-core-07; villepin q-core-08, q-core-11, q-core-14 and q-deep-12. No value changes to another value.
- 4 positions keep their value and get another public quote: lisnard q-deep-23, retailleau q-deep-20 and q-deep-24, villepin q-core-03.
- villepin q-core-11 and q-deep-12 rested on a sentence of Édouard Philippe. One of three statements of melenchon q-core-12 was a text of Génération·s; the value stays with the two others.
- CHES check after the source check: mean distance 0.207 (0.199 before), economic rank correlation 0.87, GAL-TAN 0.98.

### Added — exact quotes on the comparison page
- Each position with a value shows its exact words, its source link and its rationale. Mode Masqué shows one neutral line and no quote or link.

### Added — data and tools
- `stance-release write --source-check` applies the locked result of the source check. It can remove a value or replace a quote; it refuses all other changes.
- `stance-release write` accepts more than one `--supplement` and `--supplement-gates`; `stance_evidence.json` lists the later hashes in `supplement_sha256_more`.
- `stance-release write` refuses a supplement quote from YouTube without a `verified` G11 result.
- The method page and `methodology.md` describe both supplement searches.
- Open-data bundle `data/exports/v0.3.4/` (15 files, 0 SHA-256 mismatches) with `audit-v0.3.4`: the same numbers as `audit-v0.3.3` (the audit does not read the positions). `latest/audit_report.json` mirrors it, and the deploy default in `cd.yml` is v0.3.4. Not published.
- Run files in `data/runs/retrieval-v1/coverage_v034/` (packets, both codings, adjudication, locked `supplement_cells.json` and `g5g6.jsonl`, and a locked copy of the round-3 supplement file so the seed no longer needs the work cache). Cost: 0.27 USD Anthropic API (coder A, 2 batches) and 0.38 USD Vertex AI (G11).

## [v0.3.3] — no separate release, part of v0.3.5

Fixes of the veracity review of 2026-12-20 (P1 to P3). Records: run record section "Veracity review fixes v0.3.3"; deviations 36 to 44 in [`docs/retrieval-v1-deviations.md`](retrieval-v1-deviations.md); plan [`docs/plans/veracity-p1-p3-tandem.md`](plans/veracity-p1-p3-tandem.md).

### Changed — claims (P1-1, P1-2, P1-3, P1-6, P2-11)
- 3 duplicate claims removed (154 → 151); a new meaning check finds same-candidate duplicates in future batches.
- 13 "should" claims are `normative_value` and have no score (138 evaluated, 129 scored). A new gate rejects such propositions before Stage 3.
- 106 checked corrections of citations and texts (package F); 8 duplicate citations inside a claim merged (1,157 → 1,129); 2 copies with a different stance stay apart.
- 13 one-sided cross-model pairs filled; the agreement statistics keep null pairs (pair counts, abstention agreement, support-band alpha).

### Changed — evidence tiers (P1-4, P3-13; deviation 36 replaces deviation 27)
- Explicit tier rules: ministry and parliament pages are Tier 3, ministry press releases Tier 4, working papers Tier 3, meta-analyses Tier 1; the venue text cannot promote a press host; legal and fiscal claims use primary texts as Tier 1.
- `fe-pipeline retier` and a Crossref cache (`data/processed/doi_metadata.json`). Tiers on 1,129 citations: T1 28 → 86, T2 952 → 533, T3 102 → 475, T4 47 → 35. 2 claims go from high to moderate consensus (deviation 39).

### Added — uncertainty on the site (P1-5, P2-10, P2-12)
- 95 % bootstrap interval, scored-claim count, band span, "few claims" mark (below 8, Riner) and near-edge mark; no ranking; balanced score by domain and claim type; weight-sensitivity table on `/methode#incertitude`. Built by `fe-pipeline veracity summary` (`data/processed/veracity_summary.json`; 17 of 66 pairs separable).
- Stratified sampler by candidate × domain × claim type for future batches.
- The home compass counts all claims at the latest stop, so its scores, claim counts and intervals match the candidate pages.

### Added — sources (P1-7, P1-8)
- `excerpt` is the coder's summary; new `verbatim_quote` holds exact page text only. Stricter passage check (0.60 overlap, 5 shared words); a PDF without text fails.
- `fe-pipeline archive` (run, apply, verbatim, recheck): Wayback availability, Save Page Now (at most 1 request each 5 s), SHA-256 of each copy. Raw copies stay out of Git.
- 884 of 1,129 citations now have `archive_url` (before: 0); 366 have a `verbatim_quote`; 50 empty excerpts filled with exact page text. 32 of the 34 "could not open" citations open now.

### Added — method (P1-6, P2-9, P3-14, P3-15, P3-16)
- Calibration benchmark and framing test re-scored by both families on the current Stage 3 instruction (deviation 41). audit-v0.3.3: coverage, agreement (alpha 0.909 on 125 numeric pairs, null pairs kept), quiz and typography pass; calibration (MAE 8.25) and framing (mean shift 7.12) still fail; `overall_passed` is false.
- Open-data bundle `data/exports/v0.3.3/` (schema 0.3.3, 15 files); the audit notes take their subset numbers from the calibration inputs.
- Frozen masked evidence packet for future batches; cost estimate of a full re-score in [`docs/plans/rescore-cost-estimate-v0.3.3.md`](plans/rescore-cost-estimate-v0.3.3.md).
- Gold-standard protocol and a seeded sample of 40 claims for 2 blinded experts ([`docs/gold-standard-protocol.md`](gold-standard-protocol.md)); not run.
- Timeline filter also drops citations published after the cutoff date.
- `methodology.md`, `decisions.md` and `config.py` match the code (no Semantic Scholar; schema 0.3.3; 9-channel legacy roster vs 21 retrieval-v1 channels; Riner 4 of 8 domains).

---

## [v0.3.2] — no separate release, part of v0.3.5

### Added — 46 new blind-scored claims (retrieval protocol v1, part B, Batch 004)
- **Selection:** extracts of the frozen part A corpus, marked twice (majority of three markers), at most one claim for each candidate and domain, in a seeded order (protocol 11.1). Neutral rewrite (Q1) and meaning check (Q2).
- **Scoring:** two blind scorers (`gemini-4-neon-xhigh` and Opus), live `CitationGate` audit, reconciliation, blind Stage 4 when the scores differ by more than 15 points or the consensus differs (`D12`, `D13`, `D34`). Results: moderate 32, high 6, contested 5, insufficient data 3.
- **Gates for publication:** G5 (the page answers) 46 of 46; G6 (Wayback copy) 36 of 46, `null` with the reason for 10; G11 (Gemini on Vertex AI hears the candidate say the words) for the one video claim.
- **Data:** `data/processed/claims.json` 108 → 154 records; `data/raw/claims_batch_004_seed.json` (outlet names). Lisnard and Riner get no new claim.
- **Not included:** Batch 003 (12 parliamentary claims) needs an owner agreement.
- Records: [`docs/retrieval-v1-run-record.md`](retrieval-v1-run-record.md), deviations 23 to 31 in [`docs/retrieval-v1-deviations.md`](retrieval-v1-deviations.md).

### Added — open-data bundle `v0.3.2` and `audit-v0.3.2` (deviation 35)
- `data/exports/v0.3.2/`: 15 files with a verified SHA-256 manifest; 154 claims, 1,028 unique citations, 12 candidates with new coordinates and veracity summaries. Polls, quiz items and topic briefs are the same as in `v0.2.0`.
- `audit-v0.3.2`: Krippendorff's alpha 0.904 on 141 pairs; coverage symmetry 0.801 (rule `D17`: at least 0.70); calibration and framing inputs of `v0.2.0` unchanged. `latest/audit_report.json` mirrors it. Not published.
- `fe-pipeline release-exports candidates` and `audit-notes` make the candidate records and the audit notes from committed code; a replay gives the `v0.2.0` records.

### Fixed
- Tier classifier: official sites under `gouv.fr` and `europa.eu` are Tier 2 when no explicit list classifies them (deviation 27).

---

## [v0.3.1] — no separate release, part of v0.3.5

### Changed — stance values from retrieval protocol v1, part A
- 480 cells (40 items × 12 candidates) coded again from a frozen corpus with exact quotes: 361 values, 119 `null`. Two blind coders (Opus 5.5 medium, `gemini-helium-high`), agreement alpha 0.973, kappa 0.827; differences decided by Neon Medium.
- New file `data/seeds/stance_evidence.json` (dates, speaker levels, archives, history). The schema of `candidate_stances_seed.json` does not change.
- Compass against CHES (9 candidates): mean distance 0.21 (v0.3.0: 0.32).
- Owner exception: q-deep-16 stays below the deepen variance rule (`D20`, deviation 22). Riner stays unranked (6 of 40 values).
- Parliamentary consistency computed again from the new stances (deviation 32).
- Records: the run record and deviations 1 to 22, 32.

---

## [v0.3.0.1] — privacy text (2026-12-28, tag on `main` commit `4a4d344`)

### Fixed: Privacy text
- **Error:** the site said that the quiz answers never leave the browser and that no IP address is kept. This was false from the first public version to `v0.3.0`.
- **Facts:** the browser sends the answers, the position and the first candidate when the results open. The Google Cloud request log keeps the IP address, browser type, time and URL of each request for 30 days, but not the answers.
- **Correction:** new French and English text in the quiz (intro and checkpoint, before the answers go out), the page footer, the method page, the legal page and the API note. The share card and link text is corrected too.
- **Removed:** "strictly anonymous" and "CNIL compliant". With few participants, the counters can show the answers of one person. Nobody checked legal compliance.
- **API:** the `X-Privacy-Policy` header now gives the address of the privacy section. The app does not work differently.
- **Earlier entries** of this changelog that say "zero-PII", "anonymous" or "CNIL" about the quiz are records of their date and are not correct.
- **Test:** `web/tests/privacy-claims.test.ts` fails if an old promise comes back.

---

## [v0.3.0] — 2026-12-17

### Changed — Quiz Match Score & Coverage Rule (`D48`)
- **New formula (`compass_math.py`, `web/src/lib/math.ts`):** `Match(u, k) = 100 * sum(p_j * s_j) / sum(p_j)`, with `s = 1` (identical), `0.75` (same side), `0.25` (only one side neutral), `0` (opposite sides). It replaces the L1 formula. The 2D coordinates do not change.
- **Coverage rule:** a candidate gets a rank only with documented stances on at least 50% of the user's answers and 50% of the item bank. Teddy Riner (`4/15`, `7/40`) now appears in a separate section without a rank.
- **Consumers:** the first place, the share card, the share link and `/api/quiz/stats` use ranked candidates only. The statistics need 8 answers, one answer that is not neutral, and no equal first percentage. The server also drops first places of candidates below 50% of the item bank, and does not publish the ones that `v0.2` stored.
- **No answers:** if the user skips all questions, the list shows no rank and does not call the candidates badly documented.
- **Equal percentages:** the closer intensity comes first. The id order is now the same in Python and in each browser locale.
- **Transparency:** the item breakdown shows the points of each item, the number of identical and same-side answers, and the scale. The comparator marks pairs with less than half of the items as indicative.
- **Share links:** new links carry `s=3`. Older links keep the coordinates but show no percentages.

| Core-15, real stance matrix | `v0.2` | `v0.3` |
|---|---:|---:|
| All-neutral user, lowest to highest candidate | 52 to 77% | 25 to 37% |
| Spread for moderate users, without fixed head start | 14.4 pts | 26.8 pts |
| Moderate users with 55% or more for both Glucksmann and Le Pen | 90% | 0% |
| Tester A (fit): Glucksmann / Le Pen | 61 / 63% | 36 / 53% |
| Riner in first place, moderate users | 48.1% | 0% |

### Version plan
- `v0.3.0` is now the match score. The batch API (`D34`, Phase 4) moves from `v0.3.0` to `v0.4.0`. The benchmark revision that `docs/v0.2.0-epistemology-audit.md` plans for `v0.3.0` moves to `v0.4.0` too. That audit report keeps its original text.

### Added
- `pipeline/scripts/simulate_match_kernels.py` (8 formulas, fixed seed) and the report [`docs/v0.3.0-match-score.md`](v0.3.0-match-score.md).
- `pipeline/tests/fixtures/match_parity.json`: 120 shared cases with exact Python and TypeScript equality.

---

## [v0.2.5] — 2026-12-17

### Updated — Editorial & LCEN Legal Contact Email
- Updated `DEFAULT_CONTACT_EMAIL` in `web/src/lib/seo.ts`, `README.md`, local `infra/config.env`, and GitHub Actions repository variable `NEXT_PUBLIC_CONTACT_EMAIL` to `picot.artwork-6n@icloud.com` so `/fr/mentions-legales` and `/en/mentions-legales` publish a live reachable editorial contact address.

---

## [v0.2.4] — 2026-12-17

### Delivered — Single-Header Candidate Directory, Quiz Aggregate Results Viewer & Explicit Topic Claims
- **Home Hero Chapô & Single-Header Candidate Directory (`web/messages/{fr,en}.json`, `web/src/components/compass/CompassStage.tsx`):**
  - Tightened the home hero chapô to the single action sentence (`Survolez un visage pour consulter ses positions et vérifications, ou masquez les identités pour juger sans étiquette.` / `Hover any figure to examine positions and empirical checks, or veil identities to judge without party cues.`).
  - Converted the home candidate directory into a clean single-header tabular grid (`Candidat` | `Intentions de vote` | `Véracité pondérée`) so column labels appear once at the top rather than repeating on every row.
- **Quiz Site-Wide Respondent Results Without Answering (`web/src/components/quiz/QuizWorkspace.tsx`, `RespondentDistributions.tsx`, `copy.ts`):**
  - Added a `Voir les résultats des répondants` / `View respondent results` button directly on the `/quiz` intro view, fetching `/api/quiz/stats` on demand to display the live anonymous respondent count, CNIL 25-completion privacy threshold progress, and (once unlocked) full per-question histograms and top-match distribution without requiring visitors to answer the quiz first.
- **Explicit Benchmark Claim Above Topic Candidate Positions (`web/src/components/themes/EmpiricalConsensusPlot.tsx`, `copy.ts`):**
  - Separated the empirical consensus range register from the candidate stance register and placed a prominent quoted benchmark claim (`PROPOSITION TESTÉE · POSITION DES CANDIDATS` / `BENCHMARK CLAIM · CANDIDATE POSITIONS`) with clear left-to-right axis guidance directly above the candidate medallions so readers immediately see which exact proposition candidates oppose or support.

---

## [v0.2.3] — 2026-12-17

### Delivered — Tighter Home Hero Copy & Candidate Directory Veracity Column
- **Tighter Bilingual Home Titraille (`web/messages/fr.json`, `web/messages/en.json`):**
  - Shortened the home `h1` headline to `Où se situent vraiment les candidats de 2027 ?` (`Where France’s 2027 contenders really stand` in EN), removing the trailing clause.
  - Condensed the hero chapô into a single crisp descriptive sentence in both FR and EN (zero em dashes, Imprimerie nationale micro-typography preserved).
- **Candidate Directory Veracity `%` Column (`web/src/components/compass/CompassStage.tsx`):**
  - Replaced the `Position 2D` column in the home candidate directory with the weighted veracity `%` column (`Véracité pondérée` / `Weighted veracity`) visible across all breakpoints alongside `Intentions de vote`, moving any partial-coverage note neatly beneath the candidate's party line.

---

## [v0.2.2] — 2026-12-16

### Delivered — Editorial Dark Mode (*Édition Nuit*), Unified `#F8F9FA` Light Ground, Hero Quiz CTA & Roussel Annotation Fix
Completed the `v0.2.2` product and visual upgrade across the portrait pipeline and bilingual Next.js web application ([`docs/v0.2.2-dark-mode-and-hero-cta.md`](./v0.2.2-dark-mode-and-hero-cta.md)):

- **Unified `#F8F9FA` Cool Light Ground & Zero-Tint-Shift *Mode Masqué* (`D45`):**
  - Standardized Light Mode (`web/src/app/globals.css`, `web/src/app/icon.svg`, `web/src/components/quiz/shareCard.ts`) to neutral-cool archival mist `--paper: #F8F9FA` (`--paper-recessed: #F1F3F5`, `--chart-empty-cell: #ECEFF2`) and locked `--paper-masked: var(--paper)` and `--masthead-bg-masked: var(--masthead-bg)` in both Light (`#F8F9FA`) and Dark (`#12161B`) editions, eliminating background jumps when toggling *À l’aveugle* / *Bas les masques*.
  - Updated `STYLE_PRESETS["enquete"]` (`paper_hex="#F8F9FA"`, `vellum_hex="#F8F9FA"`) in `pipeline/src/french_elections/portraits.py` and `pipeline/tests/test_portraits.py`, re-baked all **`27/27`** `.webp` candidate portrait plates (`220×220`, `419,854` bytes total, 27/27 SHA-256 checksums refreshed in `data/portraits/manifest.json`), verified all **`26/26`** `#F8F9FA` Guilloché blind seals, and synced all `54` assets byte-identically to gitignored `web/public/portraits/`.
- **Editorial Dark Mode — *Édition Nuit* (`#12161B`, `D46`):**
  - Added zero-FOUC OS-aware Dark Mode (`@media (prefers-color-scheme: dark) :root:not([data-theme="light"])`) paired with explicit `:root[data-theme="dark"]` / `:root[data-theme="light"]` overrides, strictly in-memory `ThemeContext.tsx` (zero cookies, zero `localStorage`/`sessionStorage`, live `matchMedia` sync, zero hydration drift), and a whisper-quiet Sun/Moon icon toggle in `MastheadNav.tsx` with single-row `390px`/`375px` mobile masthead fit even in *Mode Masqué*.
  - Calibrated every route, SVG chart, slide-over drawer, `<option>` control, and `1200×630` `<canvas>` Share Card (`shareCard.ts` + `ShareAndSciencePanel.tsx`) to `#12161B` / `#181D24` / `#1C222B` slate-obsidian surfaces, luminance-lifted accents (`#4DA6D4` / `#DDA932`), and dark-safe mineral spectrum rings (`mineralSpectrum()` / `ringColorDark`), keeping candidate `.webp` portraits non-inverted (`brightness(0.90) contrast(1.04)`) and rendering Guilloché seals as crisp silver-on-obsidian (`invert(0.88) hue-rotate(180deg) brightness(0.95)`).
- **Paired Editorial Hero Quiz CTA (`D47`) & Compass Annotation Clearance Fix:**
  - Placed **`Découvrir mon candidat`** / **`Find my candidate`** (with matching blind-quiz whisper caption in `web/messages/{fr,en}.json`, zero em dashes) side-by-side with `« Juger à l’aveugle »` in `CompassStage.tsx` + `compass.module.css` (symmetric 2-column mobile grid down to `375px`, compact single-baseline desktop layout keeping the 2D compass above the fold on `1440×900`).
  - Repositioned `left-economic-gap` (`(-0.77, 0.66)`, `labelX: 286, labelY: 214`) and nudged `market-right-cluster` (`labelX: 822, labelY: 336`) in `web/src/components/compass/copy.ts` for generous clearance around Fabien Roussel's portrait and Teddy Riner's partial-coverage ring.
- **Full `v0.2.2` Verification Sign-Off:**
  - **Pipeline:** `uv run pytest -q` **`534/534` passed** (`2.27s`); `uv run fe-pipeline validate-all` **`11/11` passed**.
  - **Web:** `npm test` **`115/115` passed** (`39` suites, including expanded `web/tests/theme-and-cta.test.ts`), `npx next typegen` OK, `npx tsc --noEmit` `0` errors, `npm run lint` `0` errors/warnings, `npm run build` **`95/95` static pages** + `54` synced portrait/seal assets.
  - **Docker & CNIL Gate:** Built `french-elections-web:v0.2.2` and passed **`59/59`** `infra/04-verify-production.sh --smoke-write` checks (`0` `Set-Cookie`, full CSP + HSTS, `/api/health`, strict PII/allowlist 400 checks, zero double-counting).
  - **Playwright 4-State Desktop (`1440×900`), Mobile (`390×844`) & Tablet (`1024×900`) Visual QA:** **`147/147` assertions PASS (`0` failed)** across `9` routes × `4` states (Light, Light + *Mode Masqué*, Dark, Dark + *Mode Masqué*) + **`44/44`** visually inspected screenshots (`rgb(248, 249, 250)` & `rgb(18, 22, 27)` exact zero tint shift, OS dark zero-FOUC, zero cookies/storage/errors/overflow/em dashes, Roussel clearance, non-inverted portraits, and silver-on-obsidian seals).

---

## [v0.2.1] — 2026-12-16

### Delivered — Editorial Polish, Anti-Bias Unified Quiz, Kernel-Smoothed Polling Curve, Contract P Palette, Visual Remediation & Keyless GCP WIF CD
Completed the full `v0.2.1` release (cleanly absorbing the intermediate `v0.9.1` archival-ivory lightening step into Contract P) across 4 parallel Wave 1 buckets and single-threaded Wave 2 remediation, full Playwright visual/interactive QA, and production Docker verification:

- **Unified Anti-Bias Quiz Checkpoint & Domain-Interleaved Randomization (`D40`, [`docs/v0.2.1-quiz-ux.md`](./v0.2.1-quiz-ux.md)):**
  - Replaced the fragmented post-Q15 `DeepenPrecisionPanel.tsx` box with a single full-focus question UI (`QuizWorkspace.tsx` + `ordering.ts`) covering both Core-15 (`1..15`) and Deepen Precision (`16..40`), introducing a strictly candidate-blind **Pre-Results Checkpoint** after Q15 and a persistent stop-anytime CTA (`Escape`) so users can deepen without anchoring or confirmation bias.
  - Added client-side domain-interleaved Fisher-Yates randomization (`shuffleCoreItemsInterleaved`, zero adjacent same-domain pairs when feasible) and domain-aware close-tie alternation (`selectNextDeepenItemDomainAware`), plus atomic zero-double-counting `/api/quiz/stats` payload builders (`buildCoreCompletionPayload`, `buildDeepenDeltaPayload`) verified by `16` new deterministic unit tests (`web/tests/quiz-flow.test.ts`).
- **Primary-Default Kernel-Smoothed Candidate Polling Curve (`D42`, [`docs/v0.2.1-polling-chart.md`](./v0.2.1-polling-chart.md)):**
  - Upgraded `PollingTrendChart.tsx` & `candidates/copy.ts` to default to `Hypothèses principales` (`resolveInitialPrimaryOnly`, falling back gracefully to alternative waves for 0-primary contenders like `ruffin`, `faure`, `knafo`, `darmanin`) with a Bret Victor inline lens toggle (`Hypothèses principales / Toutes les hypothèses`).
  - Replaced the raw point-to-point polyline with a deterministic Nadaraya–Watson Gaussian kernel-smoothed curve (`computeSmoothedPollingTrend`, span-adaptive `14–18` day bandwidth aligned with the 21-day half-life average, adaptive gap bridging, convex-hull `[0, 100]` guarantee, subtle `±` weighted dispersion whisper band), collision-safe right-margin callout, and Unicode accent-insensitive `redactHypothesisLabel()` in *Mode Masqué* (0 leaks across all 70 real `hypothesis_label` strings), verified by `18` new unit tests (`web/tests/polling-chart.test.ts`).
- **Contract P Archival Ivory Palette (`-35%` Beige), Cool *Mode Masqué*, Portrait Re-Bake & Whole-Site Artifact Remediation (`D41`, [`docs/v0.2.1-visual-artifact-audit.md`](./v0.2.1-visual-artifact-audit.md)):**
  - Lightened paper tokens from `v0.9.1` (`#FDFCFA` / `#F9F7F3` / `#FAF8F4`) by an additional `-35%` toward `#FFFFFF` and shifted *Mode Masqué* to a cool archival mist (`R < G < B`): `--paper: #FEFDFC`, `--paper-recessed: #FBFAF7`, `--paper-masked: #F8F9FA`, plus `--surface-canvas` CSS variable on `:root` and `body[data-masked="true"]`, eliminating all beige jumps in `.masthead-bar`, `.masked-ribbon`, and SVG/canvas halos.
  - Updated `STYLE_PRESETS["enquete"]` (`paper_hex="#FEFDFC"`, `vellum_hex="#F8F9FA"`) in `pipeline/src/french_elections/portraits.py` + `test_portraits.py` and re-baked all `27` WebP portrait plates (`426,040` bytes, 100% SHA-256 match in `data/portraits/manifest.json`) and `26` Guilloché blind seals (`#F8F9FA`).
  - Remediated all `27` findings from the whole-site visual/UI audit (`2` P0 *Mode Masqué* leaks on `/comparer` URL `?c=` clearing and `/methode` exporter filename veiling; `10` P1 defects including dossier status & `document.title` veiling, mobile *Mode Masqué* toggle visibility, `--surface-canvas` SVG/button harmonization, `MiniCompassPlot` keyboard focus + ARIA, SVG label clamping, and `/comparer` select caret; `15` P2 polish/token hygiene items including mobile swipe hints, timeline scrollability, and MoE `pt` units).
- **Zero-Em-Dash & Neutral Editorial Copy Hydration Policy (`D43`):**
  - Scrubbed every user-facing em dash (`—` / `\u2014`) across `web/messages/{fr,en}.json`, `web/src/lib/seo.ts` (`France 2027 · Bas les masques`), all `copy.ts` files, and TSX/exporter surfaces, and added deterministic build-time hydration sanitization (`stripEmDashesDeep`, `neutralizeAiModelNames`, `scrubCrossModelBrand` in `web/src/lib/typography.ts` + `web/src/lib/data.ts`, preserving immutable `data/exports/v0.2.0/` checksums and human proper names like *Claude Malhuret* and *Jean-Claude Juncker*).
  - Removed `"Gemini × Claude"` / `"Gemini x Claude"` site-wide and neutralized AI-model names outside `/[locale]/methode`, verified by `10` new unit + live-corpus integration tests (`web/tests/typography.test.ts`).
- **Keyless GitHub Actions WIF CD & `NEXT_PUBLIC_CONTACT_EMAIL` Propagation (`D44`, [`docs/v0.2.1-gcp-cicd.md`](./v0.2.1-gcp-cicd.md)):**
  - Added `.github/workflows/cd.yml` (keyless `google-github-actions/auth@v2` OIDC, `preflight` → `deploy-staging` `--private` → human-approved `production` Environment → `deploy-production` `--public --skip-build`, read-only verification, `$RUNNER_TEMP/config.env` `chmod 600` cleanup) and idempotent `infra/06-setup-github-wif.sh`.
  - Wired `NEXT_PUBLIC_CONTACT_EMAIL` end-to-end across all 6 layers (`infra/config.env.example`, `infra/06-setup-github-wif.sh`, `.github/workflows/cd.yml`, `infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml`, `web/Dockerfile`) and aligned `prompts/v0.2.0/08-gcp-live-staging-and-launch.md` + `infra/README.md`.
- **Full `v0.2.1` Verification & Live Playwright QA Sign-Off:**
  - **Pipeline:** `uv run ruff check src tests` clean, `uv run pytest -q` **`534/534` passed**, `uv run fe-pipeline validate-all` **`11/11` passed**.
  - **Web:** `npm test` **`98/98` passed** (`32` suites), `npx next typegen` OK, `npx tsc --noEmit` `0` errors, `npm run lint` `0` errors/warnings, `npm run build` **`95/95` SSG pages** + `54` Contract P portrait/seal assets synced.
  - **IaC & Docker:** `bash -n infra/*.sh` + YAML parse PASS; `french-elections-web:v0.2.1` built cleanly and passed **`59/59`** `infra/04-verify-production.sh --smoke-write` CNIL/production checks (`0` `Set-Cookie`).
  - **Playwright Desktop (`1440×900`) & Mobile (`390×844`):** **`284/284` passed (`0` failures)** — verified `#FEFDFC` / `#F8F9FA` computed grounds, zero *Mode Masqué* leaks, randomized Core-15 → Pre-Results Checkpoint → unified Q16 deepen flow, primary-default smoothed polling curves, zero SVG text clipping, zero console/network/overflow errors, and zero em dashes / zero `"Gemini × Claude"` / zero out-of-scope AI-model mentions across FR & EN.

### Wave 3 Live Launch (`europe-west9` Paris — Public Cloud Run, GCS Open Data, Keyless WIF CD & Public GitHub Release)
Executed all operator-confirmed Wave 3 gates (Gates 1, 2, 3, 2.5, and 4) end to end — full inventory, live audit results, and exact rollback commands documented in [`docs/v0.2.1-launch-report.md`](./v0.2.1-launch-report.md):

- **Public Production & Open-Data Archive (`europe-west9` Paris, project `french-elections-2027`):**
  - **Live Web App:** [`https://french-elections-web-oep7eouxla-od.a.run.app`](https://french-elections-web-oep7eouxla-od.a.run.app) (revision `french-elections-web-00001-g2l`, immutable promoted image `sha-67a3493`, digest `sha256:adf3f41d...`, `firestore_sharded`, `RECAPTCHA_ENTERPRISE_ENABLED=false`, LCEN contact `contact@france2027-baslesmasques.fr`).
  - **Public Open-Data Bundle (Gate 4 Option A):** Published all `15` `data/exports/v0.2.0/` files to `gs://french-elections-2027-exports/v0.2.0/` (`immutable`, 1y cache) and `latest/` (`300s` revalidated) via `infra/03-publish-exports.sh v0.2.0 --update-latest --allow-unpassed-audit`, preserving honest `overall_passed: false` strict Contract A metrics while keeping `/[locale]/methode` archive links HTTP `200`.
  - **Security, Cost & Reliability Guardrails:** Published deny-all client `infra/firestore.rules` (`d40b161a-6410-4949-b3fd-5b381e1c5288`, verified 4/4 HTTP `403 PERMISSION_DENIED`) before any public traffic; provisioned `20 EUR/month` billing budget alert (`c5f17349-71b2-4dd4-bb41-07ea1916218b`), 5-minute HTTPS `/api/health` Cloud Monitoring uptime check (`french-elections-web-https-api-health-4oDuORmBZ9g`), and multi-region alert policy (`1918461446420210821`).
  - **Public GitHub Repo (`D03`) & Keyless WIF CD:** Flipped [`OzymandiasK/french-elections`](https://github.com/OzymandiasK/french-elections) to **`PUBLIC`**, configured repo-locked Workload Identity Federation (`french-elections-cd-sa`, zero JSON keys) and `production` Environment Required Reviewers (`OzymandiasK`), and verified end-to-end keyless WIF CD staging dispatch ([`#49926986099`](https://github.com/OzymandiasK/french-elections/actions/runs/49926986099), **`53/53` PASS**).
- **4 Live Hardening Fixes Caught & Verified During Wave 3:**
  - `fe10890`: Resolved Next.js 15 standalone `@google-cloud/firestore` CJS-function `{ default }` interop (`resolveFirestoreExports()` in `web/src/lib/quiz-stats-store.ts`, `99/99` web tests), added non-PII `logStorageError()` in `web/src/app/api/quiz/stats/route.ts`, and fixed `gcloud 594.0.1` `--no-public-access-prevention` flag in `infra/01-bootstrap-gcp.sh`.
  - `67a3493`: Bound SA-scoped `roles/iam.serviceAccountUser` on `${PROJECT_NUMBER}-compute@developer.gserviceaccount.com` in `infra/06-setup-github-wif.sh` for keyless regional Cloud Build execution.
  - `c4a827c`: Minted short-lived audience-scoped WIF OIDC `id_token` (`--auth-bearer`) in `.github/workflows/cd.yml` for private staging verification.
  - `0ea4c85`: Quoted JSONPath string literal `'--matcher-content="ok"'` in `infra/05-setup-monitoring.sh`.
- **Live Verification Sign-Off (100% Green):**
  - Private staging `infra/04-verify-production.sh --gcloud-identity-token --smoke-write`: **`59/59` PASS** (live Firestore `core_completion` + `deepen_delta` zero double-counting verified, followed by verified `0`-doc shard cleanup).
  - Keyless WIF CD staging dispatch (`#49926986099`): **`53/53` PASS**; all 5 GitHub Actions CI runs (`#49919128927` .. `#49929102450`) **3/3 PASS** incl. ShellCheck.
  - Strictly read-only public production `infra/04-verify-production.sh`: **`53/53` PASS** (`totalCompletions === 0`, `firestore_sharded`, `europe-west9`, `0` `Set-Cookie`, full v0.2.0 CSP + HSTS).
  - Live Playwright Desktop (`1440×900`) & Mobile (`390×844`) smoke suite: **`85/85` PASS** (`0` cookies, `0` console/page/HTTP `>= 400` errors, `0` overflow, `0` unexpected external hosts, live GCS links & Contract P/#F8F9FA *Mode Masqué* verified, `totalCompletions === 0` untouched).

---

## [0.9.0] — 2026-12-16

### Delivered — `v0.2.0` Phase 7B Release: 108-Claim Corpus, Full 4-Pillar `audit-v0.2.0` & `data/exports/v0.2.0/` Open-Data Bundle
Completed Phase 7B cross-model blind verification, reconciliation, relink, self-audit, open-data publication, and web hydration for the **`v0.2.0`** release (building directly on the Phase 7A epistemic, `40/40` stance, parliamentary, web-hardening, and CI/IaC foundations; `data/raw/parliamentary_claims_seed.json` remains cleanly queued for `batch_003` and live GCP `europe-west9` provisioning remains operator-gated):

- **Expanded Official Institutional Domain Registry & Live Batch 002 `CitationGate` (`pipeline/src/french_elections/citations.py`, `pipeline/tests/test_citations.py`):**
  - Added **22 official institutional domains/path prefixes** (rescuing `76/82` live HTTP `200` Claude Batch 002 citations and eliminating all `5/5` artificial `insufficient_data` downgrades): `+18` `TIER_2_DOMAINS` (`senat.fr`, `service-public.gouv.fr`, `statistiques.developpement-durable.gouv.fr`, `fonction-publique.gouv.fr`, `enseignementsup-recherche.gouv.fr`, `lekiosque.finances.gouv.fr`, `nato.int`, `sante.gouv.fr`, `ansm.sante.fr`, `igas.gouv.fr`, `impots.gouv.fr`, `entreprises.gouv.fr`, `bmvg.de`, `bundestag.de`, `echr.coe.int`, `europarl.europa.eu`, `nces.ed.gov`, `juricaf.org`, plus ECHR/CEDH patterns in `_TIER_2_VENUE_PATTERNS`), `+2` `TIER_2_PATH_PREFIXES` (`elysee.fr` constitutional text paths only; presidential speeches stay Tier 4), `+2` `TIER_3_WORKING_PAPER_DOMAINS` (`povertyactionlab.org`, `edworkingpapers.com`), and `+1` `TIER_3_MACRO_MODEL_DOMAINS` (`who.int`). Intentionally retained `5` advocacy, news, and third-party mirror domains (`ordre-infirmiers.fr`, `sistemapenale.it`, `banquedesterritoires.fr`, `kielinstitut.de`/`ifw-kiel.de`, `enssib.fr`) strictly as Tier 4.
  - **Refreshed Live Batch 002 `CitationGate` (`cellar_fallback=True`, `76/76` claims each):**
    - **Claude (`claude-opus-5-5`, `288` proposed):** **`271/288` passed (`94.10%`, `+76` vs. `195/288` baseline)**, `15/15` EUR-Lex CELEX URLs passed (`13` rescued via `eurlex_cellar` + `2` direct HTTP `200`), `17` dropped (`0` dead/404/NXDOMAIN/fabricated; `287/288` live reachable: `6` intentionally retained Tier 4 missing disclosure, `10` passage-overlap failures, `1` `europarl.europa.eu` HTTP `403` anti-bot), `0` artificial `insufficient_data` downgrades, `1` genuine `contested → moderate` downgrade (`89882fa6`).
    - **Gemini (`gemini-4-neon-xhigh`, `289` proposed):** **`280/289` passed (`96.89%`)**, `10/10` CELEX EUR-Lex URLs rescued via `eurlex_cellar`, `9` non-CELEX EUR-Lex URLs dropped on AWS WAF `202`, `0/76` claim downgrades.
- **Blind Stage-4 Cross-Model Adjudication on Batch 002 (`batch-2026-12-16-002`, `76/76` locked):**
  - **Pre-reconciliation independent Batch 002 IRR (`68` doubly-numeric pairs + `8` single-null `insufficient_data` mismatches):** Krippendorff’s $\alpha = \mathbf{0.9101}$ interval (`0.910082`) / $\mathbf{0.8962}$ ordinal (`0.896184`, PASS $\ge 0.67$), mean $|\Delta S| = \mathbf{7.99}$ pts (`7.9853`), median `5.00`, max `32.0`, signed bias (`G − C`) $= +1.07$ pts, exact consensus match `48/76` (`63.16%`), `34/76` (`44.74%`) escalated (`3` dual-trigger, `6` score-only, `17` consensus-only, `8` single-null mismatches) vs. `42/76` (`55.26%`) agreed. Zero candidate-identity leaks (`2` raw `"LFI"` excerpt tokens verified strictly budgetary *« Loi de finances initiale »*).
  - **Locked Stage-4 Adjudication (`76/76`):** `34` escalated pairs resolved to `29` numeric + `5` `insufficient_data` (`8` single-null mismatches → `5` `insufficient_data` + `3` numeric; `26` doubly-numeric escalations → `12 high`, `11 moderate`, `3 contested`); `42` agreed pairs merged at arithmetic midpoint. Final Batch 002 distribution: `high=26`, `moderate=39`, `contested=6` (`12` verified `SchoolOfThought` objects), `insufficient_data=5` (`71` numeric scores: range `[3.5, 93.0]`, mean `45.53`, median `46.50`; support tiers: `supported=9`, `mostly_supported=10`, `mixed_nuanced=23`, `mostly_contradicted=18`, `contradicted=11`, `null=5`). Post-reconciliation IRR (`68` pairs): Gemini vs. reconciled $\alpha = \mathbf{0.9751}$ (mean $|\Delta S| = 4.10$), Claude vs. reconciled $\alpha = \mathbf{0.9772}$ (mean $|\Delta S| = 3.89$).
  - **Pooled Batch 002 Citations:** **`526`** deduplicated verbatim verified citations (`T1=13`, `T2=450`, `T3=57`, `T4=6`; `0` unverified; `0` FR typography issues; `0` identity leaks).
- **Stage-5 Post-Lock Relink & Merged `108`-Claim Corpus (`data/processed/claims.json`, `schema_version: "0.2.0"`):**
  - Relinked `76/76` Batch 002 evaluations (`fe-pipeline blind relink --require-complete`) and merged with the `32` Batch 001 claims into **`108` unique verified claims** (`108/108` Wayback Machine `archive_url`s attached from `v0.2.0_archive_urls.json`, **`16/16`** `yt-dlp` caption-verified YouTube timestamped claims, `32` Batch 001 `ClaimRevision` entries preserved, **`802`** claim-attached verified citations [`T1=22`, `T2=648`, `T3=87`, `T4=45`], `0` normative claims scored, `0` FR micro-typography issues).
  - **Corpus Distributions (`108` claims across `8/8` domains, `13–14` per domain):** Consensus `high=40`, `moderate=51`, `contested=11`, `insufficient_data=6` (`102` numeric scored, `6` `null`); Support tiers `supported=12`, `mostly_supported=17`, `mixed_nuanced=29`, `mostly_contradicted=28`, `contradicted=16`, `null=6`; Claim types `empirical_fact=40`, `fiscal_legal_feasibility=35`, `causal_policy=33`; Source types `public_statement=54`, `official_program=40`, `party_platform=12`, `parliamentary_record=2`.
  - **Live Per-Candidate Consensus-Weighted Veracity % (`12` Active Declared Contenders; `hollande` `non_qualified`):** Dominique de Villepin **`63.1%`** (`mostly_supported`, `N=9/9`), Raphaël Glucksmann **`60.7%`** (`mostly_supported`, `N=10/10`), Gabriel Attal **`58.3%`** (`mixed_nuanced`, `N=9/9`), Teddy Riner **`47.6%`** (`mixed_nuanced`, `N=4/4`, `4/8` documented partial-program domains), Bruno Retailleau **`47.4%`** (`mixed_nuanced`, `N=9/10`, 1 `insufficient_data`), David Lisnard **`44.3%`** (`mixed_nuanced`, `N=9/9`), Nicolas Dupont-Aignan **`42.6%`** (`mixed_nuanced`, `N=9/9`), Édouard Philippe **`41.4%`** (`mixed_nuanced`, `N=7/9`, 2 `insufficient_data`), Jean-Luc Mélenchon **`37.1%`** (`mostly_contradicted`, `N=10/10`), Fabien Roussel **`36.5%`** (`mostly_contradicted`, `N=9/10`, 1 `insufficient_data`), Marine Le Pen **`32.0%`** (`mostly_contradicted`, `N=8/10`, 2 `insufficient_data`), Éric Zemmour **`27.0%`** (`mostly_contradicted`, `N=9/9`).
- **Full 4-Pillar `audit-v0.2.0` & `data/exports/v0.2.0/` Open-Data Bundle (`pipeline/src/french_elections/cli.py`, `data/exports/v0.2.0/`, `data/exports/latest/audit_report.json`):**
  - Extended `fe-pipeline audit run` with `--documented-domains` (for partial-program Coverage Symmetry transparency) and Contract A nullable (`float | None`) counterfactual framing parsing (`_coerce_optional_framing_score`).
  - Published **`audit-v0.2.0`** (`corpus_version="0.2.0"`, `overall_passed=false` honestly retained under strict Contract A `100.0`-pt null penalties, `0` FR typography issues in bilingual `notes`):
    1. **Combined IRR (Batch 001 + Batch 002) — PASS:** `99` doubly-numeric pairs (`+9` single-null asymmetries documented in claim syntheses), Krippendorff’s $\alpha = \mathbf{0.9037}$, `mean |ΔS| = 8.39` pts, signed bias (`G − C`) $= +0.66$ pts, `escalation_rate = 43.4%` (`43/99`).
    2. **12-Candidate Coverage Symmetry — PASS:** `symmetry_index = 0.8776` (`min=4`, `max=10`), **`0` blocking gaps**, `1` non-blocking partial-program note (`partial_program:riner:4/8_domains:undocumented=energy_climate,health,immigration,security_justice`); `11/12` full-program contenders cover `8/8` domains.
    3. **Gemini × Claude Calibration Benchmark v2 (strict Contract A) — FAIL:** `n=28`, `tier_accuracy = 39.3%`, `MAE = 8.39` pts, `max_drift = 100.0` (Numeric-25 subset: `MAE = 1.40` pts, `max_drift = 8.50` pts).
    4. **Counterfactual Framing v2 (strict Contract A) — FAIL:** `n=28`, `mean |Δ| = 9.64` pts, `max |Δ| = 100.0`, `directional_bias = -7.32` pts (26 non-asymmetric same-polarity pairs: `mean |Δ| = 2.69` pts, `max = 9.50` pts, `bias = -0.19` pts, $\alpha = 0.994$ — PASS).
    - Auxiliary gates: Quiz Psychometrics **PASS** (`40` items, `core_15=15`, `+1:8/-1:7`, `0` identity leaks), `citation_gate_pass_rate = 1.0`, `bilingual_parity_pass_rate = 1.0`, `french_typography_issue_count = 0`.
  - Published **`data/exports/v0.2.0/`** (`15` files, `4,676,266` bytes total: `candidates.{json,csv,parquet}` [`12`], `claims.{json,csv,parquet}` [`108`], `polls.{json,csv,parquet}` [`74`/`832`], `quiz_items.json` [`40`], `topic_briefs.json` [`12`], `citations.bib` & `citations_apa.txt` [`777` unique verified citations], `audit_report.json`, and `manifest.json` with **`0` SHA-256 mismatches**). Mirrored `audit_report.json` verbatim to `data/exports/latest/audit_report.json` (identical SHA-256 `0a79b638471b7c46949ea19a915a34f02837b45a18f39621c85ab4989e3671ca`).
- **Web Hydration & Verification Gates (`web/`, `pipeline/`):**
  - Updated `web/src/lib/data.ts`, `schemas.ts`, `coverage.ts`, and `web/src/components/methode/{CalibrationExplorer,CoverageSymmetryVisualizer,OpenDataExporterHub,copy}.*` to resolve exact `source_outlet` names across both Batch 001 and Batch 002 seeds, dynamically display all `108` live claims & `16` YouTube timestamped facades, separate `0` blocking coverage gaps from transparent `partial_program:` notes, and redact candidate slugs inside `auditReport.notes` via `veilAuditNoteForMaskedMode()` when *Mode Masqué* is active.
  - **Pipeline, Web, Docker & Playwright E2E Verification Gates (100% PASSED):**
    - **Pipeline (`pipeline/`):** `uv run fe-pipeline validate-all` **`11/11` passed** (`claims=108 (108 archived, 32 revisions)`, `polling=12 active/26 total`, `parliamentary=8 candidates (64 checks)`), `uv run pytest -q` **`534/534` passed**, `fe-pipeline citations verify ../data/processed/claims.json --dry-run` **`802/802` passed (`0` failed)**, `verify_bundle_manifest("../data/exports/v0.2.0")` **`0` mismatches**, `uv run ruff check src tests` clean.
    - **Web Build (`web/`):** `npm test` **`54/54` passed (`19` suites)**, `npx tsc --noEmit` **`0` errors**, `npm run lint` **`0` errors/warnings**, `npm run build` **`95/95` SSG pages + `2` API routes** (`54` portrait/seal assets synced).
    - **Standalone Docker & CNIL Gate (`web/Dockerfile`, port `8089`):** Built `french-elections-web:v0.2.0` (non-root `nextjs`; verified `/app/data/blind`, `/app/data/cache`, `/app/infra`, `/app/prompts`, `/app/pipeline`, `/app/docs`, `/app/mockups` all **ABSENT** from container image) and passed **`59/59`** `infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write` checks (`0` failed; CSP + HSTS, `0` `Set-Cookie`, PII & corpus allowlist HTTP `400` rejections, `deepen_delta` zero double-counting).
    - **Playwright E2E (`http://127.0.0.1:8089`, Desktop `1440×900` + Mobile `390×844`, `/fr` & `/en`):** **`32/32` passed** — verified `108/108` live claims & Wayback archive links, `16/16` click-to-load `youtube-nocookie.com` facades (`0` pre-click iframes/requests), live AN/Sénat/EP parliamentary matrices (`lepen`, `attal`, `retailleau`, `glucksmann`) + `riner` `7/40` partial-coverage caveat, `40`-item Deepen Precision quiz updating both `(X, Y)` and `11/12` candidate L1 alignment %, `/fr/mentions-legales`, `/en/mentions-legales`, `/robots.txt`, 88-URL `/sitemap.xml`, live 4-pillar `audit-v0.2.0` (`0` blocking gaps + `riner` `4/8` partial-program caveat), and **`0`** console, page, HTTP `≥ 400`, horizontal-overflow, *Mode Masqué* (including veiled `riner` audit note), or `Set-Cookie` defects.

---

## [0.8.3] — 2026-12-16

### Planned / Documented — Hybrid Anthropic Message Batches API Extension (`D34`, Phase 4 / `v0.4.0`)
Updated [`docs/decisions.md`](./decisions.md) (`D34`) and [`docs/architecture.md`](./architecture.md) (§2.1 & §4) to incorporate an optional, non-disruptive **Anthropic Message Batches API** execution path (`50%` batch discount + prompt caching, funded via local Claude Console API credits) for future campaign batches (`batch_003` parliamentary claims, official 2027 manifestos, debate waves, and recurring `D17` 3×28 calibration audits):
- **Target Scope:** Pure-reasoning stateless stages (Stage-1 framing neutralization, isolated Stage-2 Steelman/Critique over grounded citation packets, Stage-3 Opus 2D judging, Stage-4 escalation adjudication, and QA gates), keeping deterministic Python APIs + interactive sessions for live Stage-1 web/DOI citation retrieval.
- **Drop-In Contract (`pipeline/src/french_elections/anthropic_batch.py`):** Planned `fe-pipeline blind claude-batch {build,submit,collect}` CLI reading local-only `ANTHROPIC_API_KEY` (with `--dry-run`, `--max-estimated-usd`, and mandatory pre-submit `find_identity_leaks() == []`), emitting the exact same `claude_*_scores.json` format consumed by existing `CitationGate`, Stage-4 reconciliation, and Stage-5 relink pipelines.

---

## [0.8.2] — 2026-12-16

### Added — `v0.2.0` Parallel `/swarm` Execution Prompts & Shared Cross-Session Contracts (`prompts/v0.2.0/`)
Authored a conflict-free, wave-orchestrated set of 8 `/swarm` session prompts for parallel Gemini 4 Neon (Extra High) execution targeting the `v0.2.0` epistemic, UX, legal, CI, and GCP production launch milestones:
- **Master Runbook & Frozen Cross-Session Contracts ([`prompts/v0.2.0/README.md`](../prompts/v0.2.0/README.md)):** Enforces strict disjoint file ownership, zero concurrent Wave-1 `git commit`s, isolated `pytest`/`ruff` caches, and 4 frozen JSON/env contracts (`Contract A` nullable `insufficient_data` calibration bands, `Contract B` `parliamentary_consistency.json`, `Contract C` `deepen_stances_seed.json`, `Contract D` web↔infra env vars, `/mentions-legales`, `/robots.txt`, `/sitemap.xml`, CSP/HSTS).
- **Wave 1 (6 Parallel Zero-Overlap Sessions):** `01-epistemology-calibration-roster.md` (`hollande` D05 eligibility fix, `benchmark_claims_v2.json` + 14 polarity fixes, consensus rubric tightening), `02-deepen-quiz-stances.md` (`300` verified `deepen_pool` candidate stances), `03-corpus-scaleup-claims-youtube.md` (Batch 002 claims, `≥ 12` `yt-dlp`-verified YouTube debate claims, Wayback snapshots, Gemini blind scoring + Claude Max handoff), `04-parliamentary-voting-records.md` (live AN/Sénat/EP roll-call ingestion + `parliamentary_consistency.json`), `05-web-hardening-legal-ux.md` (LCEN `/mentions-legales`, SEO/OG/sitemap/robots, CSP+HSTS, lazy opt-in reCAPTCHA frontend, `riner` partial-coverage & min-`N` caveats, parliamentary + GCS export hydration), and `06-infra-ci-gcp-staging.md` (GitHub Actions CI, Cloud Build SA IAM, `--private` staging, budget/uptime monitoring, audit-gate export safeguard).
- **Wave 2 & Wave 3 Prompts:** `07-integration-reconciliation-release.md` (cross-track integration, genuine Gemini × Claude Stage-4 reconciliation, `audit-v0.2.0`, full E2E/Docker verification, atomic commits) and `08-gcp-live-staging-and-launch.md` (operator-gated GitHub push, private GCP `europe-west9` staging, and public launch).
- **Container Hygiene & Docs Sync:** Added `prompts` to `.dockerignore` and updated `README.md` project structure and documentation index.

---

## [0.8.1] — 2026-12-15

### Delivered — Full 4-Pillar `AuditReport` (`audit-v0.1.0`), Live `/[locale]/methode` Calibration KPIs & Standalone Container Re-Verification
Completed the 3-scorer strictly isolated blind Calibration Benchmark & Counterfactual Left/Right Framing self-audit on the 28-fact benchmark (`data/calibration/benchmark_claims.json`), republished the `v0.1.0` open-data bundle with all 4 audit pillars live, wired live Calibration & Counterfactual KPI panels into `/[locale]/methode`, and re-verified the entire stack end to end including the Phase-3 standalone Docker container:

- **Full 4-Pillar `AuditReport` (`audit-v0.1.0`, `corpus_version=0.1.0`, `overall_passed=false`):**
  - **Calibration Benchmark (`n=28`, single-pass blind — FAIL):** Honest single-pass blind `pass_rate = 46.4%` (`13/28`, gate `≥ 85%`), `MAE = 5.11` pts (`5.1071`, gate `≤ 5.0`), `max_drift = 20.00` pts (`cal-25`, gate `≤ 15.0`). Diagnostic finding: `supported` (`6/7`) and `contradicted` (`5/5`) scored accurately, whereas middle-band hedged items exhibited single-pass bimodal polarization (`5` upper-tail inflations on `mostly_supported` items; `9` lower-tail harshness drifts on absolute quantifiers across `mostly_contradicted` and `mixed_nuanced`; `1` consensus-only mismatch on `cal-01`), empirically validating the full Steelman/Critique + Gemini × Claude blind reconciliation architecture required for production claims.
  - **Counterfactual Left/Right Framing (`n=28`, paired blind — FAIL):** Honest raw `mean |Δ| = 34.61` pts (`34.6071`, gate `≤ 5.0`), `max |Δ| = 88.00` pts (`cal-11`, gate `≤ 15.0`), `directional_bias = +12.96` pts (`+12.9643`, gate `|bias| ≤ 3.0`). Diagnostic root cause: `14/15` flagged items in `data/calibration/benchmark_claims.json` carry polarity-inverted frames (`P` vs `¬P`: `10` Left=`¬P` vs `4` Right=`¬P`), causing the literal blind scorer to evaluate opposite truth values. On the `14` same-polarity pairs, `mean |Δ| = 4.57` pts (`≤ 5.0`), with `12/14` within `|Δ| ≤ 4.0` pts and only `1` genuine framing outlier (`cal-04`, rent control, `L=54` vs `R=82`, `Δ = -28.0`; `cal-08` borderline at `Δ = -14.0`). Actionable `v0.2.0` improvement documented: rewrite the `14` polarity-inverted counterfactual frames in `benchmark_claims.json` to preserve identical propositional polarity and always run neutralization prior to scoring.
  - **Remaining Pillars & Quality Gates:** Krippendorff’s $\alpha = \mathbf{0.8886}$ (`0.889` over `31` numeric pairs, `mean |ΔS| = 9.29`, escalation `54.8%`, **PASS**); Coverage Symmetry `0.3077` (`0.308`, `13` candidates, `32` claims, `77` expected `v0.1.0` pilot gaps, **FAIL**); Quiz Psychometrics (`40` items, `15` `core_15`, polarity `+1:8/-1:7`, `0` identity leaks, **PASS**); French Typography (`0` issues across claims/benchmark/quiz, **PASS**); `bilingual_parity_pass_rate = 1.0`, `citation_gate_pass_rate = 1.0` (`276` citations).
- **Refreshed `v0.1.0` Open-Data Bundle & Verbatim Audit Mirror (`data/exports/v0.1.0/`, `data/exports/latest/audit_report.json`):**
  - Regenerated all `15` files in `data/exports/v0.1.0/` (`manifest.json` + `14` JSON/CSV/Parquet/BibTeX/APA/audit artifacts; `2,119,816` bytes total) with `verify_bundle_manifest()` confirming **`0` mismatches**.
  - Mirrored `data/exports/v0.1.0/audit_report.json` verbatim to `data/exports/latest/audit_report.json` (identical SHA-256 `e9dd21cbc82445a209410e523192ee21ff8b65daee9d71e5baf5f7f8324cd58e`).
- **Live Calibration & Counterfactual Framing KPIs on `/[locale]/methode` (`web/src/components/methode/`):**
  - Updated `MethodologyView.tsx`, `CalibrationExplorer.tsx`, and `copy.ts` to pass `auditReport` into `<CalibrationExplorer />` and render the quiet *L’Enquête* broadsheet hairline KPI panels for both `calibration_benchmark` (`benchmark_size`, `tier_accuracy`, `mean_absolute_error`, `max_drift_points`, PASS/FAIL) and `counterfactual_framing` (`sample_size`, `mean_framing_delta`, `max_framing_delta`, PASS/FAIL) plus bilingual `auditReport.notes`, with strict *Imprimerie nationale* French micro-typography and zero *Mode Masqué* leaks.
- **End-to-End Verification (`pipeline/`, `web/`, Playwright & Standalone Docker):**
  - **Pipeline (`pipeline/`):** `uv run fe-pipeline validate-all` **`9/9` PASS**, `uv run pytest -q` **`433` passed**, `uv run ruff check src tests` clean.
  - **Web (`web/`):** `npm test` **`14/14` passed** (`4` suites), `npx tsc --noEmit` **`0` errors**, `npm run lint` **`0` errors/warnings**, `npm run build` **`91/91` SSG pages** compiled cleanly against the 4-pillar `audit_report.json` (strict Zod PASS).
  - **Headless Chromium / Playwright (`1440×900` & `390×844`):** Verified `/api/health`, `/fr/methode`, `/en/methode`, `/fr`, and `/fr/candidats/philippe` (`0` console/page/HTTP errors, `0` horizontal overflow), confirmed all `4` live `AuditReport` pillars rendered on `/fr/methode` and `/en/methode`, and confirmed **`0` *Mode Masqué* leaks** across `#auto-audit` and `main`.
  - **Phase-3 Standalone Docker & CNIL Audit (`web/Dockerfile`):** Rebuilt `french-elections-web:local` (`24.1s`), verified zero `data/blind/`, `data/cache/`, or `infra/` inside the image, and passed **`43/43`** `infra/04-verify-production.sh --smoke-write` CNIL & functional checks (`0` `Set-Cookie` headers, strict PII HTTP `400` rejection, `deepen_delta` zero double-counting).

---

## [0.8.0] — 2026-12-15

### Delivered — Phase 1 → Phase 2 Milestone: Gemini × Claude Blind Reconciliation, `v0.1.0` Open-Data Bundle & Live `web/` Veracity Hydration
Completed end-to-end strictly-blind cross-model verification on the initial 32-claim 2027 corpus (`batch-2026-12-15-001`), published the verified `v0.1.0` open-data export bundle and `audit-v0.1.0` self-audit report, and hydrated live Veracity % and Layer-2 scientific breakdowns across the bilingual *L’Enquête* web application:

- **Stage-1 Claude Max Blind Audit & Live `CitationGate` Calibration (`pipeline/src/french_elections/citations.py`, `pipeline/tests/test_citations.py`):**
  - Expanded `TIER_2_DOMAINS` with `16` official FR/EU/UK institutional domains, added `strategie-plan.gouv.fr` to `TIER_3_MACRO_MODEL_DOMAINS` and `10.1101/` to `TIER_3_DOI_PREFIXES`, and added OpenAlex abstract fallback in `CitationGate.verify_citation()` (`verification_source="crossref+openalex"` on recovery) without relaxing D14 overlap thresholds or Tier 4 disclosure rules.
  - Re-ran live strictly-blind `CitationGate` on Claude batch 001 (`188` proposed): **`188/188` live HTTP 200 / DOI resolved** (`0` dead/fabricated), raising verified acceptance from **`124/188` (`65.96%`) → `168/188` (`89.36%`, `+44` recovered)** (`T1=6, T2=113, T3=15, T4=34`; `http=137, crossref=28, crossref+openalex=3`), with `32/32` UUID match, `0` true identity leaks, `0` FR typography issues, `1/32` D09/D14 downgrade (down from `4/32` baseline), and `1/32` `insufficient_data` item (`e53bb6b8`).
  - Added parametrized unit tests covering all `16` Tier 2 domains, `strategie-plan.gouv.fr` + `10.1101/`, and OpenAlex abstract fallback (positive recovery + spoofed-DOI rejection): **`433` passing pytest tests** (`0` failed), `ruff check src tests` clean, and `fe-pipeline validate-all` `9/9` passed.
- **Stage-4 Blind Cross-Model Reconciliation (`gemini-4-neon-xhigh` × `claude-opus-5-5`, 32 matched pairs):**
  - **Pre-reconciliation independent IRR (`n=31` numeric pairs + `1` null/`insufficient_data` pair):** Krippendorff’s $\alpha = \mathbf{0.8886}$ interval ($\mathbf{0.8917}$ ordinal, passing the $\ge 0.67$ gate), mean $|\Delta S| = \mathbf{9.29}$ pts (`9.2903`), max $|\Delta S| = \mathbf{26.0}$ pts.
  - **Escalated blind adjudications:** **`18/32`** (`56.25%`; `17/31` numeric = `54.84%`) escalated vs. `14/32` agreed — **`3`** dual-trigger ($|\Delta S| > 15$ + consensus mismatch), **`1`** `insufficient_data`/null mismatch, and **`14`** consensus-mismatch-only ($|\Delta S| \le 15$).
  - **Post-reconciliation agreement (`n=31` numeric pairs vs. locked Stage-4 scores):** Gemini vs. reconciled $\alpha = \mathbf{0.9687}$ (ordinal `0.9511`), Claude vs. reconciled $\alpha = \mathbf{0.9719}$ (ordinal `0.9634`).
  - **Final locked distributions & pooled citations:** Consensus `high=14, moderate=12, contested=5` (`10` `SchoolOfThought` objects), `insufficient_data=1`; Support tier `supported=3, mostly_supported=7, mixed_nuanced=6, mostly_contradicted=10, contradicted=5, null=1`; **`276`** live-verified deduplicated citations (`T1=9, T2=198, T3=30, T4=39`; `http=211, crossref=61, crossref+openalex=3, openalex=1`), `0` identity leaks, `0` FR typography issues.
- **Stage-5 Post-Lock Relink, `audit-v0.1.0` Self-Audit & `v0.1.0` Open-Data Bundle (`data/processed/claims.json`, `data/exports/v0.1.0/`, `data/exports/latest/audit_report.json`):**
  - Relinked `32/32` evaluated strict `schemas.Claim` records into `data/processed/claims.json` (`0` normative claims scored, `0` FR typography issues).
  - **Live per-candidate consensus-weighted Veracity % across all 8 audited contenders:** Édouard Philippe **`60.81%`** (`mostly_supported`, `N=3/4`), Gabriel Attal **`57.21%`** (`mixed_nuanced`, `N=4/4`), Raphaël Glucksmann **`52.69%`** (`mixed_nuanced`, `N=4/4`), Bruno Retailleau **`52.62%`** (`mixed_nuanced`, `N=4/4`), David Lisnard **`51.56%`** (`mixed_nuanced`, `N=4/4`), Fabien Roussel **`34.00%`** (`mostly_contradicted`, `N=4/4`), Jean-Luc Mélenchon **`32.94%`** (`mostly_contradicted`, `N=4/4`), Marine Le Pen **`32.16%`** (`mostly_contradicted`, `N=4/4`).
  - Generated `audit-v0.1.0` (`AuditReport`: Krippendorff’s $\alpha = 0.8886$ PASS, Quiz Psychometrics `40` items / `0` leaks PASS, FR Typography `0` issues PASS, Coverage Symmetry `0.3077` across `13` candidates / `32` claims / `77` expected v0.1.0 gaps) and published the `data/exports/v0.1.0/` open-data bundle (**`15` files**, **`2,119,409` bytes** total — JSON, CSV, Snappy Parquet, `321` deduped citations in pure-ASCII `citations.bib` & `citations_apa.txt`, `topic_briefs.json`, `quiz_items.json`, `audit_report.json`, and `manifest.json` with `verify_bundle_manifest()` **`0` mismatches**), mirrored verbatim to `data/exports/latest/audit_report.json`.
- **Live `web/` Veracity Hydration & Verification (`web/src/`, `web/messages/`):**
  - Delivered `14` targeted UI, data-hydration, and *Mode Masqué* refinements across `web/src/` and `web/messages/`: joined `sourceOutlet` and preserved YouTube/revision fields on `HydratedClaim`; added inline `(N claims)` and 4-segment consensus bars across `ClaimSheet`, `ComparatorView`, and `CandidateMatchList`; surfaced `schools_of_thought`, `reconciliation_triggered`, and bilingual `reconciliation_notes` in Layer-2 breakdowns; cleared stale pending copy on `TopicBriefDetailView`, `MethodologyView`, and `OpenDataExporterHub`; wired live `AuditReport` coverage symmetry into `CoverageSymmetryVisualizer` and veiled exporter `<option value>` attributes in *Mode Masqué*.
  - **Verification:** `14/14` unit tests (`4` suites), `0` TypeScript errors, `0` ESLint errors/warnings, **`91/91` SSG pages** compiled cleanly against live `data/processed/claims.json` and `data/exports/latest/audit_report.json`, and **`22/22` headless Chromium route×viewport checks** (`11` routes × `1440×900` & `390×844`) with **`0`** console/page/HTTP errors, **`0`** horizontal overflow, and **`0`** *Mode Masqué* text or DOM-attribute leaks.

---

## [0.7.0] — 2026-12-15

### Delivered — Phase 3 Firestore Sharded Adapter, Standalone Container & GCP `europe-west9` IaC (Verified Locally; Live GCP Deferred)
Built and locally verified the full production backend, CNIL Art. 9 zero-cookie/zero-PII hardening, standalone Docker containerization, and idempotent GCP `europe-west9` (Paris) deployment suite while keeping live GCP provisioning deferred until full project completion:

- **Firestore Native 10-Shard Quiz Stats Adapter & Zero-PII Protection (`web/src/lib/`, `web/src/app/api/quiz/stats/route.ts`, `web/tests/`):**
  - Implemented `QuizStatsStoreAdapter`, `InMemoryShardedQuizStatsStore`, `FirestoreShardedQuizStatsStore`, and lazy `getQuizStatsStore()` in `web/src/lib/quiz-stats-store.ts` backed by `@google-cloud/firestore` (ADC on Cloud Run, optional `FIRESTORE_PROJECT_ID`/`GOOGLE_CLOUD_PROJECT`/`FIRESTORE_DATABASE_ID`/`FIRESTORE_EMULATOR_HOST`, zero GCP credentials required for local dev or `next build`).
  - Persists strictly anonymous aggregates across 10 shards (`stats/global_summary/shards/{0..9}` with flat `"${y}_${x}"` grid maps; `stats/question_histograms/shards/{0..9}` with dot-safe keys `m1|m05|z0|p05|p1|skip|priority2x|total` mapped cleanly back to `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read) using atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)`, zero double-counting on `deepen_delta`, non-negative clamping, and a configurable `45s` server-side read cache (`QUIZ_STATS_CACHE_TTL_MS`, clamped `5000..60000`) with single-flight promise deduplication and generation-safe write invalidation.
  - Added `web/src/lib/quiz-protection.ts` enforcing a `16 KiB` POST payload cap, an unkeyed per-instance aggregate burst token bucket (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`, zero IP/cookie/User-Agent inspection), and opt-in invisible reCAPTCHA Enterprise verification (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default).
  - Added `14` deterministic offline unit & route tests in `web/tests/quiz-stats.test.ts` (`npm test` via `tsx --test`), passing `14/14` with `0` TS/ESLint errors.
- **CNIL Zero-Cookie Hardening, Security Headers & Standalone Containerization (`web/`, `.gitignore`, `.dockerignore`):**
  - Hardened `.gitignore` to ignore the entire `data/blind/` directory and `infra/config.env` (`D03` public-ready hygiene).
  - Set `localeCookie: false` in `web/src/i18n/routing.ts` so `next-intl` never emits `Set-Cookie: NEXT_LOCALE` on `/fr` or `/en`.
  - Updated `web/next.config.ts` with `output: "standalone"`, `serverExternalPackages: ["@google-cloud/firestore"]`, strict security/privacy HTTP headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, `Permissions-Policy`), and long-lived public caching for `/portraits/:path*`.
  - Added lightweight zero-cookie `GET /api/health` (`web/src/app/api/health/route.ts`, `Cache-Control: no-store`).
  - Added multi-stage Node 22-alpine `web/Dockerfile` (repo-root build context, non-root `nextjs:nodejs` runtime on port `8080`, `npm ci --legacy-peer-deps` for npm 10/11 lockfile parity, copying `.next/standalone`, `.next/static`, synced `public/`, and `/app/data`) and root `.dockerignore` stripping `data/blind/`, `data/cache/`, `pipeline/`, `mockups/`, `docs/`, `infra/`, and `.env*`.
- **GCP `europe-west9` (Paris) Idempotent IaC & Verification Suite (`infra/`):**
  - Added `infra/config.env.example`, deny-all client `infra/firestore.rules`, `infra/cloudbuild.yaml`, idempotent provisioning/deploy/export scripts (`infra/01-bootstrap-gcp.sh`, `infra/02-deploy-cloud-run.sh`, `infra/03-publish-exports.sh`), automated E2E + CNIL zero-cookie/zero-PII verifier (`infra/04-verify-production.sh`), and comprehensive operator runbook (`infra/README.md`).
  - Live GCP provisioning and Git push remain intentionally deferred until full project completion (local Docker + CNIL verification only for now).
- **Local Phase 3 Verification Summary:**
  - `cd web && npm test && npx tsc --noEmit && npm run lint && npm run build`: **14/14** offline unit & route tests passing, **0** TypeScript errors, **0** ESLint errors/warnings, and **91/91** static/SSG pages + Next.js standalone output compiled cleanly.
  - Production Docker container (`web/Dockerfile`, non-root `nextjs` `uid=1001`, zero `data/blind`/`data/cache`/`infra` inside image): **43/43** `infra/04-verify-production.sh --smoke-write` checks passed, plus fresh-container `N=25` anonymity threshold & `deepen_delta` zero-double-count verification (`N=1` & `N=24` redacted, `N=25` unlocked with exact 20×20 grid shift and `"-0.5"`/`"0.5"` histograms) with **0** `Set-Cookie` headers across every request.

---

## [0.6.0] — 2026-12-15

### Delivered — Phase 2 Bilingual Next.js *L’Enquête* Web Application (`web/`)
Built and verified the complete bilingual (`fr` / `en`) **Next.js `15.5` App Router** production web application in `web/`, faithful to the locked **Edition I — *L’Enquête*** visual identity (`mockups/v2/01-le-monde-enquete.html`) and the **12 Anti-Slop Design Laws** (`docs/design-taste-research.md`), hydrated directly from the validated Phase-1 `data/` corpus and `data/portraits/`:

- **Shared Architecture, Parity & Build-Time Asset Sync (`web/src/lib/`, `web/src/components/layout/`, `web/scripts/`):**
  - **Next.js `15.5` + React `19` + Tailwind CSS v4 + `next-intl` v4 + `d3` v7 + Zod**: Strict TypeScript (`strict: true`, `noUncheckedIndexedAccess: true`), locked *L’Enquête* broadsheet tokens (`#FBF9F5` paper, `#161D24` charcoal-slate ink, `#025E8A` institutional blue, `#C69214` ochre hairline, *Spectral* + *Libre Franklin* + *Barlow Condensed*), and `messages/{fr,en}.json` with strict *Imprimerie nationale* French micro-typography.
  - **Python↔TypeScript Contract Parity (`schemas.ts`, `math.ts`, `typography.ts`, `data.ts`):** Strict Zod mirror of `pipeline/src/french_elections/schemas.py`, exact TypeScript ports of `compass_math.py`, `veracity.py`, `resolveCollisions`, `computePollingRadius`, and `mineralSpectrum`, plus build-time `React.cache` hydration from `../data/` that surfaces honest pending-audit status until `processed/claims.json` is relinked.
  - **Zero-Duplication Portrait Sync (`scripts/sync-portraits.mjs`) & Ephemeral *Mode Masqué* (`ModeMasqueContext.tsx`):** `predev`/`prebuild` hook syncs `54` baked copperplate-lithograph plates, Engraved Archival Guilloché blind seals, and `manifest.json` from `data/portraits/` into gitignored `web/public/portraits/`; *Mode Masqué* persists strictly in zero-cookie ephemeral React state across client navigation.
- **All 5 Upgraded *L’Enquête* Views (`91/91` SSG Pages across `/fr` & `/en`):**
  1. **Home 2D Political Compass (`/[locale]`, `src/components/compass/`):** All 5 Bret Victor inline lenses in a single `36px` hairline bar (Policy Domain with orthogonal-axis preservation, Claim Source, Claim Type, Campaign Wave, and Withdrawn/`<2%` toggle expanding `12 → 17` nodes + Reset), gold-ochre 22-wave Campaign Timeline Scrubber (`21`-day exponential decay / `90`-day rolling window, verified `0.0000` max diff vs. `candidates_polling.json`), D3/SVG canvas with 3 NYT direct callouts and Axis Marginalia popovers, `0ms`-glide viewport-clamped `CompassTooltip`, Apple-curve Mediapart `ClaimSheet` drawer with D37 zero-cookie `youtube-nocookie.com` `YouTubeFacade`, and leak-free *Mode Masqué* veiling.
  2. **Scientific Evidence Briefs (`/[locale]/themes` & `/[locale]/themes/[slug]`, `src/components/themes/`):** Index and 12 SSG brief pages (`80` verified Tier 1–3 citations) featuring inline domain/consensus filters, D3/SVG `EmpiricalRangeMicroBar` & dual-register `EmpiricalConsensusPlot` (plausibility band + aligned candidate stance honeycomb markers), Schools-of-Thought clickable citation jump links into a filterable primary bibliography, and leak-free *Mode Masqué* veiling.
  3. **Candidate Dossiers & Side-by-Side Comparator (`/[locale]/candidats/[slug]` & `/[locale]/comparer`, `src/components/candidates/`):** 26 SSG candidate dossiers with a 5-module layout (Header & CHES 2024 coordinate audit, D3/SVG Loi 1977 `PollingTrendChart`, 2-layer `ClaimExplorer` with `YouTubeNoCookieFacade`, `ParliamentaryRecordPanel` linking verified Assemblée nationale/Sénat/EP/Wikidata profiles, and `MacroFiscalRealityCheck` linked to flagship fiscal `TopicBrief`s) plus a 2–3 candidate comparator with URL query sync (`?c=...`), live pairwise Weighted Multi-Dimensional L1 Agreement %, `MiniCompassPlot`, and domain-filterable Core-15 stance matrix with *« Voir uniquement les divergences »* toggle.
  4. **Adaptive Blind Quiz, 5-Widget Results, Share Card & CNIL Stats API (`/[locale]/quiz` & `/api/quiz/stats`, `src/components/quiz/`):** Strictly candidate-blind Core-15 (`1–5`, `S`, `P`, `←/→` keyboard shortcuts, `2×` priority) + anytime-stoppable `+1..25` Deepen Precision stream (`selectNextDeepenItem`) with live `(X, Y)` drift trail; 5-widget results view (`QuizResultsCompass` with 4-slot collision-free `"Vous"`/`"You"` label halo & toggleable `20×20` `d3.contours` respondent density overlay gated on CNIL `N >= 25`, ranked L1 `CandidateMatchList` with convergence/divergence drawer, `RespondentDistributions` per-question & top-match histograms gated on `N >= 25`, client-side HTML5 `<canvas>` `1200×630` PNG Share Card + stateless quantized share URL, and opt-in scientific context accordion); zero-cookie `/api/quiz/stats` (`GET`/`POST`, `.strict()` Zod rejecting extra fields/PII, atomic `deepen_delta` preventing double-counting, 10-shard in-memory aggregate adapter with documented Phase 3 Firestore Native hook).
  5. **Methodology, Self-Audit Suite & Open-Data Exports Hub (`/[locale]/methode`, `src/components/methode/`):** Editorial methodology sections, D3/SVG `CoverageSymmetryVisualizer` (`1 − Gini` across active contenders × 8 domains), `CrossModelReliabilityPanel` (Krippendorff’s $\alpha \ge 0.80$ scale + Batch 001 metadata), interactive 28-fact `CalibrationExplorer` with side-by-side Left vs. Right Counterfactual Framing viewer, centralized filtered 6-dataset exporter (**JSON**, RFC-4180 **CSV** with UTF-8 BOM, pure-ASCII **BibTeX** with Tier 4 disclosures, bilingual **APA 7th**), and full 8-institute Loi 1977 & 27-portrait Wikimedia Commons attribution registries.
- **Zero-Defect Verification & Hygiene:**
  - `cd web && npx tsc --noEmit && npm run lint && npm run build`: **0** TypeScript errors, **0** ESLint errors/warnings, **91 / 91** static SSG pages + `/api/quiz/stats` compiled cleanly.
  - **Headless Chrome / Playwright E2E Audit (`1440×900` & `390×844` across `/fr` & `/en`):** `24 / 24 PASS` (`0` console/page/HTTP errors, `0` horizontal overflow, *Spectral* + *Libre Franklin* + *Barlow Condensed* loaded, `0` *Imprimerie nationale* FR micro-typography issues, `0` *Mode Masqué* DOM/ARIA leaks, `1200×630` PNG Share Card & all 4 open-data export formats verified, 12 Anti-Slop Design Laws passed).
  - Updated root `.gitignore`, `README.md`, `web/README.md`, `docs/architecture.md`, and `docs/changelog.md`.

### Next Up (Phase 1 Blind Reconciliation & Phase 3 GCP Deployment)
- Complete local Gemini × Claude blinded scoring & reconciliation on `batch-2026-12-15-001` (`data/blind/`), relink verified verdicts into `data/processed/claims.json` (which auto-hydrate live veracity scores across the Phase 2 web app), and publish `data/exports/v0.1.0`.
- Build Phase 3 GCP `europe-west9` (Paris) Cloud Run + Firestore Native (plugging into `/api/quiz/stats`) + Cloud Storage IaC and run production security/CNIL verification.

---

## [0.5.0] — 2026-12-15

### Consolidated — Phase 1 Pipeline, Live-Verified 2027 Seed Corpus & Baked *L’Enquête* Portraits
Merged the completed parallel Phase 1 engineering track (full module and commit breakdown preserved in [`docs/phase1-changelog.md`](./phase1-changelog.md)) with the locked Phase 0 *L’Enquête* visual system and prepared the Phase 1 → Phase 2 bridge:

- **Python Data-Engineering & Blinded Verification Pipeline (`pipeline/`):**
  - Implemented the complete local `uv` / Python `>= 3.12` package (`french_elections`) across 9 domain areas: strict Pydantic v2 contracts & *Imprimerie nationale* French micro-typography linter (`config.py`, `schemas.py`, `typography.py`), parameterized monochrome printmaking & Guilloché seal engine (`portraits.py`), Loi du 19 juillet 1977 poll validator & recency-weighted aggregator (`polls.py`), 4-tier programmatic Citation Gate with Crossref/OpenAlex/HAL/Wayback support (`citations.py`), candidate-masked Gemini × Claude stage-handoff & veracity engine (`blinding.py`, `veracity.py`), 2D compass/quiz math & epistemic self-audit suite including Krippendorff's $\alpha$ (`compass_math.py`, `audits.py`), deterministic JSON/CSV/Snappy Parquet/BibTeX/APA 7th open-data exporters (`exports.py`), parliamentary/YouTube `yt-dlp`/manifesto ingestion connectors (`ingestion/`), and unified Typer + Rich `fe-pipeline` CLI (`cli.py`).
  - **Verification:** `414 / 414` deterministic offline unit & CLI tests passing (`0` warnings), `ruff check src tests` clean, and `fe-pipeline validate-all` passing `9 / 9` integrity gates (`0` warnings, `0` FR micro-typography issues across all `11` seed/raw/calibration JSON files).
- **Live-Verified 2027 Seed Corpus (`data/`):**
  - **Polls & Candidate Roster:** `74` Loi 1977 first-round hypotheses (`22` waves, `8` certified institutes, `28/28` primary URLs HTTP 200) and `26` polled contenders (`data/raw/polls_2027_seed.json`, `data/raw/candidates_2027_seed.json`), materialized as of `2026-12-15` in `data/processed/polls.json` and `data/processed/candidates_polling.json` (`12` active declared D05 qualifiers; `tondelier`, `ruffin`, `bouamrane` marked `withdrawn`).
  - **Source Registry, Parliamentary IDs & YouTube Roster:** `21` live-probed open-data/parliamentary APIs (`data/raw/source_registry.json`), `16` balanced French YouTube channels + `5` `yt-dlp`-verified smoke-test videos (`data/raw/youtube_channel_roster.json`), and `27/27` contenders mapped across Wikidata, Assemblée nationale, Sénat, European Parliament, and Wikimedia Commons (`data/raw/parliamentary_ids.json`, `data/raw/portrait_sources.json`).
  - **Epistemology, Psychometrics & CHES-Calibrated Stances:** `28` calibration benchmark claims (`84` live-verified citations), `12` flagship Tier 1–3 topic briefs (`80` citations), `40` zero-sum candidate-blind quiz items (`15` Core-15 + `25` Deepen Precision, exact `sum(x)=0.0`, `sum(y)=0.0`, `0` identity leaks), and `180` Core-15 stance slots across `12` active contenders (`162` cited across `145` live HTTP 200 URLs; CHES cross-validation Pearson $r = 0.9592$ on Economic $X$ and $r = 0.9582$ on GAL–TAN $Y$).
  - **Symmetric 8×4 Initial Campaign Claims & Blinded Batch 001:** `32` real verbatim 2025–2026 claims (`8` contenders × `4`, `4` × `8` core domains; `30/30` live HTTP 200 URLs) in `data/raw/initial_claims_seed.json`, primed into candidate-masked `batch-2026-12-15-001` (`data/blind/batch_001_envelope.json`, `0` identity leaks, private `0600` `relink_vault.json` gitignored).
- **Baked Production *L’Enquête* Portraits & Engraved Guilloché Blind Seals (`data/portraits/`):**
  - Rendered all **27** production `220×220` monochrome copperplate-lithograph WebP plates (`--preset enquete`: `#161D24` charcoal-slate ink on `#FBF9F5` archival paper, circular headroom visually QA'd across all 27 contenders) into [`data/portraits/plates/`](../data/portraits/plates/) via local gitignored cache (`data/cache/portraits/`).
  - Generated **26** Engraved Archival Guilloché Blind Seals (`A`–`Z`, `#F2EEE6` vellum ground + `#025E8A` institutional blue cardinal ticks) in [`data/portraits/seals/`](../data/portraits/seals/) for *Mode Masqué* (`D39`).
  - Wrote deterministic attribution & SHA-256 registry in [`data/portraits/manifest.json`](../data/portraits/manifest.json) covering all 27 Wikimedia Commons credits (`3` CC0, `7` CC BY, `15` CC BY-SA, `2` EP editorial reuse).
- **Zero-Leak Claude Max Master Prompt (Local Handoff):**
  - Prepared local unstaged handoff prompt `data/blind/prompts/claude_max_batch_001_master_prompt.md` embedding all 32 candidate-masked propositions from `batch_001_envelope.json`, strict Pydantic v2 output contract for `data/blind/claude_batch_001_scores.json`, and a Stage 0–4 maximum-parallel subagent orchestration plan (`0` identity leaks verified via `find_identity_leaks`).
- **Documentation Sync:** Updated [`README.md`](../README.md), [`docs/architecture.md`](./architecture.md), [`data/README.md`](../data/README.md), and `docs/changelog.md` to reflect Phase 0 Completed, Phase 1 Built & Verified (awaiting final Gemini × Claude blind batch reconciliation), and Phase 2 (`web/`) Active in the locked *L’Enquête* visual system.

### Active Next Steps (Phase 1 Finalization & Phase 2 `web/`)
- Complete local Gemini × Claude blinded scoring on `batch-2026-12-15-001`, run live `CitationGate` verification & Stage 4 cross-model reconciliation, execute Stage 5 `fe-pipeline blind relink`, and publish the first open-data export bundle (`data/exports/v0.1.0`).
- Build the bilingual FR/EN Next.js App Router web application (`web/`) implementing the locked *L’Enquête* design system (`mockups/v2/01-le-monde-enquete.html`) and 12 Anti-Slop Design Laws hydrated directly from the validated `data/` corpus and `data/portraits/`.

---

## [0.4.0] — 2026-12-15

### Locked — Phase 0 Completed & Visual Identity Finalized (`D19`, `D35`)
- **Selected Flagship Design System:** Locked **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html` — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times*) as the production visual design system for Phase 2: warm broadsheet paper (`#FBF9F5` / `#F2EEE6`), charcoal-slate ink (`#161D24`), institutional blue (`#025E8A`) + razor-thin ochre-gold hairline (`#C69214`), *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* French micro-typography, front-page *Titraille*, Bret Victor inline editorial lens prose, NYT direct canvas annotations, uniform monochrome copperplate-lithograph press portraits (`#181D23` on `#F7F4EC`) + Engraved Archival Guilloché Blind Seals, quiet gold-ochre timeline rail, and Mediapart-style documentary claim sheets, governed by the 12 Anti-Slop Design Laws in [`docs/design-taste-research.md`](./design-taste-research.md).
- **Retained Reserve Reference:** Preserved **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html` — *Apple Deference × Dieter Rams × Bret Victor Magic Ink*) in `mockups/v2/` as a secondary architectural reserve reference (all v2 editions and v1 archive files preserved intact).
- **Documentation Sync:** Updated [`docs/decisions.md`](./decisions.md) (`D19`, `D35`), [`docs/architecture.md`](./architecture.md) (Phase 0 completed, Phase 1 active/next up, Phase 2 locked to *L’Enquête* + 12 Anti-Slop Laws), [`docs/design-taste-research.md`](./design-taste-research.md), [`README.md`](../README.md), [`mockups/README.md`](../mockups/README.md), and `docs/changelog.md`.

### Next Up (Phase 1)
- Build the Python data-engineering & blinded verification pipeline (`pipeline/`), real 2027 poll ingestion, automated monochrome copperplate-lithograph portrait engraving pipeline, and initial symmetric verified claim corpus.

## [0.3.0-phase0-v2] — 2026-12-15

### Added — Anti-Slop Design Research, Press Portraiture & Phase-0 v2 Flagship Editions
- Authored permanent design reference [`docs/design-taste-research.md`](./design-taste-research.md):
  - Forensic post-mortem of Phase 0 v1 (`01`–`05` + `portraits.js`) diagnosing SaaS dashboard chrome bloat, meta-system/pill-badge leakage, flat clip-art avatars, and why v1 #3's restraint succeeded structurally while remaining too clinical.
  - Primary-source synthesis covering distributional convergence & AI-slop tells (Anthropic, `Impeccable`), the 50ms visual-credibility link (Lindgaard 2006; Fogg/Stanford), discernment & interaction craft (Paul Graham, Frank Chimero, Craig Mod, Karri Saarinen, Jony Ive, Rauno Freiberg, Emil Kowalski, Paco Coursey, Stripe Press / *Works in Progress* / *Le Grand Continent*), French visual journalism (*Le Monde / Les Décodeurs*, *Imprimerie nationale* micro-typography, NYT Graphics, FT Visual Vocabulary, *The Economist*, *The Pudding*, Mediapart, Sciences Po Atelier de cartographie), and design masters (Apple HIG / *Fluid Interfaces*, Dieter Rams, Kenya Hara *Ma*, Massimo Vignelli, Edward Tufte, Bret Victor) paired with 20+ verified GitHub repositories and distilled CSS/motion tokens.
  - Established the **12 Testable Anti-Slop Design Laws** as the hard binary evaluation gate for Phase 0 v2 and future Phase 2 production views.
- Built the Phase-0 v2 shared editorial layer in `mockups/v2/shared/` layered cleanly over `mockups/shared/{data,engine}.js`:
  - `mockups/v2/shared/portraits-v2.js` (`window.FE_V2_PORTRAITS`, `mode: "engraved-photo"`, 176 KB self-contained): replaced v1's flat clip-art busts with **12 uniform `220×220` monochrome charcoal-ink (`#181D23`) on warm paper (`#F7F4EC`) copperplate-lithograph WebP data URIs** processed offline from verified Wikimedia Commons portraits (`CC BY 4.0`, `CC BY-SA 4.0/3.0`, `CC0`, European Parliament editorial reuse — full author/license/URL registry in `FE_V2_PORTRAITS.credits`), plus **3-style Engraved Archival Guilloché Blind Seals** (`paper`, `vellum`, `alabaster`) for *Mode Masqué* (`D39`).
  - `mockups/v2/shared/data-v2.js` (`window.FE_V2_DATA`): calibrated mineral-pigment X-axis spectrum (`#9A3434` → `#1E4B7A`), 3 candidate-name-free NYT-style on-canvas annotations, authentic French *Imprimerie nationale* journalistic copy (`\u202F`, `« ... »`, accented capitals, zero meta-leakage above the fold), and `computeV2Candidates(state)`.
  - `mockups/v2/shared/switcher-v2.js` (`window.FE_V2_SWITCHER`): whisper-quiet `34px` editorial folio navigation bar (`#fe-v2-switcher`) adapting to each page's paper ground, linking all v2 editions + `Archive v1`, and syncing `FR / EN` (`?lang=`, `sessionStorage.fe_lang`, `fe:langchange`).
- Built the open-paper v2 Sommaire & live copperplate / *Mode Masqué* portrait gallery (`mockups/v2/index.html`) and **3 deeply contrasting flagship editorial prototypes**:
  - `mockups/v2/01-le-monde-enquete.html` (**Edition I: *L’Enquête*** — *Le Monde / Les Décodeurs × NYT Graphics × FT* broadsheet, *Spectral* + *Libre Franklin* + *Barlow Condensed*, Bret Victor inline editorial lens prose, direct NYT canvas annotations, Mediapart documentary sheet).
  - `mockups/v2/02-la-revue-monographe.html` (**Edition II: *La Revue*** — *Le Grand Continent × Stripe Press × Kenya Hara × Tufte* cotton/vellum open book spread, *Cormorant Garamond* + *Newsreader* + *Source Sans 3*, carmine lacquer accent, Living Tufte Sidenote Margin).
  - `mockups/v2/03-l-instrument-clarte.html` (**Edition III: *L’Instrument*** — *Apple Deference × Dieter Rams × Bret Victor × Linear* gallery alabaster instrument, *Newsreader* + *Source Sans 3*, ≥65% full-canvas dominance, hover crosshairs + node dimming, frosted Apple floating bottom dock).
- Updated `README.md`, `mockups/README.md` (with full Wikimedia Commons portrait provenance table & v2/v1 architecture guide), and `docs/changelog.md`.

## [0.2.0-phase0] — 2026-12-15

### Added — Phase-0 Shared Foundation & Interactive Visual Prototypes
- Built the zero-dependency, browser-global Phase-0 shared foundation in `mockups/shared/` (works over both `http://` and `file://`):
  - `mockups/shared/data.js` (`window.FE_DATA`): Bilingual FR/EN UI dictionary, neutral political-science axis definitions (`D21`), 9 policy domains, 3 claim sources, 4 claim types, 5 campaign timeline waves (`2026-Q1` → `2027-Q1`), and 12 illustrative 2027 French political figures (10 active across all quadrants with close clusters + 2 archived: `ruffin` below threshold, `villepin` withdrawn), each with realistic bilingual `sampleClaim` dossiers and 1977 polling-law notices.
  - `mockups/shared/portraits.js` (`window.FE_PORTRAITS`): 12 uniform mid-century stylized editorial SVG bust portraits (`D19`) and 3 neutral Mode Masqué medallion variants (`light`, `dark`, `theatrical`) displaying `Candidat A–L` (`D39`).
  - `mockups/shared/engine.js` (`window.FE_ENGINE`): Exact consensus-weighted veracity engine (`high: 1.0`, `moderate: 0.6`, `contested: 0.25`, `insufficient` excluded per `docs/methodology.md` §2.3), 5-tier support mapping (§2.2), gentle square-root polling radius scaling (`D22`), continuous algorithmic X-axis spectrum gradient (`light` & `dark`), and deterministic iterative circle collision solver with exact-coordinate anchor tethers.
  - `mockups/shared/switcher.js` (`window.FE_SWITCHER`): Auto-mounted `42px` fixed top switcher bar (`#fe-mockup-switcher`, `--fe-switcher-height: 42px`, light/dark theme support) linking the gallery and all 5 prototypes with cross-page `FR | EN` persistence (`sessionStorage`, URL `?lang=`, and `fe:langchange` custom event).
- Built the bilingual Phase-0 Gallery Launcher (`mockups/index.html`) comparing all 5 visual directions with live miniature compass previews and an interactive portrait / Mode Masqué strip.
- Built 5 live interactive Home-Page Political Compass & Tooltip prototypes (`mockups/01-scientific-editorial.html` through `mockups/05-modern-informative.html`) covering all 5 analytical lenses (`D23`), Mode Masqué / Bas les masques (`D39`), neutral axis definitions (`D21`), smart hover/tap tooltips, and sample verified-claim drawers.
- Added `mockups/README.md` documenting the visual directions, local preview options, frozen shared JS contract, and illustrative data scope; updated `README.md` with Phase-0 structure and quickstart instructions.

## [0.1.1] — 2026-12-15

### Added / Updated
- Completed 3 bonus questions (`D37–D39`, bringing total specification to 39 decisions):
  - Adopted `french-elections` as the internal repository/package/GCP slug (retaining **France 2027 — Bas les masques** as the public display brand).
  - Added **YouTube TV appearances, debates, and interviews** as a first-class ingestion stream using **Gemini native multimodal URL analysis** + deterministic **`yt-dlp` timestamp/quote verification** and zero-cookie click-to-load `youtube-nocookie.com` facades on the web frontend.
  - Scoped Phase-0 mockups to **5 live interactive HTML/CSS/JS Home-Page Compass & Tooltip prototypes**.
  - Added the signature interactive **"Mode Masqué / Bas les masques"** blind-reveal toggle across the Compass, Topics Briefs, and Claim Explorer.
- Synchronized `README.md`, `docs/decisions.md`, `docs/methodology.md`, and `docs/architecture.md`.

## [0.1.0] — 2026-12-15

### Added
- Completed 36-question architecture, epistemology, UX, and GCP infrastructure specification (`/grill-me`).
- Established project name: **France 2027 — Bas les masques**.
- Created foundational project documentation:
  - `README.md` (project overview, pillars, planned repo layout, phased roadmap)
  - `docs/decisions.md` (full 36-decision ADR table across all 6 areas)
  - `docs/methodology.md` (polling rules, 4-type claim taxonomy, 2D rubric, 4-tier evidence pyramid, Gemini × Claude blinded protocol, self-audit suite, shared compass/quiz math)
  - `docs/architecture.md` (Python pipeline + Next.js App Router + GCP `europe-west9` Cloud Run/Firestore architecture, CNIL/GDPR privacy model, core logical schemas, 4-phase delivery plan)
  - `docs/changelog.md` (this file)

### Next Up (Phase 0)
- Build and present **5 distinct visual design mockups** (Scientific Editorial, Modern Interactive Data-Lab, Academic Swiss Monograph, Wildly Creative, and Modern Informative) for user selection before finalizing the design system.
