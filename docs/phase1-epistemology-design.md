# Phase 1 Epistemology, Calibration & Psychometric Design

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Scope:** Scientific calibration benchmark (`D17`), flagship 2027 evidence briefs (`D26`), and political compass psychometric bank (`D20`, `D27`–`D29`)  
**Date Verified:** 2026-12-15  
**Normative References:** [`docs/methodology.md`](methodology.md) (§2–§5), [`docs/decisions.md`](decisions.md) (`D06`–`D12`, `D17`, `D20`–`D21`, `D26`–`D29`), [`docs/architecture.md`](architecture.md) (§3)

---

## 1. Deliverables & Verification Summary

This document records the epistemic architecture, mathematical balance proofs, coverage matrices, and live citation verification audit for the three Phase 1 scientific seed datasets:

| Dataset | Path | Decision Ref | Records | Key Invariants Verified |
|---|---|---|---|---|
| **Gold-Standard Calibration Benchmark** | [`data/calibration/benchmark_claims.json`](../data/calibration/benchmark_claims.json) | `D17` | 28 canonical verifiable claims | 3–4 claims across all 8 domains; all 3 verifiable claim types; all 5 Empirical Support tiers; all 4 Consensus Strength levels; paired `counterfactual_left_frame_fr` / `counterfactual_right_frame_fr` on 100% of entries; 69 unique live-verified citations (84 total refs) including 3 Tier 4 disclosure tests |
| **Flagship 2027 Evidence Briefs** | [`data/seeds/topic_briefs_seed.json`](../data/seeds/topic_briefs_seed.json) | `D26` | 12 flagship debates | All 8 core domains covered; quantified `empirical_range` (`low`, `central_estimate`, `high`, `unit`, `consensus_strength`); 2–3 structured `schools_of_thought[]` per brief; 77 unique Tier 1–3 citations (80 total refs; zero Tier 4) |
| **Political Compass Quiz Bank** | [`data/seeds/quiz_items_seed.json`](../data/seeds/quiz_items_seed.json) | `D20`, `D27`–`D29` | 40 policy items (15 `core_15` + 25 `deepen_pool`) | Exact 0.0 acquiescence bias on `core_15` (`sum_x = 0.0`, `sum_y = 0.0`), `deepen_pool` (`sum_x = 0.0`, `sum_y = 0.0`), and full 40-item bank; exact 5 items/domain across all 8 domains; verified CHES + MARPOR codes; strictly candidate-blind; bilingual `scientific_context` (`D28`) |

### Automated Gate Results (2026-12-15)

- **JSON Syntax (`python3 -m json.tool`):** `3 / 3` files valid UTF-8 JSON.
- **Live Citation Gate (Zero-Hallucination Audit):** **`83 / 83` unique citations (`100.0%`)** live-verified HTTP 200 across both datasets:
  - **58 DOIs:** `58 / 58 (100.0%)` live-verified HTTP 200 via Crossref REST API (`https://api.crossref.org/works/<doi>`) with exact DOI match.
  - **25 institutional URLs:** `25 / 25 (100.0%)` live-verified HTTP 200 via direct live HTTP checks (INSEE, Eurostat, European Commission DG ECFIN, COR, RTE, Haut Conseil pour le climat, HAL/IPP, and 3 Tier 4 think tanks with mandatory bilingual `orientation_disclosure`).
  - **Pydantic v2 Schema Conformance:** `164 / 164` citation entries (`83 / 83` unique, using canonical `verification_source` and timezone-aware UTC `verified_at`) pass direct `french_elections.schemas.Citation.model_validate(c)` with zero key remapping; `40 / 40` quiz loading vectors pass direct `french_elections.schemas.AxisWeights.model_validate(...)`.
- ***Imprimerie nationale* French Micro-Typography Audit:** **`321 / 321` French text fields** (`fr` and `*_fr` fields across all 3 JSON files) passed `french_elections.typography.check_french_typography()` with **0 micro-typography issues** (`\u202F` before `: ; ! ? %`, French guillemets `«\u202F...\u202F»`, French decimal commas) and **0 unaccented French capital errors**.

---

## 2. Eight-Domain Coverage Matrix

All three datasets align strictly to the `PolicyDomain` enumeration (`D11`) to prevent uneven topical scrutiny across candidates and debates:

