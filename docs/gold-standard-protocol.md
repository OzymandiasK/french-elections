# Human gold standard protocol

**Status:** draft for the owner. **Package:** P3-15. **Language:** Simplified Technical English (ASD-STE100 style).

## 1. Goal

The model scores have no human reference. This study gives them one.
Two blinded French policy experts code a sample of 40 claims.
We compare the expert scores with each other and with the model scores.
We use the result to report the real accuracy of the model scores.
The owner recruits the experts. This document does not run the study.

## 2. Experts

### 2.1 Profile
- The expert has a doctorate or 5 or more years of work in public policy, economics, law, or public health.
- The expert reads French and English.
- The expert knows INSEE, Eurostat, Cour des comptes, and academic evidence.
- The two experts must work in different institutions.

### 2.2 Conflict of interest
- The expert is not a member of a party. The expert did not work for a candidate or a campaign in the last 5 years.
- The expert did not give money to a campaign in the last 5 years.
- The expert did not write a source that is in the evidence packet of a claim. If the expert did, the expert tells the owner. The owner removes that claim for that expert.
- The expert signs a conflict-of-interest form before the study.
- The expert must not talk with the other expert about the claims until the reconciliation meeting.
- The expert must not use the model, an AI tool, or a public fact-check to find a score.

## 3. Blinding

The expert sees only:
1. the neutral proposition in French and in English;
2. a frozen evidence packet: the title and the link of each citation, with an archived copy of each page.

The expert does not see:
- the candidate, the party, or the source of the claim;
- any model score, band, or consensus level;
- the other expert's work.

The sample file `sample_blind.json` has no identity field. Each claim has an opaque id.
The owner keeps `sample_key.json`. The owner does not open it until both experts finish the independent coding.
The manifest (SHA-256) of both files is published before the coding starts. This proves that the sample did not change.
Experts must not search for the claim outside the packet. If an expert thinks that the packet is not enough, the expert writes this in the free note.

## 4. Coding sheet

The expert fills one row for each claim.

| Field | Values |
|---|---|
| Support score S | Integer 0 to 100 |
| Band | 1 (0–19), 2 (20–39), 3 (40–59), 4 (60–79), 5 (80–100). The band must match S. |
| Consensus level | `high`, `moderate`, `contested`, `insufficient_data` (definitions in `docs/methodology.md` section 2.2) |
| Claim type check | Agree with the shown type, or choose another: `empirical_fact`, `causal_policy`, `fiscal_legal_feasibility`, `normative_value` |
| Normative flag | Yes if the claim is mostly a value statement, not a testable fact |
| Evidence tier of each source | 1, 2, 3, or 4 (definitions in `docs/methodology.md` section 3) |
| Free note | Text, optional |
| Time spent | Minutes |

Rules for coding:
- Score the proposition, not the person who said it.
- Use only the evidence packet.
- Use S = 50 only when the evidence is truly mixed. Do not use it to avoid a decision.
- If the claim is normative, set the flag. Still give S, or write "n/a" if S has no meaning.

## 5. Training

- Each expert codes 5 practice claims. The 5 claims are not in the sample.
- The owner chooses the 5 claims with the same script and a different seed, and removes any sample claim.
- Both experts and the owner meet once. They compare the practice scores and read the rubric together.
- The owner does not tell the experts the model scores of the practice claims.
- The rubric does not change after the training.

## 6. Coding and reconciliation

1. Each expert codes all 40 claims alone. The expected time is 20 to 30 minutes for each claim.
2. Each expert sends the sheet to the owner. The owner locks the sheets (SHA-256).
3. The owner finds the claims where:
   - the scores differ by more than 15 points, or
   - the consensus levels differ.
4. The two experts hold one reconciliation meeting for these claims only. The owner leads the meeting. The owner does not show the model scores.
5. The owner records the final value and the first value of each claim. Both values stay in the data.
6. The experts do not change the claims that have no disagreement.

Metrics for expert agreement use the **first** (independent) scores. Metrics for expert-vs-model use the **reconciled** score. The report also gives expert-vs-model results with the independent mean of the two experts.

## 7. Metrics

All metrics have a bootstrap 95 % interval (10 000 resamples of claims, fixed seed).

