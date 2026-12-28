# Retrieval protocol v1: how the project finds and selects candidate material

**Status:** stage 2, part A approved by the owner on 2026-12-17. `D49` accepted on 2026-12-17. `D37` revised by the owner on 2026-12-18: the captions find the passages, and Gemini 3.8 Flash on Vertex AI checks each video quote that is published (gate G11). Nothing in the corpus has changed.
**Date:** 2026-12-17. **Branch:** `tandem/retrieval-protocol`.
**Plan and staffing:** [`docs/plans/retrieval-protocol-v1-plan.md`](./plans/retrieval-protocol-v1-plan.md).

| File | Content |
|---|---|
| [`protocol/retrieval-v1-frame.json`](./protocol/retrieval-v1-frame.json) | The fixed source frame: sites, channels, press hosts, limits, excluded outlets with the measured reason |
| [`protocol/retrieval-v1-codebook.json`](./protocol/retrieval-v1-codebook.json) | The 40 items cut into clauses, the find pattern and the live query of each item |
| [`protocol/retrieval_v1_value.py`](./protocol/retrieval_v1_value.py) | The rule that changes clause codes into a value, with test cases |

## 0. Purpose, terms and reasons

This protocol gives evidence for the 40 quiz positions of the 12 active candidates. It also gives a pool of checkable claims for the veracity score. A third person must be able to repeat it and get the same documents, the same passages and nearly the same values.

| Term | Meaning |
|---|---|
| Cell | One candidate and one quiz item. There are 12 × 40 = 480 cells. |
| Frame | The fixed list of sources in `retrieval-v1-frame.json`. |
| T0 | The date and the hour of the freeze. |
| Document | One web page, one PDF, one video or one speech, stored with its hash. |
| Passage | About 250 words of one document around a match of the find pattern. |
| Statement | A passage that passes the screening rules of section 4. |
| Clause | One demand inside a quiz item. An item has from 1 to 4 clauses. |
| Packet | The masked statements of one cell, as the coders see them. |

### 0.1 Why the present positions need this work

These facts come from the files of `v0.2.0` and from a test on 2026-12-17.

- 418 of 480 cells have a value. 224 of these 418 have no quote: 162 of 162 in `core_15` and 62 of 256 in `deepen_pool`.
- No position stores a date, a speaker or an earlier position.
- The same worker searched and coded. Each worker had one political family. There was no second coder, so no agreement number exists.
- No position cites a national newspaper, a radio or a YouTube video. About 80% of the 820 citations go to campaign and party sites. Most others go to two parliamentary channels (`publicsenat.fr` 77, `lcp.fr` 32).
- Four test coders (two Claude models, two Gemini models) coded 30 stored quotes, with the candidate masked. With the rules of section 6, all four found that the quote does not support a value in 8 of 30 cells. All four found the opposite sign in 2 of 30 cells.
- Some stored quotes are the words of a journalist or of another person. Example: `q-deep-04` for Zemmour uses a sentence about his spokesperson.

The test used one quote of about 18 words for each cell, so it does not prove that the values are wrong. It proves that the stored evidence does not show them.

### 0.2 The sequence

1. **Freeze.** Scripts download the same kinds of documents for each candidate.
2. **Find.** Two channels search all documents: fixed patterns, and a complete reading by a model.
3. **Check the speaker.** Scripts and one role that sees the names decide who speaks.
4. **Screen.** A model reads each masked passage and gives it one disposition code.
5. **Select.** A script chooses the statements of each packet.
6. **Code.** Two coders of two model families code each clause. A script computes the value.
7. **Adjudicate.** A third model decides the differences.
8. **Verify, compare and publish.** Scripts check each quote and URL. Then the new values are compared with the old values.

No agent decides where to search. No agent that searches also codes. No agent that knows a name gives a value.

### 0.3 What is deterministic

The owner asked for a deterministic method. A script gives the same result each time. A model does not, also with the same input. So the rules are:

1. Every choice is a script with a fixed seed: documents, order, passages, selection, clause code, value, public quote.
2. A model only reads, marks and codes. It never chooses a source, a statement or a value.
3. Each model output is locked with a hash before the next step reads it.
4. **Replay test:** one command computes all values and `evidence.json` again from the locked files. Two runs must give the same bytes. This is a gate before publication.
5. The protocol measures the part that is not deterministic: the recall test, the second screening and the second coder.

## 1. Source frame

### 1.1 Streams

