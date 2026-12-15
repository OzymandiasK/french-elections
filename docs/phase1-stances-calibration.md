# Phase 1 — Candidate Spatial Stances & CHES/MARPOR Calibration (`core_15`)

**Project:** France 2027 — Bas les masques (`french-elections`)  
**As-of Date:** 2026-12-15  
**Dataset Artifact:** [`data/seeds/candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json)  
**Upstream Reference Seeds:** [`data/raw/candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json), [`data/raw/parliamentary_ids.json`](../data/raw/parliamentary_ids.json), [`data/seeds/quiz_items_seed.json`](../data/seeds/quiz_items_seed.json)  
**Methodology & Decision References:** [`methodology.md`](methodology.md) (§5), [`decisions.md`](decisions.md) (`D05`, `D20`, `D27`, `D29`), [`phase1-epistemology-design.md`](phase1-epistemology-design.md)  
**Pipeline Modules Validated Against:** [`schemas.py`](../pipeline/src/french_elections/schemas.py), [`compass_math.py`](../pipeline/src/french_elections/compass_math.py), [`typography.py`](../pipeline/src/french_elections/typography.py)

---

## 1. Executive Summary

This document records the primary-source coding, live URL verification, programmatic spatial computation, and empirical **Chapel Hill Expert Survey (CHES 2024 / 2019)** cross-validation of all **12 active declared `D05` qualifying candidates** across the **15 `core_15` political compass items** in [`candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json).

| Gate / Metric | Target | Verified Result | Status |
|---|---|---|---|
| Active declared `D05` candidates covered | 12 (`SlugStr` aligned) | **12** (`lepen`, `melenchon`, `lisnard`, `glucksmann`, `philippe`, `retailleau`, `attal`, `zemmour`, `riner`, `villepin`, `dupont-aignan`, `roussel`) | PASS |
| `core_15` candidate–item slots (`12 × 15`) | 180 | **180** (**162** non-null coded = `90.0%`, **18** honest `null` = `10.0%`) | PASS |
| Direct Pydantic v2 validation (`CandidateStance.model_validate`) | 180 / 180 | **180 / 180 passed** (`extra="forbid"`, exact `rationale` field match) | PASS |
| Live HTTP `200 OK` verification (`2026-12-15`) | 100% of unique URLs | **147 / 147 HTTP `200 OK`** (`145` unique stance URLs + `2` CHES CSV releases; `283` total stance citations, `0` `vertexaisearch` URLs) | PASS |
| Programmatic coordinate reproducibility (`compute_candidate_coordinates`) | 12 / 12 exact match | **12 / 12 exact match** (all domain breakdowns & CHES deltas verified via `compute_reference_deltas`) | PASS |
| CHES 2024/2019 cross-validation (`n = 9` benchmarked candidates) | Coherent 2D alignment | **Economic `X`: Pearson `r = 0.9592`, Spearman `ρ = 0.8833`, MAE `0.1767`** · **GAL–TAN `Y`: Pearson `r = 0.9582`, Spearman `ρ = 0.9500`, MAE `0.2499`** | PASS |
| `core_15` item stance variance (`compute_item_stance_variance`) | All items `≥ 0.15` (`D20`) | **15 / 15 passed** (`var` range `0.4023` to `0.8223`; `std` range `0.634` to `0.907`) | PASS |
| French micro-typography (`check_french_typography()`) | 0 issues | **201 / 201 FR strings clean** (`0` issues across all rationales, CHES notes, and calibration labels) | PASS |
| Full corpus gate (`fe-pipeline validate-all`) & test suite (`pytest`) | Exit 0 | **Exit 0** (`9 passed, 0 warnings, 0 failed`; `414 passed` in `pytest`) | PASS |
| JSON syntax validation (`python3 -m json.tool`) | Valid JSON | **Valid JSON** (`166,297` bytes, UTF-8) | PASS |

---

## 2. Spatial Coding Protocol & Schema Alignment (`D05`, `D20`, `D27`, `D29`)

1. **Candidate Roster (`D05`):** All 12 active declared qualifying contenders from [`candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json) are coded using their canonical `SlugStr` identifiers (also cross-aligned with [`parliamentary_ids.json`](../data/raw/parliamentary_ids.json)).
2. **Exact 5-Point Scale + Honest `null` Rule:** Every stance is coded on `{-1.0, -0.5, 0.0, +0.5, +1.0}` relative to the exact statement polarity in [`quiz_items_seed.json`](../data/seeds/quiz_items_seed.json) (`+1.0` = strongly agrees with the prompt as phrased; `-1.0` = strongly disagrees), or left `null` when no documented 2025–2026 platform, parliamentary vote, or public policy statement covers the specific question. **No position is ever imputed from party ancestry or ideological stereotypes** (`source_urls` is strictly `[]` for `null` entries and contains `≥ 1` live HTTP-200 verified URL for every non-null entry).
3. **Strict Schema Compatibility:** Every entry in `stances_by_quiz_item` conforms directly to `french_elections.schemas.CandidateStance` (`StrictModel` with `extra="forbid"`), using the exact schema field name `rationale: BilingualText` (rather than an unvalidated alias) alongside `candidate_id`, `stance`, `source_urls`, `verbatim_quote_fr`, and `linked_claim_ids`.
4. **Coordinate Projection (`compass_math.py`):** Coordinates are computed exclusively by `french_elections.compass_math.compute_candidate_coordinates()` using the locked `core_15` axis weights (`10` X-loaded items, `9` Y-loaded items, of which `4` — `q-core-07`, `q-core-08`, `q-core-09`, `q-core-10` — carry dual axis loadings). Missing `null` stances are excluded from both numerator and denominator, preventing unstated positions from artificially pulling candidates toward `(0, 0)`.

