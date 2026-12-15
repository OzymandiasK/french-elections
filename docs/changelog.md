# Changelog

All notable project milestones, methodology revisions, and architectural updates for **France 2027 — Bas les masques** are documented here.

---

## [0.4.0] — 2026-12-15

### Locked — Phase 0 Completed & Visual Identity Finalized (`D19`, `D35`)
- **Selected Flagship Design System:** Locked **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html` — *Le Monde / Les Décodeurs × NYT Graphics × Financial Times*) as the production visual design system for Phase 2: warm broadsheet paper (`#FBF9F5` / `#F2EEE6`), charcoal-slate ink (`#161D24`), institutional blue (`#025E8A`) + razor-thin ochre-gold hairline (`#C69214`), *Spectral* + *Libre Franklin* + *Barlow Condensed*, *Imprimerie nationale* French micro-typography, front-page *Titraille*, Bret Victor inline editorial lens prose, NYT direct canvas annotations, uniform monochrome copperplate-lithograph press portraits (`#181D23` on `#F7F4EC`) + Engraved Archival Guilloché Blind Seals, quiet gold-ochre timeline rail, and Mediapart-style documentary claim sheets, governed by the 12 Anti-Slop Design Laws in [`docs/design-taste-research.md`](./design-taste-research.md).
- **Retained Reserve Reference:** Preserved **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html` — *Apple Deference × Dieter Rams × Bret Victor Magic Ink*) in `mockups/v2/` as a secondary architectural reserve reference (all v2 editions and v1 archive files preserved intact).
- **Documentation Sync:** Updated [`docs/decisions.md`](./decisions.md) (`D19`, `D35`), [`docs/architecture.md`](./architecture.md) (Phase 0 completed, Phase 1 active/next up, Phase 2 locked to *L’Enquête* + 12 Anti-Slop Laws), [`docs/design-taste-research.md`](./design-taste-research.md), [`README.md`](../README.md), [`mockups/README.md`](../mockups/README.md), and `docs/changelog.md`.

### Next Up (Phase 1)
- Build the Python data-engineering & blinded verification pipeline (`pipeline/`), real 2027 poll ingestion, automated monochrome copperplate-lithograph portrait engraving pipeline, and initial symmetric verified claim corpus.

## [0.3.0-phase0-v2] — 2026-12-15

### Added — Anti-Slop Design Research, Press Portraiture & Phase-0 v2 Flagship Editions
- Authored permanent design reference [`docs/design-taste-research.md`](./design-taste-research.md):
  - Forensic post-mortem of Phase 0 v1 (`01`–`05` + `portraits.js`) diagnosing SaaS dashboard chrome bloat, meta-system/pill-badge leakage, flat clip-art avatars, and why v1 #3's restraint succeeded structurally while remaining too clinical.
  - Primary-source synthesis covering distributional convergence & AI-slop tells (Anthropic, `Impeccable`), the 50ms visual-credibility link (Lindgaard 2006; Fogg/Stanford), discernment & interaction craft (Paul Graham, Frank Chimero, Craig Mod, Karri Saarinen, Jony Ive, Rauno Freiberg, Emil Kowalski, Paco Coursey, Stripe Press / *Works in Progress* / *Le Grand Continent*), French visual journalism (*Le Monde / Les Décodeurs*, *Imprimerie nationale* micro-typography, NYT Graphics, FT Visual Vocabulary, *The Economist*, *The Pudding*, Mediapart, Sciences Po Atelier de cartographie), and design masters (Apple HIG / *Fluid Interfaces*, Dieter Rams, Kenya Hara *Ma*, Massimo Vignelli, Edward Tufte, Bret Victor) paired with 20+ verified GitHub repositories and distilled CSS/motion tokens.
  - Established the **12 Testable Anti-Slop Design Laws** as the hard binary evaluation gate for Phase 0 v2 and future Phase 2 production views.
- Built the Phase-0 v2 shared editorial layer in `mockups/v2/shared/` layered cleanly over `mockups/shared/{data,engine}.js`:
  - `mockups/v2/shared/portraits-v2.js` (`window.FE_V2_PORTRAITS`, `mode: "engraved-photo"`, 176 KB self-contained): replaced v1's flat clip-art busts with **12 uniform `220×220` monochrome charcoal-ink (`#181D23`) on warm paper (`#F7F4EC`) copperplate-lithograph WebP data URIs** processed offline from verified Wikimedia Commons portraits (`CC BY 4.0`, `CC BY-SA 4.0/3.0`, `CC0`, European Parliament editorial reuse — full author/license/URL registry in `FE_V2_PORTRAITS.credits`), plus **3-style Engraved Archival Guilloché Blind Seals** (`paper`, `vellum`, `alabaster`) for *Mode Masqué* (`D39`).
  - `mockups/v2/shared/data-v2.js` (`window.FE_V2_DATA`): calibrated mineral-pigment X-axis spectrum (`#9A3434` → `#1E4B7A`), 3 candidate-name-free NYT-style on-canvas annotations, authentic French *Imprimerie nationale* journalistic copy (`\u202F`, `« ... »`, accented capitals, zero meta-leakage above the fold), and `computeV2Candidates(state)`.
  - `mockups/v2/shared/switcher-v2.js` (`window.FE_V2_SWITCHER`): whisper-quiet `34px` editorial folio navigation bar (`#fe-v2-switcher`) adapting to each page's paper ground, linking all v2 editions + `Archive v1`, and syncing `FR / EN` (`?lang=`, `sessionStorage.fe_lang`, `fe:langchange`).