| Stream | Content | Limit for each candidate |
|---|---|---|
| O | Official sites of the candidate, and the site of the party that the candidate leads | 300 pages |
| V | Video interviews of 600 seconds or more, with captions | 8 for each outlet group, 40 in total |
| P | Floor speeches in the Assemblée nationale, the Sénat and the European Parliament | 40 speeches |
| W | Open press pages from 6 hosts | 10 for each outlet group |

The complete list of hosts and channels, with the reason for each one, is in the frame file. The frame holds 21 YouTube channels in 5 groups: public, private general, left line, right line, other. It holds 6 press hosts in 4 groups.

### 1.2 Balance rule

1. The limit is the same for each group and for each candidate.
2. A free place in one group stays free. It never goes to another group.
3. An outlet with an editorial line stays in stream W only while the opposite line also has a working host. If `valeursactuelles.com` fails, remove `mediapart.fr` and `huffingtonpost.fr`, and the opposite.
4. Before the freeze, send one control query to each outlet. Remove an outlet that fails for all 12 candidates, and log the reason.
5. Do not add an outlet after the freeze.

The balance is a balance of limits. Supply is not equal: the left group has 1 interview for Dupont-Aignan and 62 for Le Pen. Section 9 shows how to report this.

### 1.3 Access rules

- Obey `robots.txt`. Send at most 1 request each 2 seconds to one host.
- Do not bypass a paywall, a CAPTCHA or a bot wall. Use only the open part of a page.
- Log a page that is closed with the code `A_paywall`, `A_wall` or `A_robots`.

`retrieval-v1-frame.json` lists the excluded outlets. The main result of the test on 2026-12-17 is that 18 large press sites refuse our tools. Their absence comes from access, and not from a judgement.

### 1.4 What is outside the frame

- **Parliamentary votes.** The project compares positions with votes in `parliamentary_consistency.json`. If votes also set positions, that comparison becomes circular.
- **Search engines as the main tool.** The Claude search tool refuses ten large press domains and accepts `cnews.fr`, `europe1.fr` and `lejdd.fr`. A count from it shows the tool and not the candidate.
- **Social network posts.** We have no equal access for 12 candidates.

## 2. Dates

1. Lock the frame, the codebook, the scripts and the two fact tables first. Write their hashes in `run.json`.
2. **T0 is 00:00 (Paris) of the day after this lock.** The operator cannot choose it. Use one T0 for all 12 candidates.
3. The seed is `fe-retrieval-v1` + the date of T0. Nobody knows it before the lock.
4. The coding window runs from **2024-07-08** to T0. This is the first day after the last general election.
5. The freeze must end in 48 hours after T0. A document with a later date is out.
6. A dated text has its publication date. A video has its upload date.
7. A campaign page or PDF without a date takes the first date that exists in this list. Set the flag `date_estimated`.
   1. The first Wayback capture that holds the same extract.
   2. The day of T0, if no capture holds it.

   Do not use `lastmod` for this, because a site can write it again for all pages. If the result is before the window, use the first day of the window, because the text is still online.
8. A programme for the election of 2022 or an earlier one is out of the window, also when it is still online. Reject it with `D_out_of_window`. If a newer interview contradicts a campaign page that is online at T0, the interview sets the value. Publish the flag `programme_differs`.
9. A press page without a date is rejected with the code `D_no_date`.
10. A statement from before the window never sets a value. Store it only as history, with the flag `before_window`.
11. A statement from before the official start of a candidacy has the flag `before_candidacy`. It counts, for all candidates in the same way.

Section 6.3 gives the rule for a changed position.

## 3. Search procedure

Do the steps in this order. Order the candidates by `sha256(seed + candidate_id)`. Never order them by name, party or polls.

Before the freeze, make two fact tables with a source for each line: the law in force for each of the 40 items, and the party leaders and official candidates with start and end dates. A second agent checks them.

### 3.1 Freeze

**Stream O**
1. Read the sitemap of each official host. If there is no sitemap, read the links of the home page to a depth of 2.
2. Remove pages of these types: legal, privacy, donation, shop, login, tag, author, local federation.
3. Take first the pages whose path holds `programme`, `projet`, `propositions`, `mesures` or `priorites`. Then take the other pages, newest first, to the limit. Each official host gets an equal part of the 300 places. Free places go to the other host of the same candidate.
4. Download linked PDF documents that have the candidate or the party as their publisher. Extract their text. A PDF counts as one page for the limit.

**Stream V**
1. For each channel, run one channel search with the exact full name of the candidate. Read at most 120 results.
2. Keep videos of 600 seconds or more whose normalised title holds the `title_key` of the frame file.
3. Read the metadata. Keep videos with an upload date in the window and French captions.
4. Run the guest check of section 4.2. Keep videos in which the candidate speaks.
5. In each group, take the 4 newest. Then take 4 from the rest by the order of `sha256(seed + video_id)`.