---

## 3. Computed 2D Spatial Coordinates & CHES 2024 / 2019 Calibration

### External Reference Benchmark

Published expert-survey positions are pulled directly from the official Chapel Hill Expert Survey Europe releases (no secondary estimates or manual transcriptions):

- **CHES 2024 (`CHES_2024_final_v2.csv`):** Rovny, J., Polk, J., Bakker, R., Hooghe, L., Jolly, S., Marks, G., Steenbergen, M., & Vachudova, M. A. (2025). *The 2024 Chapel Hill Expert Survey on political party positioning in Europe*. *Electoral Studies*, 97, 102981. DOI: `10.1016/j.electstud.2025.102981`. Covers **8** of our 12 active candidates directly or via coalition benchmark, including newly coded **Horizons (`631`)** and **Reconquête! (`630`)**.
- **CHES 2019 (`CHES2019V3.csv`):** Used strictly for **Debout la France (`628`, `dupont-aignan`)**, which was not included in the 2024 wave.
- **Coordinate Normalization (`D20`):** CHES `0–10` scales map linearly onto `[-1, +1]` as:
  - Economic Left–Right: `X_CHES = (lrecon - 5.0) / 5.0` (`-1` = Left/interventionist, `+1` = Right/market-liberal).
  - Societal GAL–TAN (inverted so `+1` = GAL / top of compass, `-1` = TAN / bottom): `Y_CHES = (5.0 - galtan) / 5.0`.

### Full 12-Candidate Coordinate & CHES Delta Table

