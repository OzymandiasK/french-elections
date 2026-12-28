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
| D14 | **Anti-Hallucination Citation Gate** | Strict programmatic gate wired to federated academic & French institutional APIs (**OpenAlex, Crossref DOI, HAL, INSEE, Eurostat, Cour des comptes, Vie-publique, IPP, IPCC/ADEME/RTE**). Any citation failing live DOI/URL resolution or passage verification is rejected; ungrounded claims default to `Insufficient Data`. *(v0.3.3, P3-14: Semantic Scholar was never in the code and is removed from this list. The live resolvers are Crossref, OpenAlex, HAL, a direct HTTP fetch, EU CELLAR and Wayback.)* |
| D15 | **Candidate Source Scope** | All 4 primary source streams: (1) Official 2027 manifestos/programs; (2) Major public statements (TV/radio debates, interviews, official social media); (3) **Parliamentary & EU voting records** (Assemblée nationale, Sénat, European Parliament open data) for "Stated Program vs. Voting Record" consistency checks; (4) 2022–2026 party platforms as clearly labeled pre-manifesto context until official 2027 programs release. *(Note 2026-12-17: for quiz positions, `D49` replaces this scope. Social media are outside, and texts before 2024-07-08 are history only.)* |
| D16 | **Longitudinal Claim Versioning** | Immutable claim records with statement date, archived source snapshot (e.g., Wayback Machine URL), and evaluation timestamp. Program revisions or verdict updates from new research append linked revision entries preserving full history. |
| D17 | **Self-Bias & Reliability Audits** | Technical/scientific design delegated to agent: implement a lean, transparent audit suite published on the Methodology page covering (1) **Coverage Symmetry** across candidates/domains, (2) **Fixed Calibration Benchmark** (~25–30 canonical facts) to catch prompt drift, (3) **Counterfactual Left/Right Framing Tests**, and (4) **Cross-Model Inter-Rater Reliability** (Krippendorff's $\alpha$ between Gemini and Claude). |
| D18 | **Open Data & Citations** | Downloadable versioned **JSON & CSV** datasets plus **BibTeX / APA** citation exports (centralized in the Methodology & Open Data tab with user-friendly filters per D25). |
| D19 | **Candidate Visual Portraits** | **Uniform monochrome copperplate-lithograph press portraits** (`#181D23` charcoal ink on `#F7F4EC` warm archival paper, normalized from verified Wikimedia Commons open-license portraits with full colophon attribution under editorial *droit à l’information*) paired with **Engraved Archival Guilloché Blind Seals** for *Mode Masqué* (`D39`) — permanently banning flat clip-art vector avatars, eliminating press-photo lighting/color bias, and guaranteeing visual parity across all candidates inside circular compass nodes. |

---

## Area 4: 2D Political Compass, Spatial Modeling & Interactive UX

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D20 | **Coordinate Construction** | **Shared mathematical rubric + academic calibration**: every candidate is scored on the exact same standardized policy items as the user quiz (backed by verbatim program/vote citations), computing `(X, Y)` transparently and cross-validating against **Chapel Hill Expert Survey (CHES)** and **Manifesto Project (MARPOR)** datasets. *(Note 2026-12-17: under `D49`, votes stay in the parliamentary check and set no position.)* |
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
| D29 | **Candidate Matching Math** | **Hybrid transparent matching**: rank candidates by weighted multi-dimensional L1 issue agreement (respecting `2×` stars, excluding skipped items, preventing opposing views from cancelling out), while plotting the user on the 2D compass with an expandable "Where you agree / disagree" item breakdown. *(The L1 formula is replaced by `D48`. The other parts stay valid.)* |
| D30 | **Privacy & Bot Protection** | Zero logins, zero cookies, no IP address in the counters. *(Corrected 2026-12-27: the earlier text said "zero IP storage, zero PII". The Cloud Run request log keeps the IP address and time of each request for 30 days. Nobody checked legal compliance.)* Quiz aggregates (binned X/Y density cells, per-question Likert counts, top-match counts) with atomic update if the user uses Deepen Precision (preventing double-counting). Use native GCP protections (Cloud Run rate limiting / optional invisible reCAPTCHA Enterprise) rather than heavy third-party bot tooling. Clearly label respondent stats as an opt-in web sample. *(Implemented: 10-shard Firestore Native / memory adapter with dot-safe Likert keys, `45s` single-flight cache, `N >= 25` gating, `localeCookie: false` / `0` `Set-Cookie` headers, `16 KiB` cap + unkeyed `600/min` burst limiter, deny-all client `infra/firestore.rules`, and opt-in reCAPTCHA Enterprise disabled by default via `RECAPTCHA_ENTERPRISE_ENABLED=false` to preserve pure zero-cookie posture.)* |
| D31 | **Post-Quiz Results Dashboard** | Full 5-widget results experience: (1) Live "You on the Compass" dot + anonymous Respondent Density Heatmap/Contours, (2) Ranked Candidate Alignment + Veracity + Polling list, (3) Per-Question Respondent Histograms, (4) Top-Match Distribution chart, (5) Privacy-safe downloadable PNG Share Card / stateless quantized share URL. |

---

## Area 6: Technical Architecture, GCP Infrastructure, AI Pipeline & Visual Craft

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D32 | **Web & Pipeline Stack** | User is a data engineer — delegated best-practice choice: **Next.js (App Router) + TypeScript + Tailwind CSS + custom D3/SVG** for the web app (`next-intl` FR/EN, Zod validation), paired with a native **Python (`uv`, Pydantic v2, pytest)** data-engineering & verification pipeline. |
| D33 | **GCP Architecture** | **Lean Serverless EU GCP (`europe-west9` Paris)**: Cloud Run (scales to zero, auto-scales for debate spikes) + Firestore (pre-aggregated anonymous quiz buckets) + Git-versioned validated JSON/Parquet corpus + Cloud Storage for open-data bundles (~\$0–\$15/mo typical). *(Built & locally verified via standalone `web/Dockerfile` + idempotent `infra/` scripts; live GCP provisioning intentionally deferred until full completion.)* |
| D34 | **Local LLM Execution Model** | Data collection & blinded verification run **locally** using the user's **Gemini AI Ultra** and **Claude Max x5** subscriptions via structured stage-handoff artifacts + deterministic Python citation/schema validators, giving genuine cross-model-family adversarial verification at minimal marginal API cost. **Hybrid Overflow & Scale Extension (Planned `v0.4.0`):** Pure-reasoning stateless blinded stages (Stage-1 framing neutralization, isolated Stage-2 Steelman/Critique on grounded citation packets, Stage-3 Opus 2D scoring, Stage-4 escalation adjudication, and recurring `D17` calibration audits) may optionally execute via the **Anthropic Message Batches API** (`50%` batch discount + prompt caching, funded by monthly Claude Console API credits via local-only `ANTHROPIC_API_KEY`), emitting the exact same `claude_batch_XXX_scores.json` / `claude_*_scores.json` schema without modifying downstream `CitationGate`, reconciliation, or relink steps. Interactive Claude Max / deterministic Python retrieval remains primary for live web-search citation scouting (Stage 1). |
| D35 | **Visual Identity Exploration & Lock** | **Completed & Locked (Phase 0 v2; 2026-12-16 50%-brighter ivory paper refinement):** After a 5-direction v1 baseline (`mockups/01–05*.html`) and an anti-slop redesign producing 3 contrasting v2 flagship editions (`mockups/v2/`), the user locked **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html` — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times*: crisp archival ivory broadsheet `#FDFCFA` / recessed `#F9F7F3` / masked `#FAF8F4`, refined 50% closer to white from `#FBF9F5` / `#F2EEE6` / `#F5F1E8` with re-baked `27` portrait plates and `26` Guilloché seals, *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* French micro-typography, front-page *Titraille*, Bret Victor inline lens prose, NYT direct canvas annotations, monochrome copperplate-lithograph press portraits + Engraved Archival Guilloché Blind Seals, quiet gold-ochre timeline rail, Mediapart-style documentary claim sheet, governed by the 12 Anti-Slop Design Laws in [`docs/design-taste-research.md`](./design-taste-research.md)) as the **Flagship Design System** for Phase 2. **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html` — *Apple Deference × Dieter Rams × Bret Victor Magic Ink*) is preserved in `mockups/v2/` as a **Retained Reserve Reference** (alongside the v2 Sommaire, Edition II, and the v1 archive). |
| D36 | **Project Name & Phased Plan** | Public brand: **France 2027 — Bas les masques**; internal slug: **`french-elections`** (paths, packages, CLI, GCP resources). Phased sequence: **Phase 0** (Docs + Visual Mockups — *Completed & Locked*) → **Phase 1** (Python Data/Blinding Pipeline + Real 2027 Polls/Candidates/Corpus + Baked Portraits — *Built & Verified; awaiting final blind batch reconciliation*) → **Phase 2** (Full Bilingual Next.js Web App — *Completed in `web/`*) → **Phase 3** (Firestore Adapter, Standalone Docker & GCP `europe-west9` IaC — *Built & Locally Verified; live GCP deferred*). |

---

## Area 7: Media Ingestion, Mockup Scope & Signature UX Extensions (D37–D39)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D37 | **YouTube TV & Debate Ingestion** | Curated, balanced roster of French TV/radio replay channels (France 2, TF1, France Inter, BFMTV, LCI, Public Sénat/LCP) and major long-form interview channels (e.g., HugoDécrypte, Thinkerview). Use **Gemini native multimodal YouTube URL analysis** for primary claim, speaker, on-screen visual, and timestamp extraction, paired with deterministic **`yt-dlp` caption/transcript verification** to prevent timestamp drift or misquoting. On the website, link exact `?t=...` timestamps with an optional zero-cookie click-to-load `youtube-nocookie.com` facade in Layer 2. **Revised by the owner on 2026-12-18 (retrieval protocol v1):** the captions, the guest check and gate G3 find the passages. Gemini 3.8 Flash on Vertex AI watches each published video quote (the clip from 15 s before to 15 s after) and gives the words and the speaker. A video quote counts only if both agree (gate G11); else it is "not verified" and sets no position. |
| D38 | **Phase-0 Mockup Fidelity** | Build **5 live interactive HTML/CSS/JS prototypes** in `mockups/` focused specifically on the **Home-Page Cartesian Compass, Stylized Portraits, Filter Bar & Hover Tooltip** (with a unified top switcher bar) so aesthetic direction is validated fast before designing secondary views. |
| D39 | **Signature Anti-Bias UX ("Mode Masqué")** | Include an interactive **"Mode Masqué / Bas les masques"** toggle across the Compass, Topics Briefs, and Claim Explorer: visitors can mask candidate portraits and names (showing neutral masks/IDs like `Candidat A, B, …`) to evaluate claims and scientific verdicts completely blind, then click **"Bas les masques!"** to reveal who said what. |

---

## Area 8: `v0.2.1` Editorial Polish, Anti-Bias UX & Keyless CD (D40–D44)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D40 | **Unified Anti-Bias Pre-Results Quiz Checkpoint & Domain-Interleaved Randomization** | Unify Core-15 (`1..15`) and Deepen Precision (`16..40`) inside a single full-focus question UI (`QuizWorkspace.tsx` + `ordering.ts`, eliminating the legacy compact `DeepenPrecisionPanel.tsx`). Insert a strictly candidate-blind **Pre-Results Checkpoint** after Q15 so respondents can choose to deepen without anchoring or confirmation bias, with a persistent stop-anytime CTA (`Escape`) and single atomic `core_completion` submission (zero double-counting). Randomize Core-15 client-side via domain-interleaved Fisher-Yates (`shuffleCoreItemsInterleaved`, zero adjacent same-domain pairs when feasible) and apply domain-aware close-tie alternation (`selectNextDeepenItemDomainAware`) during deepening. *(Spec: [`docs/v0.2.1-quiz-ux.md`](./v0.2.1-quiz-ux.md).)* |
| D41 | **Contract P Archival Ivory Palette (`-35%` Beige) & Cool *Mode Masqué* (`--surface-canvas`)** | Adopt **Contract P** paper grounds across CSS, SVG, canvas, and re-baked `enquete` portraits/seals: `--paper: #FEFDFC` (`-35%` closer to `#FFFFFF` from `#FDFCFA`), `--paper-recessed: #FBFAF7`, and cool archival mist `--paper-masked: #F8F9FA` (`R < G < B`, eliminating yellow/beige shift when toggling *Mode Masqué*). Define `--surface-canvas: var(--paper)` on `:root` and `--surface-canvas: var(--paper-masked)` on `body[data-masked="true"]` so SVG halos, dots, and controls adapt automatically in pure CSS, and re-bake all `27` WebP portrait plates + `26` Guilloché seals (`#F8F9FA`). *(Audit & sign-off: [`docs/v0.2.1-visual-artifact-audit.md`](./v0.2.1-visual-artifact-audit.md).)* |
| D42 | **Primary-Default Kernel-Smoothed Candidate Polling Curve** | Default `PollingTrendChart.tsx` to `Hypothèses principales` (`resolveInitialPrimaryOnly`, falling back automatically to all waves for 0-primary alt-only contenders such as `ruffin`, `faure`, `knafo`, `darmanin`) with a Bret Victor inline lens toggle (`Hypothèses principales / Toutes les hypothèses`). Replace the raw point-to-point polyline with a deterministic Nadaraya–Watson Gaussian kernel-smoothed trend line (`computeSmoothedPollingTrend`, span-adaptive bandwidth `14–18` days aligned with the 21-day half-life average, adaptive gap bridging, convex-hull `[0, 100]` guarantee, subtle `±` weighted dispersion whisper band), and apply Unicode accent-insensitive `redactHypothesisLabel()` in *Mode Masqué*. *(Spec: [`docs/v0.2.1-polling-chart.md`](./v0.2.1-polling-chart.md).)* |
| D43 | **Zero-Em-Dash & Neutral Editorial Copy Hydration Policy (`typography.ts` + `data.ts`)** | Enforce **zero literal em dashes (`—` / `\u2014`)** across every rendered page (`document.title` and `document.body.innerText`, FR & EN) via clean editorial punctuation (` · `, `,`, `:`, `–`) plus deterministic build-time hydration normalization (`stripEmDashesDeep` in `web/src/lib/typography.ts` + `web/src/lib/data.ts`, keeping `data/exports/v0.2.0/` checksums immutable). Remove `"Gemini × Claude"` site-wide and neutralize AI-model mentions outside `/[locale]/methode` (`neutralizeAiModelNames`, strictly preserving human proper names such as *Claude Malhuret* and *Jean-Claude Juncker*) while preserving clean methodological prose on `/[locale]/methode`. |
| D44 | **Keyless GitHub Actions WIF CD (`.github/workflows/cd.yml` + `infra/06-setup-github-wif.sh`)** | Deploy to GCP `europe-west9` (Paris) with **zero long-lived service-account JSON keys** via GitHub OIDC Workload Identity Federation (`google-github-actions/auth@v2`), repository-locked OIDC condition (`assertion.repository == '<OWNER>/<REPO>'`), separate least-privilege deployer SA (`french-elections-cd-sa`) with runtime-SA-scoped `roles/iam.serviceAccountUser`, non-cancelling concurrency, ephemeral `chmod 600` `$RUNNER_TEMP/config.env`, private staging (`--private`) → human-approved `production` Environment promotion (`--public --skip-build`), read-only post-deploy verification, and 6-layer `NEXT_PUBLIC_CONTACT_EMAIL` propagation. *(Spec: [`docs/v0.2.1-gcp-cicd.md`](./v0.2.1-gcp-cicd.md).)* |

---

## Area 9: `v0.2.2` Unified Light Ground, Editorial Dark Mode & Hero Quiz CTA (D45–D47)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D45 | **Unified Cool `#F8F9FA` Light Ground & Zero-Tint-Shift *Mode Masqué*** | Adopt the neutral-cool archival mist `#F8F9FA` (`--paper`, `--paper-recessed: #F1F3F5`) site-wide in Light Mode and lock `--paper-masked: var(--paper)` and `--masthead-bg-masked: var(--masthead-bg)` in both Light (`#F8F9FA`) and Dark (`#12161B`) modes so toggling *À l’aveugle* / *Bas les masques* produces zero background color jump (signaling blind mode solely via Guilloché seals, the ochre masthead hairline, and `.masked-ribbon`). Update `STYLE_PRESETS["enquete"]` (`paper_hex="#F8F9FA"`, `vellum_hex="#F8F9FA"`), `web/src/app/icon.svg`, and `shareCard.ts`, and re-bake all `27` WebP candidate plates to match the `26` `#F8F9FA` Guilloché seals. *(Report: [`docs/v0.2.2-dark-mode-and-hero-cta.md`](./v0.2.2-dark-mode-and-hero-cta.md).)* |
| D46 | **Zero-Cookie OS-Aware Editorial Dark Mode (*Édition Nuit*, `#12161B`)** | Implement a calibrated prestige-press slate-obsidian dark edition (`--paper: #12161B`, `--paper-recessed: #181D24`, `--paper-elevated: #1C222B`, `--ink: #F1F3F5`, `--accent: #4DA6D4`, `--ochre: #DDA932`, dark-calibrated mineral spectrum rings, charts, drawers, and `shareCard.ts` PNG export) driven simultaneously by `@media (prefers-color-scheme: dark) :root:not([data-theme="light"])` (zero-FOUC initial SSR paint with no inline script) and explicit `:root[data-theme="dark"]` / `:root[data-theme="light"]` overrides via `ThemeContext.tsx` and a compact Sun/Moon toggle in `MastheadNav.tsx`. Preserve strict CNIL Art. 9 parity: **zero cookies, zero `localStorage`, and zero `sessionStorage`**. Never invert human portraits (`.portrait-plate` uses subtle luminance restraint); style Guilloché blind seals as silver-on-obsidian (`.portrait-seal`). *(Report: [`docs/v0.2.2-dark-mode-and-hero-cta.md`](./v0.2.2-dark-mode-and-hero-cta.md).)* |
| D47 | **Paired Editorial Hero Quiz CTA (`Découvrir mon candidat` / `Find my candidate`)** | Pair a serif editorial Quiz link (`Découvrir mon candidat` / `Find my candidate` + concise blind-quiz whisper caption, institutional underline rule, no filled SaaS pill button) side-by-side with `« Juger à l’aveugle »` inside `.heroActions` in `CompassStage.tsx` + `compass.module.css`. Render as a symmetric 2-column grid on mobile (`<= 900px`, down to `375px`) and a compact balanced pair on desktop (`1440×900`) so the 2D Political Compass stays prominently visible above the fold (Anti-Slop Law #2). *(Report: [`docs/v0.2.2-dark-mode-and-hero-cta.md`](./v0.2.2-dark-mode-and-hero-cta.md).)* |

---

## Area 10: `v0.3.0` Match Score Calibration (D48)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D48 | **Directional Match Score & Coverage Rule** | Replace the L1 match of `D29` with the weighted average of agreement points per item: **identical 1, same side 0.75, only one side neutral 0.25, opposite sides 0**. Rank a candidate only with documented stances on **at least 50% of the user's answers and at least 50% of the item bank**. Show the other candidates in a separate section without a rank. Keep them out of the first place, the share card, the share link and the top-match statistics. The 2D coordinates do not change. *(Report: [`docs/v0.3.0-match-score.md`](./v0.3.0-match-score.md). Formula: [`docs/methodology.md`](./methodology.md) §5.3.)* |

### D48 in detail

**Context.** Testers saw about 60 to 65% with candidates of opposite sides. Teddy Riner was first with 4 compared items of 15.

**Formula.** `Match(u, k) = 100 * sum(p_j * s(u_j, c_kj)) / sum(p_j)`, with the points `s` above.

**Why these points.** Four conditions fix the table: identical answers give 1, opposite sides give 0, the table is symmetric (left and right, user and candidate), and a uniform random answer earns the same for each stance. Then only one number is free. The value 0.25 keeps the 0.75 of the old formula for the same-side step.

**Before and after** (Core-15, real stance matrix, seed 20261217, `pipeline/scripts/simulate_match_kernels.py`; ranked candidates only, except the last line):

| Measure | L1 (`v0.2`) | Directional (`v0.3`) |
|---|---:|---:|
| All-neutral user: lowest and highest candidate | 52 to 77% | 25 to 37% |
| 1,000 uniform users: lowest and highest candidate mean | 51.3 to 64.8% | 39.0 to 40.6% |
| 1,000 moderate users: mean lowest and highest candidate | 48.2 / 75.2% | 24.1 / 52.2% |
| 1,000 moderate users: mean spread | 27.0 pts | 28.1 pts |
| The same spread without the fixed head start of each candidate | 14.4 pts | 26.8 pts |
| 1,000 moderate users: mean gap Glucksmann / Le Pen | 9.1 pts | 14.0 pts |
| 1,000 moderate users: 55% or more with both | 90% | 0% |
| Glucksmann / Le Pen pair in the comparator | 34% | 9% |
| Riner in first place, 1,000 moderate users | 48.1% (no coverage rule) | 0% (not ranked) |

**Cost.** A neutral answer does not separate a ±0.5 candidate from a ±1 candidate. Equal first places rise from 1.3% to 5.0% of moderate users on Core-15 (2.0% on 40 items). On screen, the lower distance comes first. This helps softly coded candidates, so equal first places do not enter the statistics.

**Rejected.**
- *Graded points 1 / 0.75 / 0.5 / 0.25 / 0:* better for neutral answers, but the candidate means for random users still differ by 5.9 points.
- *Three regimes with 0.5 for two neutral positions:* a user with exactly the answers of Villepin gets 92%, and 100% with Mélenchon's answers. This penalizes moderate candidates.
- *Cosine:* undefined for an all-neutral user, not monotone, and not a sum of items.
- *Coverage shrinkage (empirical Bayes):* the percentage no longer agrees with the item counts.

**Consequences.** Percentages from `v0.2` and `v0.3` are not comparable. Share links now carry `s=3`. Links without it keep the coordinates but show no percentages. The stored `topMatch` counters contain `v0.2` first places until the owner resets them.

---

## Area 11: Retrieval protocol v1 for quiz positions (D49–D50)

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D49 | **One Method for Quiz Positions** | Positions come only from the retrieval protocol v1: frozen sources, fixed patterns, masked double coding by clause, and a script that computes the value. A cell without evidence is `null`. A person cannot correct a value by hand. A correction needs new evidence and a new run of the cell for all 12 candidates. Votes set no position (they stay in the parliamentary check, see `D20`). Social media are outside the frame, and one coding window starts on 2024-07-08 (see `D15`). *(Accepted by the owner on 2026-12-17. Protocol: [`docs/retrieval-protocol-v1.md`](./retrieval-protocol-v1.md). It replaces the rule for compound items of [`docs/v0.2.0-deepen-stances.md`](./v0.2.0-deepen-stances.md) and makes it exact.)* |
| D50 | **The Complete Reader Is Gemini Hydrogen High** | The complete reading of the documents (channel 2 of the protocol, step P3) always uses `gemini-4-hydrogen-high` through Antigravity (`agy --no-swarm`, one folder for each run). Do not use Sonnet for this task. Reason (2026-12-18): on the 40 documents of the first recall test, against 140 extracts of the Opus check reader, Sonnet 5.5 at medium effort found 37 (0.26) in two reads, and the union with the patterns found 114 (0.81, fail). Hydrogen High alone found 132 (0.94), and the union with Hydrogen found 137 (0.98). The recall test (P3t) still uses a reader of another model. Owner decision of 2026-12-18. |

---

## Area 12: The site checks statements (D51–D54, 2026-12-27)

The owner asked for a site that is clearer about its goal: to check if the statements of the candidates are true. The plan is [`docs/plans/veracity-home-redesign.md`](./plans/veracity-home-redesign.md).

| # | Decision Topic | Agreed Decision |
|---|---|---|
| D51 | **The Home Page Shows a Check, Not the Map** | The home title names the election and asks a question: « Présidentielle 2027 : qui dit vrai ? » (changed on 2026-12-28 at the owner's request; before: « Ils l'ont dit. Est-ce vrai ? »). The page answers for each statement. It does not rank the candidates (D54). One statement with its verdict fills the first screen. The second screen shows all checked statements. The 2D map moves to `/boussole`. This replaces Design Law 1 for the home page (the map fills 55 % or more of the first screen). The law stays true for `/boussole`. |
| D52 | **One Question, Five Answers** | The question is the same for each statement: « Les preuves confirment-elles cette affirmation ? » The answers are Non, Plutôt non, En partie, Plutôt oui and Oui, one for each support tier. "On ne peut pas trancher" (not enough data) and "Choix de valeur" have no place on the scale. Reason: a different question for each type of statement turns some answers around (`clm-2026-retailleau-03`: "impossible without a revision of the Constitution"). |
| D53 | **Quotation Marks Only for the Candidate's Own Words** | The display file `data/processed/claim_display.json` says who speaks in each stored quote: `direct`, `programme` or `reported`. Only `direct` gets quotation marks. Text of a programme, a leaflet or a website is `programme`, also when it uses "nous" or "je". It is `direct` only if the candidate says it in a speech or signs it. The tested sentence always shows near the quote. |
| D54 | **No Ranking of Candidates by Veracity** | No page puts the candidates in an order of veracity, and no table shows one percentage for each candidate side by side. Reason: only 17 of 66 pairs of candidates are separable at 95 %. The home page shows one statement of each candidate in turn. The candidate page keeps its score with the interval. |
