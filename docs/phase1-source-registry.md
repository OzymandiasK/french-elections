# Phase 1 — Open-Data, Parliamentary, Media & Portrait Source Registry

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Last Verified:** 2026-12-15  
**Methodology References:** `D09` (4-Tier Evidence Pyramid), `D14` (Anti-Hallucination Citation Gate), `D15` (Parliamentary & EU Voting Records), `D16` (Wayback Archival Snapshots), `D19` (Editorial Portraits), `D37` (YouTube TV & Debate Ingestion)

---

## 1. Registry Files Overview

| Artifact | Purpose | Count / Scope |
|---|---|---|
| [`data/raw/source_registry.json`](../data/raw/source_registry.json) | Live-verified Citation Gate (`D14`) and Parliamentary/EU Open Data (`D15`) API specifications, auth models, rate limits, and sample queries | **21 sources** (15 Citation Gate + 6 Parliamentary/EU) |
| [`data/raw/parliamentary_ids.json`](../data/raw/parliamentary_ids.json) | Verified national & EU parliamentary IDs, Wikidata QIDs, and official party/campaign URLs | **27 contenders** (20 initial + 7 poll-gap-fill; 100% coverage of `candidates_2027_seed.json`) |
| [`data/raw/youtube_channel_roster.json`](../data/raw/youtube_channel_roster.json) | Politically balanced French broadcast/press/long-form YouTube channel roster + `yt-dlp` caption-verified smoke-test videos | **16 channels** + **5 smoke-test videos** |
| [`data/raw/portrait_sources.json`](../data/raw/portrait_sources.json) | Verified Wikimedia Commons portrait URLs, authors, licenses, and dimensions for uniform engraved plate generation | **27 portraits** (12 Phase 0 v2 + 15 additional verified) |

---

## 2. Citation Gate APIs (`D14`) — Live Probe Findings

All endpoints were probed directly on **2026-12-15** to document real-world auth requirements, rate limits, and bot-protection caveats rather than relying on stale documentation.

