# Phase-0 Interactive Visual Mockups (`mockups/`)

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Phase:** Phase 0 — Completed & Visual Identity Locked (`D19`, `D21`, `D22`, `D23`, `D35`, `D38`, `D39`)

This directory houses two generations of zero-dependency, browser-global HTML/CSS/JS Home-Page Political Compass prototypes:
- **`mockups/v2/` (Locked Visual System & Retained Reserve):** **3 deeply contrasting, anti-slop editorial prototypes** verified against all [12 Testable Anti-Slop Design Laws](../docs/design-taste-research.md), featuring **12 monochrome copperplate-lithograph portraits** adapted from verified Wikimedia Commons sources (`mode: "engraved-photo"`), **Engraved Archival Guilloché Blind Seals** for *Mode Masqué*, and a quiet `34px` editorial folio switcher.
  - **Selected Flagship (Locked & Implemented in `web/`):** **Edition I — *L’Enquête*** ([`v2/01-le-monde-enquete.html`](./v2/01-le-monde-enquete.html))
  - **Retained Reserve Reference:** **Edition III — *L’Instrument*** ([`v2/03-l-instrument-clarte.html`](./v2/03-l-instrument-clarte.html))
- **`mockups/` root (`01`–`05`, `index.html`) (v1 Archive):** The initial 5 Phase-0 prototypes retained intact for forensic comparison and reuse of the pure calculation & dataset core (`mockups/shared/data.js` and `mockups/shared/engine.js`).

---

## Quickstart: Preview Phase 0 v2 Locally

All prototypes attach plain globals to `window` with self-contained portrait data URIs (zero build step, zero ES-module CORS restrictions, zero external image requests), so they work identically via `file://` or a local HTTP server.

### Option 1 — Open the v2 Sommaire directly (`file://`)
```bash
open mockups/v2/index.html
```

### Option 2 — Local ephemeral HTTP server (recommended for clean URLs)
```bash
python3 -m http.server 8760 --directory mockups
# Open http://127.0.0.1:8760/v2/index.html
```

Use the whisper-quiet `34px` top editorial folio bar (`#fe-v2-switcher`) to switch cleanly across `Index`, `I. L’Enquête`, `II. La Revue`, `III. L’Instrument`, and `Archive v1`, while preserving `FR / EN` language state across pages.

---

## Phase 0 v2 — Editorial Editions & Locked Visual System (`mockups/v2/`)

| Edition | Status | File | Lineage & Soul | Paper, Ink & Accent | Signature Structural Pattern |
|---|---|---|---|---|---|
| **Sommaire** | Gallery Index | [`v2/index.html`](./v2/index.html) | Open-paper fine-press table of contents | Warm archival paper, *Cormorant Garamond* + *Spectral* + *Source Sans 3* | Zero-card editorial index, live 12-portrait copperplate & 3-style *Mode Masqué* Guilloché gallery (`Papier` / `Vélin` / `Albâtre`), link to [`docs/design-taste-research.md`](../docs/design-taste-research.md) |
| **I. *L’Enquête*** | **Selected Flagship** | [`v2/01-le-monde-enquete.html`](./v2/01-le-monde-enquete.html) | *Le Monde / Les Décodeurs × NYT Graphics × Financial Times* | Warm broadsheet `#FBF9F5` / `#F2EEE6`, charcoal-slate `#161D24`, press blue `#025E8A` + ochre-gold hairline `#C69214`; *Spectral* + *Libre Franklin* + *Barlow Condensed* | Front-page *titraille*, **Bret Victor inline editorial lens prose** (`36px`), open compass with **3 direct NYT on-canvas annotations** (zero vertical gridlines), quiet gold-ochre timeline rail, and Mediapart documentary claim sheet |
| **II. *La Revue*** | Preserved Reference | [`v2/02-la-revue-monographe.html`](./v2/02-la-revue-monographe.html) | *Le Grand Continent × Stripe Press × Kenya Hara (Ma) × Tufte* | Uncoated cotton `#F7F3EA` → warm vellum `#EFEAE0` (masked), ink `#1A1815`, French carmine `#9B2226` strictly as ink/seal; *Cormorant Garamond* + *Newsreader* + *Source Sans 3* | Asymmetrical **open two-column monograph spread** (67% compass / 29% **Living Tufte Sidenote Margin** with zero hover-tooltip occlusion) + fine-press foot timeline ruler |
| **III. *L’Instrument*** | **Retained Reserve** | [`v2/03-l-instrument-clarte.html`](./v2/03-l-instrument-clarte.html) | *Apple Deference × Dieter Rams × Bret Victor × Linear* | Gallery alabaster `#FAFAF8` + Radix sand `#F1F0EC`, graphite `#141413`, sovereign cobalt `#1D4A8A`; *Newsreader* + *Source Sans 3* (2-family Vignelli strictness) | **69.8% full-canvas dominance**, orthogonal hover crosshairs + non-hovered node dimming (`0.35`), sculptural `Visages \| À l’aveugle` segmented switch, and frosted **Apple floating bottom instrument dock** (`44px`) |

