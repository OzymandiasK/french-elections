# Session 5 — Web Production Hardening (Legal/LCEN, SEO, CSP/HSTS, reCAPTCHA Frontend, Low-Coverage & Min-N UX, Parliamentary & GCS Hydration)

> **Correction (2026-12-27):** This document is a record of its date. Its "zero IP", "zero PII", "anonymous" and "CNIL compliant" statements about the quiz are not correct. The browser sends the answers when the results open. The Google Cloud request log keeps the IP address and time of each request for 30 days. Read [`../../docs/architecture.md`](../../docs/architecture.md) §2.3.

**Wave:** Wave 1 (Parallel — ONLY Wave 1 session touching `web/`, safe alongside Sessions 1, 2, 3, 4, 6)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.0/README.md`](./README.md) (Contracts A, B, D)

---

## 1. Mission & Context

Resolve **all seven web-application bugs and pre-launch production gaps** identified in the critical project audit while strictly preserving the locked **Edition I — *L’Enquête*** visual identity (`docs/design-taste-research.md`, 12 Anti-Slop Design Laws), *Imprimerie nationale* French micro-typography, leak-free *Mode Masqué*, and **strict CNIL/GDPR Art. 9 zero-cookie / zero-PII posture**:

1. **French Legal Notices (`/[locale]/mentions-legales`), Right-of-Reply & CNIL Privacy Disclosure:**
   - Add a bilingual SSG route `web/src/app/[locale]/mentions-legales/page.tsx` covering:
     - **Mentions légales (Loi LCEN n° 2004-575, art. 6-III):** independent non-commercial editorial/scientific project notice, hosting provider (`Google Cloud France — région europe-west9, Paris`), and publication/editorial contact placeholder configurable via env (`NEXT_PUBLIC_CONTACT_EMAIL` with clean fallback).
     - **Politique de confidentialité (CNIL / RGPD art. 9):** explicit zero-cookie, zero-account, zero-IP, zero-PII commitment, `N ≥ 25` anonymity threshold, and opt-in web sample disclaimer.
     - **Droit de réponse et signalement d’erreur (*Loi du 29 juillet 1881*):** transparent procedure for candidates, researchers, or readers to submit primary-source corrections (which append immutable entries to `revisions[]` per `D16`).
     - **Loi du 19 juillet 1977 (sondages)** & **Wikimedia Commons / EP iconography** summary links.
   - Link `/mentions-legales` cleanly from `web/src/components/layout/EditorialColophon.tsx` (in both FR and EN).
2. **Security Headers (`CSP` + `HSTS`) & SEO / Social Sharing Infrastructure (`Contract D`):**
   - Update `web/next.config.ts` to add:
     - `Strict-Transport-Security: max-age=63072000; includeSubDomains`
     - Strict `Content-Security-Policy` permitting `'self'`, inline Next.js hydration/styles as required without breaking SSG, `https://www.youtube-nocookie.com` in `frame-src` (for click-to-load D37 facades), and `https://www.google.com/recaptcha/` + `https://www.gstatic.com/recaptcha/` **ONLY when `process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is configured** (so default posture permits zero third-party Google trackers!).
   - Add `web/src/app/robots.ts` and `web/src/app/sitemap.ts` enumerating all bilingual static routes (`/fr`, `/en`, `/themes`, all 12 `/themes/[slug]`, all 26 `/candidats/[slug]`, `/comparer`, `/quiz`, `/methode`, `/mentions-legales`) using `NEXT_PUBLIC_SITE_URL` fallback.
   - Enhance `generateMetadata()` in `web/src/app/[locale]/layout.tsx` (and key subpages) with `metadataBase`, `alternates.canonical`, `alternates.languages` (`fr`, `en`, `x-default`), OpenGraph, and Twitter card metadata.
3. **Fix the reCAPTCHA Enterprise Operator Footgun & Harden `/api/quiz/stats`:**
   - Currently `web/src/app/api/quiz/stats/route.ts` rejects POSTs with HTTP `403 missing_token` if `RECAPTCHA_ENTERPRISE_ENABLED=true`, because `web/src/components/quiz/QuizWorkspace.tsx` has **zero frontend reCAPTCHA integration**.
   - Implement a tiny, lazy client helper `web/src/lib/recaptcha-client.ts`:
     - When `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is **unset** (the default), it is a pure no-op — **ZERO third-party scripts or network calls are ever made**.
     - When `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` **is set**, it lazily loads `https://www.google.com/recaptcha/enterprise.js?render=<key>` only upon quiz completion and attaches `recaptchaToken` to `POST /api/quiz/stats`.
   - Harden `web/src/app/api/quiz/stats/route.ts`:
     - Validate `topMatchCandidateId`, `oldTopMatchCandidateId`, `newTopMatchCandidateId`, and every `questionDeltas[].itemId` strictly against the real loaded corpus allowlists (rejecting unknown candidate slugs / fabricated item IDs with HTTP `400`!).
     - Add a stricter separate per-instance burst limiter for `deepen_delta` writes (or cap `deepen_delta` rate relative to `core_completion`) to limit unauthenticated counter-decrement vandalism while preserving 100% zero-IP/zero-cookie CNIL compliance; add unit tests in `web/tests/quiz-stats.test.ts`.