| Source | `D09` Tier | Auth Needed | Observed Rate Limit & Quota | Live Status & Engineering Notes |
|---|---|---|---|---|
| **OpenAlex** (`api.openalex.org`) | 1–3 | Free API key recommended | `$0.10/day` anonymous IP budget (`1,000` credits); `$1.00/day` with free key. **Single DOI lookups cost `0` credits**; searches cost `10` credits (`$0.001`). | `200 OK`. Ideal primary DOI resolver (`X-RateLimit-Cost-USD: 0` on single-work lookups). Register free `OPENALEX_API_KEY` for search volume. |
| **Crossref** (`api.crossref.org`) | 1–3 | Polite email (`User-Agent` `mailto:` or `?mailto=`) | Polite pool verified live: **10 rps** single DOI (`concurrency: 3`), **3 rps** search queries (public pool: 5 rps / 1 rps). | `200 OK` on DOI lookups; back-to-back queries triggered `429` without spacing — enforce `<= 2 rps` + exponential backoff on searches. |
| **HAL** (`api.archives-ouvertes.fr/search/`) | 2–3 | None | Fair use (no hard published cap; pace `<= 2–5 rps`). | `200 OK`. Instant Solr JSON; indispensable for French-language economics/policy scholarship (PSE, OFCE, Sciences Po, CNRS). |
| **Semantic Scholar** (`api.semanticscholar.org/graph/v1`) | 1–3 | **Free API key required (`x-api-key`)** | **1 rps** baseline with free API key. | `429` immediately when unauthenticated (shared pool saturated). Treat `SEMANTIC_SCHOLAR_API_KEY` as mandatory in `.env`, with OpenAlex + Crossref as primary resolvers. |
| **INSEE** (`api.insee.fr/melodi`, `bdm.insee.fr`) | 2 | **None** | Melodi: **20 rps** unauthenticated, max `10,000` obs/call (`/file/` for bulk CSV). | `200 OK` on both Melodi (`/catalog/all`, `/data/DS_IPC_PRINC`) and BDM SDMX (`001688527`) with zero credentials. |
| **Eurostat** (`ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data`) | 2 | None | Fair use (`<= 1–2 rps`); queries `> 500k` cells require `/async/`. | `200 OK`. Returns JSON-stat 2.0 (`lang=FR`/`EN`). Verified live on `gov_10dd_edpt1` (French Debt/GDP). |
| **Cour des comptes** (`data.gouv.fr` + `ccomptes.fr`) | 2 | None | `data.gouv.fr` API v1 fair use (`<= 5 rps`). | `data.gouv.fr` org endpoint `200 OK`; direct `ccomptes.fr` timed out from automated Python client. Use Vie-publique reports catalog on `data.gouv.fr` + Wayback snapshots. |
| **Vie-publique.fr** (`data.gouv.fr` DILA + RSS) | 2 | None | `data.gouv.fr` API v1 fair use (`<= 5 rps`). | Direct HTML pages trigger JS redirect anti-bot guard; **use `data.gouv.fr` DILA datasets** (`metadonnees-des-rapports-publics-vie-publique-fr`, `metadonnees-des-discours-publics-de-vie-publique-fr`) and `actualites-feeds.xml` (`200 OK`). |
| **IPP** (`www.ipp.eu/wp-json/wp/v2`) | 2 | None | Polite pacing `<= 1 rps`. | `200 OK` live WordPress REST API returning recent briefs (latest 2026-12-11) as structured JSON. |
| **CAE** (`www.cae-eco.fr/les-notes-du-cae`) | 2 | None | Polite pacing `<= 1 rps`. | `200 OK` HTML catalog (no JSON API; `/feed` serves HTML). Combine direct URL checks with HAL/OpenAlex indexing. |
| **RTE** (`odre.opendatasoft.com/api/explore/v2.1`) | 2 | None on ODRE; OAuth2 on `digital.iservices.rte-france.com` | ODRE verified headers: `10,000,000/day` global, `50,000/month` per dataset (`100` rows/call, `/exports` for bulk). | `200 OK` (`eco2mix-national-cons-def`: 514,272 records). Primary zero-auth source for French nuclear/renewable electricity mix. |
| **OFCE** (`www.ofce.sciences-po.fr` / HAL) | 3 | None | Polite pacing `<= 1 rps` (or HAL API). | Homepage & `/publications/` (redirects to `ife.eco/ofce/publications/`) `200 OK`; legacy `/blog/` returns `404`. Query structured papers via HAL API. |
| **ADEME** (`data.ademe.fr/data-fair/api/v1`) | 3 | None | ~10 rps/IP (Data Fair default). | `200 OK` (`1,118` datasets; `base-carboner` = `18,616` emission factors). Note `librairie.ademe.fr` returns `403` to automated UAs. |
| **IPCC** (`www.ipcc.ch` + DOI resolvers) | 1 | None | Via Crossref/OpenAlex quotas. | Direct `www.ipcc.ch` returned `403` (WAF) to automated clients; AR6 DOIs (e.g., `10.1017/9781009325844`) resolve `200 OK` on Crossref & OpenAlex. Validate IPCC citations via DOI + Wayback URL. |
| **Wayback Machine** (`archive.org/wayback/available`, CDX, SPN2) | Archival (`D16`) | None (optional S3 keys for SPN2) | `<= 15 req/min` Save Page Now; `<= 1–2 rps` Availability/CDX. | `200 OK` across Availability, CDX, and Save endpoints. |

### Recommended `.env` Credentials (Never Committed)
- `OPENALEX_API_KEY` — free key for `$1.00/day` dedicated credit pool & cursor paging.
- `CROSSREF_MAILTO` — contact email sent in `User-Agent` to unlock 10 rps DOI polite pool.
- `SEMANTIC_SCHOLAR_API_KEY` — free key required to avoid immediate `429` on anonymous pool.
- `WAYBACK_ACCESS_KEY` / `WAYBACK_SECRET_KEY` — optional Internet Archive S3 keys for reliable SPN2 snapshot archival.
- `RTE_CLIENT_ID` / `RTE_CLIENT_SECRET` — optional (only needed if real-time grid telemetry beyond ODRE open datasets is required).

---

## 3. Parliamentary & EU Open Data (`D15`)

