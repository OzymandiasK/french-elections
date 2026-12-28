# France 2027 — Bas les masques (`french-elections`)

An open-methodology, bilingual (FR/EN) scientific fact-checking platform and political compass for the **2027 French Presidential Election**.

- **Public Brand:** France 2027 — Bas les masques
- **Internal Slug:** `french-elections` (repository, Python/Node packages, CLI commands, and GCP resource naming)
- **Live Production App (`europe-west9` Paris):** [`https://french-elections-web-oep7eouxla-od.a.run.app`](https://french-elections-web-oep7eouxla-od.a.run.app)
- **Public Open-Data Archive (GCS):** [`https://storage.googleapis.com/french-elections-2027-exports/v0.2.0/manifest.json`](https://storage.googleapis.com/french-elections-2027-exports/v0.2.0/manifest.json) ([`latest/manifest.json`](https://storage.googleapis.com/french-elections-2027-exports/latest/manifest.json))
- **Public Repository & Editorial Contact:** [`https://github.com/OzymandiasK/french-elections`](https://github.com/OzymandiasK/french-elections) · `picot.artwork-6n@icloud.com`

**Mission:** Evaluate the empirical validity of presidential candidates' official programs, parliamentary records, and public/TV/YouTube debate claims against peer-reviewed scientific literature and independent public statistical/audit institutions—minimizing ideological framing and partisan bias through candidate-masked (blinded) adversarial verification.

---

## Core Pillars

1. **Interactive 2D Political Compass (Home Page)**
   - **Axes:** Economic Inclination (`X`: State Intervention & Redistribution ↔ Free Market & Deregulation) × Cultural Liberalism (`Y`: Cultural Traditionalism & Authority ↔ Cultural Liberalism & Autonomy, GAL–TAN).
   - **Candidate Nodes:** Uniform monochrome copperplate-lithograph editorial portraits inside circles (no names displayed by default), gently square-root scaled by polling % with a calibrated desaturated mineral-pigment left-to-right gradient ring.
   - **Hover Tooltip:** Displays candidate name, consensus-weighted **Veracity %** (with claim count `N`), and recency-weighted **Polling %**.
   - **Interactive Lenses:** Policy Domain filter, Claim Source toggle (Official Program vs. Public/TV/YouTube Statements), Claim Type toggle, Campaign Timeline scrubber, Archived/Withdrawn candidate toggle, and an interactive **"Mode Masqué / Bas les masques"** toggle letting visitors inspect scientific verdicts blind before unmasking candidates.

2. **Scientific Epistemology & Blinded Verification**
   - **4-Type Claim Taxonomy:** Empirical Facts, Causal / Policy-Effect Claims, Fiscal / Legal Feasibility, and Normative Values (values routed strictly to political positioning, never veracity scoring).
   - **2D Scoring Rubric:** Empirical Support (`0–100%`, 5 tiers) × Evidence & Consensus Strength (`High`, `Moderate`, `Contested`, `Insufficient Data`).
   - **4-Tier Evidence Pyramid:** Meta-analyses/IPCC (Tier 1) → Peer-reviewed papers & INSEE/Eurostat/Cour des comptes/IPP/CAE/RTE (Tier 2) → Working papers & OECD/IMF/OFCE models (Tier 3) → Disclosed think tanks & expert commentary (Tier 4).
   - **Blinded Cross-Model Pipeline:** Local Python pipeline utilizing neutral proposition rewriting, strict programmatic DOI/URL citation verification, and independent **Gemini × Claude** adversarial Steelman/Critique evaluation before re-linking candidate identity.

3. **Deep-Dive Dossiers, Topics & Comparisons**
   - **Candidate Dossiers:** 2-layer progressive disclosure (At-a-Glance Card → Full Scientific Breakdown with Steelman, Counter-Evidence, Schools-of-Thought empirical range, revision history, and Tier 1–4 citations), primary-default Nadaraya–Watson kernel-smoothed Loi 1977 polling trend charts (with `Hypothèses principales / Toutes les hypothèses` lens toggle and *Mode Masqué* label redaction), Stated Program vs. Parliamentary/EU Voting Record checks, and Macro/Fiscal Reality Checks.
   - **Side-by-Side Candidate Comparator:** Head-to-head comparison of 2–3 candidates across identical policy items.
   - **Topics / Evidence Briefs Tab:** ~10–15 flagship 2027 debates plotting all candidates' claims directly onto the empirical scientific consensus range.

4. **Adaptive Political Inclination Quiz & Aggregate Stats**
   - **Unified Anti-Bias Flow (`15 + 25`):** Client-side domain-interleaved randomized **15 Core Questions** (reverse-coded, candidate-blind, 5-point Likert + No Opinion + `2×` priority toggle) leading to a strictly candidate-blind **Pre-Results Checkpoint**, followed by an optional stop-anytime **"Deepen Precision"** stream (`16..40`) in the exact same full-focus question UI with a single atomic `/api/quiz/stats` submission (zero double-counting).
   - **Hybrid Transparent Matching:** Directional issue agreement with a coverage rule (`D48`) paired with live 2D compass placement, respondent density contours, per-question respondent histograms, opt-in post-quiz scientific context, and a downloadable Share Card.
   - **Privacy:** No accounts and no cookies. When the results open, the browser sends the answers, the position and the first candidate to counters. The counters contain no IP address. The Google Cloud request log keeps the IP address, browser type, time and URL of each request for 30 days, but not the answers.

5. **Methodology & Open Data Hub**
   - Public bias self-audits (coverage symmetry, calibration benchmarks, counterfactual framing tests, inter-rater agreement) and user-friendly filtered CSV/JSON/BibTeX data exports.

---

## Project Structure

```text
french-elections/
├── .github/workflows/               # GitHub Actions CI (`ci.yml`) & keyless GCP WIF CD (`cd.yml`)
├── README.md                        # Project overview, pipeline, web & mockup quickstart
├── docs/
│   ├── decisions.md                 # Full 39-point Design & Architecture Decision Log
│   ├── design-taste-research.md     # Anti-slop design research, French press craft & 12 v2 Laws
│   ├── methodology.md               # Scientific epistemology, rubrics, polling & quiz math
│   ├── architecture.md              # System, Python pipeline, Next.js, CI & GCP europe-west9 design
│   ├── changelog.md                 # Consolidated running progress & release log
│   ├── phase1-*.md                  # Phase 1 pipeline, polls, source registry, epistemology, stances & claims docs
│   ├── v0.2.0-epistemology-audit.md # S1 + Phase 7A: D05 roster, Contract A benchmark v2 & Gemini × Claude audit
│   ├── v0.2.0-deepen-stances.md     # S2: 40/40 Core-15 + Deepen-25 candidate stances & CHES cross-validation
│   ├── v0.2.0-corpus-batch002.md    # S3: Batch 001 Wayback/D15 audit & staged Batch 002 (76 claims incl. 16 YT)
│   ├── v0.2.0-parliamentary-records.md # S4: Live AN/Sénat/EP roll-call ingestion & consistency dataset
│   ├── v0.2.0-web-hardening.md      # S5: LCEN /mentions-legales, SEO, CSP/HSTS, reCAPTCHA & UX caveats
│   ├── v0.2.0-infra-ci.md           # S6: GitHub Actions CI, GCP europe-west9 IaC & Cloud Monitoring
│   ├── v0.2.1-quiz-ux.md            # v0.2.1: Unified anti-bias quiz checkpoint & domain-interleaved randomization
│   ├── v0.2.1-polling-chart.md      # v0.2.1: Primary-default kernel-smoothed candidate polling curve
│   ├── v0.2.1-visual-artifact-audit.md # v0.2.1: Contract P palette, Mode Masqué audit & Playwright QA sign-off
│   ├── v0.2.1-gcp-cicd.md           # v0.2.1: Keyless GitHub Actions WIF CD & NEXT_PUBLIC_CONTACT_EMAIL propagation
│   ├── v0.2.1-launch-report.md      # v0.2.1: Live GCP europe-west9 launch report, verification matrix & rollback guide
│   └── v0.2.2-dark-mode-and-hero-cta.md # v0.2.2: Editorial Dark Mode (Édition Nuit), #F8F9FA ground, hero quiz CTA & QA report
├── mockups/                         # Phase 0 (Completed): locked L’Enquête visual reference
│   ├── README.md                    # v2 & v1 mockup guide, shared JS contract & portrait credits
│   ├── v2/                          # Phase 0 v2: locked flagship, retained reserve & Sommaire
│   │   ├── index.html               # Open-paper Sommaire & live copperplate / Mode Masqué gallery
│   │   ├── 01-le-monde-enquete.html # Edition I: L’Enquête [Locked Flagship] (Le Monde × NYT × FT)
│   │   ├── 02-la-revue-monographe.html # Edition II: La Revue (Le Grand Continent × Stripe Press × Tufte)
│   │   ├── 03-l-instrument-clarte.html # Edition III: L’Instrument [Retained Reserve] (Apple × Rams × Victor)
│   │   └── shared/                  # v2 layer (data-v2.js, portraits-v2.js, switcher-v2.js)
│   ├── shared/                      # Core pure dataset & calculation engine (data.js, engine.js)
│   ├── index.html                   # Phase 0 v1 archive launcher
│   └── 01..05-*.html                # Phase 0 v1 initial 5-direction archive (superseded by mockups/v2/)
├── pipeline/                        # Python uv + Pydantic v2 pipeline (v0.2.0 verified)
│   ├── README.md                    # Pipeline installation, CLI, domain registry, CELLAR fallback & test reference
│   ├── src/french_elections/        # Schemas, D05 polls, expanded Tier 2/3 & CELLAR citations, blinding, AN/Sénat/EP ingestion, math, audits, exports, portraits, CLI
│   └── tests/                       # 534 deterministic offline unit & CLI tests
├── data/                            # Verified v0.2.0 Corpus (108 claims, 802 attached / 777 unique citations, v0.2.0 bundle published)
│   ├── README.md                    # Corpus schemas, provenance & zero-hallucination rules
│   ├── raw/                         # Primary sources, Batch 001/002 seeds, parliamentary claims (Batch 003 queue), Wayback & D15 audits
│   ├── calibration/                 # 28 Contract A v2 calibration claims (3 nullable insufficient_data + 28 P/P frames)
│   ├── seeds/                       # 12 topic briefs, 40 blind quiz items & 40/40 candidate stances (480 slots)
│   ├── processed/                   # Loi 1977 polls, 12-active D05 snapshot, 108 reconciled claims (108 Wayback, 16 YT) & AN/Sénat/EP consistency
│   ├── exports/                     # Published `v0.2.0/` (15 files, 0 mismatches) & `v0.1.0/` bundles + `latest/audit_report.json` (`audit-v0.2.0`)
│   └── portraits/                   # Baked enquete assets: 27 WebP plates, 26 Guilloché seals & manifest.json
├── web/                             # Bilingual FR/EN Next.js App Router (L’Enquête) + Standalone Docker
│   ├── README.md                    # Web architecture, commands, Contract D env vars, routes & Docker guide
│   ├── Dockerfile                   # Multi-stage Node 22-alpine standalone image (Contract D build args, non-root :8080)
│   ├── messages/                    # Bilingual FR/EN UI copy (Imprimerie nationale micro-typography)
│   ├── scripts/sync-portraits.mjs   # Build-time copy from data/portraits/ -> gitignored public/portraits/
│   ├── tests/                       # 115 deterministic offline unit, contract & integration tests (39 suites)
│   └── src/                         # App Router routes (95 SSG pages incl. /mentions-legales + /robots.txt + /sitemap.xml + 2 API routes)
├── infra/                           # GCP europe-west9 Cloud Run + Firestore + Monitoring + WIF IaC (locally verified)
│   ├── README.md                    # Operator runbook, EU data residency, staging→prod flow, cost & rollback guide
│   ├── config.env.example           # Documented GCP project/region/Contract D/WIF/budget/monitoring template (`config.env` gitignored)
│   ├── firestore.rules              # Deny-all direct client Firestore security rules
│   ├── cloudbuild.yaml              # Cloud Build spec pushing to europe-west9 Artifact Registry with Contract D args
│   └── 01..06-*.sh                  # Bootstrap/IAM/budgets, staging/prod deploy, audit-gated exports, E2E verifier, monitoring & WIF setup
└── prompts/                         # Parallel `/swarm` execution runbooks & session prompts (`v0.2.0`, `v0.2.1` & `v0.2.2`)
    ├── v0.2.0/                      # Master contracts + 6 parallel Wave 1, Wave 2 integration & Wave 3 launch prompts
    ├── v0.2.1/                      # Contract P + 4 parallel Wave 1 polish/CD buckets & Wave 2 visual QA/release prompt
    └── v0.2.2/                      # Editorial Dark Mode (Édition Nuit), unified #F8F9FA light ground & hero quiz CTA prompt
```

---

## Quickstart: Run Web App, Validate Pipeline & Preview Visual System

### Bilingual Next.js Web Application (`web/`)

Requires Node.js `>= 20`. Baked monochrome portraits and Guilloché blind seals in `data/portraits/` are synced automatically into gitignored `web/public/portraits/` on `predev` and `prebuild`:

```bash
cd web
npm install
npm run dev                        # Starts local FR/EN dev server (auto-syncs portraits)
# Open http://localhost:3000/fr (or /en)

# Verification gates (115 unit/contract/integration tests across 39 suites, 0 TS errors, 0 ESLint warnings, 95 SSG pages + 2 API routes)
npm test && npx next typegen && npx tsc --noEmit && npm run lint && npm run build
```

Or build and verify the production standalone Docker container locally from the repository root:

```bash
docker build -f web/Dockerfile -t french-elections-web:local .
docker run --rm -d --name fe-local -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:local
infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
docker stop fe-local
```

See [`web/README.md`](web/README.md) for routes, Firestore adapter environment variables, and privacy rules, and [`infra/README.md`](infra/README.md) for the GCP `europe-west9` deployment runbook.

### Python Data & Epistemology Pipeline (`pipeline/`)

```bash
cd pipeline
uv run fe-pipeline validate-all    # 11/11 cross-file corpus (108 claims, 108 archived), D05, Contract A, 40/40 stances, provenance & FR typography gates
uv run pytest -q                   # 534 deterministic offline unit & CLI tests
uv run ruff check src tests        # Lint verification
```

### Locked Phase-0 Visual Reference (`mockups/v2/`)

**Visual Identity Locked (`D35`):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) is the locked flagship design system implemented in `web/` (Phase 2); **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is preserved in `mockups/v2/` as a retained reserve reference. All Phase-0 prototypes require zero build step and zero external image fetches (all 12 illustrative engraved monochrome portraits are embedded as self-contained WebP data URIs), working identically over `file://` or a local HTTP server:

```bash
# Option A: Open the locked flagship (L’Enquête) or the v2 Sommaire directly (macOS)
open mockups/v2/01-le-monde-enquete.html
open mockups/v2/index.html

# Option B: Local HTTP server
python3 -m http.server 8760 --directory mockups
# Open http://127.0.0.1:8760/v2/01-le-monde-enquete.html (or /v2/index.html)
```

Use the whisper-quiet `34px` top editorial folio bar to compare the locked flagship (*L’Enquête*), the retained reserve (*L’Instrument*), *La Revue*, and `Archive v1`, while toggling `FR / EN` across pages. See [`mockups/README.md`](mockups/README.md) for the v2/v1 API contract and Wikimedia Commons portrait attributions, and [`docs/design-taste-research.md`](docs/design-taste-research.md) for the 12 Anti-Slop Design Laws.

---

## Phased Delivery Roadmap

- **Phase 0 (Completed — Visual Identity Locked):** Foundational documentation + primary-source anti-slop & French editorial craft research ([`docs/design-taste-research.md`](docs/design-taste-research.md)) + 3 verified Phase-0 v2 prototypes (`mockups/v2/`). **Locked Flagship:** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`); **Retained Reserve:** **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`), with all v2 editions and the v1 archive preserved intact.
- **Phase 1 (Completed — Reconciled 32-Claim Corpus, Full 4-Pillar Self-Audit & `v0.1.0` Bundle Published):** Complete Python `pipeline/` (`433` passing tests, `9/9` `fe-pipeline validate-all` gates, `ruff` clean), live-verified 2027 poll waves (`74` hypotheses across `8` certified institutes) & `26` candidate roster, `27` baked `enquete` copperplate-lithograph portrait plates + `26` Guilloché blind seals (`data/portraits/`), `28` calibration claims, `12` flagship Tier 1–3 topic briefs, `40` zero-sum blind quiz items, CHES-calibrated Core-15 stances ($r \approx 0.96$), and **32/32 Gemini × Claude strictly-blind reconciled claims** (`data/processed/claims.json`, independent pre-reconciliation Krippendorff’s $\alpha = 0.8886$ interval / $0.8917$ ordinal, `276` live-verified deduplicated citations), published with the full **4-pillar `audit-v0.1.0` report** (Krippendorff’s $\alpha = 0.8886$ PASS, Coverage Symmetry `0.3077`, single-pass blind Calibration Benchmark `n=28` `46.4%` / `MAE = 5.11` pts, and paired Counterfactual Framing `n=28` raw `mean |Δ| = 34.61` pts / `4.57` pts on the `14` same-polarity pairs) in `data/exports/v0.1.0/` (`15` files, `2,119,816` bytes, `321` deduped citations in BibTeX/APA, `0` manifest mismatches) and mirrored verbatim to `data/exports/latest/audit_report.json`.
- **Phase 2 (Completed — *L’Enquête* Web Application with Live Veracity & 4-Pillar Self-Audit Hydration):** Full bilingual (FR/EN) Next.js `15.5` App Router web application (`web/`) implementing the **locked *L’Enquête* design system** and **12 Anti-Slop Design Laws** across all 5 views (Home 2D Compass with 5 Bret Victor lenses & 22-wave timeline scrubber, 12 Scientific Evidence Briefs with D3 empirical consensus plots, 26 Candidate Dossiers + 2–3 Candidate Side-by-Side Comparator, Adaptive `15+25` Blind Quiz + 5-widget Results + `1200×630` PNG Share Card + `/api/quiz/stats`, and Methodology + live 4-pillar `AuditReport` Self-Audit Suite including Calibration & Counterfactual Framing KPIs + JSON/CSV/BibTeX/APA Open-Data Exporter), hydrated live from `data/processed/claims.json`, `data/exports/latest/audit_report.json`, and `data/portraits/` (`14/14` unit tests, `91/91` SSG pages, `0` TS/ESLint errors, and Playwright `1440×900` & `390×844` checks confirming all 4 live audit pillars with `0` console/page/HTTP/overflow/Mode-Masqué-leak defects).
- **Phase 3 (Built & Locally Verified — Live GCP Provisioning Deferred):** Production Firestore Native 10-shard quiz stats adapter (`web/src/lib/quiz-stats-store.ts`), abuse protection without IP or cookie keys (`web/src/lib/quiz-protection.ts`, `localeCookie: false`), zero-cookie `/api/health` endpoint, Next.js `output: "standalone"` multi-stage Docker container (`web/Dockerfile` + `.dockerignore`), hardened `.gitignore` (`data/blind/` & `infra/config.env`), and idempotent GCP `europe-west9` (Paris) IaC & verification suite (`infra/`). Live GCP provisioning remains intentionally deferred until `v0.2.0` Phase 7B completes.
- **`v0.2.0` Phase 7A (Completed & Verified — Epistemic, Parliamentary, Web Hardening & CI/IaC Integration):**
  - **D05 Roster & Contract A Calibration v2 ([`docs/v0.2.0-epistemology-audit.md`](docs/v0.2.0-epistemology-audit.md)):** Enforced `require_primary_hypothesis=True` in `polls.py` (`12` active declared contenders; `hollande` cleanly classified `non_qualified`), promoted Contract A nullable `insufficient_data` calibration bands (`cal-12`, `cal-22`, `cal-25`) and `28/28` same-polarity L/R counterfactual frames in `data/calibration/benchmark_claims.json`, added `CONSENSUS_STRENGTH_DECISION_TREE` + Stage-1 framing neutralizer in `blinding.py`, added EU Publications Office CELLAR API fallback (`--cellar-fallback`) for `eur-lex.europa.eu` CELEX URLs in `citations.py`, and executed the strictly-blind **Gemini × Claude Calibration v2** cross-model audit (Neutral 28 Krippendorff’s $\alpha = 0.9802$, numeric escalation cut from `54.8%` to `33.3%`, Neutral 25 `MAE = 1.40` pts, Combined Conservative non-asymmetric framing `mean |Δ| = 2.69` pts / `max = 9.5` pts / `α = 0.9935`).
  - **`40/40` Adaptive Quiz Stances ([`docs/v0.2.0-deepen-stances.md`](docs/v0.2.0-deepen-stances.md)):** Integrated all `25` `deepen_pool` items with `core_15` in `data/seeds/candidate_stances_seed.json` (`quiz_tier="all_40"`, `480` slots = `418` cited / `62` honest `null`, `25/25` `deepen_pool` variance `≥ 0.15`, CHES 2024/2019 `r_X = 0.9645`, `r_Y = 0.9615`), unlocking variance-ordered Deepen Precision live `(X, Y)` and L1 ranking updates in `web/`.
  - **Batch 001 Provenance & Staged Batch 002 Seeds ([`docs/v0.2.0-corpus-batch002.md`](docs/v0.2.0-corpus-batch002.md)):** Applied `32/32` live Wayback `archive_url` snapshots, `5` D15 `source_type` reclassifications, and `32` `ClaimRevision` entries to `data/processed/claims.json`; staged `76` live-verified Batch 002 claims (`60` text + `16` `yt-dlp` caption-verified YouTube claims across `8` curated channels) in `data/raw/claims_batch_002_seed.json` alongside `v0.2.0_archive_urls.json` (`108/108` URLs) and `v0.2.0_source_type_corrections.json`.
  - **Live AN / Sénat / EP Voting Records ([`docs/v0.2.0-parliamentary-records.md`](docs/v0.2.0-parliamentary-records.md)):** Hardened `ingestion/parliament.py`, ingested `36,627` roll-call votes across Assemblée nationale, Sénat, and European Parliament, published `193` curated flagship votes across `8` parliamentarians (`64` domain checks) in `data/processed/parliamentary_consistency.json` (hydrated live into `ParliamentaryRecordPanel`), and staged `12` balanced `parliamentary_record` claims in `data/raw/parliamentary_claims_seed.json`.
  - **Web Production Hardening ([`docs/v0.2.0-web-hardening.md`](docs/v0.2.0-web-hardening.md)):** Added bilingual LCEN `/[locale]/mentions-legales`, `/robots.txt`, 88-URL `/sitemap.xml`, canonical/`hreflang`/OG SEO, strict `Content-Security-Policy` + `Strict-Transport-Security`, lazy opt-in reCAPTCHA Enterprise + `/api/quiz/stats` corpus allowlists & `deepen_delta` burst limiter, `< 50%` partial-coverage (`riner` `7/40`) and `N < 8` pilot-veracity caveats, optional GCS archive strip, and Contract D `web/Dockerfile` build args (`51/51` tests, `95` SSG pages + `2` API routes).
  - **CI & GCP `europe-west9` IaC Hardening ([`docs/v0.2.0-infra-ci.md`](docs/v0.2.0-infra-ci.md)):** Added 3-job `.github/workflows/ci.yml` (`pipeline-check`, `web-check`, `hygiene-check`), post-2024 Cloud Build dual-SA IAM & Billing Budgets (`infra/01-bootstrap-gcp.sh`), `--private`/`--public` staging & Contract D propagation (`infra/02-deploy-cloud-run.sh`, `infra/cloudbuild.yaml`), offline `overall_passed: true` audit gate (`infra/03-publish-exports.sh`), authenticated Contract D verifier (`infra/04-verify-production.sh`), and idempotent Cloud Monitoring `/api/health` uptime check (`infra/05-setup-monitoring.sh`). Verified `503/503` pipeline tests and `11/11` `fe-pipeline validate-all` gates.
- **`v0.2.0` Phase 7B (Completed — 108-Claim Corpus, Full 4-Pillar `audit-v0.2.0` & `data/exports/v0.2.0/` Open-Data Bundle):**
  - **Expanded Official Institutional Citation Registry & Batch 002 Live CitationGate:** Expanded `pipeline/src/french_elections/citations.py` (`+18` `TIER_2_DOMAINS`, `+2` `TIER_2_PATH_PREFIXES` for constitutional text on `elysee.fr`, `+2` `TIER_3_WORKING_PAPER_DOMAINS`, `+1` `TIER_3_MACRO_MODEL_DOMAINS`, plus ECHR/CEDH venue patterns; `5` advocacy/news/mirror domains strictly retained as Tier 4), paired with `--cellar-fallback` (`13/15` Claude + `10/10` Gemini CELEX EUR-Lex rescues). Live Batch 002 CitationGate passed **`271/288` (`94.10%`, `0` dead/fabricated, `0` artificial `insufficient_data` downgrades)** for Claude (`claude-opus-5-5`) and **`280/289` (`96.89%`, `0` downgrades)** for Gemini (`gemini-4-neon-xhigh`).
  - **Blind Stage-4 Reconciliation & Stage-5 Relink (`108` Live Verified Claims):** Independently reconciled all **`76/76`** Batch 002 claims (pre-reconciliation IRR on `68` numeric pairs: Krippendorff’s $\alpha = \mathbf{0.9101}$ interval / `0.8962` ordinal, mean $|\Delta S| = 7.99$ pts, `34/76` escalated; post-reconciliation Gemini $\alpha = 0.9751$ / Claude $\alpha = 0.9772$; `526` deduplicated Batch 002 citations) and relinked alongside the `32` Batch 001 claims into `data/processed/claims.json` (`schema_version: "0.2.0"`): **`108` verified claims** across all `12` active declared contenders (`108/108` Wayback `archive_url`s, `16/16` `yt-dlp`-verified YouTube timestamped claims, `32` `ClaimRevision` logs, `802` claim-attached verified citations, `0` normative claims scored, `0` FR micro-typography issues). `data/raw/parliamentary_claims_seed.json` (`12` claims) remains queued for `batch_003`.
  - **Full 4-Pillar `audit-v0.2.0` & `data/exports/v0.2.0/` Bundle:** Added `--documented-domains` and Contract A nullable framing support to `fe-pipeline audit run`, publishing `audit-v0.2.0` (`overall_passed=false` honestly retained under strict Contract A `100.0`-pt null penalties): Combined IRR **PASS** (`99` numeric pairs, $\alpha = \mathbf{0.9037}$, mean $|\Delta S| = 8.39$ pts, bias $+0.66$ pts, escalation `43.4%`), 12-Candidate Coverage Symmetry **PASS** (`index = 0.8776`, `0` blocking gaps, `1` transparent partial-program note for `riner` `4/8` domains), Calibration v2 (`n=28`, strict `MAE = 8.39` / numeric-25 `MAE = 1.40` pts, `max_drift = 8.50` pts), and Counterfactual Framing v2 (`n=28`, strict `mean |Δ| = 9.64` / 26 non-asymmetric pairs `mean |Δ| = 2.69` pts, `bias = -0.19` pts, $\alpha = 0.994$). Published the `15`-file `data/exports/v0.2.0/` bundle (`4,676,266` bytes, `777` unique citations in `citations.bib`/`citations_apa.txt`, `0` SHA-256 manifest mismatches) and mirrored `audit_report.json` verbatim to `data/exports/latest/audit_report.json` (SHA-256 `0a79b638...`).
  - **Live Web Hydration & End-to-End Verification Gates:** Hydrated all `108` claims, `16` click-to-load `youtube-nocookie.com` facades, `40/40` Deepen quiz stances, live parliamentary matrices, and `audit-v0.2.0` blocking-vs-partial-program gap separation + *Mode Masqué* audit-note veiling in `web/` (`CoverageSymmetryVisualizer`, `CalibrationExplorer`, `OpenDataExporterHub`, `coverage.ts`, `data.ts`). Verified **`534/534` pipeline tests**, **`11/11` `fe-pipeline validate-all`**, **`802/802` offline citation verify**, **`ruff` clean**, **`54/54` web tests (`19` suites)**, **`0` TS/ESLint errors**, **`95/95` SSG pages + `2` API routes**, **`59/59` standalone Docker (`:8089`) CNIL/security checks** (with clean image exclusion audit), and **`32/32` Playwright desktop (`1440×900`) + mobile (`390×844`) `/fr` & `/en` E2E checks** (`0` console/page/HTTP/overflow/*Mode Masqué*/`Set-Cookie` errors), ready for operator-gated GCP `europe-west9` staging/launch.
- **`v0.2.1` Editorial Polish, Visual QA, Keyless WIF CD & Live GCP `europe-west9` Launch (Completed & Live):**
  - **Contract P Archival Ivory Palette (`-35%` Beige) & Cool *Mode Masqué* ([`docs/v0.2.1-visual-artifact-audit.md`](docs/v0.2.1-visual-artifact-audit.md)):** Upgraded paper grounds to `#FEFDFC` / `#FBFAF7` / cool `#F8F9FA` (`--surface-canvas` CSS custom property), re-baked all `27` WebP portrait plates + `26` `#F8F9FA` Guilloché blind seals, remediated all `27` visual/UI audit findings (`2` P0 *Mode Masqué* leaks, `10` P1 defects, `15` P2 polish items), and scrubbed all rendered em dashes (`—`) and out-of-scope AI-model mentions via deterministic hydration normalization (`typography.ts` + `data.ts`).
  - **Unified Anti-Bias Quiz Flow & Domain-Interleaved Randomization ([`docs/v0.2.1-quiz-ux.md`](docs/v0.2.1-quiz-ux.md)):** Unified Core-15 (`1..15`) and Deepen Precision (`16..40`) into a single full-focus question UI with a candidate-blind Pre-Results Checkpoint after Q15, persistent stop-anytime CTA (`Escape`), client-side domain-interleaved Fisher-Yates Core-15 shuffle, and zero-double-counting `/api/quiz/stats` payloads.
  - **Primary-Default Kernel-Smoothed Candidate Polling Curve ([`docs/v0.2.1-polling-chart.md`](docs/v0.2.1-polling-chart.md)):** Defaulted `PollingTrendChart` to `Hypothèses principales` (with automatic alt-only fallback) and a Nadaraya–Watson Gaussian kernel-smoothed trend line (`14–18` day adaptive bandwidth, weighted dispersion whisper band, *Mode Masqué* `redactHypothesisLabel`).
  - **Keyless GitHub Actions WIF CD & `NEXT_PUBLIC_CONTACT_EMAIL` ([`docs/v0.2.1-gcp-cicd.md`](docs/v0.2.1-gcp-cicd.md)):** Added `.github/workflows/cd.yml` and `infra/06-setup-github-wif.sh` for keyless OIDC staging → human-approved production promotion on GCP `europe-west9`, and wired `NEXT_PUBLIC_CONTACT_EMAIL` end-to-end across all 6 layers.
  - **Wave 3 Live Launch ([`docs/v0.2.1-launch-report.md`](docs/v0.2.1-launch-report.md)):** Deployed live on GCP `europe-west9` (`french-elections-web-00001-g2l`, `sha-67a3493`) with Firestore Native deny-all rules, public GCS `v0.2.0` + `latest/` open-data exports, Cloud Monitoring `/api/health` uptime check + email alert policy, `20 EUR/month` budget alert, public GitHub repository (`D03`), and `production` Environment Required Reviewers. Verified `534/534` pytest, `11/11` `fe-pipeline validate-all`, `99/99` web tests (`32` suites), `59/59` live staging Firestore `--smoke-write` (+ verified `0`-doc shard reset), `53/53` keyless WIF CD staging dispatch, `53/53` strictly read-only live production checks (`totalCompletions === 0`), and `85/85` live Playwright Desktop + Mobile smoke checks (`0` cookies/errors/overflow).
- **`v0.2.2` Editorial Dark Mode (*Édition Nuit*), Unified `#F8F9FA` Ground & Hero Quiz CTA (Completed & Verified — Ready for Release Push):**
  - **Unified Cool `#F8F9FA` Ground & Zero-Tint-Shift *Mode Masqué* (`D45`, [`docs/v0.2.2-dark-mode-and-hero-cta.md`](docs/v0.2.2-dark-mode-and-hero-cta.md)):** Standardized Light Mode ground to `#F8F9FA` (`--paper-recessed: #F1F3F5`) with `--paper-masked: var(--paper)` in both Light (`#F8F9FA`) and Dark (`#12161B`) editions; re-baked all `27` `.webp` candidate plates (`419,854` bytes) to `paper_hex="#F8F9FA"` alongside `26/26` verified `#F8F9FA` Guilloché seals (`534/534` pytest, `11/11` `fe-pipeline validate-all`).
  - **Zero-Cookie OS-Aware Editorial Dark Mode (*Édition Nuit*, `#12161B`, `D46`):** Added zero-FOUC `@media (prefers-color-scheme: dark)` CSS + explicit `[data-theme="dark"]` / `[data-theme="light"]` overrides via in-memory `ThemeContext.tsx` (zero cookies, zero `localStorage`/`sessionStorage`) and a compact Sun/Moon toggle in `MastheadNav.tsx`; calibrated all routes, SVG charts, ClaimSheet drawer, dark-mode `shareCard.ts` PNG exports, non-inverted candidate portraits, and silver-on-obsidian Guilloché seals.
  - **Paired Hero Quiz CTA (`D47`) & Roussel Clearance Fix:** Added `Découvrir mon candidat` / `Find my candidate` side-by-side with `« Juger à l’aveugle »` in `CompassStage.tsx` (2-column mobile grid, above-the-fold desktop compass) and repositioned `left-economic-gap` & `market-right-cluster` annotations for clean portrait/ring clearance.
  - **Full `v0.2.2` Verification:** `115/115` web tests (`39` suites), `next typegen` / `tsc` / `eslint` / `next build` (`95/95` SSG pages), `59/59` standalone Docker (`french-elections-web:v0.2.2`) CNIL/security checks, and `147/147` Playwright 4-state Desktop/Mobile/Tablet assertions with `44` visually inspected screenshots (`0` failures).

---

## Documentation Index

- [Decision Log (`docs/decisions.md`)](docs/decisions.md)
- [Design Taste, Editorial Craft & Anti-Slop Reference (`docs/design-taste-research.md`)](docs/design-taste-research.md)
- [Scientific Methodology (`docs/methodology.md`)](docs/methodology.md)
- [Technical & GCP Architecture (`docs/architecture.md`)](docs/architecture.md)
- [Visual Project Rollout Schema (`docs/project-roadmap-schema.png`)](docs/project-roadmap-schema.png)
- [Phase-0 Visual Mockups Guide (`mockups/README.md`)](mockups/README.md)
- [Phase-1 Python Pipeline Guide (`pipeline/README.md` & `docs/phase1-pipeline.md`)](pipeline/README.md)
- [Phase-2 Bilingual Web Application Guide (`web/README.md`)](web/README.md)
- [Phase-3 GCP `europe-west9` Infrastructure & Runbook (`infra/README.md`)](infra/README.md)
- [Data Corpus & Provenance Guide (`data/README.md`)](data/README.md)
- [Phase-1 Release Summary (`docs/phase1-changelog.md`)](docs/phase1-changelog.md)
- [`v0.2.0` Epistemology, D05 Roster & Calibration v2 Cross-Model Audit (`docs/v0.2.0-epistemology-audit.md`)](docs/v0.2.0-epistemology-audit.md)
- [`v0.2.0` `40/40` Candidate Stances & CHES Calibration (`docs/v0.2.0-deepen-stances.md`)](docs/v0.2.0-deepen-stances.md)
- [`v0.2.0` Batch 001 Provenance & Staged Batch 002 / YouTube Corpus (`docs/v0.2.0-corpus-batch002.md`)](docs/v0.2.0-corpus-batch002.md)
- [`v0.2.0` Live AN / Sénat / EP Parliamentary Voting Records (`docs/v0.2.0-parliamentary-records.md`)](docs/v0.2.0-parliamentary-records.md)
- [`v0.2.0` Web Production Hardening, Legal & UX Report (`docs/v0.2.0-web-hardening.md`)](docs/v0.2.0-web-hardening.md)
- [`v0.2.0` GitHub Actions CI & GCP `europe-west9` IaC Report (`docs/v0.2.0-infra-ci.md`)](docs/v0.2.0-infra-ci.md)
- [`v0.2.1` Unified Anti-Bias Quiz Flow & Randomization (`docs/v0.2.1-quiz-ux.md`)](docs/v0.2.1-quiz-ux.md)
- [`v0.2.1` Primary-Default Kernel-Smoothed Candidate Polling Chart (`docs/v0.2.1-polling-chart.md`)](docs/v0.2.1-polling-chart.md)
- [`v0.2.1` Contract P Palette, Visual Artifact Audit & Playwright QA Sign-Off (`docs/v0.2.1-visual-artifact-audit.md`)](docs/v0.2.1-visual-artifact-audit.md)
- [`v0.2.1` Keyless GitHub Actions WIF CD & `NEXT_PUBLIC_CONTACT_EMAIL` (`docs/v0.2.1-gcp-cicd.md`)](docs/v0.2.1-gcp-cicd.md)
- [`v0.2.1` Live Production Launch Report & Rollback Runbook (`docs/v0.2.1-launch-report.md`)](docs/v0.2.1-launch-report.md)
- [`v0.2.2` Editorial Dark Mode (*Édition Nuit*), Unified `#F8F9FA` Ground & Hero Quiz CTA Report (`docs/v0.2.2-dark-mode-and-hero-cta.md`)](docs/v0.2.2-dark-mode-and-hero-cta.md)
- [`v0.2.2` Editorial Dark Mode & Hero Quiz CTA Swarm Prompt (`prompts/v0.2.2/01-dark-mode-and-hero-quiz-cta.md`)](prompts/v0.2.2/01-dark-mode-and-hero-quiz-cta.md)
- [`v0.2.1` Parallel Polish, Anti-Bias Quiz, Polling Chart, Visual Artifact Audit & GCP WIF CD Swarm Prompts (`prompts/v0.2.1/README.md`)](prompts/v0.2.1/README.md)
- [`v0.2.0` Parallel `/swarm` Orchestration Prompts (`prompts/v0.2.0/README.md`)](prompts/v0.2.0/README.md)
- [Consolidated Changelog (`docs/changelog.md`)](docs/changelog.md)