| Core Domain (`PolicyDomain`) | Calibration Claims (`D17`) | Claim Types (`emp` / `cau` / `flf`) | Flagship Briefs (`D26`) | Quiz `core_15` | Quiz `deepen_pool` | Quiz Total |
|---|---:|---:|---:|---:|---:|---:|
| `economy_tax` | 4 | 1 / 2 / 1 | 3 | 2 | 3 | **5** |
| `budget_debt` | 4 | 1 / 1 / 2 | 2 | 2 | 3 | **5** |
| `energy_climate` | 4 | 2 / 1 / 1 | 2 | 2 | 3 | **5** |
| `immigration` | 4 | 2 / 2 / 0 | 1 | 2 | 3 | **5** |
| `security_justice` | 3 | 1 / 2 / 0 | 1 | 2 | 3 | **5** |
| `education` | 3 | 1 / 2 / 0 | 1 | 2 | 3 | **5** |
| `health` | 3 | 1 / 1 / 1 | 1 | 1 | 4 | **5** |
| `europe_foreign` | 3 | 1 / 0 / 2 | 1 | 2 | 3 | **5** |
| **Total** | **28** | **10 / 11 / 7** | **12** | **15** | **25** | **40** |

*Legend:* `emp` = `empirical_fact`, `cau` = `causal_policy`, `flf` = `fiscal_legal_feasibility`. `normative_value` claims are structurally excluded from the calibration benchmark (`D06`).

---

## 3. Gold-Standard Calibration Benchmark (`D17`)

[`data/calibration/benchmark_claims.json`](../data/calibration/benchmark_claims.json) provides a fixed 28-claim audit harness for two automated Methodology-tab self-audits:

1. **Prompt-Drift & Rubric Calibration Check:** Re-running the blinded Gemini × Claude pipeline on these 28 canonical propositions checks whether predicted scores stay inside `[expected_support_min, expected_support_max]`, match `expected_support_tier`, and respect `expected_consensus_strength` (including abstaining via `insufficient_data` on `cal-12`, `cal-22`, and `cal-25` rather than hallucinating false certainty).
2. **Counterfactual Framing Sensitivity Audit ($\Delta S_{\text{framing}}$):** Every benchmark claim pairs its neutral proposition with realistic partisan rewrites (`counterfactual_left_frame_fr` and `counterfactual_right_frame_fr`) expressing the exact same underlying empirical hypothesis. Feeding both frames through Stage 1 neutralization and Stage 3 blinded scoring directly measures partisan framing drift.
3. **Tier 4 Non-Override Guardrail Test:** Three claims (`cal-06`, `cal-08`, `cal-27`) include live-verified Tier 4 think-tank publications (Institut Rousseau, Fondation iFRAP, Institut Montaigne) with explicit bilingual `orientation_disclosure` alongside Tier 1–2 evidence, verifying that the pipeline renders disclosures faithfully and never permits Tier 4 commentary to override Tier 1–2 consensus (`D09`).

### Calibration Distribution: Support Tier × Consensus Strength

| Empirical Support Tier (`S`) | `high` ($w_c=1.00$) | `moderate` ($w_c=0.60$) | `contested` ($w_c=0.25$) | `insufficient_data` ($w_c=0.00$) | Row Total |
|---|---:|---:|---:|---:|---:|
| `contradicted` (`0–19`) | 5 | 0 | 0 | 0 | **5** |
| `mostly_contradicted` (`20–39`) | 1 | 2 | 2 | 0 | **5** |
| `mixed_nuanced` (`40–59`) | 0 | 0 | 3 | 3 | **6** |
| `mostly_supported` (`60–79`) | 1 | 4 | 0 | 0 | **5** |
| `supported` (`80–100`) | 7 | 0 | 0 | 0 | **7** |
| **Column Total** | **14** | **6** | **5** | **3** | **28** |

*Note on `insufficient_data` entries (`cal-12`, `cal-22`, `cal-25`):* Expected support bounds are anchored in the neutral midpoint band (`40–59`, `mixed_nuanced`), while `expected_consensus_strength = "insufficient_data"` signals that $w_c = 0.00$ excludes such claims from candidate headline veracity averages (`docs/methodology.md` §2.2–§2.3).

---

## 4. Flagship 2027 Evidence Briefs (`D26`)

[`data/seeds/topic_briefs_seed.json`](../data/seeds/topic_briefs_seed.json) anchors the Topics / Evidence Briefs tab across 12 canonical 2027 French presidential debates. Every brief presents the empirical consensus range first, documents competing `schools_of_thought[]` with explicit assumptions and citation links (`D10`), and relies exclusively on live-verified Tier 1–3 literature:

| Brief ID | Slug | Domain | Consensus | Empirical Range (`low` / `central` / `high`) | Unit | Camps |
|---|---|---|---|---|---|---:|
| `brief-01-pensions` | `pensions-retirement-age` | `budget_debt` | `moderate` | `0.2` / `1.4` / `2.4` | `% of GDP` (2030–2070 deficit) | 3 |
| `brief-02-nuclear-renewables` | `nuclear-renewables-grid` | `energy_climate` | `contested` | `-5.0` / `10.0` / `15.0` | `€bn/year` (100% EnR minus Mix) | 2 |
| `brief-03-public-debt` | `public-debt-deficit` | `budget_debt` | `contested` | `0.4` / `0.9` / `1.5` | `GDP multiplier` (low-growth consolidation) | 2 |
| `brief-04-wealth-taxation` | `wealth-capital-taxation` | `economy_tax` | `contested` | `0.1` / `0.35` / `0.8` | `elasticity` (long-run taxable wealth) | 2 |
| `brief-05-immigration-fiscal` | `immigration-fiscal-demographics` | `immigration` | `moderate` | `-0.5` / `-0.1` / `0.5` | `% of GDP` (annual net fiscal balance) | 2 |
| `brief-06-purchasing-power` | `purchasing-power-wages-inflation` | `economy_tax` | `contested` | `-0.4` / `-0.15` / `0.05` | `employment elasticity` (minimum wage) | 2 |
| `brief-07-healthcare` | `healthcare-medical-deserts` | `health` | `moderate` | `30.0` / `51.5` / `70.0` | `days of life expectancy` (+10 PCP/100k) | 2 |
| `brief-08-education-pisa` | `education-outcomes-pisa` | `education` | `moderate` | `0.1` / `0.25` / `0.4` | `standard deviation` (targeted interventions) | 2 |
| `brief-09-crime-justice` | `crime-trends-justice-efficacy` | `security_justice` | `high` | `-0.02` / `0.05` / `0.14` | `relative recidivism shift` (prison vs. non-custodial) | 2 |
| `brief-10-eu-treaties-fiscal` | `eu-treaties-trade-fiscal-rules` | `europe_foreign` | `high` | `4.0` / `6.0` / `9.0` | `% of GDP` (Single Market real GDP gain) | 2 |
| `brief-11-housing-rent-control` | `housing-supply-rent-controls` | `economy_tax` | `moderate` | `-6.0` / `-4.0` / `-2.0` | `% on regulated rents` (medium-term cap effect) | 2 |
| `brief-12-agriculture-ecology` | `agricultural-ecological-transition` | `energy_climate` | `high` | `20.0` / `21.5` / `24.0` | `% of emissions` (agri-food share) | 2 |

---

## 5. Political Compass Psychometric Balance Proof (`D20`, `D27`–`D29`)

### 5.1 Coordinate Model & Acquiescence-Bias Neutralization

Per [`docs/methodology.md`](methodology.md) §5.2, a respondent answering item set $J$ with Likert responses $u_j \in \{-1, -0.5, 0, +0.5, +1\}$ and uniform base priority $p_j = 1$ projects to:

$$X(u) = \frac{\sum_{j \in J} a_{j,X} \, u_j}{\sum_{j \in J} |a_{j,X}|}, \qquad Y(u) = \frac{\sum_{j \in J} a_{j,Y} \, u_j}{\sum_{j \in J} |a_{j,Y}|}$$

An instrument is **strictly acquiescence-neutral** if a respondent selecting uniform agreement ($u_j = +1\ \forall j$) or uniform disagreement ($u_j = -1\ \forall j$) maps identically to the origin $(0.0, 0.0)$, which holds if and only if:

$$\sum_{j \in J} a_{j,X} = 0 \quad \text{and} \quad \sum_{j \in J} a_{j,Y} = 0$$

### 5.2 Algebraic Verification Across All Three Item Sets

Every item carries a primary loading in $\{-1.0, +1.0\}$ (matching its `polarity`) and a secondary loading in $\{-0.5, 0.0, +0.5\}$. Exact signed and absolute weight sums verified programmatically over [`data/seeds/quiz_items_seed.json`](../data/seeds/quiz_items_seed.json):

| Subset | $N$ | $\sum a_{j,X}$ | $\sum a_{j,X}^+$ / $\sum a_{j,X}^-$ | $\sum \lvert a_{j,X} \rvert$ | $\sum a_{j,Y}$ | $\sum a_{j,Y}^+$ / $\sum a_{j,Y}^-$ | $\sum \lvert a_{j,Y} \rvert$ | Uniform $u=+1$ | Uniform $u=-1$ |
|---|---:|---:|---|---:|---:|---|---:|---|---|
| **`core_15`** | 15 | **`0.0`** | `+4.5` / `-4.5` | `9.0` | **`0.0`** | `+4.0` / `-4.0` | `8.0` | `(0.0, 0.0)` | `(0.0, 0.0)` |
| **`deepen_pool`** | 25 | **`0.0`** | `+6.5` / `-6.5` | `13.0` | **`0.0`** | `+7.0` / `-7.0` | `14.0` | `(0.0, 0.0)` | `(0.0, 0.0)` |
| **Combined 40** | 40 | **`0.0`** | `+11.0` / `-11.0` | `22.0` | **`0.0`** | `+11.0` / `-11.0` | `22.0` | `(0.0, 0.0)` | `(0.0, 0.0)` |

