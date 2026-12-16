# `v0.2.0` Parallel `/swarm` Orchestration Runbook (`french-elections`)

This directory contains **self-contained execution prompts** designed to run across **separate Gemini 4 Neon (Extra High) sessions** using native **`/swarm`** multi-agent coordination, advancing **France 2027 — Bas les masques** from the `v0.1.0` pilot (`overall_passed: false`, 32 claims, Core-15 stances only) to a **production-hardened, legally compliant, audited `v0.2.0` release** ready for GCP `europe-west9` staging and public launch.

---

## 1. Execution Topology & Waves

```mermaid
flowchart TD
    subgraph W1["Wave 1 — Launch ALL 6 Sessions in Parallel (Zero File Overlap)"]
        S1["S1: Epistemology, Roster & Benchmark v2\n(pipeline/ + data/calibration/)"]
        S2["S2: Deepen-25 Candidate Stances\n(data/seeds/deepen_stances_seed.json)"]
        S3["S3: Corpus Batch 002 + YouTube + Wayback\n(data/raw/ + data/blind/batch_002/)"]
        S4["S4: Live Parliamentary Voting Records\n(parliament.py + parliamentary_consistency.json)"]
        S5["S5: Web Hardening, Legal/LCEN, SEO, UX\n(web/**)"]
        S6["S6: GitHub Actions CI & GCP IaC Hardening\n(.github/** + infra/**)"]
    end

    CM["Manual Cross-Model Gate (Claude Max x5)\nRun zero-leak blind prompts emitted by S1 & S3"]

    S7["Wave 2 — S7: Integration, Reconciliation & v0.2.0 Release Gate\nMerge seeds, reconcile Batch 002, audit v0.2.0, full E2E + Docker + git commits"]
    S8["Wave 3 — S8: Live GCP europe-west9 Private Staging → Public Launch\n(Operator-assisted with explicit cloud confirmations)"]

    S1 --> CM
    S3 --> CM
    S2 --> S7
    S4 --> S7
    S5 --> S7
    S6 --> S7
    CM --> S7
    S7 --> S8
```

### Why Wave 1 Is 100% Parallel-Safe
Every Wave 1 session obeys **four strict isolation invariants**:
1. **Disjoint File Ownership:** No two Wave 1 sessions ever write to the same file. New datasets are written to dedicated v2 / staging filenames (`benchmark_claims_v2.json`, `deepen_stances_seed.json`, `claims_batch_002_seed.json`, `parliamentary_consistency.json`) so `web/` (`S5`) builds continuously against an immutable baseline without race conditions.
2. **Zero Concurrent Git Commits in Wave 1:** Wave 1 sessions **NEVER** run `git add` or `git commit` (avoiding `.git/index.lock` races and cross-session commit contamination). All structured atomic commits happen in **Wave 2 (`S7`)**.
3. **Isolated Tool Caches:** Python sessions (`S1`, `S4`) pass `-o cache_dir=/tmp/pytest-fe-s<N>` to `pytest` and `--cache-dir /tmp/ruff-fe-s<N>` to `ruff`. Only **S5** touches `web/` and runs `npm run build` (`web/.next`).
4. **Frozen Cross-Session Contracts (§3 below):** Producers (`S1`, `S2`, `S3`, `S4`, `S6`) and consumers (`S5`, `S7`) build against identical JSON schemas and env-var contracts documented below.

---

## 2. Parallel File-Ownership Matrix (Wave 1)

| Session | Prompt File | Exclusive Write Scope | Strictly Forbidden in Wave 1 |
|---|---|---|---|
| **S1** | [`01-epistemology-calibration-roster.md`](./01-epistemology-calibration-roster.md) | `pipeline/src/french_elections/{polls,blinding,audits,config}.py`, `pipeline/tests/test_{polls,blinding,compass_audits}.py`, `data/calibration/benchmark_claims_v2.json`, `data/processed/candidates_polling_v2.json`, `data/blind/calibration_v2/**`, `docs/v0.2.0-epistemology-audit.md` | `web/`, `infra/`, `.github/`, `pipeline/src/french_elections/ingestion/`, `data/calibration/benchmark_claims.json`, `data/processed/candidates_polling.json`, `data/processed/claims.json`, `data/seeds/`, `docs/changelog.md`, `git commit` |
| **S2** | [`02-deepen-quiz-stances.md`](./02-deepen-quiz-stances.md) | `data/seeds/deepen_stances_seed.json`, `docs/v0.2.0-deepen-stances.md` | `data/seeds/candidate_stances_seed.json`, `pipeline/`, `web/`, `infra/`, `.github/`, `docs/changelog.md`, `git commit` |
| **S3** | [`03-corpus-scaleup-claims-youtube.md`](./03-corpus-scaleup-claims-youtube.md) | `data/raw/claims_batch_002_seed.json`, `data/raw/v0.2.0_archive_urls.json`, `data/raw/v0.2.0_source_type_corrections.json`, `data/blind/batch_002/**`, `docs/v0.2.0-corpus-batch002.md` | `data/raw/initial_claims_seed.json`, `data/processed/claims.json`, `data/calibration/`, `data/seeds/`, `pipeline/`, `web/`, `infra/`, `docs/changelog.md`, `git commit` |
| **S4** | [`04-parliamentary-voting-records.md`](./04-parliamentary-voting-records.md) | `pipeline/src/french_elections/ingestion/parliament.py`, `pipeline/tests/test_ingestion.py`, `data/processed/parliamentary_consistency.json`, `data/raw/parliamentary_claims_seed.json`, `docs/v0.2.0-parliamentary-records.md` | Other `pipeline/src/` files, `data/processed/claims.json`, `data/seeds/`, `web/`, `infra/`, `docs/changelog.md`, `git commit` |
| **S5** | [`05-web-hardening-legal-ux.md`](./05-web-hardening-legal-ux.md) | `web/**`, `docs/v0.2.0-web-hardening.md` | `pipeline/`, `data/`, `infra/`, `.github/`, `docs/changelog.md`, `git commit` |
| **S6** | [`06-infra-ci-gcp-staging.md`](./06-infra-ci-gcp-staging.md) | `infra/**`, `.github/**`, `docs/v0.2.0-infra-ci.md` | `pipeline/`, `data/`, `web/`, `docs/changelog.md`, `git commit` |

