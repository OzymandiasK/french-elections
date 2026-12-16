# Phase 1 — Initial Symmetric 2027 Campaign Claims Seed Batch (8×4)

**Project:** France 2027 — Bas les masques (`french-elections`)  
**As-of Date:** 2026-12-15  
**Dataset Artifact:** [`data/raw/initial_claims_seed.json`](../data/raw/initial_claims_seed.json)  
**Methodology & Decision References:** [`methodology.md`](methodology.md) (§2, §4), [`decisions.md`](decisions.md) (`D06`, `D11`, `D12`, `D15`, `D16`, `D34`)  
**Pipeline Modules Validated Against:** [`schemas.py`](../pipeline/src/french_elections/schemas.py), [`blinding.py`](../pipeline/src/french_elections/blinding.py), [`typography.py`](../pipeline/src/french_elections/typography.py), [`audits.py`](../pipeline/src/french_elections/audits.py)

---

## 1. Executive Summary

This document records the construction, provenance audit, symmetry balance, and automated validation of the initial **32-claim Stage-1 seed batch** ([`initial_claims_seed.json`](../data/raw/initial_claims_seed.json)) ready to enter `fe-pipeline blind prepare` and `french_elections.blinding.create_blind_batch()` for local **Gemini AI Ultra × Claude Max x5** blinded adversarial verification (`D12`, `D13`, `D34`).

| Gate / Metric | Target | Verified Result | Status |
|---|---|---|---|
| Total verifiable claims (`ClaimType` 1–3, `0` normative) | 32 | **32** (`12` empirical, `10` causal, `10` fiscal/legal) | PASS |
| Active polling contenders covered ([`candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json)) | 8 (left-to-right) | **8** (`4` claims each; per-candidate symmetry = `1.0000`) | PASS |
| Core `PolicyDomain` coverage (`D11`) | All 8 domains | **8** (`4` claims each; per-domain symmetry = `1.0000`) | PASS |
| Verbatim substring match in live fetched HTML (word-for-word, NNBSP/guillemet-normalized) | 32 / 32 | **32 / 32** (100.0%) | PASS |
| Live URL HTTP `200 OK` check (`2026-12-15`) | 100% | **30 / 30** unique URLs covering **32 / 32** claims (100.0%) | PASS |
| `assert_no_identity_leak()` on all `BlindProposition`s | 0 leaks | **32 / 32 passed** (`0` leaks, incl. extra slogan lexicon) | PASS |
| Full serialized `BlindBatchEnvelope` JSON leak scan | 0 leaks | **`0` leaked tokens** | PASS |
| `check_french_typography()` on all `neutral_proposition.fr` & `verbatim_quote_fr` | 0 issues | **64 / 64 FR fields clean** (`0` micro-typography issues) | PASS |
| `fe-pipeline validate-all` full corpus gate | Exit 0 | **Exit 0** (`9 passed, 0 warnings, 0 failed`) | PASS |
| `fe-pipeline blind prepare` CLI end-to-end smoke test | Exit 0 | **Exit 0** (`32` blinded propositions, `0o600` vault, SHA-256) | PASS |
| JSON syntax validation (`python3 -m json.tool`) | Valid JSON | **Valid JSON** | PASS |

---

## 2. Anti-Cherry-Picking 8×4 Symmetry Matrix (`D11`)

To enforce strict anti-cherry-picking sampling across the full French left-to-right ideological spectrum, the initial Stage-1 batch covers the **top 8 active polling contenders** (exact `SlugStr` IDs from [`candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json)) × **4 distinct `PolicyDomain`s per candidate**, arranged so that:

