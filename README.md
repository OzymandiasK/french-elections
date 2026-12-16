# France 2027 — Bas les masques (`french-elections`)

An open-methodology, bilingual (FR/EN) scientific fact-checking platform and political compass for the **2027 French Presidential Election**.

- **Public Brand:** France 2027 — Bas les masques
- **Internal Slug:** `french-elections` (repository, Python/Node packages, CLI commands, and GCP resource naming)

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
   - **Candidate Dossiers:** 2-layer progressive disclosure (At-a-Glance Card → Full Scientific Breakdown with Steelman, Counter-Evidence, Schools-of-Thought empirical range, revision history, and Tier 1–4 citations), Stated Program vs. Parliamentary/EU Voting Record checks, and Macro/Fiscal Reality Checks.
   - **Side-by-Side Candidate Comparator:** Head-to-head comparison of 2–3 candidates across identical policy items.
   - **Topics / Evidence Briefs Tab:** ~10–15 flagship 2027 debates plotting all candidates' claims directly onto the empirical scientific consensus range.

4. **Adaptive Political Inclination Quiz & Anonymous Stats**
   - **15 Core Questions** (reverse-coded, candidate-blind, 5-point Likert + No Opinion + `2×` priority toggle) followed by an anytime-stoppable **"Deepen Precision"** stream (`1..N` extra questions).
   - **Hybrid Transparent Matching:** Multi-dimensional weighted L1 issue agreement paired with live 2D compass placement, anonymous respondent density contours, per-question respondent histograms, opt-in post-quiz scientific context, and a privacy-safe downloadable Share Card.
   - **Strict CNIL/GDPR Privacy:** Zero logins, zero cookies, zero IP storage, zero PII.

5. **Methodology & Open Data Hub**
   - Public bias self-audits (coverage symmetry, calibration benchmarks, counterfactual framing tests, inter-rater agreement) and user-friendly filtered CSV/JSON/BibTeX data exports.

---

## Project Structure

```text
french-elections/
├── README.md                        # Project overview, pipeline & mockup quickstart
├── docs/
│   ├── decisions.md                 # Full 39-point Design & Architecture Decision Log
│   ├── design-taste-research.md     # Anti-slop design research, French press craft & 12 v2 Laws
│   ├── methodology.md               # Scientific epistemology, rubrics, polling & quiz math
│   ├── architecture.md              # System, Python pipeline, Next.js & GCP europe-west9 design
│   ├── changelog.md                 # Consolidated running progress & release log
│   ├── phase1-changelog.md          # Detailed Phase 1 module, dataset & commit summary
│   ├── phase1-pipeline.md           # Phase 1 CLI, module map & execution guide
│   ├── phase1-polls-sources.md      # Certified 2027 poll waves & Loi 1977 provenance
│   ├── phase1-source-registry.md    # Live-verified APIs, parliamentary IDs, portraits & YouTube
│   ├── phase1-epistemology-design.md# Calibration benchmark, 12 topic briefs & 40-item quiz bank
│   ├── phase1-stances-calibration.md# Core-15 candidate stances & CHES cross-validation
│   └── phase1-initial-claims.md     # Symmetric 8×4 verbatim 2025–2026 campaign claim seed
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
├── pipeline/                        # Phase 1 (Completed & Verified): Python uv + Pydantic v2 pipeline
│   ├── README.md                    # Pipeline installation, CLI & test reference
│   ├── src/french_elections/        # Schemas, polls, citations, blinding, math, audits, exports, portraits, CLI
│   └── tests/                       # 433 deterministic offline unit & CLI tests
├── data/                            # Phase 1 (Verified Corpus, v0.1.0 Bundle & Baked Portraits)
│   ├── README.md                    # Corpus schemas, provenance & zero-hallucination rules
│   ├── raw/                         # Live-verified polls, candidates, IDs, sources, portraits & 32 claims
│   ├── calibration/                 # 28 fixed gold-standard calibration claims + L/R counterfactual frames
│   ├── seeds/                       # 12 flagship topic briefs, 40 blind quiz items & 180 Core-15 stances
│   ├── processed/                   # Materialized Loi 1977 polls, polling snapshot & 32 reconciled claims (`claims.json`)
│   ├── exports/                     # Published `v0.1.0/` open-data bundle (15 files) & 4-pillar `latest/audit_report.json`
│   └── portraits/                   # Baked enquete assets: 27 WebP plates, 26 Guilloché seals & manifest.json
├── web/                             # Phase 2 & 3: Bilingual FR/EN Next.js App Router (L’Enquête) + Standalone Docker
│   ├── README.md                    # Web architecture, commands, env vars, routes & Docker guide
│   ├── Dockerfile                   # Multi-stage Node 22-alpine standalone image (non-root :8080)
│   ├── messages/                    # Bilingual FR/EN UI copy (Imprimerie nationale micro-typography)
│   ├── scripts/sync-portraits.mjs   # Build-time copy from data/portraits/ -> gitignored public/portraits/
│   ├── tests/                       # 14 deterministic offline unit & route tests (Firestore mocks, CNIL gates)
│   └── src/                         # App Router routes (91 SSG pages + /api/quiz/stats + /api/health) & Zod/math core
└── infra/                           # Phase 3 (Built & Locally Verified): GCP europe-west9 Cloud Run + Firestore IaC
    ├── README.md                    # Operator runbook, EU data residency, cost breakdown & rollback guide
    ├── config.env.example           # Documented GCP project/region/scaling template (config.env is gitignored)
    ├── firestore.rules              # Deny-all direct client Firestore security rules
    ├── cloudbuild.yaml              # Cloud Build spec pushing to europe-west9 Artifact Registry
    └── 01..04-*.sh                  # Idempotent bootstrap, Cloud Run deploy, GCS exports & E2E CNIL audit scripts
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

# Verification gates (14 unit tests, 0 TS errors, 0 ESLint warnings, 91 SSG pages + API routes)
npm test && npx tsc --noEmit && npm run lint && npm run build
```

