# Session 1 — Epistemology, Eligibility Fix, Calibration Benchmark v2 & Consensus Rubric Tightening

**Wave:** Wave 1 (Parallel — Safe alongside Sessions 2, 3, 4, 5, 6)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md)

---

## 1. Mission & Context

Audit and resolve the four foundational epistemic/pipeline bugs currently forcing `overall_passed: false` in `data/exports/latest/audit_report.json` and inflating manual Stage-4 reconciliation overhead (`54.8%` escalation rate):

1. **Candidate Eligibility Bug (`D05` — `hollande` alt-hypothesis leak):**
   - `data/raw/candidates_2027_seed.json` records `hollande` as **undeclared** (*« non déclaré (testé en hypothèse alternative) »*, `0` primary poll hypotheses after Glucksmann won the PS primary), yet `pipeline/src/french_elections/polls.py` marks him `status: "active"` (`7.78%` from 3 alt hypotheses).
   - Consequently, `data/processed/candidates_polling.json` emits **13** `active` candidates while `data/seeds/candidate_stances_seed.json` covers the **12** active *declared* contenders—making `hollande` invisible on the 2D compass while generating `9` spurious Coverage Symmetry gaps.
2. **Calibration Benchmark Schema Contradiction (`cal-12`, `cal-22`, `cal-25`) & `14` Polarity-Inverted Counterfactual Frames (`D17`):**
   - `pipeline/src/french_elections/blinding.py` (lines 797–798) instructs blind scorers to output `empirical_support_score: null` for `insufficient_data`, while `data/calibration/benchmark_claims.json` sets numeric `[42, 58]` / `[40, 58]` bands for `cal-12`, `cal-22`, `cal-25`—causing `audits.py` to emit `error = 100.0` per item (`max_drift = 100.0`, `MAE ≥ 10.71`), making the production pipeline **mathematically unable to pass** calibration.
   - `14 / 28` counterfactual pairs in `benchmark_claims.json` invert propositional polarity (`P` vs `¬P`) between Left and Right frames, causing `mean |Δ| = 34.61` pts.
   - Several neutral propositions contain absolute/universal quantifiers (`cal-02`, `cal-03`, `cal-07`, `cal-10`, `cal-19`) or hedged truisms (`cal-04`, `cal-21`, `cal-24`, `cal-27`) that warrant a documented, pre-run literature audit (strictly **no post-hoc band-tuning / p-hacking**).
3. **High Cross-Model Escalation Rate (`54.8%`, `14/18` Consensus-Tier Mismatches):**
   - Tighten the objective `high` vs `moderate` vs `contested` vs `insufficient_data` rubric criteria in `pipeline/src/french_elections/blinding.py` and add a deterministic framing-neutralization/calibration helper so Gemini × Claude agree more consistently on Dimension B (`consensus_strength`).
4. **Partial-Program Symmetry Policy (`riner` `4/15` stances):**
   - Update `pipeline/src/french_elections/audits.py` so `compute_coverage_symmetry` supports optional `partial_program_candidate_ids` (or documents documented-domain-only denominators transparently without hiding gaps) so partial-program declared candidates like `riner` never incentivize claim fabrication just to clear `symmetry_index ≥ 0.70`.

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files (you MAY create/edit ONLY these):**
  - `pipeline/src/french_elections/polls.py`
  - `pipeline/src/french_elections/blinding.py`
  - `pipeline/src/french_elections/audits.py`
  - `pipeline/src/french_elections/config.py` (only if adding explicit constants)
  - `pipeline/tests/test_polls.py`
  - `pipeline/tests/test_blinding.py`
  - `pipeline/tests/test_compass_audits.py`
  - `data/calibration/benchmark_claims_v2.json` (**NEW** — do NOT overwrite `benchmark_claims.json` yet so Session 5’s `web/` build never breaks!)
  - `data/processed/candidates_polling_v2.json` (**NEW** preview — do NOT overwrite `data/processed/candidates_polling.json` yet!)
  - `data/blind/calibration_v2/**` (gitignored — blind envelopes, Gemini scores, and zero-leak Claude Max handoff prompt)
  - `docs/v0.2.0-epistemology-audit.md` (**NEW** detailed report)
- **Strictly Forbidden:**
  - Do **NOT** touch `web/`, `infra/`, `.github/`, `pipeline/src/french_elections/ingestion/`, `pipeline/tests/test_ingestion.py`, `data/calibration/benchmark_claims.json`, `data/processed/candidates_polling.json`, `data/processed/claims.json`, `data/seeds/`, or `docs/changelog.md`.
  - Do **NOT** run `git add` or `git commit` (Wave 2 handles atomic commits).