| Candidate (`SlugStr`) | Party / Movement | Coded | X / Y Items | Computed `X` | Computed `Y` | CHES Wave & Party | Raw `lrecon` / `galtan` | CHES `X` | CHES `Y` | `ΔX` | `ΔY` | Eucl. `d` |
|---|---|---:|---:|---:|---:|---|---:|---:|---:|---:|---:|---:|
| Jean-Luc Mélenchon (`melenchon`) | La France insoumise (LFI) | 15/15 | 10/10 · 9/9 | `-0.9722` | `+0.6875` | CHES 2024 (`FI` `627`) | `0.9091` / `1.8182` | `-0.8182` | `+0.6364` | `-0.1540` | `+0.0511` | `0.1623` |
| Fabien Roussel (`roussel`) | Parti communiste français (PCF) | 14/15 | 10/10 · 8/9 | `-0.8333` | `+0.2500` | CHES 2024 (`PCF` `601`) | `1.2727` / `3.5455` | `-0.7455` | `+0.2909` | `-0.0878` | `-0.0409` | `0.0969` |
| Raphaël Glucksmann (`glucksmann`) | Place publique / PS benchmark | 14/15 | 10/10 · 8/9 | `-0.4167` | `+0.6786` | CHES 2024 (`PS` `602`*) | `3.3636` / `2.7273` | `-0.3273` | `+0.4545` | `-0.0894` | `+0.2241` | `0.2412` |
| Dominique de Villepin (`villepin`) | La France humaniste | 13/15 | 10/10 · 7/9 | `-0.0556` | `+0.2500` | *Not in CHES* | — | — | — | — | — | — |
| Marine Le Pen (`lepen`) | Rassemblement national (RN) | 15/15 | 10/10 · 9/9 | `+0.0556` | `-1.0000` | CHES 2024 (`RN` `610`) | `6.0000` / `8.3636` | `+0.2000` | `-0.6727` | `-0.1444` | `-0.3273` | `0.3578` |
| Nicolas Dupont-Aignan (`dupont-aignan`) | Debout la France (DLF) | 14/15 | 9/10 · 9/9 | `+0.2500` | `-0.9375` | CHES 2019 (`DLF` `628`) | `7.0000` / `8.2857` | `+0.4000` | `-0.6571` | `-0.1500` | `-0.2804` | `0.3180` |
| Teddy Riner (`riner`)† | Independent (`riner2027.fr`) | **4/15** | 4/10 · **1/9** | `+0.5000` | `+0.5000` | *Not in CHES* | — | — | — | — | — | — |
| Gabriel Attal (`attal`) | Renaissance (RE) | 15/15 | 10/10 · 9/9 | `+0.5833` | `-0.2812` | CHES 2024 (`RE` `626`) | `6.1818` / `4.0909` | `+0.2364` | `+0.1818` | `+0.3469` | `-0.4630` | `0.5786` |
| Éric Zemmour (`zemmour`) | Reconquête! (REC) | 13/15 | 9/10 · 8/9 | `+0.6250` | `-0.9286` | CHES 2024 (`REC` `630`) | `8.3333` / `9.1000` | `+0.6667` | `-0.8200` | `-0.0417` | `-0.1086` | `0.1163` |
| Édouard Philippe (`philippe`) | Horizons | 15/15 | 10/10 · 9/9 | `+0.6944` | `-0.4062` | CHES 2024 (`Horizons` `631`) | `6.8000` / `5.3000` | `+0.3600` | `-0.0600` | `+0.3344` | `-0.3462` | `0.4814` |
| Bruno Retailleau (`retailleau`) | Les Républicains (LR) | 15/15 | 10/10 · 9/9 | `+0.8056` | `-0.8438` | CHES 2024 (`LR` `609`) | `7.8182` / `7.1818` | `+0.5636` | `-0.4364` | `+0.2420` | `-0.4074` | `0.4738` |
| David Lisnard (`lisnard`) | Nouvelle Énergie | 15/15 | 10/10 · 9/9 | `+0.9167` | `-0.7500` | *Not in CHES* | — | — | — | — | — | — |

*\*`glucksmann` is benchmarked against coalition partner `PS` (`602`) in CHES 2024 because Place publique is not coded as a standalone CHES row (`benchmark_scope: "coalition_partner"`).*  
*†`riner` has low coverage (`4 / 15` items; only `1 / 9` Y-loaded items). See §5 for mandatory UI caveat rules.*

### Aggregate Cross-Validation Metrics (`n = 9` CHES-Benchmarked Candidates)

| Axis / Metric | Pearson `r` | Spearman `ρ` | MAE | Median Abs. Error | Max Abs. Error |
|---|---:|---:|---:|---:|---:|
| Economic Left–Right (`X`) | **`0.9592`** | **`0.8833`** | `0.1767` | `0.1500` | `0.3469` (`attal`) |
| Societal GAL–TAN (`Y`) | **`0.9582`** | **`0.9500`** | `0.2499` | `0.2804` | `0.4630` (`attal`) |
| 2D Euclidean Distance (`d`) | — | — | **Mean `0.3140`** | **Median `0.3180`** | Range `0.0969` (`roussel`) – `0.5786` (`attal`) |

### Political-Science Interpretation of Calibration Deltas

