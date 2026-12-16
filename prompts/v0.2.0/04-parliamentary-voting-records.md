# Session 4 — Live Parliamentary & EU Voting Records Ingestion and Consistency Checks

**Wave:** Wave 1 (Parallel — Safe alongside Sessions 1, 2, 3, 5, 6)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md) (Contract B)

---

## 1. Mission & Context

Turn `pipeline/src/french_elections/ingestion/parliament.py` from tested library scaffolding into **real, live-verified "Stated Program vs. Parliamentary/EU Voting Record" consistency data (`D15`, `D24`)**:
- Currently `data/processed/claims.json` has only `2` `parliamentary_record` claims and there is **no materialized `VoteRecord` / `ConsistencyCheckResult` dataset** powering candidate dossiers.
- Among the **12 declared active 2027 contenders**, **8** hold sitting or recent legislative mandates mapped in `data/raw/parliamentary_ids.json`:
  - **Sitting Assemblée nationale (17e législature):** `lepen` (`PA720614`), `attal` (`PA722190`)
  - **Former Assemblée nationale (15e–16e législature):** `melenchon` (`PA2150`), `roussel` (`PA720692`), `philippe` (`PA345619`), `dupont-aignan` (`PA1206`)
  - **Sitting / Former Sénat:** `retailleau` (`retailleau_bruno04033b`, sitting), `melenchon` (`melenchon_jean_luc86039k`, former)
  - **Sitting / Former European Parliament:** `glucksmann` (`197694`, sitting EP10), `lepen` (`28210`, former MEP), `melenchon` (`96742`, former MEP)
  - *(No legislative mandate: `lisnard`, `zemmour`, `villepin`, `riner` — must NOT be fabricated; omitted or flagged `no_vote_record`.)*

Your mission is to:
1. Ingest real, verifiable roll-call votes from official French & EU open-data endpoints (`data/raw/source_registry.json`: Assemblée nationale `Scrutins.json.zip` / Datan / NosDéputés, Sénat open data / `senat.fr`, European Parliament `howtheyvote.eu` / EP Open Data API v2).
2. Fix any live-API parsing or pagination quirks encountered in `pipeline/src/french_elections/ingestion/parliament.py`, backing every fix with offline regression tests in `pipeline/tests/test_ingestion.py`.
3. Map key flagship roll-call votes across the 8 `PolicyDomain`s (with accurate `bill_polarity` `+1.0` / `-1.0` so motions of rejection or hostile amendments are NEVER inverted!) against each candidate’s documented `core_15` stated stances (`data/seeds/candidate_stances_seed.json`), and run `compare_program_vs_votes()`.
4. Emit **`data/processed/parliamentary_consistency.json`** strictly conforming to **Contract B** in [`prompts/v0.2.0/README.md`](./README.md) so Session 5’s `ParliamentaryRecordPanel.tsx` hydrates live alignment ratios, supporting votes, and discrepancy scrutin links cleanly in Wave 2.
5. Extract **`8–12` high-salience `parliamentary_record` candidate claims** (major documented vote-vs-program consistencies or discrepancies with live HTTP 200 official scrutin URLs + Wayback snapshots + candidate-masked neutral propositions) into **`data/raw/parliamentary_claims_seed.json`** for inclusion in Wave 2 / Batch 003.

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `pipeline/src/french_elections/ingestion/parliament.py`
  - `pipeline/tests/test_ingestion.py`
  - `data/processed/parliamentary_consistency.json` (**NEW**, must conform to Contract B)
  - `data/raw/parliamentary_claims_seed.json` (**NEW**)
  - `docs/v0.2.0-parliamentary-records.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** edit any other file in `pipeline/src/` or `pipeline/tests/` (Session 1 owns `polls.py`, `blinding.py`, `audits.py`, `config.py`).
  - Do **NOT** edit `data/processed/claims.json`, `data/seeds/`, `web/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `git add` or `git commit`.
