# Session 3 — `v0.2.0` Corpus Expansion (Batch 002), YouTube Debate Ingestion & Wayback Archiving

**Wave:** Wave 1 (Parallel — Safe alongside Sessions 1, 2, 4, 5, 6)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md)

---

## 1. Mission & Context

Scale the verified 2027 campaign claim corpus from the `32`-claim pilot (`v0.1.0`) to symmetric, multi-stream `v0.2.0` coverage across all **declared active** contenders while resolving three provenance gaps uncovered in our project audit:

1. **Close Coverage Symmetry Gaps Across Declared Active Candidates (`D11`):**
   - Existing `32` claims cover `4/8` domains each for `8` contenders (`lepen`, `melenchon`, `lisnard`, `glucksmann`, `philippe`, `retailleau`, `attal`, `roussel`) and `0/8` for `zemmour`, `villepin`, `dupont-aignan`, and `riner`. *(Do NOT harvest claims for `hollande` — undeclared alt-hypothesis figure handled in Session 1!)*
   - Target for **`data/raw/claims_batch_002_seed.json`**:
     - **`+32` claims** filling the exact `4` missing domains for each of the `8` already-audited contenders (reaching `8/8` domains each!).
     - **`+24` claims** covering all `8` domains for `zemmour`, `villepin`, and `dupont-aignan` (`3 × 8`).
     - **`+2–4` claims** for `riner` **strictly where genuine verifiable public empirical claims exist** (never fabricate claims in domains he has not addressed!).
2. **Real YouTube TV/Debate Claim Ingestion (`D37`):**
   - Currently `claims.json` has **`0` YouTube-timestamped claims**.
   - Using `data/raw/youtube_channel_roster.json` and `pipeline/src/french_elections/ingestion/youtube.py` (`fetch_ytdlp_captions`, `verify_quote_against_transcript`, `build_timestamped_youtube_url`, `build_nocookie_embed_url`), extract and deterministically `yt-dlp`-verify at least **`12–16` YouTube debate/interview claims** across balanced broadcast/interview channels & contenders (either fulfilling missing candidate-domain cells above OR adding balanced `public_statement` depth with verified `youtube_video_id` + `youtube_timestamp_seconds`, drift `≤ 10s`, similarity `≥ 0.72`).
   - Note: Channels like `@FranceInter` disable captions (`CaptionNotFoundError`)—prioritize channels verified in `youtube_channel_roster.json` with working `fr`/`fr-orig` captions (e.g., `Public Sénat`, `LCP`, `BFMTV`, `TF1`, `France 2`, `LCI`, `HugoDécrypte`, `Backseat`, `Le Monde`, `Le Figaro`, `CNEWS` via `@CNEWSofficiel`).
3. **Fix `0 / 32` Missing Wayback Machine Snapshots (`D16`) & Audit `source_type` Provenance (`D15`):**
   - All `32` claims in `data/processed/claims.json` currently have `archive_url: null`. Query the real Wayback Machine CDX / Save API (`https://archive.org/wayback/available?url=...` or `https://web.archive.org/save/...`) to record verified `web.archive.org/web/<timestamp>/...` URLs for all existing 32 claims AND all new Batch 002 claims into `data/raw/v0.2.0_archive_urls.json` (leave `null` honestly if Wayback rate-limits or rejects a host; **never fabricate a snapshot URL!**).
   - Audit `source_type` on the existing 32 claims (`17` are tagged `official_program`, including press/news posts like `marinelepen.com/actualites/deplacement-a-bruxelles-...`) and record any justified `D15` reclassifications (`official_program` vs `party_platform` vs `public_statement`) in `data/raw/v0.2.0_source_type_corrections.json`.
