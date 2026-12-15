# Scientific Methodology & Epistemic Specification

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Version:** 0.1.1 (Updated 2026-12-15)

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

### 5.3 Hybrid Candidate Alignment Score
To avoid opposing stances cancelling out along a 1D axis average, ranked candidate alignment uses **weighted multi-dimensional L1 agreement** over all items $J_k$ answered by both the user and candidate $k$:

$$\text{Match}(u, k) = 100 \times \left(1 - \frac{\sum_{j \in J_k} p_j \cdot |u_j - c_{k,j}|}{2 \sum_{j \in J_k} p_j}\right)$$

Users see their live $(X, Y)$ placement on the 2D compass alongside their ranked $\text{Match}(u, k)$ list and an item-by-item agreement breakdown.
