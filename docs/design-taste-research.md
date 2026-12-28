# Design Taste, Editorial Craft & Anti-Slop Reference
### Research Synthesis & Architectural Specification for *France 2027 — Bas les masques*

**Project:** France 2027 — Bas les masques (`french-elections`)  
**Version:** Phase 0 Closed (`0.4.0` — **Edition I: *L’Enquête* Locked as Flagship**; **Edition III: *L’Instrument* Retained as Reserve**)  
**Date:** 2026-12-15  
**Scope:** Primary-source design philosophy, French visual journalism (*Le Monde / Les Décodeurs*), world-class interactive data journalism, open-source UI craft inspection, press portraiture engineering, and the 12 testable Anti-Slop Design Laws governing the Phase 0 v2 flagship prototypes.

---

## 1. Forensic Post-Mortem of Phase 0 v1

Direct inspection of the Phase 0 v1 prototypes (`mockups/01-scientific-editorial.html` through `mockups/05-modern-informative.html` and `mockups/shared/portraits.js`) revealed why a discerning reader immediately perceived all five directions as synthetic, AI-generated SaaS templates—and why **v1 #3 (`03-swiss-monograph.html`) was rated "least bad" yet still too cold and clinical**.

| Forensic Dimension | What Phase 0 v1 Shipped | Why It Triggered Instant "AI Slop / Close Tab" Recoil |
|---|---|---|
| **Chrome-to-Content Ratio (3:1)** | `01` and `03` stacked **4 UI layers** above the compass: switcher bar → folio/meta strip → cramped masthead with boxed CTA → full-width 2-row 5-lens filter ribbon or boxed Excel `param-matrix` → figure header + blind banner. | Readers had to parse a B2B BI cockpit before seeing a single human political insight. Chrome consumed the viewport before the publication earned one second of curiosity. |
| **Meta-System & Pill-Badge Leakage** | Rounded eyebrow pill with red dot (`• Données illustratives · Phase 0`), plus exposed internal engineering IDs (`VOL. 2027 · PHASE 0`, `D21`, `D22`, `FIG. 01`, `PROTOCOLE §4`, `n = 10 · 2027-Q1`). | Internal Jira/decision-log specs and status-dot pills are unmistakable LLM prompt-echo artifacts. No serious French publication prints internal spec numbers on its front page. |
| **Box-in-Box Containment ("Div Soup")** | `03` enclosed the 5 lenses in a bordered 5-cell grid AND stacked 3 bordered `spec-panel` legend boxes in a detached right sidebar. `01` wrapped the 4 Cartesian axis titles in clickable pill/card buttons with circular `(i)` info-dots (`← X = −1 (i)`). | Every label was jailed inside a border, rule, or button. Turning Cartesian axis labels into SaaS info-buttons stripped the chart canvas of editorial dignity. |
| **Compressed Scale & Default Stacks** | `01` paired `Inter` with a timid `Newsreader` heading (`1.65–2.25rem`); `03` used `IBM Plex` everywhere with an H1 clamped to `1.25–1.58rem` (`20–25px`). | Zero typographic drama or French press presence. A `22px` H1 whispers like an admin-panel header instead of announcing a landmark national civic investigation. |
| **Technocratic Copywriting** | `03` deck: *"Cartographie spatiale multidimensionnelle et audit empirique pondéré par le consensus scientifique des candidatures présidentielles."* Footer hint: `SURVOL = FICHE · CLIC = DOSSIER D'AFFIRMATION`. | Read like an LLM grant proposal rather than a French journalist addressing a curious citizen. Created immediate homework fatigue. |
| **Clip-Art Vector Avatars** | `mockups/shared/portraits.js` built all 12 candidates from one identical geometric oval head (`M39 50 C39 32 81 32 81 50...`), flat peach skin (`#ECC7AD`), identical ears, and flat jacket paths. | Flat-fill corporate vector avatars scream "Bitmoji / SaaS onboarding kit" and fatally undercut the gravitas of an empirical presidential audit. |
| **Why v1 #3 Was "Least Bad"** | `03-swiss-monograph.html` banned soft shadows, `border-radius: 999px` pills, and pastel SaaS softness, opting for sharp `#111` ink on crisp paper with one red accent (`#d92323`). | **Lesson preserved for v2:** Disciplined restraint works immediately—provided we replace *clinical lab-telemetry chrome* with *warm, open, human editorial presence*. |

---

## 2. Taste & Uniqueness in the Age of AI

