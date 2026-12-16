# Design & Architecture Decision Log

**Project:** France 2027 — Bas les masques (internal slug: `french-elections`)  
**Date Established:** 2026-12-15  
**Source:** Structured 39-question architecture & methodology interview.

---

## Area 1: Scope, Audience & Governance

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D01 | **Languages** | Bilingual **French & English from day one** (`/fr`, `/en`). All UI copy, claim summaries, evidence syntheses, and quiz items translated; verbatim French primary quotes preserved alongside English translations. |
| D02 | **Electoral & Legal Disclosures** | Standard academic disclaimers & public methodology notice, plus full 1977 French polling-law metadata (pollster, fieldwork dates, sample size, margin of error, commissioner). No automated 48-hour pre-election silence freeze. |
| D03 | **Repository & Governance** | Private GitHub repository during initial development, structured cleanly (zero committed secrets, public-ready docs & methodology) so it can be flipped to public once ready. *(Implemented: `.gitignore` and `.dockerignore` exclude the entire `data/blind/` directory, `data/cache/`, `.env*`, and `infra/config.env`; zero secrets or PII committed.)* |
| D04 | **Candidate Lifecycle** | Candidates qualifying (`≥ 2%`) remain preserved in the dataset with status badges (`Active`, `Withdrawn`, `Below Threshold`, `Non-Qualified`). Once the Conseil constitutionnel publishes the official 500-*parrainages* list, only active official candidates show by default, with a toggle to show archived/withdrawn candidates. |
| D05 | **Polling Eligibility & Aggregation** | Certified *Commission des sondages* pollsters only. Inclusion requires `≥ 2%` in at least **3 distinct poll waves** across **≥ 2 different institutes** within a rolling **90-day window**. Headline polling % uses a recency-weighted average of main-scenario hypotheses, transparently noting multi-hypothesis assumptions in tooltips/profiles. |

---

## Area 2: Scientific Epistemology & Fact-Checking Methodology

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D06 | **Claim Taxonomy** | Every logged statement is classified into 4 explicit types: **(1) Empirical Facts**, **(2) Causal / Policy-Effect Claims**, **(3) Fiscal / Legal Feasibility**, and **(4) Normative Values**. Types 1–3 receive veracity scores (separately filterable); Type 4 routes strictly to political compass positioning. |
| D07 | **2D Scoring Rubric** | Every verifiable claim gets two orthogonal scores: **(A) Empirical Support** (`0–100%` mapped to 5 tiers: *Contradicted*, *Mostly Contradicted*, *Mixed/Nuanced*, *Mostly Supported*, *Supported*) and **(B) Evidence & Consensus Strength** (`High`, `Moderate`, `Contested`, `Insufficient Data`). |
| D08 | **Headline Veracity Aggregation** | Consensus-weighted mean across systematically sampled verifiable claims: `High = 1.0`, `Moderate = 0.6`, `Contested = 0.25`, `Insufficient Data = excluded`. Tooltip displays `Veracity %` alongside claim count `N`, with click-through breakdown by claim type. |
| D09 | **Evidence Hierarchy** | Explicit **4-Tier Evidence Pyramid** tagged on every citation: **Tier 1** (peer-reviewed meta-analyses, systematic reviews, IPCC) → **Tier 2** (individual peer-reviewed studies & independent public bodies: INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE) → **Tier 3** (academic working papers: NBER, CEPR, HAL & institutional models: OFCE, OECD, IMF) → **Tier 4** (think tanks & expert commentary, always labeled with funding/orientation disclosure and never sufficient alone to override Tiers 1–2). |
| D10 | **Scientific Disagreement** | Contested claims display a structured **"Schools of Thought / Consensus Spectrum"** card mapping underlying assumptions of each empirical camp, linking peer-reviewed literature on each side, and plotting where the candidate's claim sits relative to the plausible empirical range. |
| D11 | **Anti-Cherry-Picking Sampling** | **Stratified symmetric baseline** auditing every qualifying candidate's official program across the same core domains (Economy & Tax, Budget & Debt, Energy & Climate, Immigration, Security & Justice, Education, Health, Europe & Foreign Policy), PLUS major public/media statements logged separately with a visible `Program vs. Public Statements` filter. |
| D12 | **Anti-Bias Verification Protocol** | Mandatory **Blind (candidate-masked) evaluation** (candidate identity stripped until scoring is locked) AND mandatory **Steelman + Counter-Evidence** sections on every claim dossier. |