4. **Implement Mandatory Low-Coverage Caveat (`riner` `4/15`) & Minimum-`N` Veracity Reliability Caveat:**
   - Expose `codedStanceCount` and `coreItemsTotal` on `HydratedCandidate` in `web/src/lib/data.ts`.
   - Whenever a candidate on the compass has `< 50%` of `core_15` stances coded (currently `riner`: `4/15`, only `1/9` Y-axis), display a crisp, quiet *L’Enquête* partial-coverage visual treatment (dashed compass ring + editorial caveat *« Couverture partielle (4/15 propositions documentées) »* / *“Partial coverage (4/15 documented positions)”*) in `CompassStage.tsx`, `CompassTooltip.tsx`, `CandidateDossierView.tsx`, and `ComparatorView.tsx` (respecting `Mode Masqué`!).
   - Add a quiet minimum-`N` reliability indicator (`N < 8` scored claims → subtle editorial footnote/label *"Échantillon pilote · N = X"* / *"Pilot sample · N = X"*) across `CompassTooltip.tsx`, `CandidateDossierView.tsx`, and `CandidateMatchList.tsx` so small-sample veracity scores aren’t visually indistinguishable from full-coverage scores.
5. **Hydrate Optional `data/processed/parliamentary_consistency.json` (`Contract B`) into `ParliamentaryRecordPanel.tsx`:**
   - Add `ParliamentaryConsistencyFileSchema` matching **Contract B** (`prompts/v0.2.0/README.md`) to `web/src/lib/schemas.ts`, load it optionally via `readOptionalJsonFile("processed/parliamentary_consistency.json", ...)` in `web/src/lib/data.ts` (gracefully `null` when absent during Wave 1!), attach `parliamentaryConsistency` onto `HydratedCandidate`, and upgrade `ParliamentaryRecordPanel.tsx` so whenever structured checks exist, each domain row displays the `aligned` / `contradicted` / `nuanced` status, alignment ratio (`e.g. 3/4 votes alignés`), and expandable/clickable supporting & discrepancy scrutin citations (strictly masked under *Mode Masqué*!).
6. **Wire Optional GCS Open-Data Archive Links (`Contract D`) into `OpenDataExporterHub.tsx`:**
   - When `process.env.NEXT_PUBLIC_EXPORT_BASE_URL` is defined, display a clean broadsheet hairline strip inside `OpenDataExporterHub.tsx` linking directly to the versioned immutable GCS bundle (`latest/manifest.json`, `latest/claims.parquet`, `latest/polls.parquet`, `latest/audit_report.json`) with SHA-256 verification guidance; when unset, omit cleanly without broken links.
7. **Schema Parity for Calibration Benchmark v2 (`Contract A`):**
   - Update `CalibrationClaimSchema` in `web/src/lib/schemas.ts` (`expected_support_min`, `expected_support_max`, `expected_support_tier` `.nullable()`) and `CalibrationExplorer.tsx` so both v1 numeric bands AND v2 `null` `insufficient_data` bands render cleanly with zero Zod or TypeScript errors!

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:** `web/**` and `docs/v0.2.0-web-hardening.md` (**NEW**).
- **Strictly Forbidden:**
  - Do **NOT** edit `pipeline/`, `data/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `git add` or `git commit`.

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="S5: Web Hardening, Legal/LCEN, SEO, CSP & UX")` and spawn **5 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`legal-seo-csp-eng`** (`workspace: "share"`):
   - Builds `web/src/app/[locale]/mentions-legales/page.tsx`, updates `EditorialColophon.tsx`, `web/messages/{fr,en}.json`, `web/next.config.ts` (CSP + HSTS), `web/src/app/robots.ts`, `web/src/app/sitemap.ts`, and `web/src/app/[locale]/layout.tsx` metadata (`metadataBase`, `hreflang`, OG/Twitter).
