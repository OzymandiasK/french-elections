# Retrieval protocol v1: deviations

Protocol section 14 asks for one line for each deviation: what, when, why, which cells, and if the values were known at that time.

| # | Date (UTC) | What | Why | Cells | Values known? |
|---|---|---|---|---|---|
| 1 | 2026-12-18 01:00 | The speaker rule of gate G11 (the Gemini video check) does not use face or voice recognition. A speaker agrees through a banner or words, or as the single interviewee of a guest video. | The limits of the run forbid face and voice recognition. The first live test showed that the model named speakers by recognition. | All video quotes | No |
| 2 | 2026-12-18 01:30 | Part B (new claims) is approved after the lock. The screener of part A does not ask the claim question of section 11.1. A separate masked claim marker asks it on the accepted extracts. | The screener instruction is in a locked script. A change would break the replay hashes. The marker is masked as the screener is. | No stance cell | No |
| 3 | 2026-12-18 02:10 | `run.json` was written a second time, on the same Paris day. Seed, T0 and first domain are unchanged. Only the hashes of `clean.py` and `freeze.py` changed. The first file is kept in the run folder of the orchestrator. | The real freeze stopped on two code faults (a `<meta>` tag without a name; a short answer from the Sénat ZIP). The import of the owner files did not take plain text. No document was frozen before the fix. | All cells | No |