1. **Tight Convergence Across Traditional & Polar Benchmarks (`d ≤ 0.36`):** Six of the nine benchmarked contenders align very closely with CHES 2024/2019 expert judgments: **Fabien Roussel** (`d = 0.097`), **Éric Zemmour** (`d = 0.116`), **Jean-Luc Mélenchon** (`d = 0.162`), **Raphaël Glucksmann** (`d = 0.241`), **Nicolas Dupont-Aignan** (`d = 0.318`), and **Marine Le Pen** (`d = 0.358`).
   - **Marine Le Pen (`X = +0.0556`, `Y = -1.0000`, `ΔX = -0.144`, `ΔY = -0.327`):** Her 17 November 2026 pension reform unveiled a mandatory capitalization pillar paired with tighter contribution rules alongside a €140B spending-reduction framework, while rejecting the Zucman wealth tax in favor of a narrower financial wealth tax (IFF) and maintaining national protectionism (`q-core-08`). This places her squarely near the economic center (`+0.056`, close to CHES `+0.200`), while uniform TAN positions across all `9 / 9` Y-loaded items (migration, security, school authority, EU sovereignty, climate deregulation) pull her to the boundary `-1.000` versus CHES's smoothed expert mean `-0.673`.
   - **Raphaël Glucksmann (`X = -0.4167`, `Y = +0.6786`, `ΔX = -0.089`, `ΔY = +0.224`):** Strongly aligned with PS (`602`) on economics (rejecting blanket retirement at 60 while backing progressive wealth taxation and hospital investment), and measurably more pro-European / GAL (`+0.679` vs. PS `+0.455`), reflecting Place publique's explicit European-federalist and ecological profile.
2. **Documented 2024 → 2026 Rightward Campaign Shifts (`attal`, `philippe`, `retailleau`):** The three largest Euclidean deltas (`0.474` to `0.579`) are **not** coding artifacts — they directly reflect well-documented post-2024 platform shifts captured in primary late-2026 campaign documents, while **preserving exact relative CHES ordering** on both axes (`attal` < `philippe` < `retailleau` on economic rightness AND on TAN intensity):
   - **Gabriel Attal (`d = 0.579`, `ΔX = +0.347`, `ΔY = -0.463`):** CHES 2024 scored Renaissance (`626`) from its 2022–2024 centrist record (`X = +0.236, Y = +0.182`). Attal's 224-measure 2027 platform (`attalpresident.fr`) pivots decisively toward fiscal austerity (constitutional double golden rule, zero tax increases, work-value payroll cuts) and law-and-order/migration firmness (abolishing sentence-enforcement judges, permanent algorithmic video surveillance, migration quotas, stricter school discipline).
   - **Édouard Philippe (`d = 0.481`, `ΔX = +0.334`, `ΔY = -0.346`):** His 2027 platform (`edouardphilippe.fr`) proposes raising the retirement age to 65, €150B in structural spending cuts, halving legal immigration, a 5-year moratorium on family reunification, reinstating mandatory minimum sentences, 30,000 prison places, and AI video surveillance — shifting both axes rightward relative to CHES 2024 Horizons (`+0.360, -0.060`).
   - **Bruno Retailleau (`d = 0.474`, `ΔX = +0.242`, `ΔY = -0.407`):** CHES 2024 measured LR (`609`) prior to Retailleau's 2025 election as LR president and his 2026 programmatic booklets (`LR_Produire_Plus`, `LR_Agriculture`, `LR_Ecole`, `LR_Electricite`), which combine supply-side deregulation (`X = +0.806`) with staunchly TAN positions on immigration, justice, and authority (`Y = -0.844`).
3. **Coherent Placement of Non-CHES Contenders (`lisnard`, `villepin`, `riner`):**
   - **David Lisnard (`+0.9167, -0.7500`)** anchors the liberal-conservative pole (most market-liberal on the 2027 map, paired with traditionalist security/immigration stances, yet less EU-hostile than `lepen`/`dupont-aignan`/`zemmour`).
   - **Dominique de Villepin (`-0.0556, +0.2500`)** occupies a distinct social-Gaullist humanist center-GAL position (backing a 1% single wealth tax, €200B+ payroll-to-CSG shift, new nuclear energy, a European Sovereignty Pact, and *"hospitalité et sérénité"* on migration).
   - **Teddy Riner (`+0.5000, +0.5000`)** is strictly provisional due to `4 / 15` coverage (see §5).