1. **Exact row symmetry:** Every candidate has **4 verifiable claims** (`min = 4`, `max = 4`, candidate-level Gini = `0.0`, `symmetry_index = 1.0000`).
2. **Exact column symmetry:** Every one of the **8 core `PolicyDomain`s** has **4 verifiable claims** (`min = 4`, `max = 4`, domain-level Gini = `0.0`, `symmetry_index = 1.0000`).
3. **Within-domain ideological balance:** Every single policy domain includes candidates from **both** the left/center-left/center and center-right/right/far-right blocs — preventing domain-level partisan clustering.
4. **Full 64-cell audit transparency:** Running [`audits.py`](../pipeline/src/french_elections/audits.py) `compute_coverage_symmetry()` over the full 8×8 = 64-cell matrix yields `min_claims_per_candidate = 4`, `max_claims_per_candidate = 4`, and `symmetry_index = 0.5000` — the exact theoretical value for a perfectly balanced half-filled 32/64 binary design. Stage-1 Batch 2 will fill the complementary 32 empty `(candidate, domain)` cells to reach `1.0000` across all 64 cells (`8 × 8 = 64` claims).

### Candidate × Policy Domain Incidence Grid

| Candidate (`SlugStr`) | Bloc | `economy_tax` | `budget_debt` | `energy_climate` | `immigration` | `security_justice` | `education` | `health` | `europe_foreign` | **Total** |
|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| Jean-Luc Mélenchon (`melenchon`) | Radical Left | 1 | — | — | 1 | — | — | 1 | 1 | **4** |
| Fabien Roussel (`roussel`) | Left | 1 | — | 1 | — | 1 | 1 | — | — | **4** |
| Raphaël Glucksmann (`glucksmann`) | Center-Left | — | 1 | 1 | — | — | 1 | — | 1 | **4** |
| Gabriel Attal (`attal`) | Center | — | — | — | 1 | 1 | 1 | 1 | — | **4** |
| Édouard Philippe (`philippe`) | Center-Right | 1 | 1 | — | — | — | — | 1 | 1 | **4** |
| David Lisnard (`lisnard`) | Right | 1 | 1 | — | — | 1 | — | 1 | — | **4** |
| Bruno Retailleau (`retailleau`) | Right | — | — | 1 | 1 | 1 | 1 | — | — | **4** |
| Marine Le Pen (`lepen`) | Far Right | — | 1 | 1 | 1 | — | — | — | 1 | **4** |
| **Domain Total** | — | **4** | **4** | **4** | **4** | **4** | **4** | **4** | **4** | **32** |

---

## 3. Claim-Type (`D06`) & Source-Type (`D15`) Breakdown

Every candidate covers **all three verifiable `ClaimType`s** (`empirical_fact`, `causal_policy`, `fiscal_legal_feasibility`, with **zero** `normative_value` statements entering the blinded scoring batch) and mixes **Program / Platform** (`official_program` + `party_platform` = `20` claims, 62.5%) with **Public / Parliamentary** (`public_statement` + `parliamentary_record` = `12` claims, 37.5%) to populate both sides of the `Program vs. Public Statements` lens (`D11`, `D23`).

### Breakdown by Candidate

| Candidate | `empirical_fact` | `causal_policy` | `fiscal_legal_feasibility` | `official_program` | `party_platform` | `public_statement` | `parliamentary_record` | **Total** |
|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `melenchon` | 1 | 2 | 1 | 3 | 0 | 1 | 0 | **4** |
| `roussel` | 1 | 2 | 1 | 2 | 1 | 1 | 0 | **4** |
| `glucksmann` | 1 | 1 | 2 | 1 | 0 | 3 | 0 | **4** |
| `attal` | 2 | 1 | 1 | 3 | 0 | 0 | 1 | **4** |
| `philippe` | 2 | 1 | 1 | 3 | 0 | 1 | 0 | **4** |
| `lisnard` | 2 | 1 | 1 | 0 | 2 | 2 | 0 | **4** |
| `retailleau` | 2 | 1 | 1 | 3 | 0 | 1 | 0 | **4** |
| `lepen` | 1 | 1 | 2 | 2 | 0 | 1 | 1 | **4** |
| **Total** | **12 (37.5%)** | **10 (31.25%)** | **10 (31.25%)** | **17 (53.1%)** | **3 (9.4%)** | **10 (31.25%)** | **2 (6.25%)** | **32** |

### Date Coverage (2025–2026)

- **2025 claims:** `3` (`clm-2025-roussel-03` on `2025-01-21`, `clm-2025-attal-02` on `2025-02-13`, `clm-2025-lepen-03` on `2025-05-16`).
- **2026 claims:** `29` (spanning `2026-06-08` through `2026-12-14`, drawn directly from official 2027 presidential campaign program releases and major 2026 French broadcast/parliamentary press reports).