Or build and verify the production standalone Docker container locally from the repository root:

```bash
docker build -f web/Dockerfile -t french-elections-web:local .
docker run --rm -d --name fe-local -p 8089:8080 -e QUIZ_STATS_BACKEND=memory french-elections-web:local
infra/04-verify-production.sh http://127.0.0.1:8089 --smoke-write
docker stop fe-local
```

See [`web/README.md`](web/README.md) for routes, Firestore adapter environment variables, and CNIL privacy invariants, and [`infra/README.md`](infra/README.md) for the GCP `europe-west9` deployment runbook.

### Python Data & Epistemology Pipeline (`pipeline/`)

```bash
cd pipeline
uv run fe-pipeline validate-all    # 9/9 cross-file corpus, Loi 1977, citation & FR typography gates
uv run pytest -q                   # 433 deterministic offline unit & CLI tests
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
- **Phase 2 (Completed — *L’Enquête* Web Application with Live Veracity & 4-Pillar Self-Audit Hydration):** Full bilingual (FR/EN) Next.js `15.5` App Router web application (`web/`) implementing the **locked *L’Enquête* design system** and **12 Anti-Slop Design Laws** across all 5 views (Home 2D Compass with 5 Bret Victor lenses & 22-wave timeline scrubber, 12 Scientific Evidence Briefs with D3 empirical consensus plots, 26 Candidate Dossiers + 2–3 Candidate Side-by-Side Comparator, Adaptive `15+25` Blind Quiz + 5-widget Results + `1200×630` PNG Share Card + CNIL-compliant `/api/quiz/stats`, and Methodology + live 4-pillar `AuditReport` Self-Audit Suite including Calibration & Counterfactual Framing KPIs + JSON/CSV/BibTeX/APA Open-Data Exporter), hydrated live from `data/processed/claims.json`, `data/exports/latest/audit_report.json`, and `data/portraits/` (`14/14` unit tests, `91/91` SSG pages, `0` TS/ESLint errors, and Playwright `1440×900` & `390×844` checks confirming all 4 live audit pillars with `0` console/page/HTTP/overflow/Mode-Masqué-leak defects).
- **Phase 3 (Built & Locally Verified — Live GCP Provisioning Deferred):** Production Firestore Native 10-shard quiz stats adapter (`web/src/lib/quiz-stats-store.ts`), CNIL Art. 9 zero-PII abuse protection (`web/src/lib/quiz-protection.ts`, `localeCookie: false`), zero-cookie `/api/health` endpoint, Next.js `output: "standalone"` multi-stage Docker container (`web/Dockerfile` + `.dockerignore`), hardened `.gitignore` (`data/blind/` & `infra/config.env`), and idempotent GCP `europe-west9` (Paris) IaC & verification suite (`infra/`). Verified locally via `14/14` unit/route tests and standalone Docker container verification (`43/43` `infra/04-verify-production.sh --smoke-write` + `N=25` anonymity threshold checks, `0` `Set-Cookie` headers); live GCP provisioning is intentionally deferred until full project completion.

---

## Documentation Index

- [Decision Log (`docs/decisions.md`)](docs/decisions.md)
- [Design Taste, Editorial Craft & Anti-Slop Reference (`docs/design-taste-research.md`)](docs/design-taste-research.md)
- [Scientific Methodology (`docs/methodology.md`)](docs/methodology.md)
- [Technical & GCP Architecture (`docs/architecture.md`)](docs/architecture.md)
- [Phase-0 Visual Mockups Guide (`mockups/README.md`)](mockups/README.md)
- [Phase-1 Python Pipeline Guide (`pipeline/README.md` & `docs/phase1-pipeline.md`)](pipeline/README.md)
- [Phase-2 Bilingual Web Application Guide (`web/README.md`)](web/README.md)
- [Phase-3 GCP `europe-west9` Infrastructure & Runbook (`infra/README.md`)](infra/README.md)
- [Data Corpus & Provenance Guide (`data/README.md`)](data/README.md)
- [Phase-1 Release Summary (`docs/phase1-changelog.md`)](docs/phase1-changelog.md)
- [Consolidated Changelog (`docs/changelog.md`)](docs/changelog.md)