| Source | Endpoint / Sync Pattern | Auth & License | Live Probe Finding (2026-12-15) |
|---|---|---|---|
| **Assemblée nationale** | Bulk 17th-legislature ZIPs: `AMO10_deputes_actifs_mandats_actifs_organes.json.zip` & `Scrutins.json.zip` | None · Licence Ouverte 2.0 | `200 OK` (`application/zip`). Authoritative primary source for `PA...` IDs and individual roll-call votes. |
| **Datan** | `data.gouv.fr/api/1/organizations/datan/datasets/` | None · Open Data | `200 OK`. 4 enriched CSV datasets (active & historical deputies/groups since 2002, loyalty & participation metrics). |
| **NosParlementaires / NosDéputés** | `nosparlementaires.fr/donnees-ouvertes` & `data.gouv.fr` 17e législature dataset | None · Licence Ouverte 2.0 | **Important:** Legacy `nosdeputes.fr` timed out at TLS handshake; use **NosParlementaires** (daily 17th-legislature `scrutins_an.json`, `votes_an.json.gz`, `deputes.json` on `data.gouv.fr`, `200 OK`) alongside official AN bulk ZIPs. |
| **Sénat** | `www.senat.fr/api-senat/senateurs.json` & `data.senat.fr/data/senateurs/ODSEN_GENERAL.csv` | None · Licence Ouverte 2.0 | `200 OK`. Live JSON senator roster includes `matricule`, `groupe`, `commissions`, and URL slug. |
| **European Parliament API v2** | `data.europarl.europa.eu/api/v2/meps/{id}?format=application%2Fld%2Bjson` | None · CC BY 4.0 · 500 req / 5 min | `200 OK` JSON-LD. Verified all 5 MEP IDs directly. |
| **HowTheyVote.eu** | `howtheyvote.eu/api/votes` & GitHub weekly releases (`HowTheyVote/data`) | None · ODbL 1.0 | `200 OK` (`2,593` indexed votes; latest bulk release `2026-12-12` with `members.csv.gz`, `votes.csv.gz`, `member_votes.csv.gz`). Note `/api/members` returns `404` — use bulk CSV or EP API v2. |

### Parliamentary ID Coverage (20 Contenders)
- **Total contenders mapped:** 20 (all 18 requested major 2027 contenders + Nicolas Dupont-Aignan & Nathalie Arthaud).
- **Wikidata QIDs:** 20 / 20 verified (`100%`).
- **Assemblée nationale (`PA...`):** 12 / 20 verified live (`200 OK` on `assemblee-nationale.fr/dyn/deputes/PA...`):
  - **5 sitting 17th-legislature deputies:** Marine Le Pen (`PA720614`), Gabriel Attal (`PA722190`), Laurent Wauquiez (`PA267285`), François Ruffin (`PA722142`), Olivier Faure (`PA609332`).
  - **7 former / ministerial-leave deputies with historical voting records:** Jean-Luc Mélenchon (`PA2150`), Édouard Philippe (`PA345619`), Bruno Retailleau (`PA2538`), Fabien Roussel (`PA720692`), Gérald Darmanin (`PA607846`), Xavier Bertrand (`PA267080`), Nicolas Dupont-Aignan (`PA1206`).
- **Sénat:** 2 / 20 verified live (`200 OK`): Bruno Retailleau (`retailleau_bruno04033b`, matricule `04033B`, sitting LR senator confirmed in `senateurs.json`) and Jean-Luc Mélenchon (`melenchon_jean_luc86039k`, former senator).
- **European Parliament (MEP ID):** 5 / 20 verified live via EP API v2:
  - **3 sitting 10th-term MEPs:** Jordan Bardella (`131580`), Raphaël Glucksmann (`197694`), Sarah Knafo (`256924`).
  - **2 former MEPs:** Marine Le Pen (`28210`), Jean-Luc Mélenchon (`96742`).
- **No national/EU parliamentary mandate (`null` across all 3 chambers):** Éric Zemmour, Marine Tondelier, Dominique de Villepin, David Lisnard, Nathalie Arthaud (all verified via Wikidata and official records; local/executive mandates documented in `notes`).
- **Official party & campaign websites:** Verified live (`200 OK` for 19/20; `rassemblementnational.fr` confirmed official domain returning `307` bot-redirect). Captured active 2027 campaign sites (`melenchon2027.fr`, `glucks2027.fr`, `attalpresident.fr/gabriel-attal`, `lisnard2027.fr`, `pourlecologie.fr`, `lafrancehumaniste.fr`, `debout.fr`, `mlafrance.fr`, `sarahknafo.fr`).

---

## 4. YouTube Broadcast & Long-Form Roster (`D37`)