- Built the open-paper v2 Sommaire & live copperplate / *Mode Masqué* portrait gallery (`mockups/v2/index.html`) and **3 deeply contrasting flagship editorial prototypes**:
  - `mockups/v2/01-le-monde-enquete.html` (**Edition I: *L’Enquête*** — *Le Monde / Les Décodeurs × NYT Graphics × FT* broadsheet, *Spectral* + *Libre Franklin* + *Barlow Condensed*, Bret Victor inline editorial lens prose, direct NYT canvas annotations, Mediapart documentary sheet).
  - `mockups/v2/02-la-revue-monographe.html` (**Edition II: *La Revue*** — *Le Grand Continent × Stripe Press × Kenya Hara × Tufte* cotton/vellum open book spread, *Cormorant Garamond* + *Newsreader* + *Source Sans 3*, carmine lacquer accent, Living Tufte Sidenote Margin).
  - `mockups/v2/03-l-instrument-clarte.html` (**Edition III: *L’Instrument*** — *Apple Deference × Dieter Rams × Bret Victor × Linear* gallery alabaster instrument, *Newsreader* + *Source Sans 3*, ≥65% full-canvas dominance, hover crosshairs + node dimming, frosted Apple floating bottom dock).
- Updated `README.md`, `mockups/README.md` (with full Wikimedia Commons portrait provenance table & v2/v1 architecture guide), and `docs/changelog.md`.

## [0.2.0-phase0] — 2026-12-15