- **Isolated Tool Caches:** Always run:
  - `cd pipeline && uv run pytest -o cache_dir=/tmp/pytest-fe-s1 tests/test_polls.py tests/test_blinding.py tests/test_compass_audits.py -q`
  - `cd pipeline && uv run ruff check --cache-dir /tmp/ruff-fe-s1 src/french_elections/polls.py src/french_elections/blinding.py src/french_elections/audits.py tests/test_polls.py tests/test_blinding.py tests/test_compass_audits.py`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="S1: Epistemology, Eligibility & Calibration v2")` and spawn **4 workers** (omit `model` so every worker inherits Gemini 4 Neon Extra High):

1. **`poll-eligibility-eng`** (`workspace: "share"`):
   - Reads `pipeline/src/french_elections/polls.py`, `data/raw/polls_2027_seed.json`, `data/raw/candidates_2027_seed.json`, and `docs/decisions.md` (`D04`, `D05`).
   - Updates `polls.py` so `active` eligibility under `D05` requires `≥ 2%` in `≥ 3` distinct waves across `≥ 2` distinct certified institutes in the 90-day window **with at least 1 primary-hypothesis qualification** (or explicit `require_primary_hypothesis: bool = True` parameter, defaulting cleanly while documenting alternative-hypothesis-only figures like `hollande` as `non_qualified` with preserved `alt_hypothesis_min/max_pct` and `scenario_notes`).
   - Generates `data/processed/candidates_polling_v2.json` confirming **12 active declared candidates** (exact match to `candidate_stances_seed.json`) and adds regression tests in `pipeline/tests/test_polls.py`.
   - Must update docstrings and supply a clear summary for `docs/v0.2.0-epistemology-audit.md`.

2. **`benchmark-v2-curator`** (`workspace: "share"`):
   - Reads `data/calibration/benchmark_claims.json`, `data/blind/calibration/neutral_observed.json`, `data/blind/calibration/framing_pairs.json`, and `prompts/v0.2.0/README.md` (Contract A).
   - Creates `data/calibration/benchmark_claims_v2.json` (`schema_version: "0.2.0"`):
     - Sets `expected_support_min: null`, `expected_support_max: null`, `expected_support_tier: null` on `cal-12`, `cal-22`, `cal-25` (`insufficient_data`) per Contract A.
     - Rewrites all `14` polarity-inverted counterfactual Left/Right frames so every single pair asserts **identical propositional polarity** (`P` vs `P`, differing only in ideological framing/rhetoric).
     - Conducts a transparent, primary-literature-grounded review of every ambiguous universal quantifier (`cal-02`, `cal-03`, `cal-07`, `cal-10`, `cal-19`) and hedged truism (`cal-04`, `cal-21`, `cal-24`, `cal-27`), recording every v1→v2 change and scientific justification in a structured changelog table (zero post-hoc p-hacking!).
     - Enforces zero *Imprimerie nationale* French micro-typography errors (`check_french_typography()` == 0) and zero broken citations.

3. **`rubric-audits-eng`** (`workspace: "share"`):
   - Reads `pipeline/src/french_elections/blinding.py`, `pipeline/src/french_elections/audits.py`, and `data/blind/batch_001_reconciliation_report.json` (if present).
   - Sharpens the `consensus_strength` decision tree in `build_blind_scoring_prompt` and `build_reconciliation_prompt` (`blinding.py`): explicit tie-breaker rules distinguishing `high` (convergent Tier 1–2 empirical consensus, no major peer-reviewed dissenting school), `moderate` (directional Tier 1–3 support with material methodological caveats, parameter uncertainty, or external-validity limits), `contested` (at least 2 active peer-reviewed/institutional schools producing meaningfully different empirical estimates), and `insufficient_data` (no grounded Tier 1–3 evidence; `empirical_support_score = null`).
   - Adds a neutralizer prompt builder (`build_framing_neutralization_prompt`) in `blinding.py` so counterfactual frames can be audited through the exact same Stage-1 neutralization + Stage-3 blind scoring path used in production.
   - Updates `compute_coverage_symmetry` in `audits.py` to accept optional `candidate_documented_domains: Mapping[str, Sequence[PolicyDomain]] | None = None` (default `None` for 100% backwards compatibility) so partial-program candidates (`riner`) can be tracked transparently with explicit `partial_program:` notes without distorting symmetry gates into encouraging fabrication.
   - Adds comprehensive unit tests in `pipeline/tests/test_blinding.py` and `pipeline/tests/test_compass_audits.py`.

4. **`calibration-runner-verifier`** (`workspace: "inherit"`, launched once `benchmark-v2-curator` & `rubric-audits-eng` merge):
   - Runs strictly-isolated **blind Gemini adversarial calibration** (Steelman + Critique + Scoring using the tightened `blinding.py` rubric) on `benchmark_claims_v2.json` (neutral propositions AND neutralized Left/Right counterfactual pairs!), writes artifacts under `data/blind/calibration_v2/`, and runs `evaluate_calibration_benchmark_detailed` + `evaluate_counterfactual_framing_detailed`.
   - Emits a **zero-leak Claude Max calibration handoff prompt** at `data/blind/calibration_v2/claude_max_calibration_v2_prompt.md` (`find_identity_leaks` == 0, zero expected bands leaked!) so the user can run independent cross-model calibration in Claude Max before Wave 2.
   - Runs all `pytest` and `ruff` gates with isolated cache dirs and verifies `docs/v0.2.0-epistemology-audit.md` completeness.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `polls.py` cleanly separates undeclared alternative-hypothesis-only figures (`hollande`) from active declared contenders (`12` active in `data/processed/candidates_polling_v2.json`), with unit tests passing.
- [ ] `data/calibration/benchmark_claims_v2.json` conforms strictly to Contract A (`null` bands for `insufficient_data`), has **28/28 same-polarity Left/Right frames**, `0` French typography issues, and `100%` valid citations.
- [ ] `blinding.py` & `audits.py` tightened with unit tests passing (`pytest` 0 failures, `ruff` 0 errors).
- [ ] Full blind Gemini Steelman/Critique/Scoring calibration + counterfactual framing audit executed on `benchmark_claims_v2.json` with honest scores recorded (no cherry-picking!) + zero-leak Claude Max prompt saved in `data/blind/calibration_v2/claude_max_calibration_v2_prompt.md`.
- [ ] Comprehensive documentation written in `docs/v0.2.0-epistemology-audit.md` covering all code changes, v1→v2 benchmark diff table, Gemini calibration/framing metrics, and handoff checklist for Wave 2.
- [ ] Zero edits outside owned paths; zero `git commit` calls.