### Political & Format Balance (16 Verified Channels)
To prevent platform or partisan selection bias, the roster spans 6 distinct institutional/editorial buckets:
1. **Public Service TV & Radio (3):** `franceinfo` (`@franceinfo`), `France TV` (`@francetv` — replaces defunct `@France2` handle), `France Inter` (`@FranceInter`).
2. **Parliamentary Public TV (2):** `Public Sénat` (`@publicsenat`), `LCP - Assemblée nationale` (`@lcpassembleenationale` — note `@LCP` is 404).
3. **Private Mainstream News TV (3):** `TF1 INFO` (`@TF1INFO`), `BFMTV` (`@BFMTV`), `LCI` (`@LCI`).
4. **Independent Digital Long-Form (3):** `HugoDécrypte - Grands formats` (`@hugodecryptegrandsformats`), `Thinkerview` (`@thinkerview`), `Backseat` (`@backseat_fr`, left-leaning independent).
5. **Reference & Investigative Press (3):** `Le Monde` (`@lemondefr` — note `@LeMonde` is 404), `Mediapart` (`@mediapart`, left-leaning investigative), `Le Figaro` (`@LeFigaro`, center-right/conservative press).
6. **Right-of-Center Private Broadcast (2):** `Europe 1` (`@Europe1`), `CNEWS` (`@CNEWSofficiel` — **critical verification catch:** `@CNEWS` belongs to an unrelated Taiwanese channel `CNEWS匯流新聞網`).

### Critical Operational Finding on Captions
- Live `yt-dlp --skip-download -J` inspection confirmed that **`@FranceInter` disables YouTube auto-captions** on recent political interviews (`subtitles: []`, `automatic_captions: []`). The Phase 1 ingestion module should detect empty subtitle tracks and route France Inter videos to Gemini native audio/multimodal extraction or local Whisper ASR fallback.
- **`@BFMTV`** provides **both manual `fr-FR` subtitles and `fr-orig`/`fr` auto-captions**; **`@franceinfo`**, **`@LCI`**, **`@publicsenat`**, **`@lcpassembleenationale`**, **`@thinkerview`**, and **`@backseat_fr`** all provide live `fr-orig`/`fr` auto-captions.

### Verified Smoke-Test Video Suite (5 Balanced Videos)
All 5 videos in `youtube_channel_roster.json` were verified live via `yt-dlp` on 2026-12-15 with active French captions, spanning all 5 political poles and 5 distinct channel categories:
1. **Jean-Luc Mélenchon** — *Thinkerview* (`FzzQgJntbqQ`, 2h41m, `fr-orig`/`fr`)
2. **Raphaël Glucksmann** — *franceinfo* (`QiNez2-bmLc`, 2026-02-20, 71m, `fr-orig`/`fr`)
3. **Édouard Philippe** — *BFMTV* (`ZdgBdbhKZrU`, 2026-12-15, 39m, manual `fr-FR` + `fr-orig`/`fr`)
4. **Bruno Retailleau** — *Public Sénat* (`qv0lNpx-ilQ`, 2026-10-28, 98m, `fr-orig`/`fr`)
5. **Jordan Bardella** — *LCI* (`giLlZuOiLvg`, 2026-11-13, 74m, `fr-orig`/`fr`)

---

## 5. Wikimedia Commons Portrait Coverage (`D19`)

All **20 portraits** in `data/raw/portrait_sources.json` were verified directly against `commons.wikimedia.org/w/api.php` (`prop=imageinfo`) on 2026-12-15:
- **12 carried over verbatim** from `mockups/v2/shared/portraits-v2.js` (`melenchon`, `tondelier`, `glucksmann`, `roussel`, `attal`, `philippe`, `wauquiez`, `retailleau`, `lepen`, `zemmour`, `ruffin`, `villepin`).
- **8 additional 2027 contenders verified** (`bardella`, `faure`, `lisnard`, `knafo`, `darmanin`, `bertrand`, `dupont-aignan`, `arthaud`), with verified high-resolution alternates recorded for `bardella`, `faure`, `knafo`, and `darmanin`.

### License Distribution Across All 20 Portraits
| License | Count | Candidates |
|---|---|---|
| **CC0 (Public Domain Dedication)** | 3 | Édouard Philippe, Marine Le Pen, Éric Zemmour *(+ CC0 alternates verified for Bardella & Knafo)* |
| **CC BY (2.0 / 2.5 / 4.0)** | 5 | Jean-Luc Mélenchon (`4.0`), Gabriel Attal (`4.0`), Xavier Bertrand (`4.0`), Olivier Faure (`2.0`), Gérald Darmanin (`2.5`) |
| **CC BY-SA (3.0 / 4.0)** | 10 | Marine Tondelier, Fabien Roussel, Laurent Wauquiez, Bruno Retailleau, François Ruffin, Dominique de Villepin (`3.0`), Jordan Bardella, David Lisnard, Nicolas Dupont-Aignan, Nathalie Arthaud |
| **European Parliament (editorial reuse)** | 2 | Raphaël Glucksmann, Sarah Knafo *(official 10th-term EP studio headshots, 3528×4536)* |

