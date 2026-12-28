# Cost estimate: full re-score with the frozen evidence packet (P2-9)

Status: **estimate for an owner decision**. Nothing is re-scored. Written 2026-12-20 (tandem run v0.3.3).

## What a re-score does

P2-9 (frozen masked evidence packet before Stage 3) changes how future batches are scored:

1. A separate retriever role builds one masked, hashed evidence packet for each claim (`claims_v1/packets.py`).
2. Both model families get the same packet and the same Stage 3 instruction. A cited id must come from the packet.
3. Reconciliation and Stage 4 (the blind arbiter) run as before.

A full re-score applies this to the claims of v0.3.3 that can have a score.

## Inputs (measured on batch 004b, 34 claims, 2026-12-19)

| Role | Tokens | Tokens for each claim |
|---|---|---|
| Gemini scorer (`gemini-4-neon-xhigh`, Antigravity) | 1,742,098 | about 51,000 |
| Claude scorer (Opus 5.5, Claude Code subagent) | 670,035 | about 20,000 |
| Stage 4 arbiter | — | about 11,000 for each escalated claim |

The retriever role is new. I estimate it from the calibration scorers of 2026-12-20, which searched and read sources: about 20,000 tokens for each claim.

## Estimate

| Item | Claims | Tokens |
|---|---|---|
| Retriever | 138 | about 2.8 M |
| Gemini scorer (with packet, less search) | 138 | about 5.5 M |
| Claude scorer | 138 | about 2.8 M |
| Stage 4 (about 30 % escalated) | about 41 | about 0.5 M |
| Rewrite of the 13 normative claims to testable propositions (optional) | 13 | about 0.3 M, plus their scoring |
| **Total** | | **about 12 to 14 M tokens** |

- 138 is the number of evaluated claims of v0.3.3 (151 claims minus 13 normative claims).
- API cost: USD 0 when the work runs on Claude Code subagents and Antigravity quotas, as for v0.3.2. No Opus through the Anthropic API (owner rule of 2026-12-18).
- Quota: about 8 M Gemini tokens is a large share of the Gemini plan (44 % left on 2026-12-20). Spread it over 2 or 3 days, or move the retriever to Claude.
- Time: about 6 to 10 hours of wall time with 4 Claude subagents and 2 Antigravity agents in parallel.

## Owner decisions

1. Re-score all 138 claims, or only new batches.
2. Rewrite the 13 normative claims as testable propositions and score them. This keeps the feasibility signal of claims such as Dupont-Aignan (11.0, high).
3. Which family runs the retriever role.