---

## 4. Complete `core_15` Stance Matrix, Item Variance & Domain Breakdown

### 15 × 12 Stance Matrix & Psychometric Discrimination (`compute_item_stance_variance`)

Every `core_15` item far exceeds the `D20` minimum population-variance threshold (`≥ 0.15`), confirming high discriminative power across the 2027 candidate field (`var` = `0.4023`–`0.8223`).

| Item | Domain | Weights `(x, y)` | `n` | Var (`std`) | `mel` | `rou` | `glu` | `vil` | `rin` | `lep` | `dup` | `att` | `phi` | `zem` | `ret` | `lis` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `q-core-01` | `economy_tax` | `(-1.0, 0.0)` | 11 | `0.822` (`0.907`) | `+1.0` | `+1.0` | `+1.0` | `+1.0` | `null` | `0.0` | `-0.5` | `-1.0` | `-1.0` | `-1.0` | `-1.0` | `-1.0` |
| `q-core-02` | `economy_tax` | `(+1.0, 0.0)` | 12 | `0.547` (`0.740`) | `-1.0` | `-1.0` | `-0.5` | `+0.5` | `+0.5` | `+0.5` | `+1.0` | `+0.5` | `+1.0` | `+1.0` | `+1.0` | `+1.0` |
| `q-core-03` | `budget_debt` | `(+1.0, 0.0)` | 12 | `0.556` (`0.745`) | `-1.0` | `-1.0` | `-0.5` | `0.0` | `+0.5` | `+0.5` | `+0.5` | `+1.0` | `+1.0` | `+1.0` | `+1.0` | `+1.0` |
| `q-core-04` | `budget_debt` | `(-1.0, 0.0)` | 11 | `0.603` (`0.777`) | `+1.0` | `+1.0` | `0.0` | `-0.5` | `-0.5` | `+0.5` | `+0.5` | `-1.0` | `-1.0` | `null` | `-1.0` | `-1.0` |
| `q-core-05` | `health` | `(-1.0, 0.0)` | 11 | `0.430` (`0.656`) | `+1.0` | `+1.0` | `+0.5` | `+0.5` | `null` | `-0.5` | `-0.5` | `0.0` | `+0.5` | `-0.5` | `-0.5` | `-1.0` |
| `q-core-06` | `education` | `(+1.0, 0.0)` | 10 | `0.622` (`0.789`) | `-1.0` | `-1.0` | `-1.0` | `-0.5` | `null` | `-0.5` | `null` | `+0.5` | `+0.5` | `+0.5` | `+1.0` | `+1.0` |
| `q-core-07` | `energy_climate` | `(+1.0, -0.5)` | 11 | `0.653` (`0.808`) | `-1.0` | `-0.5` | `-1.0` | `-0.5` | `null` | `+1.0` | `+1.0` | `0.0` | `+0.5` | `+1.0` | `+1.0` | `+1.0` |
| `q-core-08` | `europe_foreign` | `(-1.0, -0.5)` | 11 | `0.636` (`0.798`) | `+1.0` | `+1.0` | `-0.5` | `-0.5` | `null` | `+1.0` | `+1.0` | `-0.5` | `-1.0` | `0.0` | `-0.5` | `-1.0` |
| `q-core-09` | `energy_climate` | `(-0.5, +1.0)` | 11 | `0.409` (`0.640`) | `+1.0` | `-0.5` | `+0.5` | `-0.5` | `null` | `-1.0` | `-1.0` | `-0.5` | `-0.5` | `-1.0` | `-1.0` | `-1.0` |
| `q-core-10` | `europe_foreign` | `(+0.5, +1.0)` | 12 | `0.618` (`0.786`) | `-0.5` | `-0.5` | `+1.0` | `+0.5` | `+0.5` | `-1.0` | `-1.0` | `+1.0` | `+1.0` | `-1.0` | `-0.5` | `-0.5` |
| `q-core-11` | `immigration` | `(0.0, -1.0)` | 11 | `0.595` (`0.771`) | `-1.0` | `-0.5` | `-0.5` | `-0.5` | `null` | `+1.0` | `+1.0` | `+0.5` | `+1.0` | `+1.0` | `+1.0` | `+1.0` |
| `q-core-12` | `immigration` | `(0.0, +1.0)` | 11 | `0.744` (`0.862`) | `+1.0` | `+1.0` | `+1.0` | `+0.5` | `null` | `-1.0` | `-1.0` | `-0.5` | `-0.5` | `-1.0` | `-1.0` | `-1.0` |
| `q-core-13` | `security_justice` | `(0.0, -1.0)` | 11 | `0.537` (`0.733`) | `-1.0` | `-0.5` | `-0.5` | `0.0` | `null` | `+1.0` | `+1.0` | `+0.5` | `+1.0` | `+1.0` | `+1.0` | `+1.0` |
| `q-core-14` | `security_justice` | `(0.0, +1.0)` | 9 | `0.722` (`0.850`) | `+1.0` | `+1.0` | `+0.5` | `null` | `null` | `-1.0` | `-0.5` | `-1.0` | `-1.0` | `null` | `-1.0` | `-1.0` |
| `q-core-15` | `education` | `(0.0, -1.0)` | 8 | `0.402` (`0.634`) | `-1.0` | `null` | `null` | `null` | `null` | `+1.0` | `+1.0` | `+0.5` | `+0.5` | `+1.0` | `+1.0` | `+0.5` |

