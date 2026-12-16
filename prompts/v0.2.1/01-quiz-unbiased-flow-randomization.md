# Bucket 1 — Anti-Bias Unified Quiz Flow, Pre-Results Deepening Checkpoint & Randomized Question Order

**Wave:** Wave 1 (Parallel — Safe alongside Buckets 2, 3, 4)  
**Target Model:** Gemini 4 Neon (Extra High) with `/swarm`  
**Workspace:** `/Users/alexk/Documents/DataScience/french-elections`  
**Shared Contracts Reference:** [`prompts/v0.2.1/README.md`](./README.md) (Contract P)

---

## 1. Mission & User Feedback to Resolve

Fix three concrete UX & methodological issues observed while testing `/fr/quiz`:

1. **Unified Question Interface (Eliminate the Separate Deepen UI):**
   - Currently, Core-15 uses a clean full-focus question screen (`QuizWorkspace.tsx`), while Deepen Precision uses a completely different compact box (`DeepenPrecisionPanel.tsx`) rendered *above* the results page.
   - Refactor so **Core-15 (`1..15`) AND Deepen Precision (`16..40`) render inside the exact same, calm full-focus question interface** (same typography, same 5-point Likert strip, same keyboard shortcuts `1–5`, `S`, `P`, `←/→`, same `2×` priority toggle, same hairline progress indicator).
2. **Pre-Results Anti-Bias Checkpoint (`intro` → `active_core` → `checkpoint` → `active_deepen` → `results`):**
   - **Why:** Showing results immediately after question 15 before offering Deepen Precision exposes candidate names & rankings while the user is still answering questions `16..40`, introducing anchoring & confirmation bias!
   - **Required Flow:**
     1. User answers the `15` randomized Core-15 questions (100% candidate-blind).
     2. After question 15, transition to **`phase === "checkpoint"`** (**BEFORE** showing any coordinates or candidate rankings!):
        - Calm *L’Enquête* editorial checkpoint card explaining: *"Vous avez répondu aux 15 questions socles. Vous pouvez découvrir vos résultats immédiatement, ou poursuivre l’affinage sans biais (+1 à 25 questions à fort pouvoir discriminant — arrêt possible à tout moment)."*
        - Two clear CTAs:
          - Primary: **Poursuivre l’affinage (`+1 à 25` questions)** → enters **`phase === "active_deepen"`** using the **exact same full-focus question UI**.
          - Secondary: **Voir mes résultats maintenant** → submits stats & enters **`phase === "results"`**.
     3. While in **`phase === "active_deepen"`**:
        - Questions arrive one by one via `selectNextDeepenItem(visitedIds, quizItems, activeIds)` (variance-ordered, 100% candidate-blind).
        - Display a persistent, unmistakable **"Arrêter l’affinage et voir mes résultats"** CTA (plus `Escape` shortcut) on **every single deepen question** so the user can stop at question `16`, `17`, …, or `40` and reveal results whenever they choose!
        - Also support Previous (`←`) cleanly across already-answered questions in the current flow.
     4. **Clean Zero-Double-Count `/api/quiz/stats` Submission:**
        - When the user reveals results for the **first time** (whether straight from the checkpoint after `15` items OR after stopping `active_deepen` at `15 + k` items), submit **ONE** atomic `POST /api/quiz/stats` (`kind: "core_completion"`) containing ALL answered items (`15` to `40` — `/api/quiz/stats` already validates `.min(1).max(40)`!).
        - If the user *later* clicks *"Affiner davantage"* from the Results page (when deepen items remain), re-enter the **exact same unified `active_deepen` UI** and send incremental `kind: "deepen_delta"` updates (preserving zero double-counting!).
        - Deprecate or replace `DeepenPrecisionPanel.tsx` cleanly so there are zero unused dead components or inconsistent UIs.
3. **Randomized Question Ordering (Eliminate Fixed Domain-Cluster Order Bias):**
   - Currently `coreItems` runs in static seed order (`q-core-01` → `q-core-15`, grouped sequentially by domain!).
   - Build a clean pure helper (e.g., `web/src/components/quiz/ordering.ts`) implementing **domain-interleaved Fisher-Yates randomization** for Core-15:
     - Randomizes Core-15 order on every fresh quiz start (`handleStart`) and reset (`handleReset`) — **strictly client-side on user interaction**, never during SSR render (zero React hydration mismatch!).
     - Avoids back-to-back items from the same `PolicyDomain` whenever mathematically possible (prevents domain-priming & order bias).
     - For Deepen Precision (`selectNextDeepenItem`), keep variance-maximizing selection while breaking close variance ties (`|Δvar| <= 0.03`) or alternating domains gently so users don't get 3 consecutive questions on the exact same domain unless necessary.