Every entry includes exact `commons_file`, `source_url`, `direct_image_url`, `author`, `license`, `license_url`, and pixel dimensions ready for `pipeline/src/french_elections/portraits.py` once Phase 0 design direction is signed off.

---

## 6. Addendum (2026-12-15) — Poll-Driven Candidate Registry Gap-Fill

Cross-checking [`data/raw/candidates_2027_seed.json`](../data/raw/candidates_2027_seed.json) (26 real polled contenders from `2025–2026` *Commission des sondages* surveys, documented in [`docs/phase1-polls-sources.md`](./phase1-polls-sources.md)) against the initial 20-entry registries identified **7 missing candidates**—including active `D05` qualifier **Teddy Riner (`riner`)** and `>= 2%` polled figures **François Hollande (`hollande`)**, **Natacha Polony (`polony`)**, **Sébastien Lecornu (`lecornu`)**, and **Philippe Poutou (`poutou`)**, plus **François Asselineau (`asselineau`)** and **Karim Bouamrane (`bouamrane`)**.

All **7** candidates were live-verified on `2026-12-15` via Wikidata (`wbgetentities`), Assemblée nationale / Sénat / EP API v2 endpoints, and Wikimedia Commons `imageinfo` API, bringing both [`data/raw/parliamentary_ids.json`](../data/raw/parliamentary_ids.json) and [`data/raw/portrait_sources.json`](../data/raw/portrait_sources.json) to **27 entries** (`26/26` = **100% coverage** of `candidates_2027_seed.json`, plus Xavier Bertrand):

| `candidate_id` | Name | Wikidata QID | Parliamentary / EU IDs (Live-Verified) | Official URL (200 OK) | Wikimedia Commons Portrait (License & Size) |
|---|---|---|---|---|---|
| `riner` | Teddy Riner | `Q353514` | None (`null`) | `https://www.teddyriner.com/` *(note: `teddyriner2027.fr` is parked)* | `File:Teddy Riner Cannes 2016.jpg` (`CC BY-SA 3.0`, 565×800, Georges Biard) |
| `hollande` | François Hollande | `Q157` | AN `PA1654` (`sitting_17th_legislature`, 200 OK) · EP `4285` (`former_mep`, 200 OK) | `https://parti-socialiste.fr/` | `File:François Hollande - 2017 (27869823159) (cropped 2).jpg` (`CC BY 2.0`, 1536×2041, Web Summit) |
| `polony` | Natacha Polony | `Q941949` | None (`null`) | `https://www.npolony.fr/` (*Natacha Polony 2027*) | `File:Natacha Polony Cannes 2015.jpg` (`CC BY-SA 3.0`, 566×800, Georges Biard) |
| `lecornu` | Sébastien Lecornu | `Q20089181` | Sénat `lecornu_sebastien19265t` / `19265T` (`former_senator`, 200 OK; AN `PA643210` verified 404 → `null`) | `https://parti-renaissance.fr/` | `File:Portrait officiel de Sébastien Lecornu - Ministre des Armées.jpg` (`CC BY-SA 4.0`, 3402×4536, © Patrice Normand/Leextra via opale) |
| `poutou` | Philippe Poutou | `Q2631198` | None (`null`) | `https://npa-lanticapitaliste.org/` | `File:Philippe Poutou - Gilets jaunes (2019).jpg` (`CC BY-SA 2.0`, 507×667, Patrice CALATAYU) |
| `asselineau` | François Asselineau | `Q12972` | None (`null`) | `https://upr.fr/` | `File:François ASSELINEAU.jpg` (`CC BY-SA 4.0`, 992×1276, Union Populaire Républicaine) |
| `bouamrane` | Karim Bouamrane | `Q98251165` | None (`null`) | `null` (withdrew 2026-12-03) | `File:Karim Bouamrane en 2026.jpg` (`CC BY 4.0`, 1176×1080, Oumma) |

- **Updated totals:** `parliamentary_ids.json` now holds **27 contenders** (13 Assemblée nationale `PA...` IDs incl. 6 sitting 17th-legislature deputies; 3 Sénat IDs; 6 EP MEP IDs); `portrait_sources.json` now holds **27 portraits** (`3` CC0, `7` CC BY, `15` CC BY-SA, `2` EP editorial reuse), all passing `french_elections.portraits.parse_wikimedia_commons_file()`. *(All 27 WebP portrait plates + 26 Engraved Archival Guilloché Blind Seals `A`–`Z` + `manifest.json` have since been baked under the locked `enquete` preset into [`data/portraits/`](../data/portraits/).)*
