# Session 2 — Verified Candidate Stances for All 25 `deepen_pool` Quiz Items (`300` Slots)

**Wave:** Wave 1 (Parallel — Safe alongside Sessions 1, 3, 4, 5, 6)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md) (Contract C)

---

## 1. Mission & Context

Close the single largest UX gap in the Adaptive Political Compass Quiz (`D27`, `D29`):
- Currently, `data/seeds/candidate_stances_seed.json` only codes stances for the `15` `core_15` items and has **`0 / 25` candidate stances for `deepen_pool`** (`q-deep-01` through `q-deep-25`).
- Because `deepen_pool` items have empty `candidate_positions[]`:
  1. `selectNextDeepenItem()` (`web/src/lib/math.ts:549-600`) computes `variance = 0` on every deepen item and falls back to static array order instead of maximizing information gain.
  2. Answering Deepen Precision questions shifts the user’s `(X, Y)` dot on the compass **without ever updating candidate L1 alignment % (`rankCandidateMatches`)**, contradicting the UI copy (*« vos coordonnées et classements s’affinent en direct »*).

Your mission is to research, primary-source-verify, code, and validate all **`12 active declared candidates × 25 deepen_pool items = 300 slots`** into a new, conflict-free dataset: **`data/seeds/deepen_stances_seed.json`**.

---

## 2. Active Candidate Roster (`12` Declared Contenders)

Read exact slugs, parties, campaign URLs, and existing coding style from `data/seeds/candidate_stances_seed.json`, `data/raw/candidates_2027_seed.json`, `data/raw/parliamentary_ids.json`, and `docs/phase1-stances-calibration.md`:
1. `lepen` (Marine Le Pen — RN)
2. `melenchon` (Jean-Luc Mélenchon — LFI)
3. `lisnard` (David Lisnard — Nouvelle Énergie)
4. `glucksmann` (Raphaël Glucksmann — Place publique / PS)
5. `philippe` (Édouard Philippe — Horizons)
6. `retailleau` (Bruno Retailleau — LR)
7. `attal` (Gabriel Attal — Renaissance)
8. `zemmour` (Éric Zemmour — Reconquête)
9. `villepin` (Dominique de Villepin — La France humaniste)
10. `roussel` (Fabien Roussel — PCF)
11. `dupont-aignan` (Nicolas Dupont-Aignan — Debout la France)
12. `riner` (Teddy Riner — Sans étiquette; expect high honest `null` rate — **never fabricate or impute!**)

---

## 3. Epistemic & Data-Quality Invariants (ZERO EXCEPTIONS)

1. **Exact 5-Point Scale + Honest `null` Rule (`D20`):**
   - Code every stance on `{-1.0, -0.5, 0.0, +0.5, +1.0}` strictly relative to the exact polarity/phrasing of `statement.fr` in `data/seeds/quiz_items_seed.json` (`+1.0` = strongly agrees with the statement as written; `-1.0` = strongly disagrees).
   - If no verifiable 2024–2026 campaign program, party platform, parliamentary vote, or public statement covers an item for a candidate, set `"stance": null`, `"source_urls": []`, `"verbatim_quote_fr": null`, and write a factual bilingual `rationale` explaining the exact gap. **Never extrapolate from party stereotypes.**
2. **100% Live HTTP `200 OK` Primary URLs:**
   - Every non-null stance MUST carry `≥ 1` real, live-probed HTTP `200 OK` primary URL (campaign sites, official PDFs, Assemblée nationale / Sénat / EP records, `publicsenat.fr`, `lcp.fr`, `assemblee-nationale.fr`, etc.).
   - **Strictly forbidden URLs:** `vertexaisearch.cloud.google.com`, paywalled articles that block verification, challenge-gated hosts (`rassemblementnational.fr` HTTP 307 anti-bot, `vie-publique.fr` JS challenge — see `docs/phase1-stances-calibration.md §6`), or hallucinated/unfetched links.
3. **Strict Pydantic v2 Schema Parity (`CandidateStance`, `extra="forbid"`):**
   - Every single slot MUST pass `french_elections.schemas.CandidateStance.model_validate(entry)` verbatim (`candidate_id`, `stance`, `source_urls`, `verbatim_quote_fr`, `linked_claim_ids`, `rationale: {"fr": ..., "en": ...}`).
   - File envelope MUST conform to **Contract C** in [`prompts/v0.2.0/README.md`](./README.md).