### Added — Phase-0 Shared Foundation & Interactive Visual Prototypes
- Built the zero-dependency, browser-global Phase-0 shared foundation in `mockups/shared/` (works over both `http://` and `file://`):
  - `mockups/shared/data.js` (`window.FE_DATA`): Bilingual FR/EN UI dictionary, neutral political-science axis definitions (`D21`), 9 policy domains, 3 claim sources, 4 claim types, 5 campaign timeline waves (`2026-Q1` → `2027-Q1`), and 12 illustrative 2027 French political figures (10 active across all quadrants with close clusters + 2 archived: `ruffin` below threshold, `villepin` withdrawn), each with realistic bilingual `sampleClaim` dossiers and 1977 polling-law notices.
  - `mockups/shared/portraits.js` (`window.FE_PORTRAITS`): 12 uniform mid-century stylized editorial SVG bust portraits (`D19`) and 3 neutral Mode Masqué medallion variants (`light`, `dark`, `theatrical`) displaying `Candidat A–L` (`D39`).
  - `mockups/shared/engine.js` (`window.FE_ENGINE`): Exact consensus-weighted veracity engine (`high: 1.0`, `moderate: 0.6`, `contested: 0.25`, `insufficient` excluded per `docs/methodology.md` §2.3), 5-tier support mapping (§2.2), gentle square-root polling radius scaling (`D22`), continuous algorithmic X-axis spectrum gradient (`light` & `dark`), and deterministic iterative circle collision solver with exact-coordinate anchor tethers.
  - `mockups/shared/switcher.js` (`window.FE_SWITCHER`): Auto-mounted `42px` fixed top switcher bar (`#fe-mockup-switcher`, `--fe-switcher-height: 42px`, light/dark theme support) linking the gallery and all 5 prototypes with cross-page `FR | EN` persistence (`sessionStorage`, URL `?lang=`, and `fe:langchange` custom event).
- Built the bilingual Phase-0 Gallery Launcher (`mockups/index.html`) comparing all 5 visual directions with live miniature compass previews and an interactive portrait / Mode Masqué strip.
- Built 5 live interactive Home-Page Political Compass & Tooltip prototypes (`mockups/01-scientific-editorial.html` through `mockups/05-modern-informative.html`) covering all 5 analytical lenses (`D23`), Mode Masqué / Bas les masques (`D39`), neutral axis definitions (`D21`), smart hover/tap tooltips, and sample verified-claim drawers.
- Added `mockups/README.md` documenting the visual directions, local preview options, frozen shared JS contract, and illustrative data scope; updated `README.md` with Phase-0 structure and quickstart instructions.

## [0.1.1] — 2026-12-15

### Added / Updated
- Completed 3 bonus questions (`D37–D39`, bringing total specification to 39 decisions):
  - Adopted `french-elections` as the internal repository/package/GCP slug (retaining **France 2027 — Bas les masques** as the public display brand).
  - Added **YouTube TV appearances, debates, and interviews** as a first-class ingestion stream using **Gemini native multimodal URL analysis** + deterministic **`yt-dlp` timestamp/quote verification** and zero-cookie click-to-load `youtube-nocookie.com` facades on the web frontend.
  - Scoped Phase-0 mockups to **5 live interactive HTML/CSS/JS Home-Page Compass & Tooltip prototypes**.
  - Added the signature interactive **"Mode Masqué / Bas les masques"** blind-reveal toggle across the Compass, Topics Briefs, and Claim Explorer.
- Synchronized `README.md`, `docs/decisions.md`, `docs/methodology.md`, and `docs/architecture.md`.

## [0.1.0] — 2026-12-15

### Added
- Completed 36-question architecture, epistemology, UX, and GCP infrastructure specification (`/grill-me`).
- Established project name: **France 2027 — Bas les masques**.
- Created foundational project documentation:
  - `README.md` (project overview, pillars, planned repo layout, phased roadmap)
  - `docs/decisions.md` (full 36-decision ADR table across all 6 areas)
  - `docs/methodology.md` (polling rules, 4-type claim taxonomy, 2D rubric, 4-tier evidence pyramid, Gemini × Claude blinded protocol, self-audit suite, shared compass/quiz math)
  - `docs/architecture.md` (Python pipeline + Next.js App Router + GCP `europe-west9` Cloud Run/Firestore architecture, CNIL/GDPR privacy model, core logical schemas, 4-phase delivery plan)
  - `docs/changelog.md` (this file)

### Next Up (Phase 0)
- Build and present **5 distinct visual design mockups** (Scientific Editorial, Modern Interactive Data-Lab, Academic Swiss Monograph, Wildly Creative, and Modern Informative) for user selection before finalizing the design system.