**Stream P**
1. Read the official open data for the floor speeches of candidates with a mandate or a government post in the window.
2. Take the 40 longest speeches. Candidates without a mandate have an empty stream P. Report this.

**Stream W**
1. Read the sitemap files of each press host.
2. Keep pages with a date in the window whose path holds the `slug_key` of the frame file. Remove tag, author and topic pages.
3. In each group, take the 5 newest and 5 from the rest by the seeded order.

**All streams**
1. Extract the main text. Remove a block of text that occurs on 3 or more pages of one host.
2. Store the text, the URL, the date, the type and the SHA-256 hash in `documents.jsonl`.
3. Lock the list. Write its hash in the run file.

### 3.2 Find: two channels

**Why two.** On 2026-12-17 the first patterns matched only 61% of the 194 stored quotes. After one repair they still found only 67% of the extracts that a complete reading of 33 documents found. They missed all 3 extracts of Riner, because his words are general. A pattern alone gives false empty cells. A model alone is not repeatable. So use the union.

**Channel 1, patterns**
1. Normalise each document with the function that the codebook describes.
2. Apply the `find_regex` of each of the 40 items to each document.
3. Cut a passage of 250 words around each match. Merge passages that overlap.

**Channel 2, complete reading**
1. Mask the documents as in section 6.1. Mix the documents of all candidates in seeded order. Make batches of about 60,000 words.
2. A reader reads each document completely. It sees the 40 statements, but not the patterns and not channel 1.
3. The reader lists each extract that states a position on an item, or a proposal that cannot exist together with it. It does not write a direction.
4. A script checks that each extract is an exact copy. Then it cuts a passage of 250 words around the extract.

**Union**
1. Join the two lists. Store for each passage which channel found it.
2. Remove duplicates: the same hash, or a similarity of 0.90 or more. Keep the copy with the highest level of section 4.1, then the newest date. Store the other URLs.
3. In each cell, put first the passages of channel 2, newest first. Then put the other passages in turn from O, V, P and W, newest first.

### 3.3 Live queries for the weak cells

A cell gets exactly the 3 queries below if one of these lines is true after section 4:

- a core clause of the item has no statement
- a core clause has only statements from more than 12 months before T0

`{name}` is the full name, and `{q}` is the `live_query_fr` of the item.

| Nr | Tool | Query |
|---|---|---|
| L1 | Web search, limited to the official hosts of the candidate | `{name} {q}` |
| L2 | Web search, limited to `publicsenat.fr` and `lcp.fr` | `"{name}" {q}` |
| L3 | YouTube search, 20 results, filtered to the 21 channels of the frame | `{name} {q}` |

Open the first 5 results of each query that are not in the list of documents. Write them in a second locked list, `documents_live.jsonl`. They pass the same date rules, speaker check and screening. Then stop.

### 3.4 Recall test

1. Take by seeded order 5 documents for each candidate: 2 from O, 2 from V, 1 from P or W. This gives 60 documents.
2. A reader of another model reads them completely, with the instruction of channel 2. It does not see the results.
3. A script computes recall: the part of these extracts that the union also found.
4. If recall is 0.90 or more in total and no candidate with 5 or more extracts is below 0.75, go on.
5. If not, read the documents of channel 2 a second time with new agents, for all 12 candidates, and add the results. Test again on 5 other documents for each candidate, or on all other documents if fewer exist. Publish both numbers.
6. If the second test fails, stop and ask the owner.

## 4. Inclusion and exclusion

### 4.1 Who speaks

| Level | Source | Use |
|---|---|---|
| S1 | The words of the candidate: a direct quote, an identified voice in a video, or a floor speech | Accept |
| S2 | A text on the campaign site, or a programme that the candidate signs | Accept |
| S3 | A text of the complete party, while the candidate leads this party or is its official candidate for 2027 at the date of the text | Accept only if S1 and S2 are empty for the clause. Set the flag `party_only`. |
| none | Spokesperson, ally, coalition, local federation, former party, journalist, adviser | Reject with `R1_not_candidate` |

For Glucksmann, a text of the Parti socialiste is not S3. For Zemmour, a text of Sarah Knafo is not S1. The table of party leaders from section 3 decides this. Marine Le Pen, Jean-Luc Mélenchon and Dominique de Villepin have no formal title of party president, so the second half of the rule applies to them. The start of a candidacy is the first clear public statement of the candidate, for all 12. A party nomination is a separate date and does not start S3. The owner checks the 12 lines of the table before the lock.

