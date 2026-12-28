# Retrieval protocol v1: files and fields

This file fixes the fields of each file in `data/runs/retrieval-v1/`. The scripts in `pipeline/src/french_elections/retrieval/` write and read these files. The protocol ([`retrieval-protocol-v1.md`](../retrieval-protocol-v1.md), section 7) gives the purpose of each file.

## General rules

- All JSON files use `core.canonical_json` (JSON lines) or `core.write_json` (one document). The same content gives the same bytes.
- Each log line has the fields of `core.log_fields`: `run_id`, `time_utc`, `script_version`, `worker`. The replay output never holds a time.
- A file is locked with `core.lock(run_dir, name)` before a later step reads it. The reader calls `core.check_lock` first.
- A seeded order always uses `core.order_key(seed, key)`.
- Page texts and captions stay in `data/runs/retrieval-v1/text/`. Git ignores this folder (copyright).
- Masked folders for agents are outside the repo, in the run folder of the orchestrator. An agent gets only its input folder.

## Ids

| Id | Form |
|---|---|
| `doc_id` | `d-` + the first 16 hex characters of `sha256(url)` |
| `passage_id` | `p-` + the first 16 hex characters of `sha256(doc_id + ":" + start_word + ":" + end_word)` |
| `cell` | `candidate_id + "|" + item_id` (`core.cell_id`) |
| `mask_key` | `m-` + the first 12 hex characters of `sha256(seed + id)`. The id can be a `doc_id`, a `passage_id` or a `cell`. |
| `statement_id` | `passage_id + "|" + item_id` |

## Files

### `run.json`

`t0` (ISO with offset), `seed`, `lock_time_utc`, `hashes` (frame, codebook, the three fact tables, the scripts), `tools` (Python, `yt-dlp` and package versions), `first_domain`.

### `documents.jsonl`, `documents_live.jsonl`

One line for each document that a script saw, also a rejected one.

`doc_id`, `candidate_id`, `stream` (`O`, `V`, `P`, `W`, `L`), `group` (O: the host; V: the channel group of the frame; P: `an`, `senat` or `pe`; W: the press group; L: `L1`, `L2` or `L3`), `outlet`, `url`, `title`, `date` (`YYYY-MM-DD` or `null`), `date_basis` (`published`, `upload`, `sitting`, `wayback`, `t0`, `window_start`), `date_estimated` (bool), `type` (`page`, `pdf`, `video`, `speech`), `rank` (the order number in its stream and group, or `null`), `taken` (bool), `code` (`OK` or a code of section 7), `text_sha256` (or `null`), `words` (int), and for a video `video_id`, `duration`, `caption_lang`.

Rows of stream O have four more fields:

- `host_role`: `campaign` or `party`, from `host_roles` in the frame.
- `programme`: `current` or `old` if the URL or the PDF title is named like a programme, else `null`. A programme of 2022 or earlier is `old`. It gets the code `D_out_of_window` and a script does not take it.
- `file_sha256`: the SHA-256 of the raw file, or `null`. A script keeps each taken PDF in `files/<doc_id>.pdf`. An owner file is in `files/<doc_id>.pdf` or `files/<doc_id>.html`.
- `owner_assisted`: `true` for a file that the owner saved by hand (see `import-owner-files`), else `false`.

A row with `owner_assisted` true has also `date_seen` (`YYYY-MM-DD`, from `sources.json`). It is for the record. It never sets `date`. If a script and the owner give the same URL, the taken row of the script stays. Else the taken row of the owner stays.

A script follows links of a stream O page to a programme file. It takes a PDF on the same official host. It takes a page on the same official host whose path has a segment that starts with `programme`. It takes a PDF on another host (for example a CDN) only if its path has such a segment. The row has the official host that linked the file as `group` and `outlet`. A PDF with a priority word in its path comes first in its host. The file counts in the page cap. If a host gives no page (no sitemap and no link), the home page is its only row, so a wall shows as `A_wall`. A bot check on `robots.txt` also gives `A_wall`.

The text of a taken document is in `text/<doc_id>.txt`. For a video, `text/<doc_id>.json` holds the caption segments `[[start_s, end_s, text], …]`, and the `.txt` file holds the joined segments with one space.

### `programmes.json`

`finish-documents` writes it with `documents.jsonl`. The key `candidates` is a list with one object for each candidate of the frame, sorted by `candidate_id`:

- `candidate_id`
- `found_2027`: `yes` if a programme with `programme` = `current` is taken, `only_old` if only a programme with `programme` = `old` exists, else `no`.
- `files`: sorted by `url`. Each file has `url`, `host`, `type`, `programme`, `code`, `taken`, `date`, `date_basis`, `file_sha256`, `text_sha256` and `owner_assisted`. A programme that a wall stopped has its code (for example `A_wall`) here.

### `import-owner-files` (input folder of the owner)

The command `import-owner-files --folder DIR --candidate ID` reads `DIR/sources.json`: a list of `{"file", "url", "date_seen"}`. `file` is an HTML or PDF file in `DIR`. `url` is on an official host of the candidate. The command writes `parts/O-owner-<id>.json`. Run it before `finish-documents`. A new call replaces the earlier owner rows of this candidate.

### `queries.jsonl`