---

## 4. Complete 32-Claim Catalog

| Claim ID | Candidate | Domain | Claim Type | Source Type | Date | Primary Outlet | Blinded Core Empirical Question (EN summary) |
|---|---|---|---|---|---|---|---|
| `clm-2026-melenchon-01` | `melenchon` | `economy_tax` | `causal_policy` | `public_statement` | `2026-09-23` | Public Sénat | Fuel VAT cuts fail to pass through to pump prices; restaurant VAT cut had zero price effect |
| `clm-2026-melenchon-02` | `melenchon` | `immigration` | `causal_policy` | `official_program` | `2026-11-26` | `melenchon2027.fr` | Replacing CRA detention centers with open housing + legal aid is operationally more effective |
| `clm-2026-melenchon-03` | `melenchon` | `health` | `empirical_fact` | `official_program` | `2026-11-07` | `melenchon2027.fr` | Public hospitals lost 80,000 beds in 25 years; 6M lack a GP; >1/3 live in medical deserts |
| `clm-2026-melenchon-04` | `melenchon` | `europe_foreign` | `fiscal_legal_feasibility` | `official_program` | `2026-11-07` | `melenchon2027.fr` | France can stay in the EU/eurozone while unilaterally setting aside conflicting treaty rules |
| `clm-2026-roussel-01` | `roussel` | `economy_tax` | `empirical_fact` | `public_statement` | `2026-08-26` | `pcf.fr` (speech) | Five-year cumulative inflation hit 20% with stagnant real wages; women earn 22% less than men |
| `clm-2026-roussel-02` | `roussel` | `energy_climate` | `causal_policy` | `official_program` | `2026-11-30` | `fabienroussel2027.fr` | Exiting the EU electricity market + cutting energy VAT would reduce energy bills by 30% |
| `clm-2025-roussel-03` | `roussel` | `security_justice` | `fiscal_legal_feasibility` | `party_platform` | `2025-01-21` | `pcf.fr` | Net recruitment of 60,000 police, gendarmerie, and customs officers + pay raises is feasible |
| `clm-2026-roussel-04` | `roussel` | `education` | `causal_policy` | `official_program` | `2026-11-20` | `fabienroussel2027.fr` | Recruiting 90,000 teachers reduces class sizes, covers absences, and helps struggling pupils |
| `clm-2026-glucksmann-01` | `glucksmann` | `budget_debt` | `fiscal_legal_feasibility` | `public_statement` | `2026-08-24` | Public Sénat (TF1) | Taxing only the top 1% of largest inheritances yields €15B/year to raise net wages |
| `clm-2026-glucksmann-02` | `glucksmann` | `energy_climate` | `causal_policy` | `official_program` | `2026-11-09` | `glucks2027.fr` | €200B public investment over 5 years matches reference climate studies and crowds in private capital |
| `clm-2026-glucksmann-03` | `glucksmann` | `education` | `empirical_fact` | `public_statement` | `2026-08-24` | Public Sénat (TF1) | Per OECD, French schools reproduce inequality most in Europe; primary teachers earn less than in PT/SI |
| `clm-2026-glucksmann-04` | `glucksmann` | `europe_foreign` | `fiscal_legal_feasibility` | `public_statement` | `2026-10-09` | LCP | Permanently seizing frozen Russian sovereign asset principal for Ukraine is legally feasible |
| `clm-2026-attal-01` | `attal` | `immigration` | `fiscal_legal_feasibility` | `official_program` | `2026-09-06` | `attalpresident.fr` | Parliament can enact binding biennial immigration quotas by job, region, and nationality |
| `clm-2025-attal-02` | `attal` | `security_justice` | `empirical_fact` | `parliamentary_record` | `2025-02-13` | LCP (hemicycle) | Minors are 2× overrepresented in assault/battery cases and 4× in drug trafficking |
| `clm-2026-attal-03` | `attal` | `education` | `empirical_fact` | `official_program` | `2026-08-25` | `attalpresident.fr` | French school enrollment is projected to drop by 1.7 million pupils over ten years |
| `clm-2026-attal-04` | `attal` | `health` | `causal_policy` | `official_program` | `2026-11-24` | `attalpresident.fr` | 20,000+ medical assistants, AI triage, and 3,000 junior doctors free 15–20M visits/year |
| `clm-2026-philippe-01` | `philippe` | `economy_tax` | `causal_policy` | `official_program` | `2026-11-18` | `edouardphilippe.fr` | Cutting €50B in production taxes offset by €50B subsidy cuts boosts competitiveness deficit-neutrally |
| `clm-2026-philippe-02` | `philippe` | `budget_debt` | `fiscal_legal_feasibility` | `public_statement` | `2026-11-18` | LCP | Bringing the public deficit below 2.5% of GDP by 2032 without new taxes (~€150B effort) is feasible |
| `clm-2026-philippe-03` | `philippe` | `health` | `empirical_fact` | `official_program` | `2026-11-30` | `edouardphilippe.fr` | French households pay 9.3% of healthcare spending out of pocket vs. 15.5% EU average |
| `clm-2026-philippe-04` | `philippe` | `europe_foreign` | `empirical_fact` | `official_program` | `2026-11-18` | `edouardphilippe.fr` | France targets ~100,000 artillery shells/year vs. Germany's ~700,000 shells/year capacity |
| `clm-2026-lisnard-01` | `lisnard` | `economy_tax` | `empirical_fact` | `public_statement` | `2026-07-03` | `unenouvelleenergie.fr` | Mandatory tax/contribution wedge takes 47% of French labor cost vs. 35% EU average |
| `clm-2026-lisnard-02` | `lisnard` | `budget_debt` | `fiscal_legal_feasibility` | `public_statement` | `2026-12-14` | LCP | Cutting French public spending by €80B in a single year (2028) is fiscally feasible without major slump |
| `clm-2026-lisnard-03` | `lisnard` | `security_justice` | `empirical_fact` | `party_platform` | `2026-07-22` | `unenouvelleenergie.fr` | Since 2017, assault/battery rose 51%, homicides 16%, and attempted homicides 90% |
| `clm-2026-lisnard-04` | `lisnard` | `health` | `causal_policy` | `party_platform` | `2026-07-22` | `unenouvelleenergie.fr` | Differentiated reimbursement rates + direct paramedical access ease medical deserts without quotas |
| `clm-2026-retailleau-01` | `retailleau` | `energy_climate` | `causal_policy` | `official_program` | `2026-09-22` | `avecretailleau.fr` | 80-year nuclear lifetimes lower power costs; EPR2 full cost beats subsidized intermittent renewables |
| `clm-2026-retailleau-02` | `retailleau` | `immigration` | `empirical_fact` | `public_statement` | `2026-06-08` | Public Sénat | Apprehensions of irregular migrants jumped 30% in 2024–2025 while deportation execution lagged |
| `clm-2026-retailleau-03` | `retailleau` | `security_justice` | `fiscal_legal_feasibility` | `official_program` | `2026-09-24` | `avecretailleau.fr` | Mandatory minimums, juvenile discount reform, and dangerous-alien detention require constitutional amendment |
| `clm-2026-retailleau-04` | `retailleau` | `education` | `empirical_fact` | `official_program` | `2026-09-24` | `avecretailleau.fr` | Over 10 years France lost 44 PISA reading points and 38 math points (~2 school years) |
| `clm-2026-lepen-01` | `lepen` | `budget_debt` | `fiscal_legal_feasibility` | `public_statement` | `2026-10-06` | Public Sénat | Abolishing nearly all state agencies/operators yields €3.4B in budget savings in 2027 |
| `clm-2026-lepen-02` | `lepen` | `energy_climate` | `causal_policy` | `official_program` | `2026-10-14` | `marinelepen.com` | Setting domestic power tariffs from nuclear/hydro fleet + negotiating exports restores competitiveness |
| `clm-2025-lepen-03` | `lepen` | `immigration` | `fiscal_legal_feasibility` | `parliamentary_record` | `2025-05-16` | Public Sénat (PPL) | An Art. 11 referendum "constitutional shield" legally lets French judges override EU/treaty rules |
| `clm-2026-lepen-04` | `lepen` | `europe_foreign` | `empirical_fact` | `official_program` | `2026-10-14` | `marinelepen.com` | Since 2017 France's gross EU budget contribution rose 40% and net contribution nearly doubled to ~€10B |