### 4.2 Guest check for videos

1. Read the title, the description and the first 300 words of the captions.
2. Decide: `guest`, `not_guest` or `unsure`.
3. For `unsure`, read the name banner on the storyboard images. Use only the written name. Do not recognise faces or voices.
4. If the result stays `unsure`, reject the video with `V_unsure`.

Captions do not mark the speaker. So each passage also needs a speaker decision from its context. If the host can be the speaker, reject with `R4_speaker_unclear`.

### 4.3 What the text must be

| Case | Rule |
|---|---|
| Direct quote | Accept if the quoted words alone, at least 6 words, show the position. |
| Paraphrase by a journalist | Do not accept. If it names a source inside the frame, open this source one time. Code: `R5_paraphrase`. |
| Question or summary by the host | Reject: `R1_not_candidate`. |
| "Yes" or "no" to a question | Accept if the question and the answer are in the passage. Store both. |
| Irony, joke, report of the opinion of another person | Reject: `R6_not_own_position`. |
| Conditional ("if X, then I will do Y") | Accept with the flag `conditional`. The coder can use only a partial code. |
| Past action without a present position | Reject for the value: `R7_past_only`. Store as history. |
| Criticism of a government without a position on the clause | Reject: `R2_off_clause`. |
| A concrete proposal that cannot exist together with the clause | Accept. Example: "departure at 65" opposes "lower the age to 60 or 62". |
| Support for the law in force, when the clause would change it | Accept as opposition. The table of the law in force from section 3 decides what the law is. |
| Context that is too short to understand the direction | Reject: `R3_context`. |

### 4.4 Speaker check and screening

The speaker check needs the names. The judgement of relevance does not. So two roles do them.

1. **Speaker check, with names.** A script gives S2 or S3 to stream O and S1 to stream P. One role decides the level of each passage from V and W. It sees no quiz item. A second checker repeats 10% of its rejections for each candidate, with at least 10 passages and 5 videos. More than 5% difference: repeat the check for all 12 candidates.
2. **Screening, masked.** A script masks the passages that have a level. The screener gets batches of about 160 passages from one policy domain. Each batch mixes all 12 candidates in seeded order.
3. The screener writes one line for each passage: clauses addressed, flags, exact extract, code, checkable claim or `null`. It does not write a direction or a value.
4. Screen the first 24 passages of each cell. If a core clause has no statement from the 12 months before T0, screen the next 24. Stop at 72 or when no passage is left.
5. **Second screening.** Another screener repeats a random 10% of the accepted passages, a random 10% of the rejected passages, and all rejected passages of the cells without a statement. It does not see the first result.
6. Compute the disagreement in total, for each domain and for each candidate. If one of them is above 5% with at least 5 cases, screen this domain again for all 12 candidates with a corrected instruction.

## 5. Selection when many statements qualify

A script selects. No agent chooses a "good" quote.

1. Group the statements of a cell by clause. One statement can belong to more than one clause.
2. For each clause, sort by level (S1 and S2 before S3), then by date (newest first), then by `sha256(seed + passage_id)`.
3. For each clause, take the first 2 statements from different documents. If only one document exists, take one statement.
4. For each clause, add the oldest statement in the window if it is 12 months or more older than the newest one. It shows a possible change.
5. A packet has no other limit. With 4 clauses it has at most 12 statements.
6. Write all statements that were not selected in `selection.jsonl` with their position in the order.

**Public quote.** After the lock of the codes, a script chooses it:

1. Take the core clauses in the order of the codebook. Take the first one whose final code has the side of the value. For the value 0 from `balance`, take the first clause with `balance`.
2. Take the newest selected statement that has this code. It goes into the field `verbatim_quote_fr`.
3. For the value 0 from a mix, take the newest statement of the two sides. The evidence file holds both sides, because the seed file has place for one quote only.

## 6. Coding

### 6.1 What the coders see

The coders see the statement of the item, its clauses, and the packet. The candidate, the party, the allies, the books, the offices and the city are replaced by neutral words such as `[CANDIDAT]` and `[PARTI]`. Each statement has its age in days before T0. The coders do not see the old value, the old rationale, the source or the other coder.

The coders must not use what they know about a person, a party or a political family. The text in the packet is the only permitted basis.

### 6.2 Clause codes