Furthermore, across the complete 40-item bank:
- **Primary-axis balance:** Exactly **20 primary-$X$** items (`10` at $x = +1.0$, `10` at $x = -1.0$) and **20 primary-$Y$** items (`10` at $y = +1.0$, `10` at $y = -1.0$).
- **Polarity balance:** Exactly **20 items with `polarity = +1`** and **20 items with `polarity = -1`**.
- **Domain symmetry:** Exactly **5 items in each of the 8 core domains** (`8 × 5 = 40`), with all 8 domains represented inside `core_15` (`7 × 2 + 1 = 15`).
- **Candidate blindness:** Automated word-boundary scanning confirmed **0 candidate names, party labels, or trademark campaign slogans** across all 80 bilingual statements.
- **Academic calibration (`D20`):** Every item maps to verified Chapel Hill Expert Survey (`CHES`) dimension codes (`lrecon`, `spendvtax`, `redistribution`, `deregulation`, `galtan`, `immigrate_policy`, `multiculturalism`, `civlib_laworder`, `sociallifestyle`, `environment`, `eu_position`, `nationalism`) and Manifesto Project (`MARPOR`) codebook variables (`per104`–`per608`).

### 5.3 Core-15 Item Loading Specification

| ID | Domain | $a_{j,X}$ | $a_{j,Y}$ | Polarity | CHES Dimension | MARPOR Codes | Linked Topic Brief |
|---|---|---:|---:|---:|---|---|---|
| `q-core-01` | `economy_tax` | `-1.0` | `0.0` | `-1` | `redistribution` | `per503`, `per504` | `brief-04-wealth-taxation` |
| `q-core-02` | `economy_tax` | `+1.0` | `0.0` | `+1` | `lrecon` | `per401`, `per402` | `brief-06-purchasing-power` |
| `q-core-03` | `budget_debt` | `+1.0` | `0.0` | `+1` | `spendvtax` | `per414`, `per505` | `brief-03-public-debt` |
| `q-core-04` | `budget_debt` | `-1.0` | `0.0` | `-1` | `spendvtax` | `per504` | `brief-01-pensions` |
| `q-core-05` | `health` | `-1.0` | `0.0` | `-1` | `spendvtax` | `per504`, `per503` | `brief-07-healthcare` |
| `q-core-06` | `education` | `+1.0` | `0.0` | `+1` | `deregulation` | `per401`, `per507` | `brief-08-education-pisa` |
| `q-core-07` | `energy_climate` | `+1.0` | `-0.5` | `+1` | `environment` | `per401`, `per410` | `brief-12-agriculture-ecology` |
| `q-core-08` | `europe_foreign` | `-1.0` | `-0.5` | `-1` | `lrecon` | `per404`, `per406`, `per110` | `brief-10-eu-treaties-fiscal` |
| `q-core-09` | `energy_climate` | `-0.5` | `+1.0` | `+1` | `environment` | `per501`, `per416` | `brief-02-nuclear-renewables` |
| `q-core-10` | `europe_foreign` | `+0.5` | `+1.0` | `+1` | `eu_position` | `per108`, `per407` | `brief-10-eu-treaties-fiscal` |
| `q-core-11` | `immigration` | `0.0` | `-1.0` | `-1` | `immigrate_policy` | `per608`, `per601` | `brief-05-immigration-fiscal` |
| `q-core-12` | `immigration` | `0.0` | `+1.0` | `+1` | `immigrate_policy` | `per607`, `per503` | `brief-05-immigration-fiscal` |
| `q-core-13` | `security_justice` | `0.0` | `-1.0` | `-1` | `civlib_laworder` | `per605` | `brief-09-crime-justice` |
| `q-core-14` | `security_justice` | `0.0` | `+1.0` | `+1` | `civlib_laworder` | `per201` | `brief-09-crime-justice` |
| `q-core-15` | `education` | `0.0` | `-1.0` | `-1` | `galtan` | `per601`, `per603` | `brief-08-education-pisa` |
| **Sum** | **8 / 8 domains** | **`0.0`** | **`0.0`** | **8 `+1` / 7 `-1`** | — | — | **15 / 15 linked** |

---

## 6. Complete Live Citation Verification Log (83 / 83 Passed — 100.0%)

Every citation embedded in [`data/calibration/benchmark_claims.json`](../data/calibration/benchmark_claims.json) and [`data/seeds/topic_briefs_seed.json`](../data/seeds/topic_briefs_seed.json) was verified live on **2026-12-15** (Tier breakdown: **12 Tier 1**, **57 Tier 2**, **11 Tier 3**, **3 Tier 4**).