---

## 3. Frozen Cross-Session Contracts (DO NOT DRIFT)

### Contract A — `CalibrationClaim` Nullable `insufficient_data` Bands (`S1` ↔ `S5` ↔ `S7`)
In `data/calibration/benchmark_claims_v2.json` and `web/src/lib/schemas.ts` (`CalibrationClaimSchema`):
- `expected_support_min`: `number | null` (`0..100` when numeric; `null` when `expected_consensus_strength === "insufficient_data"`)
- `expected_support_max`: `number | null` (`0..100` when numeric; `null` when `expected_consensus_strength === "insufficient_data"`)
- `expected_support_tier`: `SupportTier | null` (`null` when `expected_consensus_strength === "insufficient_data"`)
- Both `expected_support_min` and `expected_support_max` MUST be simultaneously non-null or simultaneously `null`.

### Contract B — `data/processed/parliamentary_consistency.json` (`S4` → `S5` ↔ `S7`)
Produced by **S4**, optionally loaded by **S5** via `readOptionalJsonFile("processed/parliamentary_consistency.json", ParliamentaryConsistencyFileSchema)`:
```json
{
  "schema_version": "0.2.0",
  "generated_at": "2026-12-16T00:00:00Z",
  "as_of_date": "2026-12-16",
  "candidates": [
    {
      "candidate_id": "lepen",
      "chambers_audited": ["assemblee_nationale", "european_parliament"],
      "total_votes_ingested": 42,
      "checks": [
        {
          "candidate_id": "lepen",
          "domain": "economy_tax",
          "status": "aligned | contradicted | nuanced | no_vote_record",
          "stated_stance_summary": "string (FR or bilingual note)",
          "matched_vote_count": 4,
          "aligned_vote_count": 3,
          "contradicted_vote_count": 1,
          "abstain_or_absent_count": 0,
          "alignment_ratio": 0.75,
          "supporting_votes": [
            {
              "vote_id": "an-17-123",
              "chamber": "assemblee_nationale | senat | european_parliament",
              "legislature_or_term": "17",
              "vote_date": "2025-11-12",
              "bill_title": "string",
              "domain": "economy_tax",
              "position": "for | against | abstain | absent | non_voting",
              "bill_polarity": 1.0,
              "source_url": "https://...",
              "archive_url": "https://... | null",
              "group_or_party": "string | null"
            }
          ],
          "discrepancy_votes": [],
          "abstain_or_absent_votes": [],
          "summary_fr": "string (Imprimerie nationale micro-typography)",
          "summary_en": "string"
        }
      ]
    }
  ]
}
```
Notice every field inside `checks[]` matches `parliament.py`'s `ConsistencyCheckResult.to_dict()` verbatim (with optional `neutral_context_votes` and `discrepancy_citations` accepted by Zod).

### Contract C — `data/seeds/deepen_stances_seed.json` (`S2` → `S7`)
Matches the exact `CandidateStance` entry contract inside `data/seeds/candidate_stances_seed.json`:
```json
{
  "schema_version": "0.2.0",
  "as_of_date": "2026-12-16",
  "quiz_tier": "deepen_pool",
  "metadata": {
    "candidates_covered": ["lepen", "melenchon", "lisnard", "glucksmann", "philippe", "retailleau", "attal", "zemmour", "villepin", "roussel", "dupont-aignan", "riner"],
    "total_slots": 300,
    "non_null_count": 0,
    "null_count": 0
  },
  "stances_by_quiz_item": {
    "q-deep-01": [
      {
        "candidate_id": "lepen",
        "stance": 1.0,
        "source_urls": ["https://..."],
        "verbatim_quote_fr": "...",
        "linked_claim_ids": [],
        "rationale": { "fr": "...", "en": "..." }
      }
    ]
  }
}
```