| Code | Use it when the text … |
|---|---|
| `support` | clearly asks for the clause or approves it |
| `support_partial` | approves a smaller, narrower or conditional version |
| `oppose` | clearly rejects the clause, or proposes a measure that cannot exist together with it |
| `oppose_partial` | rejects a part, or sets conditions that mostly block it |
| `balance` | clearly takes a middle position or refuses to choose |
| `null` | does not speak about the clause |

Silence is always `null`. It is never `balance`. Each code needs the number of the statement that supports it, and a reason of at most 20 words.

### 6.3 More than one statement on a clause

Each coder codes each statement alone. Then a script makes one code for each clause and each coder. The directions are `support`, `oppose` and `balance`.

1. The newest statement sets the direction.
2. The code is the strongest one with this direction in the 12 months before the newest statement. If the newest one is weaker, set the flag `weaker_later`.
3. If an older statement has another direction, set the flag `changed` and store the old one as history.
4. If a statement of the 30 days before the newest one has another direction, set the flag `contradiction`. The provisional code is `balance`.

The agreement of section 6.6 uses these codes, before an adjudicator works. After the lock, the adjudicator decides each `contradiction`. If no clear last position exists, `balance` stays.

### 6.4 The value

The script [`retrieval_v1_value.py`](./protocol/retrieval_v1_value.py) computes the value. No coder writes a number. The table shows support. Opposition has the mirror values.

| Final clause codes | Value |
|---|---:|
| All core clauses have `support`, and nothing below is true | +1 |
| More core clauses on the support side, but one is partial, silent, balanced or opposed | +0.5 |
| All core clauses have `support`, but another independent clause is opposed or balanced | +0.5 |
| All core clauses have `support`, but the means or the concession is refused | +0.5 |
| Support and opposition on an equal number of core clauses, or only `balance` | 0 |
| No core clause has a code | `null` |

- `independent`: a demand that can stand alone. `means_of_A`: how to do the demand. `concession`: the price or the rejected alternative that the item accepts ("quitte à", "plutôt que").
- `core`: only core clauses set the side. Example: "more local police" alone does not give a value on "prefer alternative sentences".
- Silence on a clause that is not core, on the means or on the concession does not lower a value.
- The means and the concession have no mirror rule. A person who refuses the demand does not say how to pay for it. 11 items have such clauses: 6 with polarity +1 and 5 with −1.
- The old rule for compound items in [`v0.2.0-deepen-stances.md`](./v0.2.0-deepen-stances.md) stays valid. This table makes it exact.

An agent that saw only the 40 statements cut the clauses. It saw no position and no name. The codebook uses its cut for 32 items. For 8 items it keeps the first cut of the orchestrator, who knew some old positions: `q-core-09`, `q-core-15`, `q-deep-01`, `q-deep-02`, `q-deep-12`, `q-deep-14`, `q-deep-15` and `q-deep-22`. The field `cut` gives each reason. The owner must check these 8 before the lock.

### 6.5 Types of `null`

| Type | Meaning |
|---|---|
| `null_searched` | The complete procedure ran, and no statement qualified. |
| `null_off_clause` | Statements exist, but none has a code on a core clause. |
| `null_access` | More than half of the documents of the candidate in a stream failed for technical reasons. |

The site can then say: "We searched N documents with this procedure, and found no position." It must not say: "The candidate has no position."

### 6.6 Two coders, agreement and adjudication

1. Coder A is a Claude model. Coder B is a Gemini model. They get the same packets in two different seeded orders. The Claude steps that need only their input (reading, recall reading, speaker check, screening, second screening, coder A, adjudication) run through the Anthropic Message Batches API at effort `medium` (owner decision, 2026-12-17). The run file records the exact model id, the effort and the hash of each instruction.
2. Lock both files with a hash before a person or an agent compares them.
3. Compute these numbers on the 480 cells, before the adjudication:
   - **kappa:** Cohen's kappa with two categories, "value" and "`null`". Cells with an empty packet do not count, because no coder sees them. The project has no function for it, so P0b adds one.
   - **alpha:** `krippendorff_alpha(..., level="ordinal")` on the cells that both coders valued.
   - the number of opposite signs
4. `krippendorff_alpha` ignores a cell if one coder gives `null`. So always show kappa together with alpha.
5. **Gate on the total:** go on if alpha and kappa are 0.80 or more. From 0.67 to 0.80, publish with a warning. Below 0.67, stop.
6. **Report for each domain and each candidate.** A domain below 0.67 gets a better codebook, and two new coders code it again for all 12 candidates. For a candidate, publish the mean difference A − B.
7. A third model that is not coder A and not coder B decides each clause with a difference. It sees the packet and both reasons in random order, without the names of the coders.
8. Keep the codes of both coders and the decision.