4. **Strict Blind Batch 002 Preparation, Live Gemini Blind Evaluation & Claude Max Handoff (`D12`, `D14`, `D34`):**
   - Run `fe-pipeline blind prepare` on `data/raw/claims_batch_002_seed.json` into `data/blind/batch_002/` (`batch_002_envelope.json` + `0600` `relink_vault.json`, `0` identity leaks).
   - Execute a **strictly isolated Gemini blind Steelman + Critique + Live `CitationGate` + 2D Scoring** pass on `batch_002_envelope.json` (using a dedicated blind worker that NEVER sees `claims_batch_002_seed.json` or `relink_vault.json`!) saving verified output to `data/blind/batch_002/gemini_batch_002_scores.json`.
   - Emit a ready-to-paste **zero-leak Claude Max Master Prompt** at `data/blind/batch_002/claude_max_batch_002_master_prompt.md` (`find_identity_leaks` == 0) matching the Batch 001 handoff format (`data/blind/prompts/claude_max_batch_001_master_prompt.md`) so the user can run the independent Claude Max pass before Wave 2 reconciliation!

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `data/raw/claims_batch_002_seed.json` (**NEW**)
  - `data/raw/v0.2.0_archive_urls.json` (**NEW**)
  - `data/raw/v0.2.0_source_type_corrections.json` (**NEW**)
  - `data/blind/batch_002/**` (gitignored, **NEW**)
  - `docs/v0.2.0-corpus-batch002.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** edit `data/raw/initial_claims_seed.json`, `data/processed/claims.json`, `data/calibration/`, `data/seeds/`, `pipeline/`, `web/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `git add` or `git commit`.

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="S3: Batch 002 Claims, YouTube Debates & Wayback")` and spawn **6 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`claims-uncovered-3`** (`workspace: "inherit"` → `/tmp/fe-s3-uncovered.json`):
   - Harvests verified verbatim 2025–2026 French claims across all 8 domains for `zemmour` (8), `villepin` (8), `dupont-aignan` (8), plus any genuinely documented empirical claims for `riner` (2–4, zero fabrication). Live HTTP 200 on every URL; balanced across `empirical_fact`, `causal_policy`, `fiscal_legal_feasibility`; zero identity leaks in `neutral_proposition`.
2. **`claims-gaps-left-center`** (`workspace: "inherit"` → `/tmp/fe-s3-left-center.json`):
   - Fills the exact 4 missing domains each (from `audit_report.json`) for `melenchon`, `roussel`, `glucksmann`, `attal`, `philippe` (`20` claims).
3. **`claims-gaps-right`** (`workspace: "inherit"` → `/tmp/fe-s3-right.json`):
   - Fills the exact 4 missing domains each for `lepen`, `retailleau`, `lisnard` (`12` claims).
4. **`youtube-debate-ingestor`** (`workspace: "inherit"` → `/tmp/fe-s3-youtube.json`):
   - Uses `data/raw/youtube_channel_roster.json` and `cd pipeline && uv run fe-pipeline youtube verify-quote ...` (or Python `ingestion.youtube`) to extract & caption-verify **`12–16` real YouTube debate/interview claims** across balanced channels & contenders (`verified == True`, `drift_sec <= 10.0`, `similarity_score >= 0.72`), populating `youtube_video_id`, `youtube_timestamp_seconds`, exact `verbatim_quote_fr`, EN translation, and candidate-masked `neutral_proposition`.
5. **`wayback-provenance-auditor`** (`workspace: "inherit"`):
   - Audits `source_type` on all 32 existing claims in `data/processed/claims.json` per `D15` → writes `data/raw/v0.2.0_source_type_corrections.json`.
   - Fetches real verified Wayback Machine snapshot URLs (`web.archive.org/web/<ts>/...`) for all 32 existing claims + all new Batch 002 claims → writes `data/raw/v0.2.0_archive_urls.json` (strictly verified HTTP 200 snapshots, zero fabricated URLs).
6. **`gemini-blind-scorer`** (`workspace: "inherit"` — **STRICT BLIND ISOLATION**: ONLY reads `data/blind/batch_002/batch_002_envelope.json`, NEVER reads `claims_batch_002_seed.json`, `relink_vault.json`, or `/tmp/fe-s3-*`!):
   - Once coordinator merges shards into `data/raw/claims_batch_002_seed.json` and runs `fe-pipeline blind prepare` (verifying `0` identity leaks & `0` FR typography issues), `gemini-blind-scorer` executes blinded Steelman + Critique + Live `CitationGate` verification + 2D scoring into `data/blind/batch_002/gemini_batch_002_scores.json` (or shards across 2–3 blind sub-helpers if batch size > 60 to maintain deep per-claim rigor!).

Coordinator finalizes `data/blind/batch_002/claude_max_batch_002_master_prompt.md`, verifies `find_identity_leaks` == 0, runs `fe-pipeline citations verify --live` on Gemini scores, and writes `docs/v0.2.0-corpus-batch002.md`.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `data/raw/claims_batch_002_seed.json` contains **~65–76** live-verified, deduplicated claims closing all 8-domain coverage gaps for all 11 full-program declared contenders (+ honest documented claims for `riner`), including **`≥ 12` `yt-dlp`-verified YouTube claims** (`youtube_video_id` + `youtube_timestamp_seconds` populated, drift `≤ 10s`).
- [ ] `100%` of `source_url`s verified live HTTP `200 OK`; `0` `vertexaisearch` URLs; `0` FR typography issues (`check_french_typography() == 0`).
- [ ] `data/raw/v0.2.0_archive_urls.json` captures verified Wayback snapshots for existing 32 + new Batch 002 claims; `data/raw/v0.2.0_source_type_corrections.json` audits `D15` classifications.
- [ ] `data/blind/batch_002/batch_002_envelope.json` + `0600` `relink_vault.json` generated with `0` identity leaks.
- [ ] `data/blind/batch_002/gemini_batch_002_scores.json` strictly passes live `CitationGate` (`0` fabricated DOIs/URLs) and Pydantic v2 validation.
- [ ] `data/blind/batch_002/claude_max_batch_002_master_prompt.md` generated & verified `0` identity leaks for immediate Claude Max cross-model execution.
- [ ] Complete summary documented in `docs/v0.2.0-corpus-batch002.md`; zero edits outside owned paths; zero `git commit` calls.