| Metric | Definition |
|---|---|
| Krippendorff alpha (interval) | Between the two experts, independent scores |
| Expert-vs-model mean absolute difference (MAD) | Mean of the absolute difference between the reconciled expert score and the model score |
| Band agreement | Share of claims with the same band (also: within one band) |
| Spearman rho | Between the reconciled expert score and the model score |
| Consensus agreement | Share of claims with the same consensus level |
| Claim type agreement | Share of claims where the expert agrees with the type |
| Bias | Mean of (model score minus expert score), by domain and band |

### 7.1 Pre-registered success thresholds
The owner publishes these thresholds before the coding starts. They do not change.

| Test | Threshold |
|---|---|
| Alpha between experts | at least 0.67 (lower bound of the interval is reported, not tested) |
| Model-vs-expert band agreement | at least 60 % |
| Model-vs-expert MAD | at most 15 points |
| Spearman rho | at least 0.70 |
| Absolute mean bias | at most 5 points |

If the experts do not reach alpha 0.67, the model comparison is *inconclusive*. We then report this and do not make a claim about model accuracy.

## 8. Sample size

- 40 claims is a compromise between precision and expert time (about 14 to 20 hours for each expert).
- With 40 claims, the 95 % interval of a band agreement near 60 % is about ±15 points. This is enough to see a large failure. It is not enough to see small differences.
- An alpha estimate with 40 items and 2 coders has a wide interval. We treat it as a check, not as a precise value.
- If the owner has more budget, 50 claims gives a narrower interval. The script supports `--n 50`.
- The sample is stratified by domain and claim type, and it is balanced across candidates (no candidate has more than ceil(n/12)+1 claims). This prevents one candidate or one domain from driving the result.
- Normative claims are out of the sample, because the model does not score them.
- The seed is 20261220. The owner publishes the seed and the manifest.

## 9. Data handling

- GDPR applies. The owner is the controller.
- The expert names are not published without written consent. Without consent, the report says "Expert A" and "Expert B".
- The experts give only professional data. The owner does not collect any other personal data.
- The owner pays each expert a fair fixed fee. The fee does not depend on the scores. The owner states the fee in the contract.
- The key file, the signed forms, and the contracts are stored encrypted, in a restricted folder. They are not in the public repository.
- The coded sheets are stored without the expert name (use Expert A and Expert B). The link between name and letter is in the restricted folder.
- After publication, the owner keeps the personal data for as long as the law or the contract needs it, then deletes it.
- The anonymous coded data and the analysis script are published as open data.

## 10. What changes on the site

The owner decides from the results, using the thresholds in section 7.1.

| Result | Action |
|---|---|
| All thresholds met | Publish the results on the methodology page. Keep scores as they are. |
| Band agreement < 60 % or MAD > 15 | Add a visible warning on the scores. Show wider uncertainty. Review the prompts. |
| Bias > 5 points in one direction | Apply no silent correction. Publish the bias. Review the prompts and run again. |
| Disagreement in one domain only | Mark the scores of that domain as "low reliability". |
| Alpha < 0.67 between experts | Report that the rubric is not reliable. Revise the rubric. Plan a second study. |

The site never changes a single score by hand. A change needs new evidence and a new run (the rule in `docs/methodology.md` section 7).
The site always shows the study results and its limits (40 claims, 2 experts).

## 11. Timeline

| Week | Step |
|---|---|
| 0 | The owner freezes the claim file and runs the sample script. The owner publishes the seed, thresholds, and manifest. |
| 1–2 | The owner recruits the experts and signs the forms and contracts. |
| 3 | The owner builds the evidence packets (frozen copies of the pages). |
| 3 | Training on 5 practice claims. |
| 4–6 | Independent coding. |
| 7 | The owner finds disagreements. The reconciliation meeting happens. |
| 8 | The owner unseals the key and runs the analysis. |
| 9 | The owner writes the report and publishes it. The owner updates the site. |

## 12. Reproduction

```
cd pipeline
.venv/bin/python scripts/gold_sample.py \
  --claims ../data/processed/claims.json --out-dir ../data/gold
```

Same inputs give the same files. Compare the SHA-256 values with `manifest.json`.