### 2.1 Distributional Convergence & the 10 Tells of AI Slop
In **[Improving Frontend Design through Skills](https://claude.com/blog/improving-frontend-design-through-skills)**, Anthropic identifies the statistical mechanism behind synthetic web UI: **distributional convergence**. Because LLMs sample from the high-probability center of web training corpora (saturated with 2020–2024 Tailwind starters, `shadcn/ui` dashboards, and generic SaaS templates), unguided generation collapses toward the mathematical average of "modern UI." **The average of good taste is not good taste—it is anonymous wallpaper.**

Paul Bakaus's open-source anti-slop framework **[Impeccable](https://impeccable.style/)** (`pbakaus/impeccable`) codifies the exact structural fingerprints users detect instantaneously:
1. **Box-in-box card fatigue** (borders and rounded rectangles substituting for real spatial proportion).
2. **Pill-badge & status-dot soup** (`border-radius: 999px` uppercase eyebrow chips above headlines).
3. **Exposed cockpit chrome** (dumping all filters, toggles, and reset buttons above fold 1).
4. **Typographic monoculture & flat scale** (`Inter` / `Space Grotesk` / `Plus Jakarta Sans` / `Roboto` with timid `<2×` headline-to-body ratios).
5. **Machine-uniform padding & visual weight** (every box identically weighted, giving the eye nowhere to land).
6. **Uncalibrated colors & tech clichés** (pure `#FFFFFF`/`#000000`, indigo-purple gradients, neon glows, traffic-light badge rainbows).
7. **Clip-art avatars & `(i)` icon chips** bolted onto headings and axes.
8. **AI meta-narration & tutorial micro-copy** (`SURVOL = FICHE`, `Phase 0`, `Protocole §4`).
9. **Sluggish or theatrical motion** (`400ms+` fades, `scale(0)` pops, idle pulsing status dots).
10. **Generic symmetry devoid of cultural provenance** (looking indistinguishable from any Silicon Valley dashboard).

### 2.2 The 50-Millisecond Visual-Credibility Link
Aesthetic craft is not ornamental vanity—HCI research proves it directly governs whether readers trust our scientific rigor:
- **Gitte Lindgaard et al. (2006)** (*Behaviour & Information Technology*, [doi:10.1080/01449290500330448](https://doi.org/10.1080/01449290500330448)) established that viewers form stable aesthetic judgments in **50 milliseconds**, casting a lasting cognitive halo over all subsequent reading.
- **B.J. Fogg & the Stanford Web Credibility Project** ([credibility.stanford.edu](https://credibility.stanford.edu/)) found that **46.1%** of users judge a site's credibility primarily by its visual design polish, typography, and restraint. If *France 2027 — Bas les masques* looks like a vibe-coded AI dashboard, citizens subconsciously assume its fact-checking is AI slop too—regardless of how rigorous our DOI-gated Gemini × Claude pipeline is.

### 2.3 Voices of Discernment
When AI collapses the marginal cost of generating functional HTML/CSS/SVG to near zero, craft shifts entirely from *component production* to **discernment, subtraction, opinion, and visible human care**:

- **Paul Graham** (*[Taste for Makers](https://www.paulgraham.com/taste.html)*, 2002): Good design is simple, timeless, solves the right problem, and looks effortless—achieved by ruthless reduction. Because LLMs default to maximalist sycophancy (rendering a widget for every clause in a prompt), **taste is measured by what the author refuses and deletes**.
- **Frank Chimero** (*[The Web's Grain](https://frankchimero.com/talks/the-webs-grain/)*, 2015): Work *with* the web's intrinsic grain—fluidity, typographic volume, and responsive edge relationships—instead of cramping fixed software cages onto one screen.
- **Craig Mod** (*[Subcompact Publishing](https://craigmod.com/essays/subcompact-publishing/)*, 2012; *[Fast Software, the Best Software](https://craigmod.com/essays/fast_software/)*, 2019): Build quiet, single-purpose reading instruments with clear edges and `<100ms` responsiveness; speed is a tangible proxy for respecting the reader's mind.
- **Karri Saarinen (Linear)** (*[Why is Quality so Rare?](https://linear.app/now/why-is-quality-so-rare)*; *[Design is a Search for Opinions](https://karrisaarinen.com/posts/part-2-design-is-a-search-for-the-opinions)*): Mediocre tools punt complexity onto users as a blank sandbox of exposed controls; opinionated craft absorbs thousands of micro-decisions beforehand, creating an unmistakable "gravity."
- **Sir Jony Ive** (*[Stripe Sessions 2025 with Patrick Collison](https://stripe.com/sessions/2025/transcript/a-conversation-with-sir-jony-ive-kbe)* & LoveFrom collaboration with Brian Chesky): Readers may never consciously name optical kerning or omitted borders, yet **people can sense care**—just as instantly as they sense automated indifference.
- **Rauno Freiberg, Emil Kowalski & Paco Coursey** (*[Invisible Details of Interaction Design](https://rauno.me/craft/interaction-design)*, *[Web Interface Guidelines](https://interfaces.rauno.me/)*, *[Great Animations](https://emilkowal.ski/ui/great-animations)*, *[7 Practical Animation Tips](https://emilkowal.ski/ui/7-practical-animation-tips)*, *[paco.me](https://paco.me/writing)* / `cmdk`): Enforce **Frequency** (never animate high-frequency interactions), **Velocity** & **Spatial Continuity**, transitions `<300ms` with crisp `ease-out`, **never `scale(0)`** (start popovers at `0.95–0.96` from their anchor origin), tactile `:active { scale(0.97) }`, and **`0ms` subsequent hover delay** when gliding from candidate to candidate.
- **Print-Minded Intellectual Publishing** (**[Stripe Press](https://press.stripe.com)**, **[Works in Progress](https://worksinprogress.co)**, **[Asimov Press](https://asimov.press)**, **[Le Grand Continent](https://legrandcontinent.eu)**, ***Revue XXI***, ***Les Jours***): Serious scientific and geopolitical work thrives on tactile warm paper, authoritative serifs, generous whitespace, bespoke engraving/illustration, and integrated marginalia—a quiet, well-lit library rather than an operations console.

---

## 3. *Le Fond et la Forme* — *Le Monde / Les Décodeurs* & World-Class Visual Journalism

Gustave Flaubert defined the unity of substance and presentation:
> *« Enfin, je crois la forme et le fond deux subtilités, deux entités qui n’existent jamais l’une sans l’autre. »*

Paul Rand echoed it (*"Design is the synthesis of form and content"*), and Robert Bringhurst grounded it in print (*"Typography exists to honor content"*). Across France's most trusted independent press (*Le Monde*, *Le Grand Continent*, *Mediapart*, *Revue XXI*), **« la forme devient le garant du fond »**—editorial form is the visible guarantee of journalistic seriousness.

### 3.1 *Le Monde* & *Les Décodeurs* Design Grammar
Founded in 2014 alongside *Le Monde*'s Service Infographie, **Les Décodeurs** operates on the maxim **« Le texte n’est qu’une option pour raconter l’information »**. Four principles translate directly to *France 2027 — Bas les masques*:
1. **Nuance over binary stamps:** *Les Décodeurs* moved beyond simplistic green/red « Vrai / Faux » stamps toward contextualized grey zones (aligning with our `D07` 2D Empirical Support × Consensus Strength rubric, voiced in plain French prose rather than lab telemetry).
2. **One-click primary-source traceability:** Every figure links directly to INSEE, Cour des comptes, Assemblée nationale, or peer-reviewed DOIs—demonstrating rigor on inspection rather than shouting it in masthead badges.
3. **Multi-level reading (*pluralité des niveaux de lecture*):** Lead with one immediately legible spatial truth on open paper, reveal concrete human examples on hover/click, and house full methodology/protocols in a rich secondary layer (`Notre méthode` / Layer 2).
4. **Desaturated electoral color discipline:** *Le Monde*'s Service Infographie overrides loud partisan branding with print-ink calibrated tones so maps stay readable and calm across elections. Our `D22` continuous left-to-right X-axis ring adopts a **mineral-pigment spectrum** (bordeaux `#9A3434` → terracotta `#B5674A` → warm ochre-slate `#7B7263` → slate-teal `#3D6A73` → deep Prussian blue `#1E4B7A`), applied solely as a delicate `2–2.2px` ring around monochrome portraits.

### 3.2 French *Titraille* & *Imprimerie nationale* Micro-Typography
Small typographic errors immediately betray an anglicized or AI-generated mockup to French readers. Every prototype and production view MUST follow the *Lexique des règles typographiques en usage à l'Imprimerie nationale*:
- ***Titraille* hierarchy:** (1) **Surtitre / Rubrique** (small tracked uppercase condensed sans, e.g., `PRÉSIDENTIELLE 2027 · ENQUÊTE`), (2) **Titre** (commanding display serif stating a real journalistic question or thesis, never a `22px` dashboard title), (3) **Chapô** (2–3 crisp editorial lines framing why this matters to a voter today, `max-width: 60–62ch`), (4) **Signature / Colophon** (quiet hairline publication note; illustrative/1977 polling-law disclosures live in the bottom colophon, never as red warning pills above the headline).
- **French guillemets:** `«\u202F...\u202F»` (never straight `"..."`).
- **Espace fine insécable (`\u202F`):** Mandatory before double punctuation (`:`, `;`, `!`, `?`), inside `« »`, before `%` (`74\u202F%`, `18,4\u202F%` with French decimal comma), and as thousands separator (`12\u202F450`)—**never** inside years (`2027`).
- **Mandatory accented capitals:** `É`, `È`, `Ê`, `À`, `Ç`, `Œ` (e.g., `ÉCONOMIE`, `À L’AVEUGLE`, `ÉTAT`).
- **French ordinals:** `1er`, `1re` (never `1ère`), `2e` (never `2ème`), `Ve République`.

### 3.3 French-Lineage Typography Pairings
*Le Monde*'s visual authority stems from **Jean-François Porchez**'s *Le Monde* superfamily (Typofonderie, 1994–1999) and its modern digital pairing of **TheAntiquaB / TheSerif** (Luc(as) de Groot, LucasFonts) with **Marr Sans / Marr Sans Condensed** (Paul Barnes & Dave Foster, Commercial Type). We explicitly **ban `Inter`, `Space Grotesk`, `Plus Jakarta Sans`, and `Roboto`** and map to open-source Google Fonts with authentic French/editorial DNA:

| Role | Direction I (*L’Enquête*) | Direction II (*La Revue*) | Direction III (*L’Instrument*) | Lineage & Function |
|---|---|---|---|---|
| **Display Serif** | **Spectral** (Production Type) | **Cormorant Garamond** | **Newsreader** | 19th-c. French *Elzevir*, Garamond literary drama, or optical-size press serif at `3.0×–4.0×` body scale (`weight: 400`, tight leading `1.0–1.08`, tracking `-0.025em` to `-0.03em`). |
| **Editorial Prose / Margin Serif** | **Spectral** (regular & italic) | **Newsreader** (optical size) | **Newsreader** (captions/quotes) | Warm, effortless reading rhythm with sharp italics for axis poles, pull-quotes, and Tufte marginalia. |
| **Utility / Data Sans** | **Libre Franklin** (`tabular-nums`) | **Source Sans 3** (`tabular-nums`) | **Source Sans 3** (`tabular-nums`) | Crisp, non-Silicon-Valley legibility for small UI triggers, timeline ticks, and jitter-free numeric figures. |
| **Kicker / Rubrique (Optional)** | **Barlow Condensed** (`500`, tracked) | — *(pure serif/sans restraint)* | — *(Vignelli 2-family strictness)* | Echoes *Marr Sans Condensed* in French press rubriques (`PRÉSIDENTIELLE 2027`). |

### 3.4 World-Class Visual Journalism Benchmarks

| Desk / Publication | Core Principle | Direct Move Adopted in *France 2027* v2 |
|---|---|---|
| **NYT Graphics & The Upshot** *(Amanda Cox, Archie Tse)* | *"The annotation layer is critical"* (Cox). **Archie Tse's 3 Malofiej 2016 Rules**: (1) clicks must trigger something spectacular; (2) assume nobody sees rollovers; (3) never give readers homework. | Place **2–3 calm French editorial annotations directly on the compass canvas** (thin leader lines noting real clusters/spreads) so frame 1 already delivers an insight without touching a control. |
| **Financial Times Visual Journalism** *(Alan Smith — Visual Vocabulary / Chart Doctor)* | Warm newsprint (`#FFF1E0`), soft charcoal ink, strict 4-tier chart anatomy (**Active Title → Scope Subtitle → Directly Labeled Plot → Bottom Source**), `0.3px` ticks, `0px` spines, `tnum`. | Eliminate outer chart frames and detached legend boxes; use active civic titles and put provenance/method disclosures calmly at the foot. |
| **The Economist — Graphic Detail** | Razor-thin top rule + signature red mark strictly as *ink* (never bloated boxes), **zero vertical gridlines**, faint horizontal rules, never slanted text. | Strip decorative frames around the compass; keep gridlines subliminal (`0.08–0.09` opacity) and zero vertical clutter in broadsheet layouts. |
| **The Pudding** *(Matt Daniels, Russell Goldenberg/Samora)* | **Scaffolded progressive disclosure** (`Scrollama.js`), Paul Tol colorblind-safe restraint, inviting human framing before sandbox exploration. | Lead with a clear civic question and the irresistible **Mode Masqué** blind challenge; keep the 5 `D23` lenses unobtrusive and one gesture away. |
| **Mediapart** | Ad-free forensic seriousness; documentary exhibits surfacing verbatim primary quotes and voting records cleanly. | Style Layer 1/2 claim sheets as crisp documentary exhibits: thin left rule, verbatim French quote in `«\u202F...\u202F»`, neutral proposition, Evidence Tier, and direct primary-source link. |
| **Sciences Po — Atelier de cartographie** *(Jacques Bertin)* | Fighting *« infobésité »*; strict Bertinian separation of visual variables (position = ideology, `r ∝ √poll%` = area, muted hue = continuous X-orientation). | Enforce true square-root area scaling, exact-coordinate anchor pins on displaced clusters, and calm neutral `D21` axis poles directly in the margins. |
| **Bloomberg Graphics & *Der Spiegel*** | Full-viewport *« dataview »* stage dominance (65–75% desktop visual field); clean typographic register shift between editorial prose and analytical figures. | Give the compass overwhelming viewport dominance (`≥55–65%` above the fold) and separate editorial voice from tabular data using typography and air—never gray boxes. |

---

## 4. Design Philosophies of Apple & Great Masters + Inspected GitHub Craft

Across six distinct lineages—consumer hardware, German industrial rationalism, Japanese *Ma*, Swiss/Italian modernism, statistical graphics, and interactive computing—one single invariant governs everything: **the interface must step aside so meaning occupies the room.**

### 4.1 Six Canonical Masters

1. **Apple (HIG, Steve Jobs, Jony Ive, WWDC *Fluid Interfaces*):**
   - **Deference, Clarity, Depth:** Chrome recedes so content carries the viewport; spatial layers communicate provenance without heavy boxes.
   - **"The Back of the Fence" (Jobs) & Reduction to Inevitability (Ive):** Carry craft into invisible details (`tabular-nums`, `text-wrap: balance`, French thin spaces, `:focus-visible`, `prefers-reduced-motion`, clean SVG hit targets) until the solution feels *inevitable*.
   - **Optical Alignment & Concentricity:** Match optical weight over raw math; nest radii concentrically (`R_inner = max(0, R_outer - padding)`).
   - **Fluid Interfaces (WWDC 2018 Session 803):** Respond on `pointerdown` (`:active`), keep every transition interruptible, and default to **critically damped springs** (`damping = 1.0`, zero theatrical bounce, `0.3–0.4s` settle).
2. **Dieter Rams (*Ten Principles for Good Design*, Braun — *"Weniger, aber besser"*):**
   - Especially **#4 Understandable** (structure explains itself without tutorial banners), **#5 Unobtrusive** (neutral civic tool leaving room for citizen judgment), **#6 Honest** (truthful consensus weights & `√poll%` areas), **#7 Long-lasting** (ban trend-chasing SaaS pills/glows), **#8 Thorough**, and **#10 As little design as possible** (every rule or border must earn its existence).
3. **Kenya Hara / MUJI (*Designing Design*, *White* — *Ma* / Emptiness):**
   - Unlike cold Western minimalism, Japanese **Emptiness (*Ma / Kyūhaku*)** is an *active open vessel* inviting the reader to step in and complete the meaning. Warm, light-absorbing paper and anti-shouting stillness make citizens lean *in* rather than skim past.
4. **Massimo Vignelli (*The Vignelli Canon*):**
   - **Semantics → Syntactics → Pragmatics**; extreme restraint (**≤2 font families** where possible, decisive `2×–3×+` scale jumps instead of muddy 7-step ladders); structural grid discipline; **anti-literalism** (no tricolore gimmicks or clip-art ballot boxes—let dignified editorial form carry French civic gravitas).
5. **Edward Tufte (*The Visual Display of Quantitative Information*, 1983):**
   - Maximize the **data-ink ratio**; erase chart frames and box-in-box chartjunk; place **direct labels & margin sidenotes** in the spatial field so the eye never ping-pongs to detached legend sidebars; pair soft warm paper (`#fffff8`) with soft off-black ink (`#111111`, ~17.5:1 AAA).
6. **Bret Victor (*[Magic Ink](https://worrydream.com/MagicInk/)*, 2006; *[Explorable Explanations](https://worrydream.com/ExplorableExplanations/)*, 2011):**
   - Information software (built for understanding and judgment, not creation) is **information graphic design, not widget assembly**. Detached filter dropdown ribbons act as a cognitive tax. Weave controls inline into editorial phrasing (*« Afficher : **Tous les domaines** · **Toutes les sources** · **Mars 2027** »*) or tuck them quietly below the canvas, and let readers manipulate the core analytical model directly (*Mode Masqué ↔ Bas les masques*).

### 4.2 Curated Catalog of Inspected High-Rated GitHub Repositories
All star counts and code patterns below were verified directly via live GitHub repository inspection:

| Category | Repository | Stars | Key Craft Pattern Extracted from Source |
|---|---|---:|---|
| **Anti-Slop & Design Eng** | [`pbakaus/impeccable`](https://github.com/pbakaus/impeccable) | 126,900 ★ | OKLCH paper/ink tokens (`oklch(97.8% 0 0)` / `13%`), `0.08` hairlines, `ghost-card` & `gradient-text` bans, one authored motion moment. |
| | [`emilkowalski/skills`](https://github.com/emilkowalski/skills) | 65,624 ★ | Frequency decision matrix, `65ch` prose ceiling, `scale(0.95–0.96)→1` popovers, tactile `scale(0.97)` press feedback. |
| | [`raunofreiberg/interfaces`](https://github.com/raunofreiberg/interfaces) | 1,969 ★ | *Web Interface Guidelines*: touch hover hygiene (`@media (hover: hover)`), no `font-weight` shift on hover, SVG `<g>` transform rules. |
| | [`vercel-labs/web-interface-guidelines`](https://github.com/vercel-labs/web-interface-guidelines) | 1,409 ★ | Production audit rules for typographic punctuation, `:focus-visible`, `transition: all` ban, and deterministic state sync. |
| **Tactile UI & Motion** | [`motiondivision/motion`](https://github.com/motiondivision/motion) | 36,662 ★ | Critically damped spring physics (`bounce: 0`), velocity inheritance, interruptible layout transitions. |
| | [`radix-ui/primitives`](https://github.com/radix-ui/primitives) / [`radix-ui/colors`](https://github.com/radix-ui/colors) | 19,798 ★ / 1,776 ★ | Accessible unstyled interaction primitives + APCA-calibrated 12-step `sand` warm-neutral scale (`sand1 #fdfdfc`, `sand11 #63635e`, `sand12 #21201c`). |
| | [`emilkowalski/sonner`](https://github.com/emilkowalski/sonner) / [`vaul`](https://github.com/emilkowalski/vaul) | 13,503 ★ / 8,867 ★ | Apple iOS drawer curve (`cubic-bezier(0.32, 0.72, 0, 1)`), `overscroll-behavior: contain`, crisp 1px borders + restrained elevation. |
| | [`dip/cmdk`](https://github.com/dip/cmdk) / [`pacocoursey/paco`](https://github.com/pacocoursey/paco) | 13,351 ★ / 316 ★ | Zero-latency keyboard-first responsiveness; `0.1s` micro-transitions; radical monochrome restraint. |
| **Editorial & Print-Web** | [`edwardtufte/tufte-css`](https://github.com/edwardtufte/tufte-css) | 6,612 ★ | `#fffff8` archival paper, `#111` ink, regular-weight `400` `3.2rem` H1 (`line-height: 1.0`), margin `.sidenote` composition. |
| | [`gwern/gwern.net`](https://github.com/gwern/gwern.net) | 851 ★ | Extreme long-form typographic hierarchy, monochrome discipline, hover previews, scholarly footnotes. |
| | [`GouvernementFR/dsfr`](https://github.com/GouvernementFR/dsfr) | 405 ★ | French *Système de Design de l'État*: `4px` (`1v`) baseline grid, `Spectral` serif, progressive title leading tightening (`1.20→1.10`). |
| **Newsroom Data-Viz** | [`d3/d3`](https://github.com/d3/d3) / [`observablehq/plot`](https://github.com/observablehq/plot) | 114,144 ★ / 5,462 ★ | Force/collision geometry, `0.1` opacity hairlines (`strokeOpacity: 0.1`), automatic `tabular-nums`, zero chartjunk defaults. |
| | [`russellsamora/scrollama`](https://github.com/russellsamora/scrollama) / [`the-pudding/svelte-starter`](https://github.com/the-pudding/svelte-starter) | 6,018 ★ / 477 ★ | `60ch` measure, `clamp(1rem, 6vw, 4.5rem)` page gutters, Paul Tol colorblind-safe palettes, progressive narrative staging. |
| | [`Financial-Times/chart-doctor`](https://github.com/Financial-Times/chart-doctor) / [`ft-interactive/visual-vocabulary`](https://github.com/ft-interactive/visual-vocabulary) | 3,418 ★ / 355 ★ | `#fff1e0` canvas, `0.3px` ticks, `0.6px` origin baseline, `0px` axis spines, `'tnum' 1` numerals. |
| | [`reuters-graphics/graphics-components`](https://github.com/reuters-graphics/graphics-components) | 56 ★ | Live newsroom pairing of open-source `Newsreader` serif + clean sans mapped strictly to `.font-hed`, `.font-subhed`, `.font-body`, `.font-note`. |

### 4.3 Distilled Production CSS, Color, Typography & Motion Tokens

```css
:root {
  /* Paper & Ink (Tufte + Radix Sand + Impeccable OKLCH calibration) */
  --paper:           #faf8f4;              /* warm archival sheet, zero glare */
  --paper-subtle:    #f2efe8;              /* recessed tonal shift, no border needed */
  --paper-elevated:  #ffffff;              /* floating tooltip / documentary sheet */
  --ink-primary:     #191816;              /* ~17:1 AAA / APCA Lc > 90 */
  --ink-secondary:   #5a564f;              /* warm-tinted secondary ink (~6.8:1 AA/AAA) */
  --ink-muted:       #767168;              /* captions & axis hints (≥ 4.5:1 AA floor) */
  --rule-hairline:   rgba(25, 24, 22, 0.09); /* Observable Plot / Impeccable 8–11% rule */
  --rule-strong:     rgba(25, 24, 22, 0.24); /* central 0-axes & active underlines */

  /* Measure & Rhythm (The Pudding + Butterick + DSFR 4px grid) */
  --measure-prose:   62ch;
  --gutter-page:     clamp(1.25rem, 5vw, 4.5rem);

  /* Motion Physics (Apple WWDC + Emil Kowalski Vaul / Skills) */
  --ease-ui:         cubic-bezier(0.23, 1, 0.32, 1);  /* tooltips/popovers, 150–200ms */
  --ease-glide:      cubic-bezier(0.77, 0, 0.175, 1); /* compass coordinate glide, 340ms */
  --ease-sheet:      cubic-bezier(0.32, 0.72, 0, 1);  /* Apple iOS drawer sheet, 380–450ms */
}

/* Mandatory micro-typography & touch hygiene */
body {
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
  font-feature-settings: "kern" 1, "liga" 1;
}
h1, h2, h3 { text-wrap: balance; letter-spacing: -0.025em; }
p { text-wrap: pretty; max-width: var(--measure-prose); }
.num, .axis-tick, .stat-value { font-variant-numeric: tabular-nums; }
```

**Hard Motion & Interaction Rules:**
- **Zero `transition: all`** (animate strictly `transform` and `opacity`).
- **Zero `scale(0)`** (start popovers from `scale(0.96); opacity: 0` anchored at trigger origin).
- **Zero `ease-in`** on entrances; **zero idle pulsing animations**.
- **Zero delay (`0ms`) on subsequent hovers** when gliding across candidate nodes.
- Wrap hover styling in `@media (hover: hover)`, set `touch-action: manipulation`, honor `@media (prefers-reduced-motion: reduce)`, and never shift `font-weight` on hover.

---

## 5. Solving Editorial Portraiture Without Clip-Art

### 5.1 Why Hand-Coded Cartoon Busts Fail (`mockups/shared/portraits.js`)
Human vision is acutely sensitive to facial bone structure and proportion. Stamping 12 politicians onto one identical geometric oval head (`#ECC7AD` peach skin, symmetric ears, flat jacket shapes) produces an unmistakable Bitmoji / corporate-SaaS uncanny valley that instantly erodes editorial credibility.

### 5.2 Prestige Press Law: Monochrome Ink, Printmaking Craft & Strict Visual Parity
*The Wall Street Journal* (Kevin Sprouls & Noli Novak's stippled **hedcuts**), *The New York Review of Books* (David Levine's pen crosshatching), and *Le Monde* (Serguei, Pessin, Pancho) solve political portraiture with three ironclad rules:
1. **Strict monochrome or single-tone ink on paper** (never peach cartoon fills or inconsistent press-photo lighting).
2. **Physical printmaking texture** (stipple dots, copperplate line engraving, or lithograph halftone grain) that unifies every candidate into one museum-grade print plate.
3. **Absolute framing parity** (identical eye-line alignment, crop scale, contrast curve, and ink density)—signaling non-partisan impartiality visually before a single word is read.

### 5.3 Three Buildable Technical Pipelines

1. **Production & Phase 0 v2 Implemented Gold Standard — Monochrome Copperplate-Lithograph Plates from Verified Wikimedia Commons Portraits (`mode = "engraved-photo"`):**
   - Source verified **CC BY 4.0 / CC BY-SA 4.0 & 3.0 / CC0 / European Parliament editorial-reuse** official portraits on Wikimedia Commons under editorial *droit à l'information*, recording every author, license, and source URL cleanly in `window.FE_V2_PORTRAITS.credits` and in each edition's editorial colophon.
   - Normalize all 12 candidates via an offline Python (`Pillow` + `numpy`) engraving pipeline into uniform `220×220` monochrome charcoal-ink (`#181D23`) on warm archival paper (`#F7F4EC`) copperplate-lithograph WebP plates (176 KB total, embedded as self-contained data URIs inside `mockups/v2/shared/portraits-v2.js` so `file://` preview runs with zero external requests). For Phase 2 high-DPI production, this same pipeline extends cleanly to Adrian Secord / Mike Bostock weighted Voronoi stippling or banknote contour-wave SVGs.
2. **Rapid Zero-Build Photo Pipeline — Inline SVG Lithograph Filter:**
   - Pure SVG `<feColorMatrix>` grayscale + `<feComponentTransfer>` chiaroscuro curve + warm-paper/charcoal duotone remap + subtle `45°` diagonal `<pattern>` engraving crosshatch + faint `<feTurbulence>` paper grain—ideal for fast candidate onboarding before offline stippling runs.
3. **Zero-Photo Fallback & *Mode Masqué* (`D39`) — Engraved Guilloché Seals (Zero Fake Faces!):**
   - Whenever a candidate lacks a cleared portrait (or whenever **Mode Masqué** is active), **never** fall back to synthetic cartoon faces. Render an **Engraved Archival Guilloché Seal** (`viewBox="0 0 120 120"`): fine concentric hairline engraving rings, subtle `45°` etching crosshatch, and a high-contrast editorial serif monogram or blind letter (`A`–`L`) tailored to each direction's paper stock (`"paper"`, `"vellum"`, `"alabaster"`).

---

## 6. The 12 Testable Anti-Slop Design Laws & Evaluation Rubric

Every Phase 0 v2 prototype (and future Phase 2 production view) MUST pass all 12 binary gates before sign-off:

| # | Law | Hard Specification | Binary Pass / Fail Gate |
|---|---|---|---|
| **1** | **5-Second Editorial Hook** | Above the fold shows only: commanding masthead + 1 human deck sentence, unobstructed 2D compass on open paper, and one quiet *Mode Masqué* invitation. | At `1440×900`, compass occupies **≥55%** of visible viewport with **0** multi-row filter ribbons above it. |
| **2** | **Quiet Chrome (D23)** | All 5 lenses remain 100% functional via a single whisper-quiet inline strip, Bret Victor prose selector, or floating dock + minimal timeline scrubber. | Collapsed default control chrome is **≤46px** tall (no 110–160px parameter matrices). |
| **3** | **Zero Box-in-Box Card Soup** | Compose directly on open paper using whitespace, alignment, and single `1px` hairlines (`opacity ≤ 0.12`). | **0** static bordered + rounded card boxes on the initial viewport (interactive popovers/sheets excluded). |
| **4** | **French Editorial Typography** | Ban `Inter`, `Space Grotesk`, `Plus Jakarta Sans`, `Roboto`. Use French-lineage display serif + crisp editorial sans (`tabular-nums`). Enforce *Imprimerie nationale* rules. | 0 banned fonts; H1 ≥ `3.0×` body (or decisive Vignelli contrast); accented caps (`É È À Ç`), `«\u202F...\u202F»`, `\u202F` before `: ; ! ? %`. |
| **5** | **Zero Meta Leakage & Pill Extinction** | Ban `Phase 0`, `D21`, `D22`, `FIG. 01`, `Protocole §4`, telemetry readouts, and rounded red-dot status pills above the fold. Place disclosures in a quiet bottom colophon. | Grep visible above-the-fold text & DOM: **0** meta IDs and **0** rounded status-dot pills. |
| **6** | **Human Journalistic Voice** | Write like an articulate *Le Monde* / *Le Grand Continent* editor addressing a curious citizen—never a grant abstract or `SURVOL = FICHE` caption. | Read aloud in French: draws an ordinary intelligent reader in within 3 seconds without homework fatigue. |
| **7** | **Calibrated Paper & Ink** | Warm archival paper ground (no sterile `#FFF`/`#000`, no tech gradients), deep charcoal ink (AAA), ≤1 signature editorial accent, muted mineral-pigment `D22` ring. | No pure `#000`/`#FFF` page ground; ≤1 UI accent outside `D22` ring; zero gradient chrome. |
| **8** | **Direct Canvas Labeling & Native Axes** | Erase detached multi-box legend sidebars. Set neutral `D21` axis poles directly in open canvas margins—never inside bordered `(i)`/`?` buttons. | **0** detached legend sidebar boxes; **0** bordered `(i)` axis buttons; axis definitions open cleanly on phrase hover/click. |
| **9** | **Press Portraiture & Ritualized Mode Masqué** | Press-grade monochrome copperplate/stipple portraits (or engraved guilloché medallions—zero peach clip-art). *Mode Masqué* feels like an authored editorial ritual with zero identity leaks. | Zero flat clip-art faces; Mode Masqué leaks **0** names/parties across visible DOM, closed sheets, hidden tooltips, and ARIA in FR & EN. |
| **10** | **Asymmetry & Breathing Whitespace** | Break uniform symmetrical grid cages; maintain generous outer gutters (`clamp(1.25rem, 5vw, 4.5rem)`) and open negative space (`≥35%`). | Clear focal hierarchy (Masthead → Compass → Quiet Chrome) with zero cramped strips or horizontal overflow (`1440×900` & `390×844`). |
| **11** | **Instrument-Grade Micro-Interactions** | `0ms` subsequent hover glide across candidates; GPU-only `transform`/`opacity` `150–260ms` `ease-out`; origin-aware `scale(0.96)→1` popovers; Apple sheet curve; zero idle pulsing. | 0 `scale(0)`, 0 `transition: all`, 0 idle animations, 0 hover loops or `appendChild`-on-`focus` click bugs. |
| **12** | **Cover-the-Title & Parisian Café Gate** | Hide the title: is it unmistakable for a generic Tailwind/v0 startup template? Show a non-engineer for 5s: do they feel curiosity and respect? | Unambiguous **Pass** on both ruthless aesthetic checks via real-browser full-window visual inspection. |

> **Change of 2026-12-27 (D51):** law 1 and the map part of law 10 apply to `/boussole` only. The first screen of the home page has one main object: a statement and its verdict.

---

## 7. The Three Contrasting Phase 0 v2 Flagship Directions

> **Phase 0 Final Decision (`docs/decisions.md` D35, 2026-12-15):** **Edition I — *L’Enquête*** (`mockups/v2/01-le-monde-enquete.html`) is locked as the **Selected Flagship Design System** for Phase 2 production; **Edition III — *L’Instrument*** (`mockups/v2/03-l-instrument-clarte.html`) is preserved in `mockups/v2/` as a **Retained Reserve Reference**.

Rather than presenting five minor cosmetic variations of one SaaS dashboard, Phase 0 v2 explored **three genuinely distinct, museum-grade editorial architectures** built on a unified v2 shared layer (`mockups/v2/shared/{data-v2,portraits-v2,switcher-v2}.js`) layered cleanly over the verified v1 mathematical engine (`mockups/shared/{data,engine}.js`):

| Dimension | Direction I: *L’Enquête* (**Selected Flagship**) (`01-le-monde-enquete.html`) | Direction II: *La Revue* (`02-la-revue-monographe.html`) | Direction III: *L’Instrument* (**Retained Reserve**) (`03-l-instrument-clarte.html`) |
|---|---|---|---|
| **Lineage & Soul** | *Le Monde / Les Décodeurs × NYT Graphics × Financial Times* | *Le Grand Continent × Stripe Press × Kenya Hara (Ma) × Tufte* | *Apple Deference × Dieter Rams × Bret Victor × Linear* |
| **Paper, Ink & Single Accent** | Warm broadsheet `#FBF9F5` / `#F2EEE6`, charcoal-slate `#161D24`, institutional blue `#025E8A` + hairline ochre-gold `#C69214` | Uncoated cotton `#F7F3EA` → warm vellum `#EFEAE0` (masked), ink `#1A1815`, fine-press carmine `#9B2226` strictly as ink/seal | Gallery alabaster `#FAFAF8` + Radix sand `#F1F0EC`, graphite `#141413`, sovereign cobalt `#1D4A8A` |
| **Typography** | **Spectral** + **Libre Franklin** + **Barlow Condensed** (*surtitre* only) | **Cormorant Garamond** + **Newsreader** + **Source Sans 3** | **Newsreader** + **Source Sans 3** (Vignelli 2-family discipline) |
| **Layout Innovation** | Front-page *titraille* + open broadsheet compass with **2–3 direct NYT on-canvas annotations** (zero vertical gridlines) | Asymmetrical **open two-column book spread** (67% compass / 29% **Living Tufte Sidenote Margin** separated only by air + 1px hairline) | Maximum **≥65% full-canvas deference** with orthogonal hover crosshair guides & **non-hovered node dimming** (`0.35`) |
| **5-Lens Control Pattern (`D23`)** | **Bret Victor inline editorial prose line** (`≤40px`): *« Afficher : **Tous les domaines** · **Toutes les sources** · … »* + hairline foot timeline | Whisper-quiet fine-press **timeline ruler** + single-line inline filter strip (`≤40px`) tucked beneath the compass | Frosted porcelain **Apple floating bottom instrument dock** (`≤46px`, concentric radii, inline timeline + compact lens popovers) |
| **Inspection UX** | `0ms` instant floating index-card tooltip + **Mediapart documentary claim sheet** on click | Right margin transforms in `0ms` into a **Living Tufte Specimen Note** (zero tooltip occlusion!) and locks into full exhibit on click | Floating hover inspection card with live axis crosshairs + **Apple iOS-curve** (`cubic-bezier(0.32, 0.72, 0, 1)`) claim sheet |
| ***Mode Masqué* Ritual (`D39`)** | Quiet paper mood shift + engraved `"paper"` seals + crisp staggered *« Bas les masques »* unmasking | Cotton paper shifts to warm archival vellum + engraved `"vellum"` seals + carmine *« Lever le voile »* action | Sculptural **`Visages \| À l’aveugle`** physical segmented switch + engraved `"alabaster"` seals |

All three directions are linked alongside an editorial gallery table of contents (`mockups/v2/index.html`) via a whisper-quiet `34px` editorial folio bar (`mockups/v2/shared/switcher-v2.js`) that preserves `FR / EN` across pages and links transparently back to the v1 archive (`mockups/index.html`).

---

## 8. Primary Sources & Verified References

### Taste, AI Slop & Interaction Craft
- **Anthropic Engineering**, *Improving Frontend Design through Skills*: [claude.com/blog/improving-frontend-design-through-skills](https://claude.com/blog/improving-frontend-design-through-skills)
- **Paul Bakaus**, *Impeccable — Anti-Slop Design System*: [impeccable.style](https://impeccable.style/) · [github.com/pbakaus/impeccable](https://github.com/pbakaus/impeccable)
- **Paul Graham**, *Taste for Makers* (2002): [paulgraham.com/taste.html](https://www.paulgraham.com/taste.html)
- **Frank Chimero**, *The Web's Grain* (2015): [frankchimero.com/talks/the-webs-grain/](https://frankchimero.com/talks/the-webs-grain/)
- **Craig Mod**, *Subcompact Publishing* (2012) & *Fast Software, the Best Software* (2019): [craigmod.com/essays/subcompact-publishing/](https://craigmod.com/essays/subcompact-publishing/) · [craigmod.com/essays/fast_software/](https://craigmod.com/essays/fast_software/)
- **Karri Saarinen (Linear)**, *Why is Quality so Rare?* & *Design is a Search for the Opinions*: [linear.app/now/why-is-quality-so-rare](https://linear.app/now/why-is-quality-so-rare) · [karrisaarinen.com/posts/part-2-design-is-a-search-for-the-opinions](https://karrisaarinen.com/posts/part-2-design-is-a-search-for-the-opinions)
- **Sir Jony Ive & Patrick Collison**, *Stripe Sessions 2025 Transcript*: [stripe.com/sessions/2025/transcript/a-conversation-with-sir-jony-ive-kbe](https://stripe.com/sessions/2025/transcript/a-conversation-with-sir-jony-ive-kbe)
- **Rauno Freiberg**, *Invisible Details of Interaction Design* & *Web Interface Guidelines*: [rauno.me/craft/interaction-design](https://rauno.me/craft/interaction-design) · [interfaces.rauno.me](https://interfaces.rauno.me/)
- **Emil Kowalski**, *Great Animations*, *7 Practical Animation Tips*, `skills`, `vaul`, `sonner`: [emilkowal.ski/ui/great-animations](https://emilkowal.ski/ui/great-animations) · [emilkowal.ski/ui/7-practical-animation-tips](https://emilkowal.ski/ui/7-practical-animation-tips) · [github.com/emilkowalski/skills](https://github.com/emilkowalski/skills)
- **Paco Coursey**, *Writing* & `cmdk`: [paco.me/writing](https://paco.me/writing) · [cmdk.paco.me](https://cmdk.paco.me/)
- **Gitte Lindgaard et al. (2006)**, *"Attention web designers: You have 50 milliseconds to make a good first impression!"*, *Behaviour & Information Technology*: [doi:10.1080/01449290500330448](https://doi.org/10.1080/01449290500330448)
- **B.J. Fogg / Stanford Persuasive Technology Lab**, *Stanford Web Credibility Project*: [credibility.stanford.edu](https://credibility.stanford.edu/)

### Editorial Journalism, Print-Web & Design Masters
- **Le Monde — Les Décodeurs**: [lemonde.fr/les-decodeurs/](https://www.lemonde.fr/les-decodeurs/) · **Typofonderie** (Jean-François Porchez): [typofonderie.com](https://typofonderie.com/) · **LucasFonts** (*TheAntiquaB*): [lucasfonts.com](https://www.lucasfonts.com/) · **Commercial Type** (*Marr Sans*): [commercialtype.com/catalog/marr_sans](https://commercialtype.com/catalog/marr_sans)
- **Le Grand Continent**: [legrandcontinent.eu](https://legrandcontinent.eu) · **Mediapart**: [mediapart.fr](https://www.mediapart.fr/) · **Sciences Po Atelier de cartographie**: [sciencespo.fr/cartographie/](https://www.sciencespo.fr/cartographie/)
- **Stripe Press**, **Works in Progress**, **Asimov Press**: [press.stripe.com](https://press.stripe.com) · [worksinprogress.co](https://worksinprogress.co) · [asimov.press](https://asimov.press)
- **Archie Tse (NYT Graphics)**, *Malofiej 2016*: [github.com/archietse/malofiej-2016](https://github.com/archietse/malofiej-2016)
- **Financial Times Visual Journalism**, *Chart Doctor* & *Visual Vocabulary*: [github.com/Financial-Times/chart-doctor](https://github.com/Financial-Times/chart-doctor) · [ft-interactive.github.io/visual-vocabulary/](https://ft-interactive.github.io/visual-vocabulary/)
- **The Economist — Graphic Detail**: [economist.com/graphic-detail](https://www.economist.com/graphic-detail) · **The Pudding**: [pudding.cool/process/](https://pudding.cool/process/)
- **Bret Victor**, *Magic Ink* (2006) & *Explorable Explanations* (2011): [worrydream.com/MagicInk/](https://worrydream.com/MagicInk/) · [worrydream.com/ExplorableExplanations/](https://worrydream.com/ExplorableExplanations/)
- **Edward Tufte**, *The Visual Display of Quantitative Information* (1983) & `tufte-css`: [github.com/edwardtufte/tufte-css](https://github.com/edwardtufte/tufte-css)
- **Massimo Vignelli**, *The Vignelli Canon* (2009); **Kenya Hara**, *Designing Design* (2007) & *White* (2009); **Dieter Rams**, *Ten Principles for Good Design*; **Apple HIG & WWDC 2018 Session 803 (*Designing Fluid Interfaces*)**
- **Matthew Butterick**, *Practical Typography* (citing Robert Bringhurst): [practicaltypography.com/bibliography.html](https://practicaltypography.com/bibliography.html) · **Imprimerie nationale**, *Lexique des règles typographiques en usage à l'Imprimerie nationale*
- **Mike Bostock**, *Weighted Voronoi Stippling* (Adrian Secord 2002): [observablehq.com/@mbostock/voronoi-stippling](https://observablehq.com/@mbostock/voronoi-stippling)
- **Wikimedia Commons French Politician Portrait Categories**: [Portrait photographs of politicians of France](https://commons.wikimedia.org/wiki/Category:Portrait_photographs_of_politicians_of_France) · [Deputies of the 16th National Assembly](https://commons.wikimedia.org/wiki/Category:Deputies_of_the_16th_National_Assembly_of_the_French_Fifth_Republic) · [Official portraits of EU politicians](https://commons.wikimedia.org/wiki/Category:Official_portrait_photographs_of_European_Union_politicians)