- **Isolated Tool Caches:** Always pass isolated cache dirs so parallel Session 1 runs never collide:
  - `cd pipeline && uv run pytest -o cache_dir=/tmp/pytest-fe-s4 tests/test_ingestion.py -q`
  - `cd pipeline && uv run ruff check --cache-dir /tmp/ruff-fe-s4 src/french_elections/ingestion/parliament.py tests/test_ingestion.py`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="S4: Live Parliamentary Voting Records & Consistency")` and spawn **4 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`an-votes-ingestor`** (`workspace: "share"` for any `parliament.py` AN parser fixes; outputs raw normalized votes to `/tmp/fe-s4-an.json`):
   - Fetches real Assemblée nationale 17e (and 16e archival where relevant) roll-call votes via `Scrutins.json.zip` / Datan / NosDéputés for `lepen` (`PA720614`), `attal` (`PA722190`), `roussel` (`PA720692`), `dupont-aignan` (`PA1206`), `melenchon` (`PA2150`), and `philippe` (`PA345619`).
   - Curates high-salience flagship votes across the 8 `PolicyDomain`s with verified `bill_polarity` (`+1.0` / `-1.0`), official `assemblee-nationale.fr` scrutin URLs (HTTP 200 verified), and clean domain tags.
2. **`senat-votes-ingestor`** (`workspace: "share"` for any Sénat parser fixes; outputs `/tmp/fe-s4-senat.json`):
   - Fetches real Sénat public scrutin records for sitting senator `retailleau` (`retailleau_bruno04033b`) (and historical `melenchon` if available via `senat.fr` scrutin archives), verifying exact vote position, `bill_polarity`, and live HTTP 200 scrutin URLs.
3. **`ep-votes-ingestor`** (`workspace: "share"` for any EP parser fixes; outputs `/tmp/fe-s4-ep.json`):
   - Fetches real European Parliament EP9/EP10 roll-call votes via `howtheyvote.eu` / EP Open Data API v2 for sitting MEP `glucksmann` (`197694`) and former MEPs `lepen` (`28210`) / `melenchon` (`96742`), verifying `bill_polarity` and live HTTP 200 URLs.
4. **`consistency-verifier`** (`workspace: "inherit"`, runs after workers 1–3 report back):
   - Integrates any parser fixes cleanly into `pipeline/src/french_elections/ingestion/parliament.py` and adds offline unit/regression tests to `pipeline/tests/test_ingestion.py`.
   - Runs `compare_program_vs_votes()` per candidate × domain against documented stances in `data/seeds/candidate_stances_seed.json` to emit `data/processed/parliamentary_consistency.json` (strictly matching Contract B).
   - Audits every `source_url` (100% live HTTP 200), checks `0` French micro-typography issues via `check_french_typography()`, builds `data/raw/parliamentary_claims_seed.json` (`8–12` balanced `parliamentary_record` claims with `0` blind identity leaks in `neutral_proposition`), runs isolated `pytest` + `ruff`, and writes `docs/v0.2.0-parliamentary-records.md`.

Every worker brief MUST require zero fabricated votes/URLs, explicit verification of `bill_polarity` on every bill (especially motions of rejection, censures, and opposition amendments), and clear documentation summaries.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `data/processed/parliamentary_consistency.json` created matching **Contract B** verbatim, covering all sitting/recent parliamentarians (`lepen`, `attal`, `retailleau`, `glucksmann`, `roussel`, `melenchon`, `dupont-aignan`, `philippe`) with real, HTTP-200-verified scrutin URLs and accurately verified `bill_polarity`.
- [ ] `data/raw/parliamentary_claims_seed.json` contains `8–12` balanced, verifiable `parliamentary_record` claims (`0` identity leaks in `neutral_proposition`, `0` FR typography issues, live HTTP 200 URLs).
- [ ] Any live-API fixes in `pipeline/src/french_elections/ingestion/parliament.py` covered by deterministic offline tests in `pipeline/tests/test_ingestion.py`; isolated `pytest` & `ruff` pass with 0 errors.
- [ ] Full methodology, chamber coverage table, discrepancy audit, and API notes documented in `docs/v0.2.0-parliamentary-records.md`.
- [ ] Zero edits outside owned paths; zero `git commit` calls.