### Contract D — Web ↔ Infra Env Vars, Routes & Security Headers (`S5` ↔ `S6`)
- **Build-time / Public Env Vars:**
  - `NEXT_PUBLIC_SITE_URL` (optional; defaults safely to `https://france2027-baslesmasques.fr` or Cloud Run URL for `metadataBase`, `sitemap.ts`, `robots.ts`)
  - `NEXT_PUBLIC_EXPORT_BASE_URL` (optional; e.g. `https://storage.googleapis.com/${EXPORT_BUCKET}`; when set, `OpenDataExporterHub` renders a versioned Parquet + SHA-256 `manifest.json` open-data archive strip)
  - `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` (optional; ONLY set when `RECAPTCHA_ENTERPRISE_ENABLED=true`; when unset, ZERO third-party Google reCAPTCHA scripts load)
- **New Public Routes Verified by `infra/04-verify-production.sh`:**
  - `GET /fr/mentions-legales` → HTTP 200, zero `Set-Cookie`
  - `GET /en/mentions-legales` → HTTP 200, zero `Set-Cookie`
  - `GET /robots.txt` → HTTP 200, zero `Set-Cookie`
  - `GET /sitemap.xml` → HTTP 200, zero `Set-Cookie`
- **New Security Headers in `web/next.config.ts` Verified by `infra/04-verify-production.sh`:**
  - `Content-Security-Policy` (strict policy permitting self, `youtube-nocookie.com` `frame-src`, and optional reCAPTCHA hosts only when configured)
  - `Strict-Transport-Security: max-age=63072000; includeSubDomains`

---

## 4. Short Initiator Prompts (Copy-Paste Into Separate Neon Extra High Sessions)

### Wave 1 — Launch All 6 Simultaneously

- **Session 1 (Epistemology, Eligibility & Calibration v2):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/01-epistemology-calibration-roster.md, then execute Session 1 completely using a swarm of parallel workers. Respect all Wave 1 file-ownership boundaries, never run git commit, isolate pytest/ruff caches, and verify every gate before finishing.`
- **Session 2 (Deepen-25 Candidate Stances):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/02-deepen-quiz-stances.md, then execute Session 2 completely using a swarm of parallel workers sharded by candidate cluster. Respect all Wave 1 file-ownership boundaries, verify live HTTP 200 on every URL, never run git commit, and verify every gate before finishing.`
- **Session 3 (Corpus Batch 002, YouTube Debates & Wayback Archiving):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/03-corpus-scaleup-claims-youtube.md, then execute Session 3 completely using a swarm of parallel workers. Respect all Wave 1 file-ownership boundaries, enforce zero fabrication and zero blind identity leaks, never run git commit, and verify every gate before finishing.`
- **Session 4 (Live Parliamentary Voting Records & Consistency Checks):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/04-parliamentary-voting-records.md, then execute Session 4 completely using a swarm of parallel workers by chamber (AN, Sénat, EP). Respect all Wave 1 file-ownership boundaries, isolate pytest/ruff caches, never run git commit, and verify every gate before finishing.`
- **Session 5 (Web Production Hardening — Legal/LCEN, SEO, CSP, reCAPTCHA, UX & Hydration):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/05-web-hardening-legal-ux.md, then execute Session 5 completely using a swarm of parallel workers with workspace:"share" for authors. Respect all Wave 1 file-ownership boundaries, never run git commit, and pass tests, tsc, lint, build, and Playwright verification before finishing.`
- **Session 6 (GitHub Actions CI & GCP IaC Hardening):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/06-infra-ci-gcp-staging.md, then execute Session 6 completely using a swarm of parallel workers. Respect all Wave 1 file-ownership boundaries, never run git commit, and validate all shell/YAML scripts before finishing.`

### Wave 2 — Launch After Wave 1 + Claude Max Blind Pass Complete

- **Session 7 (Integration, Cross-Model Reconciliation & `v0.2.0` Release Gate):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/07-integration-reconciliation-release.md, then execute Session 7 completely using a swarm of workers to integrate Sessions 1–6, run Gemini × Claude Stage-4 reconciliation and v0.2.0 self-audits, verify pipeline + web + Playwright + Docker end-to-end, sync all docs, and create clean atomic commits.`

### Wave 3 — Launch After Wave 2 Passes & GitHub Remote / GCP Project Ready

- **Session 8 (Live GCP `europe-west9` Private Staging → Public Launch):**
  > `/swarm Read prompts/v0.2.0/README.md and prompts/v0.2.0/08-gcp-live-staging-and-launch.md, then execute Session 8 step by step using a swarm for verification, pausing for my explicit approval before any billable GCP provisioning, Firestore rules publish, public traffic flip, or GitHub visibility change.`