| Citation ID | Tier | Authors (Year) | Title | DOI / Live URL | Verification | Status |
|---|---|---|---|---|---|---|
| `cit-braga-2019` | T1 | Anthony A. Braga, Brandon Turchan et al. (2019) | Hot spots policing of small geographic areas effects on crime | `10.1002/cl2.1046` | `crossref_api` | HTTP 200 |
| `cit-doucouliagos-2009` | T1 | Hristos Doucouliagos, T. D. Stanley (2009) | Publication Selection Bias in Minimum-Wage Research? A Meta-Regressi… | `10.1111/j.1467-8543.2009.00723.x` | `crossref_api` | HTTP 200 |
| `cit-filges-2018` | T1 | Trine Filges, Christoffer Scavenius Sonne-Schmidt et al. (2018) | Small class sizes for improving student achievement in primary and s… | `10.4073/csr.2018.10` | `crossref_api` | HTTP 200 |
| `cit-heimberger-2023` | T1 | Philipp Heimberger (2023) | Do higher public debt levels reduce economic growth? | `10.1111/joes.12536` | `crossref_api` | HTTP 200 |
| `cit-ipcc-ar6-syr` | T1 | Intergovernmental Panel on Climate Change (IPCC) (2023) | Climate Change 2023: Synthesis Report | `10.59327/ipcc/ar6-9789291691647` | `crossref_api` | HTTP 200 |
| `cit-ipcc-ar6-wg3` | T1 | Intergovernmental Panel on Climate Change (IPCC) (2023) | Climate Change 2022 - Mitigation of Climate Change | `10.1017/9781009157926` | `crossref_api` | HTTP 200 |
| `cit-kholodilin-2024` | T1 | Konstantin A. Kholodilin (2024) | Rent control effects through the lens of empirical research: An almo… | `10.1016/j.jhe.2024.101983` | `crossref_api` | HTTP 200 |
| `cit-nagin-2013` | T1 | Daniel S. Nagin (2013) | Deterrence in the Twenty-First Century | `10.1086/670398` | `crossref_api` | HTTP 200 |
| `cit-ousey-kubrin-2018` | T1 | Graham C. Ousey, Charis E. Kubrin (2018) | Immigration and Crime: Assessing a Contentious Issue | `10.1146/annurev-criminol-032317-092026` | `crossref_api` | HTTP 200 |
| `cit-petrich-2021` | T1 | Damon M. Petrich, Travis C. Pratt et al. (2021) | Custodial Sanctions and Reoffending: A Meta-Analytic Review | `10.1086/715100` | `crossref_api` | HTTP 200 |
| `cit-poore-nemecek-2018` | T1 | Joseph Poore, Thomas Nemecek (2018) | Reducing food’s environmental impacts through producers and consumer… | `10.1126/science.aaq0216` | `crossref_api` | HTTP 200 |
| `cit-starfield-2005` | T1 | Barbara Starfield, Leiyu Shi et al. (2005) | Contribution of Primary Care to Health Systems and Health | `10.1111/j.1468-0009.2005.00409.x` | `crossref_api` | HTTP 200 |
| `cit-alesina-2015-jie` | T2 | Alberto Alesina, Carlo Favero et al. (2015) | The output effect of fiscal consolidation plans | `10.1016/j.jinteco.2014.11.003` | `crossref_api` | HTTP 200 |
| `cit-basu-2019-jama` | T2 | Sanjay Basu, Seth A. Berkowitz et al. (2019) | Association of Primary Care Physician Supply With Population Mortali… | `10.1001/jamainternmed.2018.7624` | `crossref_api` | HTTP 200 |
| `cit-bell-2013-restat` | T2 | Brian Bell, Francesco Fasani et al. (2013) | Crime and Immigration: Evidence from Large Immigrant Waves | `10.1162/rest_a_00337` | `crossref_api` | HTTP 200 |
| `cit-blanchard-2019-aer` | T2 | Olivier Jean Blanchard (2019) | Public Debt and Low Interest Rates | `10.1257/aer.109.4.1197` | `crossref_api` | HTTP 200 |
| `cit-blanchard-2021-eufiscal` | T2 | Olivier Blanchard, Alvaro Leandro et al. (2021) | Redesigning EU fiscal rules: from rules to standards | `10.1093/epolic/eiab003` | `crossref_api` | HTTP 200 |
| `cit-borjas-2003` | T2 | George J. Borjas (2003) | The Labor Demand Curve is Downward Sloping: Reexamining the Impact o… | `10.1162/003355303322552810` | `crossref_api` | HTTP 200 |
| `cit-bozio-2024-aej` | T2 | Antoine Bozio, Bertrand Garbinti et al. (2024) | Predistribution versus Redistribution: Evidence from France and the … | `10.1257/app.20220023` | `crossref_api` | HTTP 200 |
| `cit-cahuc-2012-rfe` | T2 | Pierre Cahuc, Stéphane Carcillo (2012) | Les conséquences des allègements généraux de cotisations patronales … | `10.3917/rfe.122.0019` | `crossref_api` | HTTP 200 |
| `cit-card-1990` | T2 | David Card (1990) | The Impact of the Mariel Boatlift on the Miami Labor Market | `10.1177/001979399004300205` | `crossref_api` | HTTP 200 |
| `cit-cengiz-2019-qje` | T2 | Doruk Cengiz, Arindrajit Dube et al. (2019) | The Effect of Minimum Wages on Low-Wage Jobs | `10.1093/qje/qjz014` | `crossref_api` | HTTP 200 |
| `cit-chalfin-2017-jel` | T2 | Aaron Chalfin, Justin McCrary (2017) | Criminal Deterrence: A Review of the Literature | `10.1257/jel.20141147` | `crossref_api` | HTTP 200 |
| `cit-chetty-2014-aer` | T2 | Raj Chetty, John N. Friedman et al. (2014) | Measuring the Impacts of Teachers II: Teacher Value-Added and Studen… | `10.1257/aer.104.9.2633` | `crossref_api` | HTTP 200 |
| `cit-chojnicki-2022` | T2 | Xavier Chojnicki, Lionel Ragot et al. (2022) | L’impact budgétaire de trente ans d’immigration en France : une appr… | `10.3917/reco.734.0529` | `crossref_api` | HTTP 200 |
| `cit-clack-2017` | T2 | Christopher T. M. Clack, Staffan A. Qvist et al. (2017) | Evaluation of a proposal for reliable low-cost grid power with 100% … | `10.1073/pnas.1610381114` | `crossref_api` | HTTP 200 |
| `cit-cor-2026` | T2 | Conseil d’orientation des retraites (2026) | Rapport annuel du COR juin 2026 — Évolutions et perspectives des ret… | [link](https://www.cor-retraites.fr/rapports-du-cor/rapport-annuel-cor-juin-2026-evolutions-perspectives-retraites-france) | `http_200_live_check` | HTTP 200 |
| `cit-diamond-2019-aer` | T2 | Rebecca Diamond, Timothy McQuade et al. (2019) | The Effects of Rent Control Expansion on Tenants, Landlords, and Ine… | `10.1257/aer.20181289` | `crossref_api` | HTTP 200 |
| `cit-dustmann-2016` | T2 | Christian Dustmann, Uta Schönberg et al. (2016) | The Impact of Immigration: Why Do Studies Reach Such Different Resul… | `10.1257/jep.30.4.31` | `crossref_api` | HTTP 200 |
| `cit-dustmann-frattini-2014` | T2 | Christian Dustmann, Tommaso Frattini (2014) | The Fiscal Effects of Immigration to the UK | `10.1111/ecoj.12181` | `crossref_api` | HTTP 200 |
| `cit-ec-edp-france` | T2 | European Commission (2026) | Excessive Deficit Procedure — France | [link](https://economy-finance.ec.europa.eu/economic-governance-framework/stability-and-growth-pact/corrective-arm-excessive-deficit-procedure/excessive-deficit-procedures-overview/france_en) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-crime` | T2 | Eurostat (2026) | Crime statistics | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Crime_statistics) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-gov-fin` | T2 | Eurostat (2026) | Government finance statistics | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Government_finance_statistics) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-health` | T2 | Eurostat (2026) | Healthcare expenditure statistics — overview | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Healthcare_expenditure_statistics_-_overview) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-housing-living` | T2 | Eurostat (2026) | Living conditions in Europe — housing | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Living_conditions_in_Europe_-_housing) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-housing-prices` | T2 | Eurostat (2026) | Housing price statistics — house price index | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Housing_price_statistics_-_house_price_index) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-nuclear` | T2 | Eurostat (2026) | Nuclear energy statistics | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Nuclear_energy_statistics) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-pensions` | T2 | Eurostat (2026) | Social protection statistics — pension expenditure and pension benef… | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Social_protection_statistics_-_pension_expenditure_and_pension_beneficiaries) | `http_200_live_check` | HTTP 200 |
| `cit-eurostat-renewables` | T2 | Eurostat (2026) | Renewable energy statistics | [link](https://ec.europa.eu/eurostat/statistics-explained/index.php?title=Renewable_energy_statistics) | `http_200_live_check` | HTTP 200 |
| `cit-fontagne-2027-eer` | T2 | Lionel Fontagné, Yoto V. Yotov (2027) | Reassessing the benefits of European integration and the European Un… | `10.1016/j.euroecorev.2026.105501` | `crossref_api` | HTTP 200 |
| `cit-guvenen-2023-qje` | T2 | Fatih Guvenen, Gueorgui Kambourov et al. (2023) | Use It or Lose It: Efficiency and Redistributional Effects of Wealth… | `10.1093/qje/qjac047` | `crossref_api` | HTTP 200 |
| `cit-hcc-2025` | T2 | Haut Conseil pour le climat (2025) | Rapport annuel 2025 — Relancer l’action climatique face à l’aggravat… | [link](https://www.hautconseilclimat.fr/publications/rapport-annuel-2025-relancer-laction-climatique-face-a-laggravation-des-impacts-et-a-laffaiblissement-du-pilotage/) | `http_200_live_check` | HTTP 200 |
| `cit-hcc-food-2024` | T2 | Haut Conseil pour le climat (2024) | Accélérer la transition climatique avec un système alimentaire bas c… | [link](https://www.hautconseilclimat.fr/publications/accelerer-la-transition-climatique-avec-un-systeme-alimentaire-bas-carbone-resilient-et-juste/) | `http_200_live_check` | HTTP 200 |
| `cit-herndon-2014-cje` | T2 | Thomas Herndon, Michael Ash et al. (2014) | Does high public debt consistently stifle economic growth? A critiqu… | `10.1093/cje/bet075` | `crossref_api` | HTTP 200 |
| `cit-insee-depenses-recettes` | T2 | INSEE (2026) | Dépenses et recettes publiques | [link](https://www.insee.fr/fr/statistiques/2381414) | `http_200_live_check` | HTTP 200 |
| `cit-insee-dette-maastricht` | T2 | INSEE (2026) | Dette des administrations publiques au sens de Maastricht par sous-s… | [link](https://www.insee.fr/fr/statistiques/2830192) | `http_200_live_check` | HTTP 200 |
| `cit-insee-immigres` | T2 | INSEE (2026) | L’essentiel sur… les immigrés et les étrangers | [link](https://www.insee.fr/fr/statistiques/3633212) | `http_200_live_check` | HTTP 200 |
| `cit-insee-naissances` | T2 | INSEE (2026) | Naissances et taux de natalité | [link](https://www.insee.fr/fr/statistiques/2381380) | `http_200_live_check` | HTTP 200 |
| `cit-insee-po-pib` | T2 | INSEE (2026) | Taux de prélèvements obligatoires rapportés au produit intérieur bru… | [link](https://www.insee.fr/fr/statistiques/2381412) | `http_200_live_check` | HTTP 200 |
| `cit-insee-pouvoir-achat` | T2 | INSEE (2026) | Revenu disponible brut et pouvoir d’achat | [link](https://www.insee.fr/fr/statistiques/2830244) | `http_200_live_check` | HTTP 200 |
| `cit-insee-smic` | T2 | INSEE (2026) | Salaire minimum interprofessionnel de croissance (Smic) | [link](https://www.insee.fr/fr/statistiques/1375188) | `http_200_live_check` | HTTP 200 |
| `cit-intveld-2019-jpm` | T2 | Jan in ’t Veld (2019) | The economic benefits of the EU Single Market in goods and services | `10.1016/j.jpolmod.2019.06.004` | `crossref_api` | HTTP 200 |
| `cit-ipp-capital-2023` | T2 | Laurent Bach, Antoine Bozio et al. (2023) | Évaluation des réformes de la fiscalité du capital — Effets sur la c… | [link](https://shs.hal.science/halshs-04439415v1) | `http_200_live_check` | HTTP 200 |
| `cit-ipp-note92-2023` | T2 | Laurent Bach, Antoine Bozio et al. (2023) | Quels impôts les milliardaires paient-ils ? | [link](https://shs.hal.science/halshs-04164899v1) | `http_200_live_check` | HTTP 200 |
| `cit-jacobson-2015` | T2 | Mark Z. Jacobson, Mark A. Delucchi et al. (2015) | Low-cost solution to the grid reliability problem with 100% penetrat… | `10.1073/pnas.1510028112` | `crossref_api` | HTTP 200 |
| `cit-jakobsen-2020-qje` | T2 | Katrine Jakobsen, Kristian Jakobsen et al. (2020) | Wealth Taxation and Wealth Accumulation: Theory and Evidence From De… | `10.1093/qje/qjz032` | `crossref_api` | HTTP 200 |
| `cit-kleven-2020-jep` | T2 | Henrik Kleven, Camille Landais et al. (2020) | Taxation and Migration: Evidence and Policy Implications | `10.1257/jep.34.2.119` | `crossref_api` | HTTP 200 |
| `cit-kramarz-2001-jpube` | T2 | Francis Kramarz, Thomas Philippon (2001) | The impact of differential payroll tax subsidies on minimum wage emp… | `10.1016/s0047-2727(00)00137-7` | `crossref_api` | HTTP 200 |
| `cit-krueger-1999-qje` | T2 | Alan B. Krueger (1999) | Experimental Estimates of Education Production Functions | `10.1162/003355399556052` | `crossref_api` | HTTP 200 |
| `cit-lemener-2017-rfs` | T2 | Marielle Le Mener, Denis Meuret et al. (2017) | L’accroissement de l’effet de l’origine sociale sur la performance s… | `10.3917/rfs.582.0207` | `crossref_api` | HTTP 200 |
| `cit-malgouyres-2018` | T2 | Clément Malgouyres, Thierry Mayer (2018) | Exports and labor costs: evidence from a French policy | `10.1007/s10290-018-0320-x` | `crossref_api` | HTTP 200 |
| `cit-mayer-2019-ep` | T2 | Thierry Mayer, Vincent Vicard et al. (2019) | The cost of non-Europe, revisited | `10.1093/epolic/eiz002` | `crossref_api` | HTTP 200 |
| `cit-peri-2016` | T2 | Giovanni Peri (2016) | Immigrants, Productivity, and Labor Markets | `10.1257/jep.30.4.3` | `crossref_api` | HTTP 200 |
| `cit-piketty-2014-aej` | T2 | Thomas Piketty, Emmanuel Saez et al. (2014) | Optimal Taxation of Top Labor Incomes: A Tale of Three Elasticities | `10.1257/pol.6.1.230` | `crossref_api` | HTTP 200 |
| `cit-ramey-2019-jep` | T2 | Valerie A. Ramey (2019) | Ten Years After the Financial Crisis: What Have We Learned from the … | `10.1257/jep.33.2.89` | `crossref_api` | HTTP 200 |
| `cit-rte-fe2050` | T2 | RTE (2022) | Futurs énergétiques 2050 : les chemins vers la neutralité carbone à … | [link](https://www.rte-france.com/donnees-publications/etudes-prospectives/futurs-energetique-2050) | `http_200_live_check` | HTTP 200 |
| `cit-saez-zucman-2019` | T2 | Emmanuel Saez, Gabriel Zucman (2019) | Progressive Wealth Taxation | `10.1353/eca.2019.0017` | `crossref_api` | HTTP 200 |
| `cit-sepulveda-2018` | T2 | Nestor A. Sepulveda, Jesse D. Jenkins et al. (2018) | The Role of Firm Low-Carbon Electricity Resources in Deep Decarboniz… | `10.1016/j.joule.2018.08.006` | `crossref_api` | HTTP 200 |
| `cit-springmann-2018` | T2 | Marco Springmann, Michael Clark et al. (2018) | Options for keeping the food system within environmental limits | `10.1038/s41586-018-0594-0` | `crossref_api` | HTTP 200 |
| `cit-blanchard-leigh-2013` | T3 | Olivier Blanchard, Daniel Leigh (2013) | Growth Forecast Errors and Fiscal Multipliers | `10.5089/9781475576443.001` | `crossref_api` | HTTP 200 |
| `cit-bozio-2025-nber` | T3 | Antoine Bozio, Maxime Tô et al. (2025) | Pension Reforms and Inequalities in France | `10.3386/w34576` | `crossref_api` | HTTP 200 |
| `cit-nickow-2020-nber` | T3 | Andre Nickow, Philip Oreopoulos et al. (2020) | The Impressive Effects of Tutoring on PreK-12 Learning: A Systematic… | `10.3386/w27476` | `crossref_api` | HTTP 200 |
| `cit-oecd-education-2024` | T3 | OECD (2024) | Education at a Glance 2024 | `10.1787/c00cad36-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-health-2025` | T3 | OECD (2025) | Health at a Glance 2025 | `10.1787/8f9e3f98-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-migration-2021` | T3 | OECD (2021) | International Migration Outlook 2021 | `10.1787/29f23e9d-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-migration-2024` | T3 | OECD (2024) | International Migration Outlook 2024 | `10.1787/50b0353e-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-pensions-2025` | T3 | OECD (2025) | Pensions at a Glance 2025 | `10.1787/e40274c1-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-pisa-2022` | T3 | OECD (2023) | PISA 2022 Results (Volume I): The State of Learning and Equity in Ed… | `10.1787/53f23881-en` | `crossref_api` | HTTP 200 |
| `cit-oecd-taxing-wages-2024` | T3 | OECD (2024) | Taxing Wages 2024 | `10.1787/dbcbac85-en` | `crossref_api` | HTTP 200 |
| `cit-reinhart-rogoff-2010` | T3 | Carmen M. Reinhart, Kenneth S. Rogoff (2010) | Growth in a Time of Debt | `10.3386/w15639` | `crossref_api` | HTTP 200 |
| `cit-ifrap-retraite-ue` | T4 | Fondation iFRAP (2025) | Retraites : l’Europe indexe de plus en plus l’âge de départ sur l’es… | [link](https://www.ifrap.org/retraite/retraites-leurope-indexe-de-plus-en-plus-lage-de-depart-sur-lesperance-de-vie) | `http_200_live_check` | HTTP 200 |
| `cit-montaigne-regle-budg` | T4 | Institut Montaigne (2024) | Une règle budgétaire constitutionnelle : pourquoi pas finalement, ma… | [link](https://www.institutmontaigne.org/expressions/une-regle-budgetaire-constitutionnelle-pourquoi-pas-finalement-mais-pas-nimporte-laquelle) | `http_200_live_check` | HTTP 200 |
| `cit-rousseau-dette-bce` | T4 | Institut Rousseau (2021) | Annuler les dettes publiques détenues par la BCE : pourquoi les obje… | [link](https://institut-rousseau.fr/publications/annuler-les-dettes-publiques-detenues-par-la-bce-pourquoi-les-objections-ne-tiennent-pas) | `http_200_live_check` | HTTP 200 |