---

## 5. Live URL Verification Log (2026-12-15)

All **30 unique source URLs** (spanning 11 authoritative campaign, party, and parliamentary broadcast domains, covering all **32 claims**) were live-checked via HTTP GET on **2026-12-15**, and every single `verbatim_quote_fr` string was programmatically verified to exist as an **exact contiguous substring** in the fetched live HTML text (`32 / 32 = 100.0%`).

| # | HTTP Status | Latency | Claim ID(s) | Live Verified URL |
|---|:---:|---:|---|---|
| 1 | `200 OK` | 2625 ms | `clm-2026-attal-01` | <https://attalpresident.fr/programme/mesures/quotas-migratoires-revises> |
| 2 | `200 OK` | 1969 ms | `clm-2026-attal-04` | <https://attalpresident.fr/programme/mesures/reponse-medicale-48-heures> |
| 3 | `200 OK` | 1910 ms | `clm-2026-attal-03` | <https://attalpresident.fr/programme/mesures/vingt-eleves-par-classe> |
| 4 | `200 OK` | 1244 ms | `clm-2026-glucksmann-02` | <https://glucks2027.fr/revolution-ecologique/200-milliards/> |
| 5 | `200 OK` | 1871 ms | `clm-2025-attal-02` | <https://lcp.fr/actualites/delinquance-des-mineurs-la-proposition-de-loi-de-gabriel-attal-pour-restaurer-l-autorite> |
| 6 | `200 OK` | 2377 ms | `clm-2026-glucksmann-04` | <https://lcp.fr/actualites/glucksmann-faure-royal-maurel-guedj-quelles-differences-entre-les-candidats-a-la> |
| 7 | `200 OK` | 1806 ms | `clm-2026-philippe-02` | <https://lcp.fr/actualites/presidentielle-2027-edouard-philippe-promet-des-reformes-radicales-pour-relancer-sa> |
| 8 | `200 OK` | 970 ms | `clm-2026-lisnard-02` | <https://lcp.fr/actualites/presidentielle-2027-retraites-immigration-sante-que-propose-david-lisnard-446793> |
| 9 | `200 OK` | 953 ms | `clm-2026-melenchon-03` | <https://melenchon2027.fr/programme/livre/le-gout-du-futur-aux-nouvelles-frontieres-de-l-humanite/chapitre4/> |
| 10 | `200 OK` | 922 ms | `clm-2026-melenchon-04` | <https://melenchon2027.fr/programme/livre/un-monde-ordonne/chapitre1/> |
| 11 | `200 OK` | 1208 ms | `clm-2026-melenchon-02` | <https://melenchon2027.fr/programme/livre/un-monde-ordonne/chapitre3/> |
| 12 | `200 OK` | 1525 ms | `clm-2026-retailleau-03` | <https://www.avecretailleau.fr/projet/mesure/inscrire-le-droit-a-la-securite-dans-la-constitution> |
| 13 | `200 OK` | 1557 ms | `clm-2026-retailleau-04` | <https://www.avecretailleau.fr/projet/theme/education> |
| 14 | `200 OK` | 1131 ms | `clm-2026-retailleau-01` | <https://www.avecretailleau.fr/projet/theme/electricite> |
| 15 | `200 OK` | 1041 ms | `clm-2026-philippe-04` | <https://www.edouardphilippe.fr/programme/defense> |
| 16 | `200 OK` | 1066 ms | `clm-2026-philippe-01` | <https://www.edouardphilippe.fr/programme/entreprises> |
| 17 | `200 OK` | 1085 ms | `clm-2026-philippe-03` | <https://www.edouardphilippe.fr/programme/sante> |
| 18 | `200 OK` | 1421 ms | `clm-2026-roussel-02` | <https://www.fabienroussel2027.fr/pages/1rwsiNi7SAI0XvTGq0MO4N/nos-propositions> |
| 19 | `200 OK` | 1013 ms | `clm-2026-roussel-04` | <https://www.fabienroussel2027.fr/pages/1zNkJbvz1Oj3QOxqkUzTkJ/recrutement-de-90-000-enseignantes-et-enseignants> |
| 20 | `200 OK` | 1449 ms | `clm-2026-lepen-02`, `clm-2026-lepen-04` | <https://www.marinelepen.com/actualites/deplacement-a-bruxelles-pour-une-renaissance-europeenne> |
| 21 | `200 OK` | 1411 ms | `clm-2025-roussel-03` | <https://www.pcf.fr/posts/3HQUMvhJ76Oe14YtyVHzsf/au-ministere-de-l-interieur-pour-porter-la-voix-des-elus-locaux> |
| 22 | `200 OK` | 1320 ms | `clm-2026-roussel-01` | <https://www.pcf.fr/posts/6yYM3u5UWiybJfZiAu4NUz/universite-d-ete-2026-discours-de-fabien-roussel> |
| 23 | `200 OK` | 2012 ms | `clm-2026-lepen-01` | <https://www.publicsenat.fr/actualites/politique/140-milliards-deuros-deconomies-dici-2032-leffort-radical-propose-par-marine-le-pen-pour-redresser-les-f> |
| 24 | `200 OK` | 2276 ms | `clm-2026-retailleau-02` | <https://www.publicsenat.fr/actualites/politique/deboutes-du-droit-dasile-bruno-retailleau-met-la-pression-sur-renaissance-et-horizons-dans-lapplication-du-futur-cadre-migratoire-europeen> |
| 25 | `200 OK` | 2209 ms | `clm-2026-glucksmann-01`, `clm-2026-glucksmann-03` | <https://www.publicsenat.fr/actualites/politique/fiscalite-ecole-immigration-ce-que-propose-raphael-glucksmann> |
| 26 | `200 OK` | 2096 ms | `clm-2025-lepen-03` | <https://www.publicsenat.fr/actualites/politique/immigration-comment-une-proposition-de-loi-des-senateurs-ps-tente-de-dejouer-les-plans-de-marine-le-pen> |
| 27 | `200 OK` | 2238 ms | `clm-2026-melenchon-01` | <https://www.publicsenat.fr/actualites/politique/jean-luc-melenchon-denonce-un-gouvernement-depasse-face-a-la-flambee-des-prix-des-carburants> |
| 28 | `200 OK` | 2373 ms | `clm-2026-lisnard-04` | <https://www.unenouvelleenergie.fr/notre-programme/sante/> |
| 29 | `200 OK` | 2157 ms | `clm-2026-lisnard-03` | <https://www.unenouvelleenergie.fr/notre-programme/securite/> |
| 30 | `200 OK` | 1668 ms | `clm-2026-lisnard-01` | <https://www.unenouvelleenergie.fr/questions/david-lisnard-veut-il-baisser-les-impots/> |

