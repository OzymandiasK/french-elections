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
├── README.md                        # Project overview & Phase-0 preview quickstart
├── docs/
│   ├── decisions.md                 # Full 39-point Design & Architecture Decision Log
│   ├── design-taste-research.md     # Anti-slop design research, French press craft & 12 v2 Laws
│   ├── methodology.md               # Scientific epistemology, rubrics, polling & quiz math
│   ├── architecture.md              # System, Python pipeline, Next.js & GCP europe-west9 design
│   └── changelog.md                 # Running progress & release log
├── mockups/                         # Phase 0: live interactive HTML/CSS/JS visual prototypes
│   ├── README.md                    # v2 & v1 mockup guide, shared JS contract & portrait credits
│   ├── v2/                          # Phase 0 v2: locked flagship, retained reserve & Sommaire
│   │   ├── index.html               # Open-paper Sommaire & live copperplate / Mode Masqué gallery
│   │   ├── 01-le-monde-enquete.html # Edition I: L’Enquête [Selected Flagship] (Le Monde × NYT × FT)
│   │   ├── 02-la-revue-monographe.html # Edition II: La Revue (Le Grand Continent × Stripe Press × Tufte)
│   │   ├── 03-l-instrument-clarte.html # Edition III: L’Instrument [Retained Reserve] (Apple × Rams × Victor)
│   │   └── shared/                  # v2 layer (data-v2.js, portraits-v2.js, switcher-v2.js)
│   ├── shared/                      # Core pure dataset & calculation engine (data.js, engine.js) + v1 legacy helpers
│   ├── index.html                   # Phase 0 v1 archive launcher
│   └── 01..05-*.html                # Phase 0 v1 initial 5-direction archive (superseded by mockups/v2/)
├── pipeline/                        # Phase 1 (Planned): Python (uv + Pydantic v2) ingestion & blinding
├── data/                            # Phase 1 (Planned): Git-versioned validated JSON/Parquet corpus
├── web/                             # Phase 2 (Planned): Bilingual Next.js (App Router) + Tailwind + D3/SVG
└── infra/                           # Phase 3 (Planned): GCP europe-west9 Cloud Run + Firestore IaC
```

---

## Quickstart: Preview Locked Visual System (`mockups/v2/`)

**Visual Identity Locked (`D35`):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) is the selected flagship design system for Phase 2; **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is preserved in `mockups/v2/` as a retained reserve reference. All Phase-0 prototypes require zero build step and zero external image fetches (all 12 engraved monochrome portraits are embedded as self-contained WebP data URIs), working identically over `file://` or a local HTTP server:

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

- **Phase 0 (Completed — Visual Identity Locked):** Foundational documentation + primary-source anti-slop & French editorial craft research ([`docs/design-taste-research.md`](docs/design-taste-research.md)) + 3 verified Phase-0 v2 prototypes (`mockups/v2/`) with 12 Wikimedia Commons monochrome copperplate-lithograph portraits & Engraved Archival Guilloché Blind Seals. **Locked Flagship:** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`); **Retained Reserve:** **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`), with all v2 editions and the v1 archive preserved intact.
- **Phase 1 (Next Up / Active):** Python data-engineering & blinded verification pipeline (`pipeline/`), real 2027 poll ingestion, candidate qualification (`≥ 2%` in ≥ 3 waves across ≥ 2 certified institutes), automated monochrome copperplate-lithograph press portrait pipeline, and initial symmetric verified claim corpus.
- **Phase 2:** Full bilingual (FR/EN) Next.js web application (`web/`) implementing the **locked *L’Enquête* design system** and **12 Anti-Slop Design Laws** across all 5 views (Compass, Topics/Briefs, Compare, Adaptive Quiz + Results, Methodology & Open Data).
- **Phase 3:** GCP `europe-west9` (Paris) serverless deployment (Cloud Run + Firestore + Cloud Storage + optional native GCP rate limiting / reCAPTCHA Enterprise) and end-to-end verification.

---

## Documentation Index

- [Decision Log (`docs/decisions.md`)](docs/decisions.md)
- [Design Taste, Editorial Craft & Anti-Slop Reference (`docs/design-taste-research.md`)](docs/design-taste-research.md)
- [Scientific Methodology (`docs/methodology.md`)](docs/methodology.md)
- [Technical & GCP Architecture (`docs/architecture.md`)](docs/architecture.md)
- [Phase-0 Visual Mockups Guide (`mockups/README.md`)](mockups/README.md)
- [Changelog (`docs/changelog.md`)](docs/changelog.md)