---

## Area 3: Data Collection, Epistemic Pipeline & Anti-Hallucination Rigor

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D13 | **Pipeline Orchestration** | **Fully automated multi-stage blinded adversarial pipeline** (no pre-publish manual bottleneck; user reviews and overrides directly in the final product): (1) Extract verbatim claims & rewrite into neutral, de-identified propositions; (2) Programmatic source retrieval; (3) Independent cross-model Steelman & Critique passes; (4) Blinded judge 2D scoring; (5) Re-link candidate identity after lock. |
| D14 | **Anti-Hallucination Citation Gate** | Strict programmatic gate wired to federated academic & French institutional APIs (**OpenAlex, Semantic Scholar, Crossref DOI, HAL, INSEE, Eurostat, Cour des comptes, Vie-publique, IPP, IPCC/ADEME/RTE**). Any citation failing live DOI/URL resolution or passage verification is rejected; ungrounded claims default to `Insufficient Data`. |
| D15 | **Candidate Source Scope** | All 4 primary source streams: (1) Official 2027 manifestos/programs; (2) Major public statements (TV/radio debates, interviews, official social media); (3) **Parliamentary & EU voting records** (Assemblée nationale, Sénat, European Parliament open data) for "Stated Program vs. Voting Record" consistency checks; (4) 2022–2026 party platforms as clearly labeled pre-manifesto context until official 2027 programs release. |
| D16 | **Longitudinal Claim Versioning** | Immutable claim records with statement date, archived source snapshot (e.g., Wayback Machine URL), and evaluation timestamp. Program revisions or verdict updates from new research append linked revision entries preserving full history. |
| D17 | **Self-Bias & Reliability Audits** | Technical/scientific design delegated to agent: implement a lean, transparent audit suite published on the Methodology page covering (1) **Coverage Symmetry** across candidates/domains, (2) **Fixed Calibration Benchmark** (~25–30 canonical facts) to catch prompt drift, (3) **Counterfactual Left/Right Framing Tests**, and (4) **Cross-Model Inter-Rater Reliability** (Krippendorff's $\alpha$ between Gemini and Claude). |
| D18 | **Open Data & Citations** | Downloadable versioned **JSON & CSV** datasets plus **BibTeX / APA** citation exports (centralized in the Methodology & Open Data tab with user-friendly filters per D25). |
| D19 | **Candidate Visual Portraits** | **Uniform monochrome copperplate-lithograph press portraits** (`#181D23` charcoal ink on `#F7F4EC` warm archival paper, normalized from verified Wikimedia Commons open-license portraits with full colophon attribution under editorial *droit à l’information*) paired with **Engraved Archival Guilloché Blind Seals** for *Mode Masqué* (`D39`) — permanently banning flat clip-art vector avatars, eliminating press-photo lighting/color bias, and guaranteeing visual parity across all candidates inside circular compass nodes. |

---

## Area 4: 2D Political Compass, Spatial Modeling & Interactive UX

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D20 | **Coordinate Construction** | **Shared mathematical rubric + academic calibration**: every candidate is scored on the exact same standardized policy items as the user quiz (backed by verbatim program/vote citations), computing `(X, Y)` transparently and cross-validating against **Chapel Hill Expert Survey (CHES)** and **Manifesto Project (MARPOR)** datasets. |
| D21 | **Axis Labels & Polarity** | Neutral political-science axis-end labels only (no loaded quadrant labels): `X` = *State Intervention & Redistribution ↔ Free Market & Deregulation* (FR: *Interventionnisme & redistribution ↔ Économie de marché*); `Y` (up = higher cultural liberalism) = *Cultural Traditionalism & Authority ↔ Cultural Liberalism & Autonomy* (FR: *Traditionalisme & autorité ↔ Libéralisme culturel & autonomie*), with hoverable axis definitions. |
| D22 | **Compass Visual Encoding** | Circular portraits with **no name until hover**; **gentle square-root circle scaling by polling %**; **smooth algorithmic left-to-right color gradient ring** driven by X-axis inclination; smart anti-overlap collision handling with exact-coordinate anchors on clusters. |
| D23 | **Home Compass Interactive Lenses** | Compact control bar with all 5 lenses: (1) Policy Domain filter, (2) Claim Source toggle (Program vs. Public), (3) Claim Type toggle, (4) Campaign Timeline scrubber, (5) Show Withdrawn/Archived toggle. |
| D24 | **Candidate Dossier & Comparator** | Full 5-module experience: (1) Structured Dossier Overview (2D veracity, polling trend, coordinate audit), (2) Filterable Claim Explorer, (3) Stated Program vs. Voting Record tab, (4) Side-by-Side Candidate Comparator (2–3 candidates), (5) Macro & Fiscal Reality Check summary vs. institutional costings. |
| D25 | **Progressive Disclosure & Exports** | **2-layer claim UX** (Layer 1: At-a-Glance Card → Layer 2: Full Scientific Breakdown including Steelman, Counter-Evidence, Schools-of-Thought, revision history, and Tier 1–4 clickable citations). All **Data Exports** (CSV/JSON/BibTeX) live exclusively on the **Methodology & Open Data** tab with user-friendly filters. |
| D26 | **Topics / Evidence Briefs Tab** | Dedicated tab featuring ~10–15 flagship 2027 scientific debates (pensions, nuclear vs. renewables, debt/deficit, wealth tax, immigration fiscal impact, etc.), presenting the empirical consensus range first and plotting all candidates' claims directly onto that scale. |

---

## Area 5: Political Compass Quiz, Psychometrics & Privacy-Preserving Analytics

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D27 | **Quiz Structure** | **15 core balanced reverse-coded questions** (~2 min) to unlock full results immediately, followed by an optional **"Deepen Precision"** stream (`1` to `N` extra high-information questions) that the user can **stop at any time** while watching coordinates & matches refine live. 5-point Likert + separate `No Opinion / Skip` + optional `2× Important` toggle. |
| D28 | **Quiz × Science Integration** | Strictly candidate-blind, un-nudged quiz while answering. On the Results page: show each candidate's **Veracity %** alongside **Alignment %**, plus an opt-in **"See what scientific literature says about the empirical topics in your quiz"** accordion. |
| D29 | **Candidate Matching Math** | **Hybrid transparent matching**: rank candidates by weighted multi-dimensional L1 issue agreement (respecting `2×` stars, excluding skipped items, preventing opposing views from cancelling out), while plotting the user on the 2D compass with an expandable "Where you agree / disagree" item breakdown. |
| D30 | **Privacy & Bot Protection** | Zero logins, zero cookies, zero IP storage, zero PII (strict CNIL / GDPR Art. 9 compliance). Strictly anonymized quiz aggregates (binned X/Y density cells, per-question Likert counts, top-match counts) with atomic update if the user uses Deepen Precision (preventing double-counting). Use native GCP protections (Cloud Run rate limiting / optional invisible reCAPTCHA Enterprise) rather than heavy third-party bot tooling. Clearly label respondent stats as an opt-in web sample. *(Implemented: 10-shard Firestore Native / memory adapter with dot-safe Likert keys, `45s` single-flight cache, `N >= 25` gating, `localeCookie: false` / `0` `Set-Cookie` headers, `16 KiB` cap + unkeyed `600/min` burst limiter, deny-all client `infra/firestore.rules`, and opt-in reCAPTCHA Enterprise disabled by default via `RECAPTCHA_ENTERPRISE_ENABLED=false` to preserve pure zero-cookie posture.)* |
| D31 | **Post-Quiz Results Dashboard** | Full 5-widget results experience: (1) Live "You on the Compass" dot + anonymous Respondent Density Heatmap/Contours, (2) Ranked Candidate Alignment + Veracity + Polling list, (3) Per-Question Respondent Histograms, (4) Top-Match Distribution chart, (5) Privacy-safe downloadable PNG Share Card / stateless quantized share URL. |

---

## Area 6: Technical Architecture, GCP Infrastructure, AI Pipeline & Visual Craft

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D32 | **Web & Pipeline Stack** | User is a data engineer — delegated best-practice choice: **Next.js (App Router) + TypeScript + Tailwind CSS + custom D3/SVG** for the web app (`next-intl` FR/EN, Zod validation), paired with a native **Python (`uv`, Pydantic v2, pytest)** data-engineering & verification pipeline. |
| D33 | **GCP Architecture** | **Lean Serverless EU GCP (`europe-west9` Paris)**: Cloud Run (scales to zero, auto-scales for debate spikes) + Firestore (pre-aggregated anonymous quiz buckets) + Git-versioned validated JSON/Parquet corpus + Cloud Storage for open-data bundles (~\$0–\$15/mo typical). *(Built & locally verified via standalone `web/Dockerfile` + idempotent `infra/` scripts; live GCP provisioning intentionally deferred until full completion.)* |
| D34 | **Local LLM Execution Model** | Data collection & blinded verification run **locally** using the user's **Gemini AI Ultra** and **Claude Max x5** subscriptions via structured stage-handoff artifacts + deterministic Python citation/schema validators, giving genuine cross-model-family adversarial verification at minimal marginal API cost. **Hybrid Overflow & Scale Extension (Planned `v0.3.0`):** Pure-reasoning stateless blinded stages (Stage-1 framing neutralization, isolated Stage-2 Steelman/Critique on grounded citation packets, Stage-3 Opus 2D scoring, Stage-4 escalation adjudication, and recurring `D17` calibration audits) may optionally execute via the **Anthropic Message Batches API** (`50%` batch discount + prompt caching, funded by monthly Claude Console API credits via local-only `ANTHROPIC_API_KEY`), emitting the exact same `claude_batch_XXX_scores.json` / `claude_*_scores.json` schema without modifying downstream `CitationGate`, reconciliation, or relink steps. Interactive Claude Max / deterministic Python retrieval remains primary for live web-search citation scouting (Stage 1). |
| D35 | **Visual Identity Exploration & Lock** | **Completed & Locked (Phase 0 v2):** After a 5-direction v1 baseline (`mockups/01–05*.html`) and an anti-slop redesign producing 3 contrasting v2 flagship editions (`mockups/v2/`), the user locked **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html` — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times*: warm broadsheet `#FBF9F5`, *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* French micro-typography, front-page *Titraille*, Bret Victor inline lens prose, NYT direct canvas annotations, monochrome copperplate-lithograph press portraits + Engraved Archival Guilloché Blind Seals, quiet gold-ochre timeline rail, Mediapart-style documentary claim sheet, governed by the 12 Anti-Slop Design Laws in [`docs/design-taste-research.md`](./design-taste-research.md)) as the **Flagship Design System** for Phase 2. **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html` — *Apple Deference × Dieter Rams × Bret Victor Magic Ink*) is preserved in `mockups/v2/` as a **Retained Reserve Reference** (alongside the v2 Sommaire, Edition II, and the v1 archive). |
| D36 | **Project Name & Phased Plan** | Public brand: **France 2027 — Bas les masques**; internal slug: **`french-elections`** (paths, packages, CLI, GCP resources). Phased sequence: **Phase 0** (Docs + Visual Mockups — *Completed & Locked*) → **Phase 1** (Python Data/Blinding Pipeline + Real 2027 Polls/Candidates/Corpus + Baked Portraits — *Built & Verified; awaiting final blind batch reconciliation*) → **Phase 2** (Full Bilingual Next.js Web App — *Completed in `web/`*) → **Phase 3** (Firestore Adapter, Standalone Docker & GCP `europe-west9` IaC — *Built & Locally Verified; live GCP deferred*). |

---

## Area 7: Media Ingestion, Mockup Scope & Signature UX Extensions (D37–D39)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D37 | **YouTube TV & Debate Ingestion** | Curated, balanced roster of French TV/radio replay channels (France 2, TF1, France Inter, BFMTV, LCI, Public Sénat/LCP) and major long-form interview channels (e.g., HugoDécrypte, Thinkerview). Use **Gemini native multimodal YouTube URL analysis** for primary claim, speaker, on-screen visual, and timestamp extraction, paired with deterministic **`yt-dlp` caption/transcript verification** to prevent timestamp drift or misquoting. On the website, link exact `?t=...` timestamps with an optional zero-cookie click-to-load `youtube-nocookie.com` facade in Layer 2. |
| D38 | **Phase-0 Mockup Fidelity** | Build **5 live interactive HTML/CSS/JS prototypes** in `mockups/` focused specifically on the **Home-Page Cartesian Compass, Stylized Portraits, Filter Bar & Hover Tooltip** (with a unified top switcher bar) so aesthetic direction is validated fast before designing secondary views. |
| D39 | **Signature Anti-Bias UX ("Mode Masqué")** | Include an interactive **"Mode Masqué / Bas les masques"** toggle across the Compass, Topics Briefs, and Claim Explorer: visitors can mask candidate portraits and names (showing neutral masks/IDs like `Candidat A, B, …`) to evaluate claims and scientific verdicts completely blind, then click **"Bas les masques!"** to reveal who said what. |