### Domain Coordinate Breakdown Preview (`(X, Y)` per `PolicyDomain`)

Full per-domain breakdowns are persisted inside `computed_coordinates_preview.<candidate_id>.domain_breakdowns` in [`candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json):

| Candidate | `economy_tax` (`x`) | `budget_debt` (`x`) | `health` (`x`) | `education` (`x, y`) | `energy_climate` (`x, y`) | `europe_foreign` (`x, y`) | `immigration` (`y`) | `security_justice` (`y`) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `melenchon` | `-1.00` | `-1.00` | `-1.00` | `(-1.00, +1.00)` | `(-1.00, +1.00)` | `(-0.83, -0.67)` | `+1.00` | `+1.00` |
| `roussel` | `-1.00` | `-1.00` | `-1.00` | `(-1.00, 0.00)`* | `(-0.17, -0.17)` | `(-0.83, -0.67)` | `+0.75` | `+0.75` |
| `glucksmann` | `-0.75` | `-0.25` | `-0.50` | `(-1.00, 0.00)`* | `(-0.83, +0.67)` | `(+0.67, +0.83)` | `+0.75` | `+0.50` |
| `villepin` | `-0.25` | `+0.25` | `-0.50` | `(-0.50, 0.00)`* | `(-0.17, -0.17)` | `(+0.50, +0.50)` | `+0.50` | `0.00`* |
| `lepen` | `+0.25` | `0.00` | `+0.50` | `(-0.50, -1.00)` | `(+1.00, -1.00)` | `(-1.00, -1.00)` | `-1.00` | `-1.00` |
| `dupont-aignan` | `+0.75` | `0.00` | `+0.50` | `(0.00, -1.00)`* | `(+1.00, -1.00)` | `(-1.00, -1.00)` | `-1.00` | `-0.75` |
| `riner` | `+0.50`* | `+0.50` | `null` | `null` | `null` | `(+0.50, +0.50)`* | `null` | `null` |
| `attal` | `+0.75` | `+1.00` | `0.00` | `(+0.50, -0.50)` | `(+0.17, -0.33)` | `(+0.67, +0.83)` | `-0.50` | `-0.75` |
| `zemmour` | `+1.00` | `+1.00`* | `+0.50` | `(+0.50, -1.00)` | `(+1.00, -1.00)` | `(-0.33, -0.67)` | `-1.00` | `-1.00`* |
| `philippe` | `+1.00` | `+1.00` | `-0.50` | `(+0.50, -0.50)` | `(+0.50, -0.50)` | `(+1.00, +1.00)` | `-0.75` | `-1.00` |
| `retailleau` | `+1.00` | `+1.00` | `+0.50` | `(+1.00, -1.00)` | `(+1.00, -1.00)` | `(+0.17, -0.17)` | `-1.00` | `-1.00` |
| `lisnard` | `+1.00` | `+1.00` | `+1.00` | `(+1.00, -0.50)` | `(+1.00, -1.00)` | `(+0.50, 0.00)` | `-1.00` | `-1.00` |

*\*Domain contains `1` coded item (`1` `null`); zero-weight axis defaults to `0.00` in `DomainCoordinate`.*

---

## 5. Unstated (`null`) Coverage Transparency (`18 / 180` Cells)

In strict compliance with `D20` and our zero-fabrication policy, **18 of 180** candidate–item pairs are explicitly recorded as `stance: null` with `source_urls: []` and a bilingual explanation of the exact gap in the public record as of `2026-12-15`:

> **Mandatory UI Low-Coverage Caveat — Teddy Riner (`riner`):** Only **4 / 15** `core_15` items (`26.7%`) have a documented public position from Teddy Riner as of 15 December 2026 (`q-core-02: +0.5`, `q-core-03: +0.5`, `q-core-04: -0.5`, `q-core-10: +0.5`). Critically, his societal `Y` coordinate (`+0.5000`) rests on a **single Y-loaded item (`1 / 9`, `q-core-10` on EU sovereignty)**, while `immigration`, `security_justice`, `energy_climate`, `health`, and `education` are completely `null`. The frontend compass MUST render a clear *"Couverture partielle (4/15 propositions documentées)"* / *"Partial coverage (4/15 documented positions)"* indicator alongside his pin and update automatically once his detailed program is published.

### Complete Enumeration of All 18 Honest `null` Cells

| Candidate | `null` Count | Unstated `core_15` Items & Documented Reason |
|---|---:|---|
| `riner` | **11** | `q-core-01` (wealth tax), `q-core-05` (coercive doctor installation regulation), `q-core-06` (principal hiring autonomy / school choice), `q-core-07` (environmental deregulation), `q-core-08` (EU-derogating national tariffs), `q-core-09` (nuclear vs. renewables / sufficiency caps), `q-core-11` (migration tightening), `q-core-12` (work-based regularization / AME), `q-core-13` (peines planchers / prison expansion), `q-core-14` (ID-check receipts / algorithmic video surveillance), `q-core-15` (mandatory school uniforms / discipline). Only 4 macro economic/EU stances are documented on `riner2027.fr` and in 10 Nov 2026 `lcp.fr` / `publicsenat.fr` coverage. |
| `villepin` | **2** | `q-core-14` (security chapter emphasizes *Police–Nation* ties without an explicit stance on ID-check receipts or algorithmic surveillance); `q-core-15` (education chapter focuses on core skills, tutoring, and social mixity without a documented stance on mandatory uniforms or stricter disciplinary codes). |
| `zemmour` | **2** | `q-core-04` (`ericzemmour.fr/priorites` as of 15 Dec 2026 does not specify a statutory retirement age or pension financing formula); `q-core-14` (no explicit documented 2027 position on algorithmic video surveillance or ID-check receipts). |
| `dupont-aignan` | **1** | `q-core-06` (DLF's *Instruction publique* platform focuses on national curricula, uniforms, and discipline without an explicit stance on principal hiring autonomy or expanded private-school choice). |
| `glucksmann` | **1** | `q-core-15` (Place publique / `glucks2027.fr` education documents focus on teacher pay and social mixity without an explicit stance on mandatory school uniforms). |
| `roussel` | **1** | `q-core-15` (verified PCF education proposals focus on teacher hiring, free schooling, and public funding without an explicit documented stance on mandatory school uniforms). |

The remaining **6 candidates** (`lepen`, `melenchon`, `lisnard`, `philippe`, `retailleau`, `attal`) have **15 / 15 (`100%`)** documented coverage across all `core_15` items.

---

## 6. Live Source Verification & Provenance Breakdown

All **147 unique URLs** referenced across [`candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json) (**145** unique stance URLs + **2** official CHES Europe GitHub CSV releases) were verified live on `2026-12-15` and returned **HTTP `200 OK` (`147 / 147`, `100.0%`)**, totaling **283 URL citations** across the **162** non-null stances (`1.75` verified primary URLs per coded stance, `0` `vertexaisearch` URLs, `0` paywalls).