4. **French Micro-Typography & Zero Identity Leaks:**
   - Every French string (`rationale.fr`, `verbatim_quote_fr`) MUST score **0 issues** on `french_elections.typography.check_french_typography()` (narrow non-breaking spaces `\u202f` before `; : ! ? %`, French guillemets `« ... »`, curly apostrophes `’`, French decimal commas).
5. **Psychometric & Spatial Sanity Check:**
   - Verify `compute_item_stance_variance(item, active12)` across all 25 `deepen_pool` items (flag any item `< 0.15` in docs).
   - Compare each candidate’s `core_15` vs `all_40` `(X, Y)` coordinates and CHES 2024 Pearson `r` / Spearman `ρ` — document any meaningful shift transparently in `docs/v0.2.0-deepen-stances.md`.

---

## 4. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `data/seeds/deepen_stances_seed.json` (**NEW**)
  - `docs/v0.2.0-deepen-stances.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** edit `data/seeds/candidate_stances_seed.json` (Wave 2 merges cleanly!), `pipeline/`, `web/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `git add` or `git commit`.

---

## 5. Recommended `/swarm` Topology

Call `swarm(action="title", title="S2: Deepen-25 Candidate Stances (300 Slots)")` and spawn **5 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`stances-left`** (`workspace: "inherit"` — outputs scratch JSON shard to `/tmp/fe-s2-left.json`):
   - Researches & codes all `25` `deepen_pool` items for **`melenchon`, `roussel`, `glucksmann`** (`75` slots) using live web search + HTTP 200 verification.
2. **`stances-center`** (`workspace: "inherit"` — outputs `/tmp/fe-s2-center.json`):
   - Researches & codes all `25` `deepen_pool` items for **`attal`, `philippe`, `villepin`, `riner`** (`100` slots; strictly honest `null` for undocumented `riner` slots).
3. **`stances-right`** (`workspace: "inherit"` — outputs `/tmp/fe-s2-right.json`):
   - Researches & codes all `25` `deepen_pool` items for **`retailleau`, `lisnard`** (`50` slots).
4. **`stances-far-right`** (`workspace: "inherit"` — outputs `/tmp/fe-s2-far-right.json`):
   - Researches & codes all `25` `deepen_pool` items for **`lepen`, `zemmour`, `dupont-aignan`** (`75` slots).
5. **`stances-verifier`** (`workspace: "inherit"`, runs after workers 1–4 report back):
   - Merges the 4 shards into `data/seeds/deepen_stances_seed.json` in exact canonical item order (`q-deep-01`..`q-deep-25`) and candidate order.
   - Runs a Python validation script via `cd pipeline && uv run python ...` checking:
     - `300/300` `CandidateStance.model_validate` PASS (`extra="forbid"`)
     - Live async HTTP `200 OK` check on **100%** of unique `source_urls` (replaces or flags any dead/challenge-gated URL before finishing!)
     - `0` French micro-typography issues via `check_french_typography()`
     - Item stance variance across all 25 items (`compute_item_stance_variance`)
     - `core_15` vs `all_40` coordinate & CHES 2024 correlation comparison table
   - Authors `docs/v0.2.0-deepen-stances.md` (mirroring the structure & rigor of `docs/phase1-stances-calibration.md`).

Every worker brief MUST explicitly require citing exact live-verified URLs, recording honest `null` reasons, and preserving *Imprimerie nationale* French micro-typography.

---

## 6. Acceptance Criteria & Deliverables

- [ ] `data/seeds/deepen_stances_seed.json` created matching Contract C with exactly `25` items × `12` candidates = `300` strict Pydantic-validated `CandidateStance` entries.
- [ ] `100%` of non-null `source_urls` live-verified HTTP `200 OK` (`0` `vertexaisearch`, `0` dead links, `0` unverified URLs).
- [ ] `0` French typography issues across all FR strings.
- [ ] `core_15` vs `all_40` coordinate audit & CHES 2024 cross-validation correlation documented in `docs/v0.2.0-deepen-stances.md` (with full `25 × 12` stance matrix, item variance table, and `null` gap enumeration).
- [ ] Zero edits outside owned paths; zero `git commit` calls.