> **Archive Snapshot Note (`D16`):** All `archive_url` fields are initialized to `null` in Stage 1 and should be populated with Wayback Machine (`web.archive.org`) permalinks during the Stage-2 citation & archiving ingestion pass.

---

## 6. Programmatic Blinding, Typography & CLI Validation Results

All programmatic checks were executed inside [`pipeline/`](../pipeline/) via `uv run python` and `uv run fe-pipeline` on `2026-12-15`:

1. **Identity-Leak Isolation (`assert_no_identity_leak`):**
   - Checked all **32 / 32** `BlindProposition` objects (`.neutral_proposition.fr` and `.neutral_proposition.en`) against `DEFAULT_IDENTITY_TOKENS` **plus** extended dynamic tokens (`melenchon`, `glucksmann`, `roussel`, `philippe`, `attal`, `lisnard`, `retailleau`, `lepen`, `Nouvelle Énergie`, `NE`, `Nouvelle France`, `Avec Édouard`, `Ordre et Progrès`, `Croire en nous`, `Prenons un temps d'avance`, `Pour le peuple et par le peuple`, `La Renaissance`, `Révolution écologique`, `Place publique`, `PP`, `HOR`, `RE`).
   - Result: **32 / 32 passed, `0` leaks**.
2. **Blinded Envelope Creation & Full-JSON Leak Scan (`create_blind_batch`):**
   - Executed `create_blind_batch(..., batch_id="phase1-seed-batch-001", shuffle_seed=2027)` into an isolated temporary directory.
   - Verified `32` candidate-masked `BlindProposition` entries, private vault permissions `0o600`, deterministic SHA-256 checksum, and ran `find_identity_leaks()` over the **entire serialized `BlindBatchEnvelope` JSON string**: **`0` leaked tokens (`[]`)**.