### Source Stream Breakdown

| Source Stream | Unique URLs | Live HTTP `200` | Domains Covered |
|---|---:|---:|---|
| Official 2026–2027 campaign websites, thematic pages & official program PDFs | **123** | **123 / 123** | `attalpresident.fr` (26), `melenchon2027.fr` (13), `republicains.fr` (12), `edouardphilippe.fr` (12), `lafrancehumaniste.fr` (11), `debout-la-france.fr` (11), `pcf.fr` (11), `unenouvelleenergie.fr` (8), `mlafrance.fr` (7), `glucks2027.fr` (3), `projet-socialiste.fr` (2), `ericzemmour.fr` (2), `parti-reconquete.fr` (2), `place-publique.eu` (1), `riner2027.fr` (1), `stop-immigration.com` (1) |
| Institutional French parliamentary press (public service) | **22** | **22 / 22** | `publicsenat.fr` (20), `lcp.fr` (2) |
| Official CHES Europe dataset releases (`github.com/chesdata`) | **2** | **2 / 2** | `CHES_2024_final_v2.csv`, `CHES2019V3.csv` |
| **Total** | **147** | **147 / 147 (`100.0%`)** | **19 domains** |

### Per-Candidate Source Density

| Candidate | Coded Stances | Total URL Citations | Unique URLs | Avg. URLs / Stance |
|---|---:|---:|---:|---:|
| `lepen` | 15 | 27 | 14 | `1.80` |
| `melenchon` | 15 | 30 | 14 | `2.00` |
| `lisnard` | 15 | 21 | 8 | `1.40` |
| `glucksmann` | 14 | 27 | 8 | `1.93` |
| `philippe` | 15 | 22 | 12 | `1.47` |
| `retailleau` | 15 | 27 | 20 | `1.80` |
| `attal` | 15 | 29 | 26 | `1.93` |
| `zemmour` | 13 | 20 | 7 | `1.54` |
| `riner` | 4 | 7 | 3 | `1.75` |
| `villepin` | 13 | 24 | 11 | `1.85` |
| `dupont-aignan` | 14 | 21 | 11 | `1.50` |
| `roussel` | 14 | 28 | 20 | `2.00` |

