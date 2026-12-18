# Scientific Methodology & Epistemic Specification

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Version:** 0.7.0 (Updated 2026-12-15)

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

---

## 3. Four-Tier Evidence Pyramid & Citation Gate

Every supporting or contradicting citation must pass deterministic programmatic validation (DOI resolution via Crossref/OpenAlex or live institutional URL + archived snapshot + exact passage check) and is tagged with one of four evidence tiers:

1. **Tier 1 (Highest):** Peer-reviewed meta-analyses, systematic reviews, Cochrane/Campbell reviews, IPCC / IPBES assessment reports.
2. **Tier 2:** Individual peer-reviewed journal articles (especially top disciplinary venues) & independent public statistical/audit institutions (**INSEE, Eurostat, Cour des comptes, IPP, CAE, RTE, Haut Conseil pour le Climat, Conseil d'État / Conseil constitutionnel**).
3. **Tier 3:** Academic working papers (**NBER, CEPR, HAL, IZA**) & major intergovernmental/macro models (**OECD, IMF, World Bank, ECB, OFCE, ADEME**).
4. **Tier 4:** Think tanks & individual expert commentary (**Institut Montaigne, Terra Nova, IFRAP, Institut Rousseau, CEPII**, etc.). Always tagged with explicit funding/orientation disclosure and **never permitted alone to override Tiers 1–2**.

---

## 4. Blinded Adversarial Cross-Model Verification Protocol

To eliminate both partisan brand bias and single-model blind spots:

1. **Ingestion & Neutralization (Stage 1):** Extract verbatim French quote + source archive URL + date. For **YouTube TV debates & interviews** (curated balanced roster of French broadcast and long-form channels), run **Gemini native multimodal YouTube analysis** (capturing speech, speaker attribution, on-screen figures, and timestamps) followed by deterministic **`yt-dlp` transcript verification** to guarantee verbatim accuracy and exact `?t=...` timestamp links. Rewrite each claim into a **candidate-masked, slogan-neutral empirical proposition** (stripping candidate names, party names, and trademark campaign phrasing) stored with an opaque UUID (`claim_blind_id`).
2. **Programmatic Evidence Retrieval (Stage 2):** Query OpenAlex, Semantic Scholar, Crossref, HAL, INSEE, Eurostat, and official French public repositories to assemble a grounded candidate-citation packet. Reject unresolvable DOIs/URLs.
3. **Adversarial Blinded Evaluation (Stage 3 — Gemini × Claude):**
   - **Pass A (Steelman):** Construct the strongest charitable empirical interpretation and best supporting evidence from the grounded packet.
   - **Pass B (Critique):** Construct the strongest empirical counter-evidence, methodological caveats, and range bounds from the grounded packet.
   - **Cross-Model Scoring:** Run independent blinded scoring passes across **Gemini** and **Claude** on the exact same neutral proposition + grounded evidence packet.
4. **Disagreement & Consensus Reconciliation (Stage 4):**
   - Compute cross-model score delta $|\Delta S|$. If $|\Delta S| > 15$ points or consensus tier differs, automatically trigger an escalated reconciliation pass and widen uncertainty / flag for post-generation inspection.
5. **Identity Re-Linking & Bilingual Output (Stage 5):** Re-attach the locked dossier to the original candidate & verbatim French quote, validate FR/EN parity via Pydantic schemas, and write immutable versioned JSON artifacts.

### Self-Audit Suite (Published on Methodology Tab)
- **Coverage Symmetry Index:** Tracks claim counts per candidate × 8 core policy domains to prevent uneven scrutiny.
- **Gold-Standard Calibration Benchmark:** Fixed suite of ~25–30 canonical facts across macroeconomics, energy, demographics, and law run whenever prompts change to detect drift.
- **Counterfactual Framing Test:** Re-runs a stratified sample with synthetically left-coded vs. right-coded framing to measure and report framing sensitivity ($\Delta S_{\text{framing}}$).
- **Inter-Rater Reliability:** Publishes Krippendorff's $\alpha$ between Gemini and Claude blinded scores.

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

**Statistics.** A first place enters the anonymous statistics only if the user gave at least 8 answers, at least one of them is not neutral, and no other ranked candidate has the same percentage. The server also drops first places of candidates below 50% of the item bank.

The 2D coordinates of §5.2 do not use this score. Users see their live $(X, Y)$ placement next to the ranked list and an item-by-item breakdown. Full comparison: [`v0.3.0-match-score.md`](v0.3.0-match-score.md).

### 5.4 Privacy-Preserving Anonymous Quiz Analytics (`D30`, CNIL / GDPR Art. 9)
Because political opinions constitute sensitive personal data under **GDPR Art. 9 / CNIL**, anonymous respondent statistics are engineered for strict privacy by design (`web/src/lib/quiz-stats-store.ts`, `web/src/lib/quiz-protection.ts`, `/api/quiz/stats`):

- **Zero Cookies, Zero IP Storage, Zero PII:** No user accounts, no session/analytics/consent cookies (`localeCookie: false` in `web/src/i18n/routing.ts`, verified `0` `Set-Cookie` headers across all routes), no IP address or `User-Agent` logging, no device fingerprints, and no persistent `localStorage` tracking IDs.
- **10-Shard Aggregate Counter Architecture (Firestore Native `europe-west9` / Local Memory Parity):**
  - `stats/global_summary/shards/{0..9}` stores `completions`, a flat `grid` map keyed by `"${y}_${x}"` (`20 × 20` binned `(X, Y)` counts, avoiding Firestore nested arrays), `topMatch` candidate-slug counts, and `updatedAt: FieldValue.serverTimestamp()`.
  - `stats/question_histograms/shards/{0..9}` stores per-question counters under **dot-safe field keys** (`m1`, `m05`, `z0`, `p05`, `p1`, `skip`, `priority2x`, `total`) mapped cleanly back to public API keys `"-1" | "-0.5" | "0" | "0.5" | "1" | "skip"` on read so Firestore dot notation never splits decimal keys.
  - Every write uses an atomic `WriteBatch` `set(..., { merge: true })` + `FieldValue.increment(±1)` on a randomly chosen shard (`0..9`), and merged reads clamp every counter at `>= 0`.
- **Zero Double-Counting on Deepen Precision (`deepen_delta`):** Completing the Core-15 quiz records one `core_completion` (`completions + 1`). Continuing into Deepen Precision (`+1..25` items) submits only incremental question counts plus atomic `+1 / -1` shifts for `(old_bin → new_bin)` and `(old_top_match → new_top_match)` without incrementing `completions`.
- **Server-Side Caching, Anonymity Threshold & Abuse Protection:**
  - Merged shard reads are served through a configurable server-side cache (`QUIZ_STATS_CACHE_TTL_MS`, default `45s`, clamped `5–60s`) with single-flight promise deduplication and generation-safe invalidation on local writes.
  - Respondent density contours, per-question histograms, and top-match charts remain strictly redacted (`null`) until reaching **$N \ge 25$** completions (`MIN_ANON_RESPONDENTS`) and carry an explicit disclaimer that they represent an opt-in web sample rather than a representative French poll.
  - Write abuse protection combines strict `.strict()` Zod validation (HTTP `400` on unknown/PII fields), a `16 KiB` POST body ceiling, an unkeyed per-instance aggregate burst limiter (`QUIZ_STATS_BURST_LIMIT_PER_MIN`, default `600/min`, zero IP/cookie keying), deny-all direct client Firestore security rules (`infra/firestore.rules`), and an optional invisible reCAPTCHA Enterprise gate (`RECAPTCHA_ENTERPRISE_ENABLED=false` by default to maintain zero third-party cookies).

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

### 7.5 Replay

The scripts and the frozen files give the same values again. The stored requests and answers of the video check make the replay possible. Model reading is not fully deterministic. The report publishes the measured difference between runs.
