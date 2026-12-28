# Plan: a site that says clearly what it checks (veracity home)

Date: 2026-12-27. Status: built and tested. The owner asked for the release on 2026-12-28 (v0.3.5). Branch: `claude/veracity-home`, cut from `d8576b9`.
Run folder: `/Users/alexk/.cache/tandem/french-elections-veracity-home-2026-12-27-1626` (Carbon answers, briefs, screenshots).
Models: Gemini Carbon High for the brainstorm (Carbon has no Extra High level in `agy`). Claude Opus 5.5 medium for the implementation (owner request).

## 1. Goal (owner, 2026-12-27)

- More passages and opinions as the base of the work.
- A site that is clear about its goal: to check if the statements of the candidates are true.
- A home page that is clean and as clear as `chiffrage2027.fr`, without its generic look.
- A more creative display of the statements, with a verdict that is easy to read.

## 2. Decisions

| # | Decision | Reason |
|---|---|---|
| 1 | The home title is a question: "Présidentielle 2027 : qui dit vrai ?" (changed on 2026-12-28; before: "Ils l'ont dit. Est-ce vrai ?"). | The owner wants a title that is clear for a first visit. It names the election and the goal. |
| 2 | One statement fills the first screen. Its verdict shows at once. | A reader sees a complete check in 5 seconds. |
| 3 | The form is a note in the margin. The tested words have an ochre line. The note gives the answer and one sentence of evidence. | The form comes from the content: a text and its correction. |
| 4 | One question for each statement: "Les preuves confirment-elles cette affirmation ?" Five answers: Non, Plutôt non, En partie, Plutôt oui, Oui. | A question for each type turns some answers around (example: `clm-2026-retailleau-03`, found by Carbon). |
| 5 | "On ne peut pas trancher" (9 statements) and "Choix de valeur" (13) have no place on the scale. | Missing proof is not a contradiction. |
| 6 | Only the exact words of the candidate get quotation marks. | 42 of 151 stored quotes are the words of a journalist or a text in the third person. |
| 7 | The home page shows no ranking and no percentage for a candidate. | Only 17 of 66 pairs of candidates are separable at 95 %. |
| 8 | One statement for each candidate in turn, drawn by date. | Equal treatment. |
| 9 | Each statement has its own address. The address names nobody. | Sharing, and the masked mode. |
| 10 | The map moves to `/boussole`. | It answers another question. |

Rejected: a title such as "Programmes et annonces de 2027 face à l'état des savoirs" (Carbon). It does not make a reader want to continue. Rejected: a table of 12 candidates and 8 subjects as the first screen (abstract marks before one human sentence).

## 3. Packages

| ID | Result | Files | Needs | Status |
|---|---|---|---|---|
| P0 | Verdict words, statement view, display text of 151 claims | `web/src/lib/{verdict,statements}.ts`, `data/processed/claim_display.json`, `pipeline/scripts/build_claim_display.py` | none | done |
| S | The statement with its margin note, three sizes | `web/src/components/statement/` | P0 | done |
| F | The field of all checked statements | `web/src/components/home/EvidenceField.tsx` | P0 | done |
| N | Menu, `/boussole`, `/candidats`, sitemap, page titles | `MastheadNav`, `messages/`, routes | P0 | done |
| Q | The 375 quoted positions on the candidate pages | `web/src/components/candidates/PositionsSection.tsx` | P0 | done |
| H | Home page | `app/[locale]/page.tsx`, `components/home/` | S, F, N | done |
| V | `/verifications` and one page for each statement | `app/[locale]/verifications/` | S, N | done |
| C | The same display on candidate and subject pages, method text | `ClaimExplorer`, themes, methode | S, Q | done |
| Z | Review, browser checks, documents | all | all | last |

## 4. More evidence (not started, owner decision)

Facts, measured on 2026-12-27:

- The project stores 2,954 documents (1.88 million words) and the captions of 312 videos (1.96 million words).
- Only the text near the 40 quiz questions was read for checkable claims.
- The claim step kept the levels S1 (exact words) and S2 (own site). It dropped S3 (site of the party that the candidate leads): 813 checked passages. S3 holds 39 of the 40 quotes of Lisnard and 25 of the 26 quotes of Villepin.
- 117 marked extracts are not used, but all are for candidates that already have many claims.

Proposal: read all stored text for checkable claims, with S3, the same limit for each candidate and subject, and no extra search for one candidate. Carbon estimates 110 to 145 new scored claims for about 31 million plan tokens and 0 USD of paid API. The rules must be a new deviation, committed before the first reading.