The present corpus has no agreement number to compare with. The old values are a comparison and not a third coder.

### 6.7 Comparison with the old values

After the lock, a script makes a table of the 480 cells: old value, new value, reason of the change. The owner checks these cells:

- all opposite signs and all `null`-against-value differences between the coders
- all changes of 1 point or more, and all changes of sign, against the old values (the list does not say why a cell is in it)
- a random 5% of all other cells, so that the check does not pull the values back to the old ones

In this list the candidate, the source and the direction of the change are hidden. The owner sees the masked packet, the codes and the computed value, in seeded order. The owner has two answers: "accept" or "code again". "Code again" sends the cell one time to two new coders, who do not see the reason. Their result is final. The owner does not write a value. Publish the number of "code again" answers for each candidate.

## 7. Search log

All files are in `data/runs/retrieval-v1/`. Each line has the run id, the time in UTC, the script version and the name of the worker model.

| File | One line for each | Fields |
|---|---|---|
| `run.json` | run | T0, seed, hashes of frame, codebook and document list, versions of the tools |
| `queries.jsonl` | query | candidate, stream, outlet, tool, exact text, number of results, HTTP code |
| `documents.jsonl`, `documents_live.jsonl` | document that was seen | URL, title, date, date basis, group, hash, taken or not, code |
| `passages.jsonl` | match | cell, document, position, hash, channel, duplicate of |
| `speakers.jsonl` | passage from V or W | level, text that proves it |
| `screening.jsonl` | screened passage | level, clauses, flags, extract, code, screener |
| `selection.jsonl` | statement | cell, order number, selected or not |
| `coding_a.jsonl`, `coding_b.jsonl` | statement and clause | code, reason, coder model |
| `adjudication.jsonl` | difference | both codes, decision, reason |
| `evidence.json` | cell | value, quotes, URL, archive URL, date, level, flags, history |

A third person can repeat the run with the hashes of `run.json`. Web pages and channel searches change. So the repeat of the freeze gives other documents. From the two locked lists, the scripts give the same patterns, orders and values. The steps of a model can differ, so the second reader, the second screener and the second coder measure this difference. The stored page texts stay local because of copyright. The public log has the URL, the hash and the extract.

**Codes.** Access: `A_paywall`, `A_wall`, `A_robots`, `A_error`, `A_gone`. Document: `D_no_date`, `D_out_of_window`, `D_over_limit`, `D_type`. Video: `V_not_guest`, `V_unsure`, `V_no_captions`. Passage: `R1_not_candidate`, `R2_off_clause`, `R3_context`, `R4_speaker_unclear`, `R5_paraphrase`, `R6_not_own_position`, `R7_past_only`, `R8_duplicate`, `R9_over_limit`. Accepted: `OK`.

## 8. Stopping rule

A cell is complete when one of these lines is true:

1. Each core clause has a statement from the 12 months before T0.
2. The screener saw all passages up to the limit of 72, and the 3 live queries ran and were screened.

In both cases the second screening of section 4.4 must also be complete.

No agent can stop earlier because "the result is clear". No agent can go on because a result is surprising. A later find outside the procedure goes to the list for the next version.

## 9. Control of bias

| Risk | Control | Number to publish |
|---|---|---|
| Unequal effort | Same streams, limits, patterns and live queries | Queries, documents, passages and screened passages for each candidate |
| Unequal supply | No transfer between groups. No minimum number of positions or claims. | Free places for each candidate and group |
| Order of the candidates | Seeded order, mixed batches | The seed |
| Media line | Equal limits on both sides | Share of statements for each group. A test without each group: how many values change? |
| Own sites dominate | Streams V, P and W have separate limits | Share of cells with S2 evidence only |
| Loss of meaning by the mask | After the lock, code 40 packets again without the mask | Values that change, and in which direction |
| Model bias | Two model families, masked packets, clause codes | Mean signed difference A − B for each candidate |
| The model recognises the person | After the coding, each coder guesses the candidate of 60 packets | Correct guesses, and agreement for recognised and not recognised packets |
| Codebook favours one side | A blind cut, and a lock before the freeze | Mean number of core clauses: now 1.75 for the 20 items with polarity +1 and 1.70 for the 20 items with −1 |
| The value rule decides | Run two other rules on the same codes: first core clause only, and mean of the clauses | Number of cells that change |

Do not give one candidate more search because the result is thin. Riner has 70 long videos with his name in the title, and Le Pen has 466. Most of the Riner videos are about him and not with him. If he keeps few positions, that is the result.