4. **Contract P Palette Sync Inside Quiz Owned Files:**
   - Update the hardcoded paper hexes inside `web/src/components/quiz/QuizResultsCompass.tsx` and `web/src/components/quiz/shareCard.ts` to **Contract P** (`--paper`: `#FEFDFC`, `--paper-masked`: `#F8F9FA`, zero beige jump in *Mode Masqué*!).

---

## 2. Parallel Isolation Rules (MANDATORY)

- **Exclusive Owned Files:**
  - `web/src/components/quiz/**` (`QuizWorkspace.tsx`, `DeepenPrecisionPanel.tsx`, `QuizResultsCompass.tsx`, `shareCard.ts`, `copy.ts`, `types.ts`, new `ordering.ts`)
  - `web/tests/quiz-flow.test.ts` (**NEW** deterministic unit tests covering domain-interleaved randomization, checkpoint state transitions, unified deepen stop-anytime payload generation, and zero double-counting)
  - `docs/v0.2.1-quiz-ux.md` (**NEW**)
- **Strictly Forbidden:**
  - Do **NOT** touch `web/src/app/globals.css`, `web/src/components/candidates/**`, `web/src/components/methode/**`, `web/src/app/api/**`, `pipeline/`, `data/`, `infra/`, `.github/`, or `docs/changelog.md`.
  - Do **NOT** run `npm run build` (`web/.next` reserved for Wave 2!) or `git commit`.
- **Safe Verification Commands:**
  - `cd web && npx tsx --test tests/quiz-flow.test.ts tests/quiz-stats.test.ts`
  - `cd web && npx tsc --noEmit`
  - `cd web && npx eslint src/components/quiz tests/quiz-flow.test.ts`

---

## 3. Recommended `/swarm` Topology

Call `swarm(action="title", title="B1: Anti-Bias Unified Quiz Flow & Randomization")` and spawn **3 workers** (omit `model` to inherit Gemini 4 Neon Extra High):

1. **`quiz-ordering-eng`** (`workspace: "share"`):
   - Builds `web/src/components/quiz/ordering.ts` (seeded/crypto-random domain-interleaved Fisher-Yates shuffle for Core-15 + domain-aware top-variance selector wrapper for Deepen Precision) + `web/tests/quiz-flow.test.ts` testing statistical uniformity, non-adjacent domain interleaving, deterministic seeded reproducibility, and single-submission `15..40` payload invariants.
2. **`quiz-ui-flow-eng`** (`workspace: "share"`):
   - Refactors `QuizWorkspace.tsx`, `copy.ts`, `types.ts` (and removes/simplifies `DeepenPrecisionPanel.tsx` into the unified question component) implementing `intro` → `active_core` → `checkpoint` → `active_deepen` (stop anytime) → `results`, updating `QuizResultsCompass.tsx` & `shareCard.ts` to Contract P (`#FEFDFC` / `#F8F9FA`), strictly preserving *Imprimerie nationale* French micro-typography (`\u202f`, `« ... »`, `’`), zero cookies/zero `localStorage`, keyboard shortcuts, and 12 Anti-Slop Design Laws.
3. **`quiz-verifier`** (`workspace: "inherit"`, runs after merge):
   - Runs `npx tsx --test tests/quiz-flow.test.ts tests/quiz-stats.test.ts`, `npx tsc --noEmit`, `npx eslint src/components/quiz tests/quiz-flow.test.ts`, audits bilingual FR/EN copy & micro-typography, and writes `docs/v0.2.1-quiz-ux.md`.

---

## 4. Acceptance Criteria & Deliverables

- [ ] Core-15 AND Deepen Precision (`16..40`) share ONE identical, calm full-focus question UI.
- [ ] Candidate-blind **Checkpoint** appears after question 15 *before* revealing any results, letting the user either view results immediately or continue deepening (`+1..25`) and stop at any question.
- [ ] Core-15 questions randomize per attempt with domain interleaving (zero SSR hydration mismatch).
- [ ] Single atomic `core_completion` submission covers all `15..40` pre-results answers (zero double-counting; optional post-results further deepening continues to use `deepen_delta`).
- [ ] `QuizResultsCompass.tsx` and `shareCard.ts` updated to Contract P (`#FEFDFC` / `#F8F9FA`).
- [ ] `quiz-flow.test.ts`, `quiz-stats.test.ts`, `tsc --noEmit`, and `eslint` pass cleanly; `docs/v0.2.1-quiz-ux.md` complete; zero `next build` or `git commit`.
