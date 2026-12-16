# Phase 1 — Real 2027 French Presidential Polling Sources & Candidate Seed Roster

**Project:** France 2027 — Bas les masques (`french-elections`)  
**As-of Date:** `2026-12-15`  
**Rolling 90-Day Eligibility Window (`D05`):** `2026-09-16` to `2026-12-15` (inclusive)  
**Seed Artifacts:**
- [`data/raw/polls_2027_seed.json`](../data/raw/polls_2027_seed.json) — **74** verified first-round poll-hypothesis records across **22** distinct published waves (**17** in-window + **5** historical pre-window benchmarks) and **8** certified *Commission des sondages* institutes (`100%` aligned with `french_elections.config.CERTIFIED_POLLSTERS`).
- [`data/raw/candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json) — **26** real polled candidates with bilingual December 2026 roles, verified CHES / MARPOR party codes, lifecycle status notes, and Phase 0 comparison flags.

---

## 1. Primary-Source Verification Methodology & Legal Compliance (`D02`)

Every poll wave in [`polls_2027_seed.json`](../data/raw/polls_2027_seed.json) adheres strictly to a **zero-fabrication, primary-source verification protocol**:

1. **Certified Institutes Only (`config.CERTIFIED_POLLSTERS` Parity):** All 8 institutes represented (`Elabe`, `Ifop-Fiducial`, `Ipsos-BVA`, `Toluna Harris Interactive`, `OpinionWay`, `Cluster17`, `Odoxa`, `Verian`) file statutory notices with the French *Commission des sondages* under *Loi n° 77-808 du 19 juillet 1977* (`https://www.commission-des-sondages.fr/notices/`) and validate `74/74` cleanly through `french_elections.polls.load_polls_seed()`. *(Note: YouGov also files presidential notices with the Commission des sondages—e.g., notice `10382`, 12–17 Nov 2026 for Le HuffPost—but is omitted from the seed JSON until `"YouGov"` is formally added to `config.CERTIFIED_POLLSTERS`.)*
2. **Direct Primary PDF Verification:** All fieldwork dates, publication dates, sample sizes, sampling/weighting methods, 95% confidence intervals, hypothesis wording, and first-round voting-intention percentages were extracted directly from official *Commission des sondages* PDF notices and/or official polling-institute PDF reports. Every unique primary URL (`28/28`) returned live HTTP `200` on `2026-12-15`.
3. **Correction of Secondary Aggregator Errors:** Direct inspection of primary PDFs resolved multiple transcription discrepancies present in secondary summaries (e.g., Wikipedia):
   - *Elabe (10–11 Dec 2026)*: Primary PDF slide 7 reports Édouard Philippe at **10.5%** (not 10%) in Configuration 3 and Nathalie Arthaud at **1.0%** (not 0.5%) in Configuration 4, making all five configurations sum to exactly `100.0%`.
   - *OpinionWay PrésiTrack V5 (8–9 Dec 2026)*: Official notice (`10424`) specifies **944** registered voters (not 945), extracted from 1,014 French adults.
   - *Odoxa (2–3 Dec 2026)*: Official notice (`10419`) specifies **1,202** registered voters (extracted from 1,302 French adults; 881–929 expressed likely voters), rather than the secondary figure 1,032.
   - *Elabe (25–27 Mar 2026)*: Official Article 3 notice (`10166`) confirms online CAWI collection (*« interrogation en ligne »*), correcting an internal slide-2 typo (*« par téléphone »*) in Elabe's deck.
4. **Convention for Sub-0.5% / Rounded-Zero Scores:** Where an official notice displays `-` or `<1%` alongside `0%` in the published weighting reference column (e.g., Teddy Riner in OpinionWay PrésiTrack V5; Nathalie Arthaud in Ifop 7–9 Dec H1 and OpinionWay 21–22 Oct; Karim Bouamrane in Ifop 27–30 Nov H1 and OpinionWay Oct/Nov), `voting_intention_pct` is stored as `0.0` so each hypothesis reproduces the exact published `100%` column.
5. **Exclusion of Unverified Flash Releases:** On `2026-12-15`, CNews published an *OpinionWay* flash poll (fieldwork 14–15 Dec 2026, `n=1,001`, first survey after Marine Tondelier's 13 Dec withdrawal) reporting partial top-7 scores (`Le Pen 32%`, `Mélenchon 19%`, `Lisnard 18%`, `Glucksmann 12%`, `Philippe 7%`, `Retailleau 3%`, `Attal 2%`). Because the complete candidate breakdown and statutory *Commission des sondages* notice were not yet deposited as of `2026-12-15`, this flash poll is intentionally excluded from `polls_2027_seed.json` to preserve 100% primary-PDF completeness.

---

## 2. Institute Coverage & Temporal Span

- **Overall Date Span:** Fieldwork from `2025-04-02` to `2026-12-11` (published `2025-04-05` to `2026-12-12`).
- **Rolling 90-Day Window (`2026-09-16` to `2026-12-15`):** **17 distinct waves** (60 hypothesis records) across **7 certified institutes**, including two mega-sample panel waves (**Ipsos-BVA Enquête électorale V4**, `n=12,490` registered voters; **Odoxa-Backbone**, `n=12,005` regionally stratified adults).
- **Historical Pre-Window Benchmarks (`2025-04-02` to `2026-07-10`):** **5 distinct waves** (14 hypothesis records) across **4 certified institutes** (`Verian`, `Ifop-Fiducial`, `Ipsos-BVA`, `Elabe`), included explicitly to document pre-appeal **Marine Le Pen vs. Jordan Bardella** hypotheses, the immediate post-reinstatement Verian wave (`2026-07-10`), **Bruno Retailleau vs. Laurent Wauquiez** hypotheses (`2025-04-04`), and earlier 2025–H1 2026 contenders (`Gérald Darmanin`, `Sarah Knafo`, `Sébastien Lecornu`, `Philippe Poutou`).

| Certified Institute | Total Waves | In-Window Waves (90d) | Historical Waves | Hypothesis Records | Sample Size Range ($n$) |
|---|---:|---:|---:|---:|---|
| **Elabe** | 5 | 3 | 2 | 20 | 1,391 – 1,553 registered |
| **Ifop-Fiducial** | 4 | 3 | 1 | 18 | 1,393 – 1,884 registered |
| **Ipsos-BVA** | 3 | 2 | 1 | 10 | 1,500 – 12,490 registered |
| **OpinionWay** | 3 | 3 | 0 | 6 | 944 – 973 registered |
| **Toluna Harris Interactive** | 2 | 2 | 0 | 7 | 2,088 – 2,103 registered |
| **Cluster17** | 2 | 2 | 0 | 7 | 1,534 – 2,817 registered |
| **Odoxa** | 2 | 2 | 0 | 5 | 1,202 registered – 12,005 adults |
| **Verian** | 1 | 0 | 1 | 1 | 987 registered |
| **Total** | **22** | **17** | **5** | **74** | **944 – 12,490** |

---

## 3. Complete Verified Poll Wave Inventory

### 3.1 Rolling 90-Day Window Waves (`2026-09-16` – `2026-12-15`)

| Wave ID | Pollster | Commissioner | Fieldwork | Published | $n$ | Hyps | Max 95% MoE | Primary Source / Notice |
|---|---|---|---|---|---:|---:|---:|---|
| `elabe-2026-12-11` | Elabe | BFMTV / La Tribune Dimanche | 2026-12-10 – 12-11 | 2026-12-12 | 1,420 | 5 | ±3.4 pts | [Elabe PDF](https://elabe.fr/fichier-pdf/13479-20261212_elabe_bfmtv_la-tribune-dimanche_les-francais-et-lelection-presidentielle-2027/) · [Notice 10430](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10430-pres-les-francais-et-l-election-presidentielle-elabe-12-decembre.pdf) |
| `opinionway-2026-12-09` | OpinionWay | Les Échos / Radio Classique | 2026-12-08 – 12-09 | 2026-12-10 | 944 | 3 | ±4.0 pts | [Notice 10424](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10424-pres-presitrack-vague-5-opinionway-10-decembre.pdf) |
| `ifop-2026-12-09` | Ifop-Fiducial | LCI / Sud Radio | 2026-12-07 – 12-09 | 2026-12-10 | 1,884 | 5 | ±2.8 pts | [Notice 10423](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10423-pres-iv-ifop-lci-10-decembre.pdf) |
| `odoxa-2026-12-03` | Odoxa | Public Sénat / PQR / Le Nouvel Obs | 2026-12-02 – 12-03 | 2026-12-08 | 1,202 | 3 | ±3.3 pts | [Odoxa PDF](https://www.odoxa.fr/wp-content/uploads/2026/12/Odoxa-pour-la-Presse-Regionale-Public-Senat-et-le-Nouvel-Obs-Intentions-de-vote-a-lelection-presidentielle-de-2027.pdf) · [Notice 10419](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10419-pres-iv-odoxa-8-decembre.pdf) |
| `harris-2026-12-03` | Toluna Harris Interactive | M6 / RTL / L’Express | 2026-12-02 – 12-03 | 2026-12-06 | 2,103 | 4 | ±2.9 pts | [Notice 10414](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10414-pres-iv-toluna-harris-interactive-rtl-6-decembre.pdf) |
| `ipsos-2026-12-03` | Ipsos-BVA | Le Monde / CEVIPOF / FJJ / Montaigne | 2026-11-26 – 12-03 | 2026-12-06 | 12,490 | 5 | ±1.0 pt | [Notice 10415](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10415-pres-enquete-electorale-v4-ipsos-bva-6-decembre.pdf) |
| `ifop-2026-11-30` | Ifop-Fiducial | LCI / Le Figaro / Sud Radio | 2026-11-27 – 11-30 | 2026-12-01 | 1,694 | 6 | ±3.0 pts | [Notice 10405](https://www.commission-des-sondages.fr/files/notices/2026/decembre/10405-pres-iv-ifop-1er-decembre.pdf) |
| `cluster17-2026-11-26` | Cluster17 | Politico | 2026-11-24 – 11-26 | 2026-11-30 | 1,534 | 4 | ±3.1 pts | [Notice 10404](https://www.commission-des-sondages.fr/files/notices/2026/novembre/10404-pres-iv-cluster17-politico-30-novembre.pdf) |
| `harris-2026-11-19` | Toluna Harris Interactive | M6 / RTL / L’Express | 2026-11-18 – 11-19 | 2026-11-23 | 2,088 | 3 | ±2.9 pts | [Notice 10393](https://www.commission-des-sondages.fr/files/notices/2026/novembre/10393-pres-iv-vague-10-toluna-harris-interactive-23-novembre.pdf) |
| `elabe-2026-11-13` | Elabe | BFMTV / La Tribune Dimanche | 2026-11-12 – 11-13 | 2026-11-14 | 1,391 | 3 | ±3.5 pts | [Elabe PDF](https://elabe.fr/fichier-pdf/13399-les-francais-et-lelection-presidentielle-2027/) · [Notice 10375](https://www.commission-des-sondages.fr/files/notices/2026/novembre/10375-pres-iv-elabe-14-novembre.pdf) |
| `opinionway-2026-11-12` | OpinionWay | CNews | 2026-11-10 – 11-12 | 2026-11-12 | 964 | 2 | ±4.0 pts | [Notice 10371](https://www.commission-des-sondages.fr/files/notices/2026/novembre/10371-pres-iv-opinionway-cnews-12-novembre.pdf) |
| `ipsos-2026-10-22` | Ipsos-BVA | Le Parisien | 2026-10-21 – 10-22 | 2026-10-24 | 1,500 | 3 | ±2.9 pts | [Notice 10338](https://www.commission-des-sondages.fr/files/notices/2026/octobre/10338-pres-iv-ipsos-bva-le-parisien-24-octobre.pdf) |
| `opinionway-2026-10-22` | OpinionWay | CNews | 2026-10-21 – 10-22 | 2026-10-22 | 973 | 1 | ±3.7 pts | [Notice 10333](https://www.commission-des-sondages.fr/files/notices/2026/octobre/10333-pres-iv-opinionway-cnews-22-octobre.pdf) |
| `cluster17-2026-10-22` | Cluster17 | Politico | 2026-10-19 – 10-22 | 2026-10-26 | 2,817 | 3 | ±2.2 pts | [Notice 10339](https://www.commission-des-sondages.fr/files/notices/2026/octobre/10339-pres-iv-cluster17-politico-26-octobre.pdf) |
| `elabe-2026-10-16` | Elabe | BFMTV / La Tribune Dimanche | 2026-10-14 – 10-16 | 2026-10-17 | 1,553 | 4 | ±2.8 pts | [Elabe PDF](https://elabe.fr/fichier-pdf/13329-les-francais-et-lelection-presidentielle-2027/) · [Notice 10324](https://www.commission-des-sondages.fr/files/notices/2026/octobre/10324-pres-iv-elabe-17-octobre.pdf) |
| `odoxa-2026-10-07` | Odoxa | Public Sénat / PQR / Le Nouvel Obs | 2026-09-24 – 10-07 | 2026-10-14 | 12,005 | 2 | ±1.2 pts | [Odoxa PDF](https://www.odoxa.fr/wp-content/uploads/2026/10/Odoxa-Backbone-pour-la-Presse-Regionale-Public-Senat-et-le-Nouvel-Obs-IV-a-lelection-presidentielle-de-2027.pdf) |
| `ifop-2026-09-29` | Ifop-Fiducial | LCI / Le Figaro / Sud Radio | 2026-09-25 – 09-29 | 2026-09-30 | 1,393 | 4 | ±3.5 pts | [Notice 10284](https://www.commission-des-sondages.fr/files/notices/2026/septembre/10284-pres-barometre-election-presidentielle-v6-ifop-le-figaro-30-septembre.pdf) |

### 3.2 Historical Pre-Window Benchmark Waves (`2025-04-02` – `2026-07-10`)

Included strictly outside the rolling 90-day window so the seed corpus captures verifiable historical A/B hypotheses for **Marine Le Pen vs. Jordan Bardella**, **Bruno Retailleau vs. Laurent Wauquiez**, **Gérald Darmanin**, **Sarah Knafo**, **Sébastien Lecornu**, and **Philippe Poutou**:

| Wave ID | Pollster | Commissioner | Fieldwork | Published | $n$ | Hyps | Key Historical Scenarios | Primary Source / Notice |
|---|---|---|---|---|---:|---:|---|---|
| `verian-2026-07-10` | Verian | L’Hémicycle | 2026-07-08 – 07-10 | 2026-07-10 | 987 | 1 | First post-appeal wave after Le Pen's 7 July reinstatement (Le Pen 37%, Philippe 17%, Mélenchon 15%) | [Notice 10225](https://www.commission-des-sondages.fr/files/notices/2026/juillet/10225-pres-iv-1er-tour-verian-lhemicycle-10-juillet.pdf) |
| `ifop-2026-06-24` | Ifop-Fiducial | LCI / Le Figaro / Sud Radio | 2026-06-22 – 06-24 | 2026-06-25 | 1,415 | 3 | Bardella (36%) vs. Le Pen (32%); Lisnard baseline (2%) | [Notice 10211](https://www.commission-des-sondages.fr/files/notices/2026/juin/10211-pres-iv-ifop-le-figaro-25-juin.pdf) |
| `ipsos-2026-05-28` | Ipsos-BVA | Le Parisien | 2026-05-27 – 05-28 | 2026-06-01 | 1,500 | 2 | Controlled A/B: Bardella (33.5%) vs. Le Pen (31.0%) | [Notice 10195](https://www.commission-des-sondages.fr/files/notices/2026/juin/10195-pres-ipsos-bva-le-parisien-1er-juin.pdf) |
| `elabe-2026-03-27` | Elabe | BFMTV / La Tribune Dimanche | 2026-03-25 – 03-27 | 2026-03-28 | 1,422 | 4 | Bardella (35–38.5%) vs. Le Pen (34%); Darmanin (8%), Lecornu (6.5%), Knafo (3.5–4%), Ruffin (8%) | [Elabe PDF](https://elabe.fr/fichier-pdf/12955-20260328_elabe_bfmtv_la-tribune-dimanche_election-presidentielle-2027/) · [Notice 10166](https://www.commission-des-sondages.fr/files/notices/2026/mars/10166-pres-elabe-28-mars.pdf) |
| `elabe-2025-04-04` | Elabe | BFMTV / La Tribune Dimanche | 2025-04-02 – 04-04 | 2025-04-05 | 1,413 | 4 | Controlled A/B: Le Pen (32%) vs. Bardella (31.5%); Retailleau (8–9%) vs. Wauquiez (4.5%); Poutou (1.5–2%) | [Elabe PDF](https://elabe.fr/wp-content/uploads/2025/04/05042025_elabe_bfmtv_la-tribune-dimanche_les-francais-et-lelection-presidentielle.pdf) · [Notice 9916](https://www.commission-des-sondages.fr/files/notices/2025/avril/9916-pres-elabe-bfmtv-tribune-dimanche-5-avril.pdf) |

---

## 4. Multi-Hypothesis Nuances & 2025–2026 Campaign Dynamics

Per `docs/methodology.md` §1.3, each wave designates **one** `is_primary_hypothesis: true` configuration (the broadest realistic declared-field configuration tested at the time of fieldwork) for headline recency-weighted averaging, while preserving alternative hypotheses for dossier range disclosures and tooltips:

1. **RN Nomination Reversal (Marine Le Pen vs. Jordan Bardella):** Following Marine Le Pen's five-year ineligibility ruling on 31 March 2025, pollsters primarily tested Jordan Bardella (31.0%–38.5% across 2025–June 2026), often alongside controlled A/B Marine Le Pen hypotheses (e.g., Ipsos May 2026: Bardella 33.5% vs. Le Pen 31.0%; Ifop June 2026: Bardella 36.0% vs. Le Pen 32.0%). After the appellate court reinstated Le Pen's eligibility on **7 July 2026**, Bardella declined to run and endorsed Le Pen, who has been the sole RN candidate tested in every post-July 2026 wave (28.5%–39.0% across our verified waves).
2. **Right & Center Realignment (Philippe / Attal / Retailleau / Lisnard / Wauquiez):**
   - In April 2025, Édouard Philippe led the center-right (20.5%–24.0%), while Bruno Retailleau outperformed Laurent Wauquiez inside LR (8.0%–10.0% vs. 4.5% in Elabe April 2025). Wauquiez subsequently declined to run and disappeared from 2026 questionnaires.
   - Between October and December 2026, **David Lisnard** (*Nouvelle Énergie*) rose sharply from 2.0% (Ifop June 2026) and 3.5%–8.0% (Sep–Oct 2026) to **13.5%–17.5%** in December 2026 broad-field primary hypotheses and **18.0%–23.0%** in sole right/center unity hypotheses (Elabe Dec H4: 21.0%; Ifop Dec H5: 23.0%; Odoxa Dec H3: 20.0%).
   - Correspondingly, Philippe declined from 12.0%–17.0% (Oct 2026) to **6.0%–9.5%** in December multi-candidate fields (rising to 15.5%–19.0% when tested without Lisnard), Retailleau fell from 6.0%–11.5% to **2.0%–4.0%**, and Attal fell from 4.0%–12.0% to **2.0%–5.0%**.
   - **Sensitivity of Le Pen's First-Round Score:** Across Elabe, Ifop, Odoxa, Ipsos, and Cluster17 Nov–Dec waves, removing Lisnard pushes Le Pen up by **+4 to +8.5 percentage points** (e.g., Elabe Dec H1 30.0% → H5 38.5%; Odoxa Dec H1 30.5% → H2 37.0%). Disclosing hypothesis ranges in candidate tooltips (`D05`) is therefore essential.
3. **Left Primary & Ecological Alliance (Glucksmann / Hollande / Faure / Mélenchon / Tondelier / Ruffin):**
   - **Raphaël Glucksmann** won the 11 October 2026 Socialist presidential primary against Olivier Faure, Ségolène Royal, Jérôme Guedj, and Emmanuel Maurel, establishing himself as the primary PS–Place publique candidate (8.0%–17.0% depending on field width), while François Hollande remains tested only in alternative hypotheses (6.5%–8.0%).
   - **François Ruffin** withdrew on **21 November 2026** (previously 3.0% in Oct–Nov alternative scenarios), **Karim Bouamrane** withdrew on **3 December 2026** endorsing Glucksmann, and **Marine Tondelier** withdrew on **13 December 2026** endorsing **Jean-Luc Mélenchon** after *Les Écologistes* ratified an LFI electoral pact. Toluna Harris Interactive (2–3 Dec 2026) provides a clean pre-withdrawal A/B comparison with vs. without Tondelier (`H1` vs. `H2`).
4. **Independent & Sovereignist Entrants:** **Teddy Riner** announced on 9 November 2026 (initially polling 3.0%–5.0% across mid-Nov polls, receding to 0.0%–3.0% by early Dec), **Dominique de Villepin** officialized his candidacy on 20 November 2026 (1.0%–4.0%), **Natacha Polony** entered on 13 October 2026 (1.0%–2.0%), and **Nicolas Dupont-Aignan** (1.0%–3.5%) and **Fabien Roussel** (1.0%–3.5%) are tested across virtually all waves.

---

## 5. Preliminary `D05` Qualification Preview & Recency-Weighted Averages

Verified directly by running `french_elections.polls.load_polls_seed()` and `aggregate_all_candidates(..., as_of=date(2026, 12, 15))` on [`polls_2027_seed.json`](../data/raw/polls_2027_seed.json) (rolling 90-day window `2026-09-16` to `2026-12-15`; exponential decay half-life $t_{1/2} = 21$ days from `fieldwork_end`; `D05` threshold `≥ 2.0%` in `≥ 3` distinct poll waves across `≥ 2` distinct certified institutes):

| Candidate (`id`) | Party | Phase 0? | Primary Waves ≥2% (Inst.) | All-Hyp Waves ≥2% (Inst.) | 21d-WAvg (Primary) | 90d Range (All Hyps) | Preliminary `D04`/`D05` Status |
|---|---|---:|---:|---:|---:|---:|---|
| **Marine Le Pen** (`lepen`) | RN | Yes | 17w / 7i | 17w / 7i | **31.42%** ($n=17$) | 28.5–39.0% | **`active`** (Qualifies) |
| **Jean-Luc Mélenchon** (`melenchon`) | LFI | Yes | 17w / 7i | 17w / 7i | **17.68%** ($n=17$) | 14.0–22.0% | **`active`** (Qualifies) |
| **David Lisnard** (`lisnard`) | NE | **No** | 12w / 7i | 16w / 7i | **14.00%** ($n=12$) | 3.5–23.0% | **`active`** (Qualifies — NEW) |
| **Raphaël Glucksmann** (`glucksmann`) | PP (PS) | Yes | 17w / 7i | 17w / 7i | **10.67%** ($n=17$) | 8.0–17.0% | **`active`** (Qualifies) |
| **Édouard Philippe** (`philippe`) | HOR | Yes | 17w / 7i | 17w / 7i | **8.46%** ($n=17$) | 6.0–23.0% | **`active`** (Qualifies) |
| **Bruno Retailleau** (`retailleau`) | LR | Yes | 16w / 7i | 16w / 7i | **3.72%** ($n=16$) | 2.0–13.0% | **`active`** (Qualifies) |
| **Gabriel Attal** (`attal`) | RE | Yes | 14w / 6i | 16w / 7i | **3.30%** ($n=14$) | 2.0–13.0% | **`active`** (Qualifies) |
| **Éric Zemmour** (`zemmour`) | REC | Yes | 17w / 7i | 17w / 7i | **3.19%** ($n=17$) | 2.0–5.5% | **`active`** (Qualifies) |
| **Teddy Riner** (`riner`) | SE | **No** | 5w / 5i | 6w / 6i | **1.89%** ($n=11$) | 0.0–5.0% | **`active`** (Qualifies — NEW) |
| **Dominique de Villepin** (`villepin`) | LFH | Yes | 5w / 5i | 11w / 6i | **1.86%** ($n=8$) | 1.0–4.0% | **`active`** (Qualifies) |
| **Marine Tondelier** (`tondelier`) | LE | Yes | 11w / 6i | 12w / 7i | **1.81%** ($n=17$) | 1.0–5.0% | **`withdrawn`** (Met D05; withdrew 2026-12-13) |
| **Nicolas Dupont-Aignan** (`dupont-aignan`) | DLF | **No** | 9w / 5i | 12w / 6i | **1.77%** ($n=17$) | 1.0–3.5% | **`active`** (Qualifies — NEW) |
| **Fabien Roussel** (`roussel`) | PCF | Yes | 8w / 5i | 13w / 7i | **1.51%** ($n=17$) | 1.0–3.5% | **`active`** (Qualifies) |
| **François Hollande** (`hollande`) | PS | No | 0w / 0i | 3w / 3i | — *(7.78% alt)* | 6.5–8.0% | *Alt-only / Undeclared* (0 primary waves) |
| **François Ruffin** (`ruffin`) | D! | Yes | 0w / 0i | 3w / 2i | — *(3.00% alt)* | 3.0–3.0% | **`withdrawn`** (Alt-only D05; withdrew 2026-11-21) |
| **François Asselineau** (`asselineau`) | UPR | No | 0w / 0i | 0w / 0i | 1.50% ($n=1$) | 1.5–1.5% | *Below threshold* (1 wave <2%) |
| **Natacha Polony** (`polony`) | SE | No | 1w / 1i | 1w / 1i | 1.30% ($n=6$) | 1.0–2.0% | *Below threshold* (1 wave ≥2%) |
| **Nathalie Arthaud** (`arthaud`) | LO | No | 0w / 0i | 0w / 0i | 0.64% ($n=17$) | 0.0–1.5% | *Below threshold* (0 waves ≥2%) |
| **Karim Bouamrane** (`bouamrane`) | FHuF | No | 0w / 0i | 0w / 0i | 0.00% ($n=3$) | 0.0–1.0% | *Withdrawn* (2026-12-03; never met D05) |
| **Olivier Faure** (`faure`) | PS | No | 0w / 0i | 1w / 1i | — *(3.00% alt)* | 3.0–3.0% | *Eliminated* (lost PS primary 2026-10-11) |
| **Laurent Wauquiez** (`wauquiez`) | LR | Yes | 0w / 0i | 0w / 0i | — | — | *Declined* (0 waves in 90d; Apr 2025 only) |
| **Jordan Bardella** (`bardella`) | RN | No | 0w / 0i | 0w / 0i | — | — | *Declined* (pre-appeal 2025–Jun 2026 RN stand-in) |
| **Gérald Darmanin** (`darmanin`) | RE | No | 0w / 0i | 0w / 0i | — | — | *Declined* (Mar 2026 historical only) |
| **Sarah Knafo** (`knafo`) | REC | No | 0w / 0i | 0w / 0i | — | — | *Declined* (Mar 2026 historical only) |
| **Sébastien Lecornu** (`lecornu`) | RE | No | 0w / 0i | 0w / 0i | — | — | *Non-candidate* (Mar 2026 historical only) |
| **Philippe Poutou** (`poutou`) | NPA-A | No | 0w / 0i | 0w / 0i | — | — | *Declined* (Apr 2025 historical only) |

### Key Implementation Notes Observed During Live `polls.py` Smoke Test

1. **Discrete `D05` Rule vs. Continuous 21-Day Weighted Average:** Four active candidates (**Teddy Riner** `1.89%`, **Dominique de Villepin** `1.86%`, **Nicolas Dupont-Aignan** `1.77%`, and **Fabien Roussel** `1.51%`) have a 21-day recency-weighted primary average slightly below `2.0%` due to December broad-field fragmentation, yet **all four cleanly satisfy `D05`** (`≥ 2.0%` in 5–9 distinct primary waves across 5 distinct certified institutes within 90 days). `polls.py` correctly evaluates the discrete wave/institute count rule independently of the continuous weighted mean.
2. **Primary-Only vs. All-Hypothesis Eligibility (`François Hollande` edge case):** When tested against `french_elections.polls.aggregate_all_candidates()`, **François Hollande** currently resolves to `status=active` (`weighted_pct=7.78%`, `qW=3/3`, `qI=3/3`) because `polls.py` falls back to alternative hypotheses when a candidate has 0 primary hypotheses. Since Hollande is **undeclared** and lost/skipped the PS nomination won by Glucksmann, editorial configuration should either restrict `D05` qualification to `is_primary_hypothesis == true` or exclude undeclared alternative-only figures via lifecycle metadata.
3. **Lifecycle Overrides (`D04`):** Passing `withdrawn_ids={"tondelier", "ruffin", "bouamrane"}` cleanly archives **Marine Tondelier** (withdrew 13 Dec 2026) and **François Ruffin** (withdrew 21 Nov 2026) as `status=withdrawn` while preserving their trailing 90-day polling history.

---

## 6. Comparison vs. Phase 0's 12 Illustrative Candidates

Inspecting [`mockups/v2/shared/portraits-v2.js`](../mockups/v2/shared/portraits-v2.js) (lines 1–100) shows 12 illustrative Phase 0 candidates. Comparing that mockup roster against real verified December 2026 polling yields an exact **3-out / 3-in active roster shift** (retaining 12 active qualifying declared candidates, plus 2 archived withdrawn candidates from Phase 0):

| Category | Candidates | Real-World Reason (as of `2026-12-15`) |
|---|---|---|
| **Retained Active (9)** | Marine Le Pen, Jean-Luc Mélenchon, Raphaël Glucksmann, Édouard Philippe, Bruno Retailleau, Gabriel Attal, Éric Zemmour, Dominique de Villepin, Fabien Roussel | All 9 are declared active candidates cleanly satisfying `D05` in primary 90-day waves. |
| **Phase 0 → Archived / Removed (3)** | **Marine Tondelier** (`withdrawn` 2026-12-13), **François Ruffin** (`withdrawn` 2026-11-21), **Laurent Wauquiez** (`declined`, 0 waves in 90d) | Tondelier & Ruffin transition to `withdrawn` per `D04`; Wauquiez declined to run and is absent from 2026 polls. |
| **Real-World Active Additions (3)** | **David Lisnard** (`lisnard`, 14.00% #3 overall), **Teddy Riner** (`riner`, 1.89%, 5w/5i primary), **Nicolas Dupont-Aignan** (`dupont-aignan`, 1.77%, 9w/5i primary) | All 3 are active declared candidates meeting `D05` on primary hypotheses. Note for downstream Phase 1/2 tasks: `lisnard` and `dupont-aignan` already have aligned `SlugStr` entries in `data/raw/portrait_sources.json` and `data/raw/parliamentary_ids.json`, while **`riner`** (`Teddy Riner`) will need a verified Wikimedia portrait and dossier entry added *(subsequently resolved in `68d1ad2` & `50bffa5`: `riner` added to both registries and baked into `data/portraits/plates/riner.webp`)*. |

---

## 7. Seed File Schema & Academic Benchmark Mapping (`CHES` / `MARPOR`)

- **`data/raw/polls_2027_seed.json`:** Contains `metadata` and `polls[]`. Each poll object includes `id`, `wave_id`, `pollster`, `commissioner`, `fieldwork_start`, `fieldwork_end`, `published_date`, `sample_size`, `sampling_method`, `margin_of_error_note`, `margin_of_error_max_pct`, `hypothesis_label`, `is_primary_hypothesis`, `source_url`, `commission_des_sondages_notice_url`, and `results[]` (`candidate_id`, `candidate_name`, `party`, `voting_intention_pct`). All `candidate_id` values conform strictly to `schemas.SlugStr` (`^[a-z0-9]+(?:-[a-z0-9]+)*$`).
- **`data/raw/candidates_2027_seed.json`:** Contains `metadata` and `candidates[]`. Verified academic party codes:
  - **CHES (`party_id`, France country code `6`):** `601` (PCF), `602` (PS), `605` (Les Écologistes / EÉLV), `609` (LR), `610` (RN), `626` (Renaissance / LREM), `627` (LFI), `628` (DLF).
  - **MARPOR / CMP (France prefix `31`):** `31110` (Les Écologistes / EÉLV), `31220` (PCF), `31240` (LFI), `31320` (PS), `31425` (Renaissance / LREM), `31626` (LR), `31720` (RN).
  - Post-2019 or extra-parliamentary formations (**Horizons**, **Nouvelle Énergie**, **Place publique**, **Reconquête**, **La France humaniste**, **Lutte ouvrière**, **NPA-A**, **Debout !**, **UPR**, **Sans étiquette**) carry `null` rather than unverified proxy codes, with coalition cross-references documented in `preliminary_status_note`.