`candidate_id`, `stream`, `outlet`, `tool` (`sitemap`, `home_links`, `yt_channel_search`, `yt_metadata`, `open_data`, `web_search`, `yt_search`), `query`, `n_results`, `http_code`.

### `passages.jsonl`

`passage_id`, `doc_id`, `candidate_id`, `start_word`, `end_word`, `text_sha256`, `channels` (list: `pattern`, `reading`), `items` (item ids of the find step), `duplicate_of` (`passage_id` or `null`), `other_urls` (list).

### `extracts_recall.jsonl`, `recall_rejected.jsonl`, `recall.json` (recall test)

`extracts_recall.jsonl` has the fields of `extracts.jsonl` for the documents of the recall reader. `recall_rejected.jsonl` has the rejected lines. `recall.json` has `total`, `by_candidate` and `pass`. A second test uses other file names.

### `live_queries.json`, `queries_search.jsonl` (section 3.3)

`live_queries.json` (locked) has one object for each exact query of a weak cell: `candidate_id`, `item_id`, `nr` (`L1`, `L2`, `L3`), `tool`, `hosts` (list or `null`), `query`. `queries_search.jsonl` (locked) has the lines of the live searcher that match these queries, with the fields of `queries.jsonl`.

### `reading/<batch>.jsonl` (model output of channel 2)

The reader writes `mask_key` (of the document), `item_id`, `extract`. The script `find.check_reading` keeps an extract only if it is an exact copy after `core.normalise`, and logs the others in `reading_rejected.jsonl`.

### `guests.jsonl` (P2)

`doc_id`, `decision` (`guest`, `not_guest`, `unsure`), `proof` (the text of the title, description or captions), `banner_used` (bool), `checker`.

### `speakers.jsonl` (P4s)

`passage_id`, `level` (`S1`, `S2`, `S3`, `none`), `code` (`OK`, `R1_not_candidate` or `R4_speaker_unclear`), `proof`, `checker`. A script writes the lines of streams O and P (`checker` = `script`).

### `screening_w1.jsonl`, `screening_w2.jsonl`, `screening_w3.jsonl` (P4a, one file for each wave)

Each wave writes its own file with the fields of `screening.jsonl`. Each file is locked when it is written. A wave after the first reads the wave files before it. The step `merge-screening` joins the wave files into `screening.jsonl`, sorted by `mask_key` and `item_id`. It runs once, after the last wave. A pair (passage, item) is in one wave only.

### `screening.jsonl` (P4a, the merge of the waves), `screening_2.jsonl` (P4b)

One line for each passage and item. `mask_key` (of the passage), `item_id`, `clauses` (clause ids), `flags` (list), `extract` (exact copy), `code` (`OK` or `R1` to `R9`), `claim` (always `null` in part A), `screener`.

### `screening_disagreement.json` (P4b)

`groups` (for each of `total`, `domain:<id>` and `candidate:<id>`: `cases`, `differences`, `rate`) and `flagged` (the groups above 5% with 5 cases or more).

### `selection.jsonl`

`cell`, `clause_id`, `statement_id`, `order` (int, from 1), `selected` (bool), `reason` (`top2`, `oldest`, `not_selected`, `gate_failed:<gate>`).

### `gates.jsonl` (P6)

`statement_id`, `gate` (`G1` to `G10`), `pass` (bool), `detail`, `checked_on` (`YYYY-MM-DD`). Gates G5 and G6 hold the archive URL in `detail`. The replay reads this file and does not call the network.

### `packets/<mask_key>.json`

`mask_key` (of the cell), `item_id`, `statement_fr`, `clauses`, `statements` (list of `{"n", "text", "age_days", "flags"}`). No name, no URL, no source.

### `coding_a.jsonl`, `coding_b.jsonl`

`mask_key` (of the cell), `n` (statement number), `clause_id`, `code` (`support`, `support_partial`, `oppose`, `oppose_partial`, `balance`, `null`), `reason`, `coder`.

### `adjudication.jsonl`

`mask_key`, `clause_id`, `code_a`, `code_b`, `decision`, `reason`, `adjudicator`. A `contradiction` decision has `clause_id` and `decision` too.

### `evidence.json` (replay output)

One object with `run_id`, `seed`, `t0`, `inputs` (the hash of each locked input) and `cells`. `cells` is sorted by `cell`. Each cell has: `cell`, `candidate_id`, `item_id`, `value` (−1, −0.5, 0, 0.5, 1 or `null`), `value_reason`, `null_type` (`null_searched`, `null_off_clause`, `null_access` or `null`), `clause_codes` (`a`, `b`, `final` for each clause), `flags`, `quote` (`text`, `url`, `archive_url`, `date`, `level`, `doc_id`) or `null`, `quotes_other_side` (for the value 0 from a mix), `history` (statements before the window, or older positions), `n` (`documents`, `passages`, `screened`, `statements`).

### `agreement.json`

`kappa`, `alpha`, `opposite_signs`, `n_cells`, `by_domain`, `by_candidate` (with `mean_diff_a_minus_b`).

### `comparison.jsonl`, `owner_list.json`, `bias.json` (reports)

The step `reports` writes them after the lock of `evidence.json`. They are not inputs of the replay.