### Excluded Challenge-Gated Domains (Independent Verifiability Rule)

Two otherwise authoritative domains were intentionally excluded from `source_urls` because automated HTTP clients encounter anti-bot or JavaScript challenge barriers rather than clean `200 OK` HTML/PDF content:
- `rassemblementnational.fr` (HTTP `307` anti-bot redirect) — replaced by official primary RN campaign PDFs hosted on `mlafrance.fr/pdfs/...` plus `publicsenat.fr` and `lcp.fr` parliamentary coverage.
- `vie-publique.fr` (JS/cookie challenge page for non-browser clients) — replaced by direct campaign PDFs and `publicsenat.fr` / `lcp.fr`.

---

## 7. Automated Verification Checklist

All checks below were executed cleanly on `2026-12-15` after writing [`candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json):

```bash
# 1. JSON syntax validation
python3 -m json.tool data/seeds/candidate_stances_seed.json > /dev/null

# 2. Full data-integrity & French micro-typography gate across data/ (11 JSON files)
cd pipeline && uv run fe-pipeline validate-all

# 3. Full pipeline regression test suite
cd pipeline && uv run pytest -q
```

- `python3 -m json.tool`: **PASS** (exit `0`).
- `CandidateStance.model_validate(...)`: **180 / 180 PASS** (`162` non-null with `≥ 1` verified URL, `18` honest `null` with `[]`).
- `compass_math.compute_candidate_coordinates()` & `compute_reference_deltas()`: **12 / 12 PASS** (exact match to `computed_coordinates_preview`).
- `typography.check_french_typography()`: **0 issues** across all **201** French strings recursively scanned in [`candidate_stances_seed.json`](../data/seeds/candidate_stances_seed.json).
- `fe-pipeline validate-all`: **9 passed, 0 warnings, 0 failed, 0 skipped** (`11 JSON file(s) parsed cleanly`).
- `uv run pytest`: **414 passed in 1.36s** (`0` failures, `0` warnings).