---

## v2 Shared Architecture (`mockups/v2/shared/`)

Each v2 page layers 3 focused v2 editorial modules cleanly on top of the verified v1 dataset and calculation engine:

```html
<script src="../shared/data.js"></script>
<script src="../shared/engine.js"></script>
<script src="./shared/data-v2.js"></script>
<script src="./shared/portraits-v2.js"></script>
<script src="./shared/switcher-v2.js"></script>
```

### 1. `v2/shared/data-v2.js` → `window.FE_V2_DATA`
- `mineralSpectrum(x)`: Desaturated fine-press left-to-right pigment ramp (`#9A3434` bordeaux → `#B5674A` terracotta → `#7B7263` ochre-slate → `#3D6A73` slate-teal → `#1E4B7A` Prussian blue) for `D22` compass rings.
- `annotations.{fr,en}`: 3 candidate-name-free NYT-style direct on-canvas editorial annotations (safe for *Mode Masqué* with zero identity leaks).
- `copy.{fr,en}`: Complete human French & English journalistic copy adhering to *Imprimerie nationale* micro-typography (`\u202F`, `« ... »`, accented capitals, zero meta-system leakage above the fold).
- `computeV2Candidates(state)`: Wraps `window.FE_ENGINE.computeCandidates(state)` and enriches each node with `mineralRingColor`, `initials` (masked to `A`–`L` when `state.masked` is true), `displayName`, `displayShortName`, `displayParty`, `formattedVeracity`, `formattedPolling`, `formattedX`, and `formattedY`.
- Helpers: `formatVeracity(score, lang)`, `formatPolling(pct, lang)`, `formatCoord(val, lang)`, `getCopy(lang)`.

### 2. `v2/shared/portraits-v2.js` → `window.FE_V2_PORTRAITS`
- `mode`: `"engraved-photo"` (176 KB self-contained). All 12 candidates are processed offline from verified Wikimedia Commons portraits into uniform `220×220` monochrome charcoal-ink (`#181D23`) on warm archival paper (`#F7F4EC`) copperplate-lithograph WebP data URIs—banishing flat clip-art avatars forever while requiring zero external image fetches.
- `getPortraitDataUri(candidateId)`: Returns the self-contained engraved WebP data URI for any of the 12 candidates.
- `getMaskedDataUri(maskedLetter, style = "paper")`: Returns an **Engraved Archival Guilloché Blind Seal** SVG (`viewBox="0 0 120 120"`) displaying `A`–`L` tailored to `"paper"`, `"vellum"`, or `"alabaster"`.
- `credits` & `getCredit(candidateId)`: Structured attribution registry (`{ candidateId, name, author, license, sourceUrl }`) rendered in each edition's printed editorial colophon.

### 3. `v2/shared/switcher-v2.js` → `window.FE_V2_SWITCHER`
- Auto-mounts the `34px` hairline editorial folio bar (`#fe-v2-switcher`, `--fe-switcher-height: 34px`), matching each page's `body[data-v2-id]` and `body[data-v2-paper]` ground.
- Syncs `FR / EN` across `?lang=`, `sessionStorage.fe_lang`, and the `window` `fe:langchange` CustomEvent, and exposes `mount()`, `getLang()`, `setLang(lang)`, and `items`.

---

## Portrait Provenance & Wikimedia Commons Credits (`portraits-v2.js`)

All 12 monochrome copperplate-lithograph plates in `mockups/v2/shared/portraits-v2.js` are derived from verified Wikimedia Commons portraits under editorial *droit à l’information* with full open-license attribution:

| Candidate | Author / Source | License | Wikimedia Commons Source |
|---|---|---|---|
| **Jean-Luc Mélenchon** | jlm2017.fr | CC BY 4.0 | [File:Jean Luc Mélenchon en mai 2026- 55261894422 (cropped).jpg](https://commons.wikimedia.org/wiki/File:Jean_Luc_M%C3%A9lenchon_en_mai_2026-_55261894422_(cropped).jpg) |
| **Marine Tondelier** | Greenbox | CC BY-SA 4.0 | [File:20210819 tondelier.m-cr3.jpg](https://commons.wikimedia.org/wiki/File:20210819_tondelier.m-cr3.jpg) |
| **Raphaël Glucksmann** | European Union 2024 - Source : EP | European Parliament (editorial reuse) | [File:1720448398743 20240708 GLUCKSMANN Raphael FR 006.jpg](https://commons.wikimedia.org/wiki/File:1720448398743_20240708_GLUCKSMANN_Raphael_FR_006.jpg) |
| **Fabien Roussel** | NakaraZn Zouhaïr NAKARA | CC BY-SA 4.0 | [File:Fabien Roussel 2022 (cropped).jpg](https://commons.wikimedia.org/wiki/File:Fabien_Roussel_2022_(cropped).jpg) |
| **Gabriel Attal** | Ismail Aissoub | CC BY 4.0 | [File:Gabriel Attal 2025 (close crop).jpg](https://commons.wikimedia.org/wiki/File:Gabriel_Attal_2025_(close_crop).jpg) |
| **Édouard Philippe** | Wasasaq8 | CC0 | [File:Edouard Philippe 3x4 crop.jpg](https://commons.wikimedia.org/wiki/File:Edouard_Philippe_3x4_crop.jpg) |
| **Laurent Wauquiez** | Un Gone | CC BY-SA 4.0 | [File:Laurent Wauquiez 2021.jpg](https://commons.wikimedia.org/wiki/File:Laurent_Wauquiez_2021.jpg) |
| **Bruno Retailleau** | Jean Baptiste DOAT | CC BY-SA 4.0 | [File:Bruno Retailleau.png](https://commons.wikimedia.org/wiki/File:Bruno_Retailleau.png) |
| **Marine Le Pen** | Vox España | CC0 | [File:Marine Le Pen 2025 (cropped).jpg](https://commons.wikimedia.org/wiki/File:Marine_Le_Pen_2025_(cropped).jpg) |
| **Éric Zemmour** | Anh De France | CC0 | [File:Portrait d'Éric Zemmour, avril 2022.jpg](https://commons.wikimedia.org/wiki/File:Portrait_d%27%C3%89ric_Zemmour,_avril_2022.jpg) |
| **François Ruffin** | Thinkerview | CC BY-SA 4.0 | [File:François Ruffin (cropped).jpg](https://commons.wikimedia.org/wiki/File:Fran%C3%A7ois_Ruffin_(cropped).jpg) |
| **Dominique de Villepin** | Georges Seguin (Okki) | CC BY-SA 3.0 | [File:Dominique de Villepin 20100330 Salon du livre de Paris 2 cropped.jpg](https://commons.wikimedia.org/wiki/File:Dominique_de_Villepin_20100330_Salon_du_livre_de_Paris_2_cropped.jpg) |

---

## Core Data & Calculation Engine (`mockups/shared/`)

Used directly by both v1 and v2 prototypes (`data.js` + `engine.js`):
- **`shared/data.js` → `window.FE_DATA`**: Neutral `D21` political-science axis labels & definitions, 9 policy domains, 3 claim sources, 4 claim types, 5 campaign timeline waves (`2026-Q1` → `2027-Q1`), 12 illustrative 2027 figures (10 active with deliberate clusters + 2 archived: `ruffin` below threshold, `villepin` withdrawn), bilingual `sampleClaim` dossiers (including YouTube timestamps per `D37`), and 1977 polling-law notices.
- **`shared/engine.js` → `window.FE_ENGINE`**: Exact consensus-weighted veracity (`high: 1.0`, `moderate: 0.6`, `contested: 0.25`, `insufficient` excluded per [`docs/methodology.md`](../docs/methodology.md) §2.3), 5-tier support mapping (§2.2), gentle `√poll%` radius scaling (`computeRadius`), and deterministic iterative circle collision solver with exact-coordinate anchor tethers (`resolveCollisions`).
- **`shared/portraits.js` & `shared/switcher.js`**: v1-only legacy flat vector busts and `42px` switcher bar (superseded in v2 by `v2/shared/portraits-v2.js` and `v2/shared/switcher-v2.js`).

---

## Phase 0 v1 — Initial Exploration Archive (`mockups/01–05*.html`)

Preserved in the `mockups/` root for transparent design-evolution reference (see the forensic post-mortem in [`docs/design-taste-research.md`](../docs/design-taste-research.md) §1 explaining why v1 read as SaaS dashboard chrome and motivated the v2 redesign):

| # | File | Legacy Direction |
|---|---|---|
| — | [`index.html`](./index.html) | v1 Gallery Launcher |
| 01 | [`01-scientific-editorial.html`](./01-scientific-editorial.html) | v1 Scientific Editorial |
| 02 | [`02-modern-datalab.html`](./02-modern-datalab.html) | v1 Modern Interactive Data-Lab (dark-first) |
| 03 | [`03-swiss-monograph.html`](./03-swiss-monograph.html) | v1 Academic Swiss Monograph *(rated least bad in v1 for its restraint; evolved into v2 Direction II)* |
| 04 | [`04-wildly-creative.html`](./04-wildly-creative.html) | v1 Wildly Creative |
| 05 | [`05-modern-informative.html`](./05-modern-informative.html) | v1 Modern Informative Crowd-Pleaser |

---

## Illustrative Scope Notice

All candidate coordinates, polling averages, claim counts, and veracity scores in `mockups/shared/data.js` are **Phase-0 illustrative prototype data** engineered solely to evaluate visual craft, legibility, collision behavior, and interactive UX. Real certified *Commission des sondages* polls, CHES-calibrated candidate stances, flagship scientific evidence briefs, baked `enquete` portraits, and verbatim 2025–2026 campaign claims now live in [`data/`](../data/) (generated and validated by [`pipeline/`](../pipeline/)) and hydrate the production bilingual Next.js *L’Enquête* web application in [`web/`](../web/).