3. **French Micro-Typography Gate (`check_french_typography`):**
   - Scanned all **32 / 32** `neutral_proposition.fr` **and** **32 / 32** `verbatim_quote_fr` strings (`64 / 64` French fields total) for Imprimerie nationale narrow no-break spaces (`\u202F`) before `:`, `;`, `!`, `?`, `%`, French guillemets (`«\u202F…\u202F»`), thousands grouping, and French decimal commas (`verbatim_quote_fr` preserves verbatim wording and numbers identically to the live source while applying `format_french_typography()` punctuation/guillemet spacing to match `ingestion/manifestos.py:ingest_raw_claim()`).
   - Result: **64 / 64 clean, `0` issues** (strict `fe-pipeline validate-all` French Micro-Typography gate PASS).
4. **Schema Validation (`Claim` & `BlindProposition`):**
   - All 32 records validate cleanly against strict Pydantic v2 models (`extra="forbid"`), verified `SlugStr` candidate IDs present in [`candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json), valid `PolicyDomain` / `ClaimSourceType` / `ClaimType` enums, and 2025–2026 ISO dates.
5. **CLI, `validate-all` & JSON Gate (`fe-pipeline` + `pytest` + `json.tool`):**
   - `python3 -m json.tool data/raw/initial_claims_seed.json > /dev/null` → **exit 0**.
   - `uv run fe-pipeline validate-all` → **exit 0** (`9 passed, 0 warnings, 0 failed, 0 skipped`).
   - `uv run pytest tests/test_cli.py -k test_validate_all_real_data_tree_passes` → **PASSED**.
   - `uv run fe-pipeline blind prepare ../data/raw/initial_claims_seed.json --batch-id phase1-seed-001 --out-envelope ... --vault ... --shuffle-seed 2027 --prompts-dir ...` → **exit 0**, emitting `32` blinded propositions (`0` identity leaks), `0o600` private vault, and ready-to-paste Steelman & Critique prompts.

---

## 7. Next Steps — Running Stage 2 & Stage 3 Blinded Evaluation (`D34`)

To prepare a local blinded Gemini AI Ultra × Claude Max x5 handoff batch from this seed file (keeping all blind envelopes, prompts, and the `0600` relink vault inside gitignored `data/blind/`):

```bash
cd pipeline
uv run fe-pipeline blind prepare ../data/raw/initial_claims_seed.json \
  --batch-id batch-2026-12-15-001 \
  --out-envelope ../data/blind/batch_001_envelope.json \
  --vault ../data/blind/relink_vault.json \
  --shuffle-seed 2027 \
  --prompts-dir ../data/blind/prompts
```

1. **Stage 2 (Citation Gate):** Retrieve and verify Tier 1–3 institutional/peer-reviewed citations (INSEE, Eurostat, OECD, DREES, SSMSI, RTE, Cour des comptes, Conseil constitutionnel, OpenAlex/Crossref) and populate Wayback Machine `archive_url` snapshots (`D14`, `D16`).
2. **Stage 3 (Adversarial Blind Passes):** Run Pass A (Steelman) and Pass B (Critique), followed by independent blinded 2D scoring across **Gemini AI Ultra** and **Claude Max x5** (`D12`, `D34`).
3. **Stage 4–5 (Reconciliation & Relink):** Trigger escalated reconciliation whenever $|\Delta S| > 15$ or consensus tiers disagree, then re-attach candidate identities post-lock via `fe-pipeline blind relink`.
