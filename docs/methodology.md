# Scientific Methodology & Epistemic Specification

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Version:** 0.9.1 (Updated 2026-12-28, claims data v0.3.3, positions data v0.3.6)

---

## 1. Candidate Inclusion & Polling Methodology

### 1.1 Eligibility Rule
A candidate is included in the active dataset when they achieve **$\ge 2.0\%$** first-round voting intention in **at least 3 distinct poll waves** conducted by **at least 2 distinct polling institutes** certified by the French *Commission des sondages* (e.g., IFOP, Ipsos, Elabe, OpinionWay, Harris Interactive/Toluna, Odoxa, Cluster17, BVA Xsight, CSA) within a **rolling 90-day window**.

### 1.2 Lifecycle States
- `active`: Meets the polling threshold (and, post-March 2027, appears on the Conseil constitutionnel's official 500-*parrainages* list). Displayed by default.
- `below_threshold`: Previously qualified, currently below the rolling 90-day inclusion threshold. Archived; viewable via the *Show Withdrawn / Archived* toggle.
- `withdrawn` / `non_qualified`: Officially withdrew or did not obtain the 500 *parrainages*. Archived with full historical claims preserved.

### 1.3 Headline Polling % Aggregation
- **Recency-Weighted Average:** Exponential decay half-life of **21 days** across main-scenario first-round hypotheses published within the trailing 90 days.
- **Multi-Hypothesis Handling:** When a pollster tests competing hypotheses (e.g., Hypothesis A vs. Hypothesis B for the same political bloc), the primary/baseline hypothesis is used for the aggregate, and alternative hypothesis ranges are stored and disclosed in the candidate dossier & tooltip metadata.
- **Legal Metadata (Loi du 19 juillet 1977):** Every ingested poll records pollster, commissioner, fieldwork start/end dates, sample size $n$, sampling method, and 95% margin of error.

---

## 2. Claim Taxonomy & 2D Verification Rubric

### 2.1 Four-Type Claim Classification
Every extracted statement from a manifesto, public interview, or parliamentary record is categorized as:
1. **`empirical_fact`**: Verifiable statement about past or present measurable reality (statistics, demographics, budgets, legal provisions, scientific constants).
2. **`causal_policy`**: Empirical prediction about the causal impact of a proposed policy (employment elasticity, fiscal multiplier, emissions reduction, behavioral tax response).
3. **`fiscal_legal_feasibility`**: Quantified budgetary costing or constitutional/EU-treaty legal feasibility claim.
4. **`normative_value`**: Ethical, ideological, or priority statement not empirically falsifiable. **Excluded from veracity scoring**; routed strictly to political compass coordinate coding.

### 2.2 Orthogonal 2D Rubric (Types 1–3)

#### Dimension A — Empirical Support ($S \in [0, 100]$)
| Tier | Score Range | Label (EN) | Label (FR) |
|---|---|---|---|
| 1 | `0–19` | Contradicted | Contredit par les données |
| 2 | `20–39` | Mostly Contradicted | Plutôt contredit |
| 3 | `40–59` | Mixed / Nuanced | Mitigé / Nuancé |
| 4 | `60–79` | Mostly Supported | Plutôt étayé |
| 5 | `80–100` | Supported | Étayé par la recherche |

**Band rule (P2-12, the rule for a score on a band edge).** The bands are half-open intervals on the real line: `[0, 20)`, `[20, 40)`, `[40, 60)`, `[60, 80)` and `[80, 100]`. A score of 19.5 is in band 1 and a score of 39.5 is in band 2, because a reconciled score is the mean of two scores and can end in .5. The integer labels in the table above are short names for these intervals. The site shows a score that is not an integer with one decimal. A score less than 1 point from an edge (20, 40, 60 or 80) gets the mark "near a band edge".

#### Dimension B — Evidence & Consensus Strength ($C$)
| Level | Weight ($w_c$) | Definition |
|---|---|---|
| `high` | `1.00` | Strong peer-reviewed meta-analytic consensus or direct official statistical/legal record (INSEE, Eurostat, IPCC, Cour des comptes). |
| `moderate` | `0.60` | Multiple credible peer-reviewed studies or official institutional models with bounded uncertainty ranges. |
| `contested` | `0.25` | Genuine active disagreement across top peer-reviewed schools of thought; rendered with a **Schools of Thought / Consensus Spectrum** card. |
| `insufficient_data` | `0.00` (excluded) | Lack of verifiable empirical literature or ungrounded citation gate fallback. Excluded from headline averages and surfaced transparently. |

### 2.3 Headline Candidate Veracity Formula
For a candidate $k$ (and active filter slice $F$, e.g., domain or source type), with verifiable claims $i \in F_k$ where $w_{c_i} > 0$:

$$\text{Veracity}_k(F) = \frac{\sum_{i \in F_k} w_{c_i} \cdot S_i}{\sum_{i \in F_k} w_{c_i}}$$

Always displayed alongside claim count $N = |F_k|$ and broken down by claim type and consensus tier in the candidate dossier.

**Uncertainty (P1-5, show the interval and not a strict order).** The pipeline writes `data/processed/veracity_summary.json` (command `fe-pipeline veracity summary`). For each candidate it gives a 95 % interval: a percentile bootstrap with 10,000 resamples of the candidate's scored claims (with replacement, weights kept), seed 20261220. The site shows the score with this interval, the claim count $N$ and the support band. The site never sorts or numbers candidates by veracity. A candidate with fewer than 8 scored claims gets the mark "few claims", and the site says that the interval is not reliable. The interval is for the headline score only: a filtered view (domain, source type, date) shows no interval. The file also counts the candidate pairs whose bootstrap difference excludes 0.

**Balanced view (P2-10).** Beside the headline score, the site shows a balanced score: each (domain × claim type) cell with at least one scored claim gets the same total weight. A candidate with many claims of one type (for example `fiscal_legal_feasibility`, which has a lower mean score) then does not dominate the result.

**Weight sensitivity (P2-12).** The weights `1.00 / 0.60 / 0.25` are a convention, not a calibration. The summary file and the method page give the scores and ranks under other weights (equal, strict, steep, mild, high only) and the Spearman correlation with the base ranking.

**Normative wording (P1-2).** A neutral proposition that says what "should" or "must" be done is a `normative_value` claim, also when the candidate's quote is a promise. It gets no score. The claim step refuses such wording in a proposition of types 1 to 3.

**Duplicates (P1-1).** Before scoring, the claim step compares each new proposition with the existing claims by meaning (content words and numbers), not only by text similarity. A duplicate does not enter the corpus.

---

## 3. Four-Tier Evidence Pyramid & Citation Gate

Every supporting or contradicting citation must pass deterministic programmatic validation (DOI resolution via Crossref/OpenAlex or live institutional URL + archived snapshot + passage check) and is tagged with one of four evidence tiers:

1. **Tier 1 (Highest):** Peer-reviewed meta-analyses, systematic reviews, Cochrane/Campbell reviews, IPCC / IPBES assessment reports.
2. **Tier 2:** Individual peer-reviewed journal articles & independent public statistical, audit, judicial and scientific institutions (**INSEE, the ministry statistics services (DREES, DARES, DEPP, SSM), Eurostat, Cour des comptes, HCFP, IPP, CAE, RTE, CRE, COR, Haut Conseil pour le Climat, Conseil d'État / Conseil constitutionnel decisions**) and primary legal texts (Legifrance, EUR-Lex).
3. **Tier 3:** Academic working papers (**NBER, CEPR, HAL, IZA, SSRN, IMF and Federal Reserve FEDS working papers, Insee working papers**), book chapters, major intergovernmental/macro models (**OECD, IMF, World Bank, ECB, OFCE, ADEME**), and official bodies that are not independent: ministry pages and data, parliament reports, written questions and bills (Assemblée nationale, Sénat), and official summaries (vie-publique.fr).
4. **Tier 4:** Think tanks, press and individual expert commentary (**Institut Montaigne, Terra Nova, IFRAP, Institut Rousseau, CEPII**, press sites such as Public Sénat or Euronews), and executive political communication (ministry press releases). Always tagged with explicit funding/orientation disclosure and **never permitted alone to override Tiers 1–2**.

**Rules of the classifier (P1-4, deviation 36).** The classifier uses explicit host, path and DOI rules. There is no general rule for all `*.gouv.fr` or `*.europa.eu` hosts: an official host with no rule is Tier 3. A press host is Tier 4, and the venue text (for example "rapport de la Cour des comptes") never promotes a press URL. Working-paper rules apply before the peer-review flag, so a working paper with a DOI stays Tier 3. One URL or DOI gets the same tier in every claim. The Crossref metadata of each DOI is kept in `data/processed/doi_metadata.json`, so a re-tier needs no network (command `fe-pipeline retier run`).

**Question-specific tiers (P3-13).** For a `fiscal_legal_feasibility` claim, the best evidence is the law and the audited accounts. For these claims, primary legal texts (Legifrance, EUR-Lex legal acts, Conseil constitutionnel and Conseil d'État decisions) and audited accounts (Cour des comptes certification and budget execution reports, HCFP opinions) are Tier 1.

**Consensus cap.** A `high` consensus level needs at least one Tier 1–2 citation, and a `moderate` level needs at least one Tier 1–3 citation. When a re-tier removes this support, the level goes down (high to moderate, or to `insufficient_data` when only Tier 4 sources remain). Each change is a claim revision.

**Excerpt and verbatim quote (P1-7).** The field `excerpt` is the coder's summary of the passage. It can be a paraphrase. The field `verbatim_quote` holds exact text of the source only: the pipeline fills it by a machine match on the fetched page text and never writes words that are not on the page. The passage check of the citation gate has two parts. An `excerpt` must have an overlap of at least 0.60 with the source text (before v0.3.3: 0.25) and share at least 5 content words with it. A `verbatim_quote` must have at least 0.65 of its 3-word groups in the source text and a contiguous run of at least 5 words. A PDF with no extractable text does not pass.

**Archive (P1-8).** Each cited page has a Wayback Machine copy (`archive_url`) when the Wayback Machine accepts it, and the SHA-256 of the fetched page (`archive_sha256`). When the Wayback Machine refuses the page, the owner keeps a local copy (`archive_local_path`); this copy is not published, for copyright reasons, but its hash is.

---

## 4. Blinded Adversarial Cross-Model Verification Protocol

To eliminate both partisan brand bias and single-model blind spots:

1. **Ingestion & Neutralization (Stage 1):** Extract verbatim French quote + source archive URL + date. For **YouTube TV debates & interviews** (v0.2 pipeline: the 9 channels of D37, the curated balanced roster in `config.YOUTUBE_CURATED_CHANNELS`; retrieval-v1 run of the v0.3.x data: the 21 channels in 5 groups of `docs/protocol/retrieval-v1-frame.json`), run **Gemini native multimodal YouTube analysis** (capturing speech, speaker attribution, on-screen figures, and timestamps) followed by deterministic **`yt-dlp` transcript verification** to guarantee verbatim accuracy and exact `?t=...` timestamp links. Rewrite each claim into a **candidate-masked, slogan-neutral empirical proposition** (stripping candidate names, party names, and trademark campaign phrasing) stored with an opaque UUID (`claim_blind_id`).
2. **Evidence Retrieval (Stage 2):** A retriever (a model session that proposes sources and gives no score) and the citation gate (Crossref, OpenAlex, HAL, and live HTTP checks of official pages) assemble the evidence packet. Unresolvable DOIs and URLs are rejected. The packet is deduplicated by URL and DOI, masked (no candidate or party names in titles, authors or links), frozen with a SHA-256 and given to both scorers (P2-9, for batches after v0.3.3). Batches 001 to 004 used an older method: each scorer added its own sources in Stage 3.
3. **Adversarial Blinded Evaluation (Stage 3 — Gemini × Claude):**
   - **Pass A (Steelman):** Construct the strongest charitable empirical interpretation and best supporting evidence from the grounded packet.
   - **Pass B (Critique):** Construct the strongest empirical counter-evidence, methodological caveats, and range bounds from the grounded packet.
   - **Cross-Model Scoring:** Run independent blinded scoring passes across **Gemini** and **Claude** on the exact same neutral proposition + grounded evidence packet.
4. **Disagreement & Consensus Reconciliation (Stage 4):**
   - Compute cross-model score delta $|\Delta S|$. If $|\Delta S| > 15$ points or consensus tier differs, automatically trigger an escalated reconciliation pass and widen uncertainty / flag for post-generation inspection. A pair where one scorer abstains (`insufficient_data`, null score) and the other gives a number is also escalated. The pair stays in the record and in the agreement statistics.
5. **Identity Re-Linking & Bilingual Output (Stage 5):** Re-attach the locked dossier to the original candidate & verbatim French quote, validate FR/EN parity via Pydantic schemas, and write immutable versioned JSON artifacts.

### Self-Audit Suite (Published on Methodology Tab)
- **Coverage Symmetry Index:** Tracks claim counts per candidate × 8 core policy domains to prevent uneven scrutiny. Data v0.3.3: 11 candidates have claims in 8 of 8 domains. Riner has claims in 4 of 8 domains (budget and debt, economy and tax, education, Europe and foreign policy); the program is partial, and the site marks the score with "few claims" (4 scored claims, rule: fewer than 8).
- **Gold-Standard Calibration Benchmark:** Fixed suite of ~25–30 canonical facts across macroeconomics, energy, demographics, and law run whenever prompts change to detect drift.
- **Counterfactual Framing Test:** Re-runs a stratified sample with synthetically left-coded vs. right-coded framing to measure and report framing sensitivity ($\Delta S_{\text{framing}}$).
- **Inter-Rater Reliability:** Publishes Krippendorff's $\alpha$ between Gemini and Claude blinded scores on the pairs with two numbers, and also the count of pairs with one or two null scores, the abstention agreement, and an ordinal $\alpha$ on bands with "insufficient" as a category (P1-6).
- **Human gold standard (P3-15, prepared, not run):** two blinded French policy experts code a seeded sample of 40 claims (`docs/gold-standard-protocol.md`).

---

## 5. Political Compass Coordinate & Quiz Mathematics

### 5.1 Shared Latent Space
Both candidates and quiz respondents are projected into the exact same normalized 2D space:
- $X \in [-1, +1]$: **Economic Inclination** (`-1` = State Intervention & Redistribution, `+1` = Free Market & Deregulation).
- $Y \in [-1, +1]$: **Cultural Liberalism (GAL–TAN)** (`-1` = Cultural Traditionalism & Authority, `+1` = Cultural Liberalism & Autonomy).

Every quiz item $j$ has:
- An axis loading vector $(a_{j,X}, a_{j,Y})$ (primary loading $\pm 1$, secondary loading in $\{-0.5, 0, +0.5\}$, balanced 50/50 in polarity to neutralize acquiescence bias).
- A **Core** flag (`15` balanced items) or **Deepen Precision** pool priority (ordered dynamically by maximum variance across qualifying candidates / highest information gain).
- Every candidate's stance $c_{k,j} \in [-1, +1]$ (on the same 5-point scale: `-1, -0.5, 0, +0.5, +1`, or `null` if genuinely unstated) backed by verbatim manifesto/voting citations and cross-validated against **CHES** and **MARPOR** academic benchmarks.

### 5.2 Coordinate Formula
Given user responses $u_j \in \{-1, -0.5, 0, +0.5, +1\}$ (excluding skipped items) and priority weights $p_j \in \{1, 2\}$:

$$X = \frac{\sum_{j} p_j \cdot a_{j,X} \cdot u_j}{\sum_{j} p_j \cdot |a_{j,X}|}, \qquad Y = \frac{\sum_{j} p_j \cdot a_{j,Y} \cdot u_j}{\sum_{j} p_j \cdot |a_{j,Y}|}$$

### 5.3 Directional Candidate Match Score (`D48`, replaces the `v0.2` L1 formula)
The match score is the weighted average of agreement points over all items $J_k$ that the user answered and for which candidate $k$ has a documented stance:

$$\text{Match}(u, k) = 100 \times \frac{\sum_{j \in J_k} p_j \cdot s(u_j, c_{k,j})}{\sum_{j \in J_k} p_j}$$

$p_j$ is the priority weight (`1` or `2`). The points $s$ depend on the direction and the intensity of the two positions:

| Answer \ stance | -1 | -0.5 | 0 | +0.5 | +1 |
|---|---:|---:|---:|---:|---:|
| **-1** | 1 | 0.75 | 0.25 | 0 | 0 |
| **-0.5** | 0.75 | 1 | 0.25 | 0 | 0 |
| **0** | 0.25 | 0.25 | 1 | 0.25 | 0.25 |
| **+0.5** | 0 | 0 | 0.25 | 1 | 0.75 |
| **+1** | 0 | 0 | 0.25 | 0.75 | 1 |

- **Same classes as the item breakdown:** `agree` = 1 or 0.75, `partial` = 0.25, `disagree` = 0. The drawer shows the number of identical answers separately. With these four counts, the user can compute the percentage again. With `2×` priorities, each `2×` item counts twice.
- **No left/right bias:** $s(u, c) = s(-u, -c)$. Also $s(u, c) = s(c, u)$, so the same score is valid for candidate pairs in the comparator.
- **No fixed head start:** a random answer from the five choices gets 0.4 points on average for each possible stance (0, ±0.5, ±1). This is exact only for uniform random answers. Users who give mostly neutral or soft answers still score higher with softly coded candidates: a random answer from {-0.5, 0, +0.5} gets 0.5 points for stance 0, 0.42 for ±0.5 and 0.33 for ±1. The L1 formula gave 0.83, 0.75 and 0.5.
- **Monotone:** a move toward the stance of the candidate never lowers the score.
- **Opposing views never cancel out:** the points are added per item.

**Ranking rule.** A candidate gets a rank only if both conditions are true:
1. The candidate has a documented stance on at least 50% of the items that the user answered.
2. The candidate has a documented stance on at least 50% of the item bank.

Other candidates stay visible in a separate section, with their percentage and their number of compared items. They never appear as first match, on the share card, in the share link or in the top-match statistics.

**Equal percentages** are separated by the lower mean distance $\sum p_j |u_j - c_{k,j}| / \sum p_j$, then by the number of compared items, then by the candidate id.

**Statistics.** A first place enters the statistics only if the user gave at least 8 answers, at least one of them is not neutral, and no other ranked candidate has the same percentage. The server also drops first places of candidates below 50% of the item bank.

The 2D coordinates of §5.2 do not use this score. Users see their live $(X, Y)$ placement next to the ranked list and an item-by-item breakdown. Full comparison: [`v0.3.0-match-score.md`](v0.3.0-match-score.md).

### 5.4 Quiz Analytics and Privacy (`D30`)
Political opinions are sensitive personal data under **GDPR Art. 9**. The respondent statistics are counters (`web/src/lib/quiz-stats-store.ts`, `web/src/lib/quiz-protection.ts`, `/api/quiz/stats`):

- **What the browser sends:** When the results open, the browser sends each answer, the 2x priorities, the binned position and the first candidate. It sends later answers when the reader returns to the results.
- **What the log keeps:** The Google Cloud request log keeps the IP address, `User-Agent`, time and URL of each request for 30 days, also for quiz submissions. It does not keep the answers.
- **Limit:** With few participants, the counters of one shard can show the answers of one person. The counters are thus not always anonymous.
- **No Cookies, No Accounts:** No user accounts, no session/analytics/consent cookies (`localeCookie: false` in `web/src/i18n/routing.ts`, verified `0` `Set-Cookie` headers across all routes), no IP address or `User-Agent` in the counters, no device fingerprints, and no persistent `localStorage` tracking IDs.
- **10-Shard Aggregate Counter Architecture (Firestore Native `europe-west9` / Local Memory Parity):**
  - `stats/global_summary/shards/{0..9}` stores `completions`, a flat `grid` map keyed by `"${y}_${x}"` (`20 × 20` binned `(X, Y)` counts, avoiding Firestore nested arrays), `topMatch` candidate-slug counts, and `updatedAt: FieldValue.serverTimestamp()`.
  - `stats/question_histograms/shards/{0..9}` stores per-question counters under **dot-safe field keys** (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`, `priority2x`, `total`) mapped cleanly back to public API keys `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read so Firestore dot notation never splits decimal keys.
  - Every write uses an atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)` on a randomly chosen shard (`0..9`), and merged reads clamp every counter at `>= 0`.
- **Zero Double-Counting on Deepen Precision (`deepen_delta`):** Completing the Core-15 quiz records one `core_completion` (`completions + 1`). Continuing into Deepen Precision (`+1..25` items) submits only incremental question counts plus atomic `+1 / -1` shifts for `(old_bin → new_bin)` and `(old_top_match → new_top_match)` without incrementing `completions`.
- **Server-Side Caching, Anonymity Threshold & Abuse Protection:**
  - Merged shard reads are served through a configurable server-side cache (`QUIZ_STATS_CACHE_TTL_MS`, default `45s`, clamped `5–60s`) with single-flight promise deduplication and generation-safe invalidation on local writes.
  - Respondent density contours, per-question histograms, and top-match charts remain strictly redacted (`null`) until reaching **$N \ge 25$** completions (`MIN_ANON_RESPONDENTS`) and carry an explicit disclaimer that they represent an opt-in web sample rather than a representative French poll.
  - Write abuse protection combines strict `.strict()` Zod validation (HTTP `400` on unknown/PII fields), a `16 KiB` POST body ceiling, an unkeyed per-instance aggregate burst limiter (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`, no IP or cookie keys), deny-all direct client Firestore security rules (`infra/firestore.rules`), and an optional invisible reCAPTCHA Enterprise gate (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default to maintain zero third-party cookies).

---

## 6. Open-Data Exports, Blinding Hygiene & Reproducibility (`D03`, `D18`, `D25`)

- **Versioned Offline Release Bundles (`pipeline/src/french_elections/exports.py`):** `fe-pipeline export bundle` produces deterministic, sorted open-data releases containing UTF-8 JSON, RFC-4180 CSV, Snappy-compressed Apache Parquet (with Arrow metadata), pure-ASCII BibTeX (with explicit Tier 4 orientation disclosures), bilingual APA 7th bibliographies, optional `AuditReport` JSON, and a SHA-256 `manifest.json` self-checked via `verify_bundle_manifest()`.
- **Centralized Interactive Web Exports (`/[locale]/methode`):** All visitor-facing filtered downloads (**JSON**, RFC-4180 **CSV** with UTF-8 BOM, **BibTeX**, and **APA 7th**) live exclusively on the Methodology & Open Data hub (`D25`).
- **Strict Anti-Peek Blinding Boundary (`D03`, `D12`):** The entire `data/blind/` workspace (blind envelopes, handoff prompts, `0600` `relink_vault.json`, and raw single-model score files) along with `data/cache/` and `infra/config.env` are excluded from version control via `.gitignore` and stripped from container builds via `.dockerignore`.

---

## 7. Quiz positions: retrieval protocol v1 (D49)

The positions of the 12 candidates on the quiz items come from one fixed method. The full rules are in [`retrieval-protocol-v1.md`](./retrieval-protocol-v1.md). The list of changes to the plan is in [`retrieval-v1-deviations.md`](./retrieval-v1-deviations.md).

### 7.1 Rules of `D49`

- **Frozen sources.** The sources are stored before the coding starts. The coders read only the stored files.
- **Fixed patterns plus a complete reading.** Fixed search patterns find passages. A reader also reads each document completely and lists passages. The method uses the union of the two lists, because a pattern alone gives false empty cells.
- **Masked double coding by clause.** Two coders code each clause of an item. They do not see the candidate names.
- **A script computes the value.** The coders give codes. A script turns the codes into the value.
- **No evidence, no value.** A cell without evidence is `null`.
- **No hand correction.** A person does not change a value. A change needs new evidence and a new run of the cell for all 12 candidates.
- **Votes set no position.** Votes stay in the parliamentary check (`D20`, the coordinate construction).
- **No social media.** Social media posts are outside the source frame.
- **Window.** The coding window starts on 2024-07-08. Older texts are history only (`D15`, the candidate source scope).

### 7.2 The five streams

| Stream | Content |
|---|---|
| O | Official sites of the candidate and of the party that the candidate leads |
| V | Long videos (600 s or more, with captions) of named channels |
| P | Floor speeches in the Assemblée nationale, the Sénat and the European Parliament |
| W | Open press pages from named hosts |
| L | Live search, for the weak cells only (3 queries for each cell, run after the first search) |

Each stream has the same limit for each candidate and for each outlet group. A free place in one group stays free.

### 7.3 Verification gates

- **G3 (the quote keeps the same negations, numbers, units, direction words and names as the source).** The gate rejects a quote that removes a negation, swaps "augmenter" and "baisser", or changes 150 to 100.
- **G11 (the video check, from `D37`, the video ingestion decision).**
  1. The captions find the passage.
  2. Gemini 3.8 Flash on Vertex AI watches the clip from 15 s before the quote to 15 s after it.
  3. Gemini writes the words and names the speaker.
  4. The quote counts only if the words and the speaker both agree with the quote.
  5. The method uses no face recognition and no voice recognition. The speaker name comes from a banner or from words in the clip. Or the turn belongs to the single interviewee of a guest video.
  6. Otherwise the quote is "not verified". A quote that is not verified sets no position.

### 7.4 Label "evidence under review"

A position without a checked quote shows the label "evidence under review". The site does not hide the position. The label tells the reader that no published quote supports it yet.

### 7.5 Supplement searches

Two later searches filled cells that the main run left `null`. They use statements since 2022-01-01. A cell that already has a value never changes.

- **First search (v0.3.1, deviation 22):** at most 10 empty cells for each candidate, drawn at random with a fixed seed.
- **Second search (v0.3.4, deviations 45 to 49):** every cell that was still empty.
  - One part used old quotes and open pages. Its agreement check failed (kappa 0.554, limit 0.67). Only cells that both coders valued were kept. This rule came after the result, and each rationale says so.
  - One part used the captions of videos. Its agreement check passed. Each quote also needs G11.

### 7.6 Source check before the release

Gate G4 (the speaker level) passed one sentence of another candidate. For this reason, two more models read every statement behind a value again (deviation 50, 2026-12-27).

- **Scope:** 873 statements of 390 positions.
- **Readers:** Claude Sonnet 5.6 and Gemini Neon High. They see the page address, the title and the text around the quote. They do not see our value, our codes or the other reader.
- **Questions:** whose words are these, and what do they say about the quiz statement?
- **Judge:** Claude Opus 5.6 decides when the results of the readers differ, or when a speaker is unclear (62 statements). For a speech in a parliament, the judge also sees the speaker name of the official record.
- **Rejection:** a statement fails if another person or body speaks, if it is not about the statement, or if it goes the other way than our codes. 44 statements failed.
- **Effect:** the script computes the position again without the failed statement. If the value is not the same, the position becomes empty. No value changes to another value.
- **Result:** 15 positions became empty and 4 got another public quote. 375 positions stay.
- **Agreement of the readers:** the same speaker class for 92.1 % of the statements (kappa 0.882), and the same pass or fail result for 97.0 % (kappa 0.660).
- **Limit:** the check looks at the side of a statement, not at its strength (0.5 or 1). Models can also share an error.

### 7.7 A refused condition (deviation 52)

Some quiz statements ask for a demand and add a condition: a means ("financed by debt") or a concession ("without a tax rise"). The value rule lowered full support to +0.5 when a candidate refused the condition. It did not lower support in part. Since v0.3.6, support in part with a refused condition is 0.

- **Effect:** five positions go from +0.5 to 0: Attal q-deep-15, Glucksmann q-core-03, Le Pen q-deep-06, Philippe q-core-09 and Villepin q-deep-06.
- **Test before the change (deviation 51):** two new readers of two model families read all 375 positions without our values. On these five, the mean distance between our value and their answers goes from 0.90 to 0.40.
- **Selection:** a script finds the positions from the published clause codes. No person selects a position or sets a value.
- **Limit:** we set this form of the rule after we saw the results of the test. The owner accepted it on 2026-12-28.
- **Sources:** each of these positions keeps its quote. The page that refuses the condition is the second source, if it is another page. The candidate page shows both quotes and the reason.

### 7.8 Replay

The scripts and the frozen files give the same values again. The stored requests and answers of the video check make the replay possible. Model reading is not fully deterministic. The report publishes the measured difference between runs.
