# Plan: correct the privacy text (2026-12-27)

## Goal
Make each privacy sentence of the site true and short, in French and English. Do not change what the app does.

## Facts
- The browser sends the answers, the position and the first candidate when the results open. It sends later answers when the reader returns to the results.
- The server adds them to counters in Firestore. It does not write an IP address there.
- The Cloud Run request log keeps the IP address, the time, the browser type and the page address of each request for 30 days. It does not keep the answers.
- A shared link contains a position and at most three percentages. The log keeps the address of a shared link that a person opens.
- reCAPTCHA is off (`RECAPTCHA_ENTERPRISE_ENABLED=false`).
- With few participants, one shard can contain the answers of one person. Do not call the counters "strictly anonymous".

## Steps
1. Make a table of all promises with the evidence.
2. Write the new sentences. Put them in the quiz intro and at the checkpoint, before the answers go out.
3. Correct the legal page, the method page, the API note, the documents and the code comments.
4. Add `web/tests/privacy-claims.test.ts`. It fails if an old promise comes back.
5. Run the tests, the build and a browser check with invented answers on a local memory store.
6. Ask the owner for the release decision.

## Limits
- No push, pull request, merge, release or cloud change before the owner says yes.
- No new button and no consent step. This is a question for the owner.