The match score gives no rank below 50% coverage (`D48`). This protocol does not change that rule.

## 10. Verification gates

Each selected statement must pass all gates before the coding. A failed statement leaves the packet, and the next one in the order replaces it.

| Gate | Rule |
|---|---|
| G1 Exact text | The quote is an exact part of the stored text or of the stored captions, after the normalisation of the codebook. Cuts need `[…]`. For a video, a second field holds the spelling for display. |
| G2 Captions | Only for the display spelling of a video: time difference ≤ 10 s and similarity ≥ 0.72 to the captions (existing gate in `youtube.py`). |
| G3 Negation and numbers | In addition to G2: all words of negation, all numbers with their units, and all verbs of direction must be equal. |
| G4 Speaker | The level of section 4.1 is set, with the text that proves it. |
| G5 Live URL | HTTP 200 on the day of the check. A video has the parameter `t`. If a page disappears after the freeze, a working archive address is enough. Without one, reject with `A_gone`. |
| G6 Archive | A Wayback address that works. If the archive fails three times, store `null` and the reason. |
| G7 Date | In the window, with its basis. |
| G8 Typography | `check_french_typography()` gives 0 errors. |
| G9 Identity | `find_identity_leaks()` gives 0 errors on the masked packet. Package P0c adds a list of offices, cities, books, allies and slogans for the 12 candidates. |
| G10 Schema | The present Pydantic and Zod schemas accept the seed file. |
| G11 Video check | Only for stream V, after G1 to G10. `gemini-3.8-flash` on Vertex AI watches the clip from 15 s before the quote to 15 s after it. It writes the words and names the speaker. The quote counts only if both agree (rule below). Else the quote is "not verified" and sets no position. |

**Why G3.** A test on 2026-12-17 changed three quotes. The existing gate G2 accepted all of them: a removed negation (0.948), "augmenter" in place of "baisser" (0.939) and 100 billion in place of 150 (0.966).

A caption is not an official transcript. For each video quote, a second agent compares the extract with the captions from 30 seconds before to 30 seconds after.

**Rule of G11 (`D37`, owner decision of 2026-12-18).** The captions find the passages. Gemini 3.8 Flash checks only the quotes that pass G1 to G10, never complete videos. The script `video.py` stores the request, the answer and the SHA-256 of the instruction for each clip, so the replay reads the stored answers. The words agree if at least 85% of the quote words are in the best Gemini span, in order, and the G3 terms (negation, numbers, units, direction, names) are equal. The speaker agrees in one of two ways, and never by face or voice recognition. Way 1: a name banner or words in the clip name the candidate. Way 2: the span is of the single interviewee of the clip, the guest check found the candidate as the guest, and no banner or words give another name. A test on 2026-12-18 gave `verified` for an Attal quote (way 2) and `not_verified` for a journalist's sentence in a Lisnard interview. The model reading is not deterministic: a new request can give another answer. A test on ten passages on 2026-12-17 gave all speakers right and no known word error. In one passage, the caption test had a journalist's words as the candidate's words. Cost limit: 20 USD for the run.

## 11. Blinding and separation of roles

| Role | Sees the names | Can give a value | Can give a veracity score |
|---|---|---|---|
| Scripts for freeze, find, select, mask | yes | no | no |
| Guest and speaker checker, live searcher, quote verifier | yes | no | no |
| Reader, recall reader, screener, second screener | no | no | no |
| Stance coder A and B, stance adjudicator | no | clause codes only | no |
| Blind scorer (Gemini, Claude) and Stage 4 adjudicator | no | no | yes |
| Orchestrator | yes | no | no |

1. Each role is a new agent with a new context. An agent never has two roles in two different rows.
2. A blind agent works in a separate folder that holds only its input. It gets no path to `data/`, to the project log or to another folder.
3. A blind scorer never sees `data/seeds/`, `data/raw/*claims*`, `data/processed/claims.json`, `relink_vault.json` or a file of `data/runs/`.
4. Scripts write the vault file. No agent opens it before all scores are locked.
5. The veracity process stays as it is: separate Gemini and Claude scores, `CitationGate`, and a blind Stage 4 when the difference is more than 15 or the consensus differs (`D12`, `D13`, `D34`).

### 11.1 New claims for the veracity score