2. **`quiz-recaptcha-hardening-eng`** (`workspace: "share"`):
   - Builds `web/src/lib/recaptcha-client.ts`, wires lazy opt-in token fetch in `QuizWorkspace.tsx`, adds corpus candidate/item allowlist validation & `deepen_delta` hardening in `web/src/app/api/quiz/stats/route.ts` + `web/src/lib/quiz-protection.ts`, and expands `web/tests/quiz-stats.test.ts` (covering allowlist rejection, lazy reCAPTCHA behavior, and zero-cookie invariants).
3. **`compass-ux-caveats-eng`** (`workspace: "share"`):
   - Adds `codedStanceCount` / `coreItemsTotal` to `HydratedCandidate` (`web/src/lib/data.ts`) and implements the *L’Enquête* partial-coverage caveat (`< 50%` coded stances, e.g. `riner`) and pilot-sample `N < 8` veracity caveat across `CompassStage.tsx`, `CompassTooltip.tsx`, `CandidateDossierView.tsx`, `ComparatorView.tsx`, and `CandidateMatchList.tsx` (verified leak-free in *Mode Masqué*).
4. **`parl-exports-calibration-eng`** (`workspace: "share"`):
   - Updates `web/src/lib/schemas.ts` (Contract A nullable calibration bands + Contract B `ParliamentaryConsistencyFileSchema`), `web/src/lib/data.ts` (optional `parliamentary_consistency.json` hydration), `CalibrationExplorer.tsx` (renders `null` `insufficient_data` bands cleanly), `ParliamentaryRecordPanel.tsx` (renders live structured roll-call consistency checks when present, with zero *Mode Masqué* leaks), and `OpenDataExporterHub.tsx` (optional `NEXT_PUBLIC_EXPORT_BASE_URL` Parquet/manifest archive links).
5. **`web-qa-verifier`** (`workspace: "inherit"`, runs after coordinator merges workers 1–4):
   - Runs `cd web && npm test && npx tsc --noEmit && npm run lint && npm run build`.
   - Starts the built Next.js server locally and runs headless Chromium Playwright verification across desktop (`1440×900`) & mobile (`390×844`) on `/fr`, `/en`, `/fr/mentions-legales`, `/en/mentions-legales`, `/fr/candidats/riner`, `/fr/candidats/lepen`, `/fr/quiz`, `/fr/methode`, `/robots.txt`, and `/sitemap.xml`, confirming: `0` console/page/HTTP errors, `0` horizontal overflow, `0` *Mode Masqué* DOM/text leaks, `0` `Set-Cookie` headers, `Content-Security-Policy` + `Strict-Transport-Security` present, and `0` third-party reCAPTCHA requests by default.
   - Writes `docs/v0.2.0-web-hardening.md`.

Every worker brief MUST enforce the 12 Anti-Slop Design Laws (`docs/design-taste-research.md`), *Imprimerie nationale* French micro-typography (`\u202f`, `« ... »`, `’`), zero cookies/zero PII, and clear documentation summaries.

---

## 4. Acceptance Criteria & Deliverables

- [ ] `/fr/mentions-legales`, `/en/mentions-legales`, `/robots.txt`, `/sitemap.xml` built as SSG/route handlers returning HTTP 200 and zero `Set-Cookie`.
- [ ] `Content-Security-Policy` + `Strict-Transport-Security` active in `web/next.config.ts` without breaking fonts, D3/SVG, Share Card canvas, or click-to-load `youtube-nocookie.com` embeds.
- [ ] Lazy opt-in reCAPTCHA Enterprise client wired (zero network requests when disabled; sends `recaptchaToken` when `NEXT_PUBLIC_RECAPTCHA_SITE_KEY` is configured); `/api/quiz/stats` enforces corpus allowlists + `deepen_delta` guardrails.
- [ ] `riner` (`4/15`) partial-coverage caveat and `N < 8` pilot-sample veracity caveat visible & leak-free in *Mode Masqué*.
- [ ] `CalibrationClaimSchema` supports Contract A (`null` `insufficient_data` bands); `ParliamentaryRecordPanel` supports Contract B (`parliamentary_consistency.json`); `OpenDataExporterHub` supports Contract D (`NEXT_PUBLIC_EXPORT_BASE_URL`).
- [ ] `npm test` (expanded suite passing), `npx tsc --noEmit` (0 errors), `npm run lint` (0 errors/warnings), `npm run build` (all SSG pages passing), Playwright QA clean, and `docs/v0.2.0-web-hardening.md` complete.
- [ ] Zero edits outside `web/**` & `docs/v0.2.0-web-hardening.md`; zero `git commit` calls.