1. The screener marks each extract that states a fact, a cause or a number. It sees masked text only, so it cannot choose by person.
2. The screener answers one question with yes or no: "Can a published source measure or test this sentence?" A wish, a value and a promise without a measurable effect get "no". The second screener repeats 10% of both answers.
3. A script keeps the levels S1 and S2, and removes duplicates and claims that already exist.
4. A script orders the pool of each candidate and domain by `sha256(seed + passage_id)`. It takes the first one that passes the gates. So there is at most 1 new claim for each candidate and domain, and at most 96 in total.
5. A neutral rewriter makes the proposition for the blind envelope. A second agent checks that the meaning is the same.
6. The 12 parliamentary claims that wait in `parliamentary_claims_seed.json` keep the name Batch 003. The new claims are **Batch 004**.
7. There is no minimum for a candidate. Philippe can stay below 8 scored claims.

A random order is slower than a choice by interest, but nobody can say that the project chose the worst sentences of a candidate.

## 12. Versions and effects

| Release | Content |
|---|---|
| `v0.3.1` | New stance values and `data/seeds/stance_evidence.json`. No change to the formula or to the schema. |
| `v0.3.2` | Batch 003 and Batch 004, after blind scoring. `architecture.md` puts Batch 003 in `v0.4.0`, so the owner must agree. |
| `v0.4.0` | Stays reserved for the batch API and the new benchmark. |

- **Store.** `CandidateStance` refuses new fields in Pydantic and in Zod. So dates, levels, archives and history go into the new evidence file. The seed file keeps its present fields, with a quote for each value.
- **Compass.** The coordinates change, because they use the stance values. Publish old and new coordinates.
- **Match score.** Percentages change, and candidates can fall below 50% coverage. Share links of `v0.3` can show other percentages than before. Publish the date of the data next to the score.
- **Veracity.** Not changed by `v0.3.1`. New claims change it in `v0.3.2`.
- **Parliamentary check.** Run `parliamentary_consistency.json` again, because it compares votes with the old positions.
- **Tests.** These tests hold fixed counts and need new numbers: `phase7a-integration.test.ts`, `coverage-caveats.test.ts`, `match-score.test.ts`, `test_cli.py`, `test_compass_audits.py` and `match_parity.json`.
- **Exports.** `data/exports/v0.2.0/` never changes. Make a new folder. `cd.yml` and `03-publish-exports.sh` use `v0.2.0` by default, so change them on purpose.
- **Order of publication.** Change the values of all 12 candidates in one commit. Never publish a part of the candidates.

## 13. Conflicts with existing decisions

No decision changes before the owner agrees. The proposals are for [`decisions.md`](./decisions.md).

| Decision | Conflict | Proposal |
|---|---|---|
| `D37` | It asks for native Gemini analysis of YouTube videos. Our Antigravity workers have no video tool. | Decided by the owner on 2026-12-18: captions, guest check and gate G3 find the passages. Gemini 3.8 Flash on Vertex AI checks each published video quote (G11). The channel list becomes the 21 channels of the frame. |
| Rule for compound items (`v0.2.0-deepen-stances.md`) | It has no core clause and no exact count. | New decision `D49`: this protocol is the only method to set a position. |
| `D20` | It accepts votes as citations for a position. | `D49`: votes stay in the parliamentary check and set no position. |
| `D15` | It includes official social media and the platforms of 2022–2026. | `D49`: social media are outside, and texts before 2024-07-08 are history only. |
| Window of the positions (2025–2026 and 2024–2026) | Two windows exist. | `D49`: one window from 2024-07-08. |
| Present positions without a quote | They stay public until stage 2 ends. | Owner decision: keep them, or show "evidence under review". |

**Text for `D49` (proposal).** *Positions come only from the retrieval protocol v1: frozen sources, fixed patterns, masked double coding by clause, and a script that computes the value. A cell without evidence is `null`. A person cannot correct a value by hand. A correction needs new evidence and a new run of the cell for all 12 candidates.*

## 14. Deviations

A run never follows a plan completely. Write each deviation in `docs/retrieval-v1-deviations.md`: what, when, why, which cells, and if the values were known at that time. After the lock of the codes, the only permitted deviation is a new coding of complete cells by two new coders. Nobody changes a value by hand.

## 15. Known limits

- 18 large press sites are closed to our tools. Their interviews are in the corpus only if a channel of the frame shows them.
- Automatic captions have errors. Gate G3 rejects some good quotes.
- Gate G11 uses one model reading of each clip. The reading is stored, but a new request can give another answer.
- The media line labels come from this project. The owner can change them before the freeze.
- Two models can share an error. Agreement is not truth. So the owner also checks a random 5% of the cells where both agree.
- Most numbers in this document come from tests with 1 to 3 candidates. The run can need other limits. Change a limit only before the freeze.
