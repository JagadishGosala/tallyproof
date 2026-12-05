
### 2026-12-05 19:23:37 · SESSION END · session e2ecf555 → transcripts/e2ecf555-32ab-4c32-82e8-b206c70e02ee.jsonl

### 2026-12-05 19:23:49 · PROMPT · session b27d52ab

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\.claude\hooks\log_interaction.py in the IDE. This may or may not be related to the current task.</ide_opened_file>


<pasted_content id="0dcf">
We're starting TallyProof. This session produces the design documents only. Do NOT write any code.

Read CLAUDE.md and docs/PRODUCT_BRIEF.md. Here are the design decisions already made in design review:

PRINCIPLE: Models read; code judges. Models only transcribe what is printed and point to where they read it. Whether a value is trustworthy is decided by deterministic code from independent evidence. A model's self-reported confidence is never used.

PIPELINE:
1. Ingest: list images, SHA-256, flag exact duplicates (duplicate_of).
2. Preprocess: EXIF orientation, crop to content area (receipts often sit in the middle of a big white page), auto-contrast, long edge â‰¤ 2,576 px. Record quality metrics (content size, sharpness, contrast).
3. Local OCR: RapidOCR (pip, ONNX, no system deps) â†’ numbered lines L01..LNN with boxes and scores. If OCR fails or finds nothing, continue without it.
4. Primary extraction: Claude Sonnet via the Claude Code CLI headless (`claude -p`, Read tool only, JSON schema output, env TALLYPROOF_EXTRACTION_SUBPROCESS=1). Input: the image AND the numbered OCR lines. Output: every field as printed text plus the OCR line id(s) it came from, or null with a reason. It may correct OCR misreads from the image but must still cite the line.
5. Independent second read: Gemini Flash free tier, image only (no OCR, no primary answer): vendor, date, subtotal, tax, total, currency.
6. Validate (pure functions): grounding (cited value fuzzy-matches its cited OCR line; normalised digits/punctuation; O/0, S/5, I/1 tolerated); arithmetic (qty Ã— unit â‰ˆ amount; lines â‰ˆ subtotal, or â‰ˆ total when prices include tax; subtotal âˆ’ discount + service charge + tax + rounding â‰ˆ total; |rounding| â‰¤ 0.05; change â‰ˆ paid âˆ’ total when printed); plausibility (tax rate vs tax summary: 6%, 0% or none; currency evidence; date parses, not future, not ambiguous); agreement (primary vs second read on total, date, normalised vendor, currency). Every finding: code, severity, plain-English message with the actual numbers.
7. Confidence bands, rule-based:
   HIGH = OCR available; total, date, vendor grounded; arithmetic reconciles; both reads agree on total and date; no hard finding.
   MEDIUM = reconciles, no hard finding, but a HIGH condition missing (missing OCR caps at MEDIUM; ungrounded key value; non-total disagreement; soft finding).
   LOW = any hard finding (totals don't reconcile; reads disagree on total; total ungrounded and unconfirmed; key field partly legible).
   FAILED = extraction_failed (error, timeout, invalid output) or unreadable (key fields unreadable); empty values with reason.
8. Output: receipts.csv (one row per document) + line_items.csv; sorted FAILED â†’ LOW â†’ MEDIUM â†’ HIGH, then by finding count; UTF-8 with BOM; ISO dates; empty cells (never 0) for unknown values; plain-English review reasons.

MODEL ACCESS: one Extractor interface; backends claude-code (primary), gemini (second read, GEMINI_API_KEY), replay (cache only: default for tests and reproducible runs), anthropic (paid API production path, fake-client tested only, lowest priority). Cache at cache/<sha256>__<prompt-version>__<backend>-<model>.json; never re-read a cached image; --offline uses only the cache. Usage is limited: minimal claude -p calls, parallelism 2.

EVALUATION: golden set of ~10 receipts hand-labelled by a person in eval/golden/<file-stem>.json (vendor, date, currency, subtotal, tax, total, line items); pytest replays cached responses for the golden receipts through the deterministic pipeline and asserts field accuracy and band rules; `tallyproof eval --live` re-runs the golden receipts live and reports per-field accuracy and per-band precision; planted errors (digit change in total, swapped subtotal/total, dropped line, decimal shift, changed tax, plus synthetic blank and noise images) with detection rates; a blank/noise image must be FAILED or LOW and never contain invented values; report how many clean receipts a naive "lines = subtotal" check would flag.

STACK: Python 3.12, uv, Pydantic v2, Pillow, numpy, RapidOCR, google-genai, anthropic (optional), pytest. CLI `tallyproof`.

CUT LIST (cut from the top first): static HTML review page â†’ anthropic backend â†’ tiling very tall images â†’ date-aware tax regime checks (keep simple 6%/0%) â†’ change â‰ˆ paid âˆ’ total. NEVER CUT: grounding, arithmetic, agreement, FAILED rows, never-invent rule, cache/offline replay, golden-set tests, planted-error tests, both CSVs.

Produce:
1. docs/DESIGN.md: architecture (pipeline diagram, module layout under tallyproof/, the Extractor interface, data flow, caching, failure handling), the confidence-band definition and why it is defensible (three independent kinds of evidence; measured, not asserted), key decisions with alternatives considered and why rejected (e.g. vision-only without OCR, OCR-only + text model, model self-confidence, a second Claude model as second read), risks.
2. docs/SPEC.md: concise, testable. Sections: Overview & stack; Goals/non-goals; Assumptions (A-xx); Requirements (REQ-xx, one testable statement each); Extraction data model incl. OCR line citations; Findings table (code, rule, tolerance, severity, when N/A); Confidence band rules; CSV contracts (exact columns and order, formats, sort); Golden-set file format; CLI; Acceptance criteria (AC-xx, each testable without network, naming the fixture or sample file that exercises it where possible); Open questions; Revisions.
3. docs/TASKS.md: tasks grouped into batches â€” A scaffold + money + models; B validator (findings) test-first; C preprocess + OCR + extractors + cache, with a spike first; D confidence + CSVs + CLI + offline end-to-end; E evaluation (golden regression tests, eval --live, planted errors, naive baseline); F README and docs. Each task: depends-on, done-when, verification gate (AC ids), test-first flag. Plus the cut list and never-cut list, and delegation rules from CLAUDE.md.
4. docs/TRACEABILITY.md: REQ | Summary | Implementation (planned file) | ACs Â· tests (planned) | Result (blank) | Evidence (blank).

Every requirement in PRODUCT_BRIEF.md must map to at least one REQ and AC. Don't add scope beyond the above; put anything you think is missing under Open questions. Append the AI log entry.
</pasted_content id="0dcf">
````

### 2026-12-05 19:42:27 · REPLY · session b27d52ab

````text
I've written the four design documents and no code. A script checked the cross-references: every REQ has at least one AC, and every AC appears in both TRACEABILITY and TASKS. I made no model calls. I only read `claude --help` (version 2.1.274) to confirm the flag names (`-p`, `--json-schema`, `--tools`, `--allowedTools`, `--add-dir`, `--no-session-persistence`).

**Files**
- [docs/DESIGN.md](docs/DESIGN.md): pipeline diagram, module layout, the shared model interface, how responses are cached and replayed, a failure-handling table, why the confidence bands can be trusted, alternatives considered and why rejected, risks, cut list.
- [docs/SPEC.md](docs/SPEC.md): 12 assumptions, 59 requirements (5 of them cut-list items), the data model with OCR line citations, a findings catalogue (rule, tolerance, severity, when it doesn't apply), band rules, exact CSV columns and sort order, golden-file format, CLI, 65 acceptance criteria and 15 open questions. Revisions is empty.
- [docs/TASKS.md](docs/TASKS.md): batches Aâ€“F with 37 tasks. Each one lists the files it may touch, what it depends on, whether it's test-first, when it's done and which ACs gate it. Also the rules from CLAUDE.md, the cut and never-cut lists, and a budget of at most 64 `claude -p` calls.
- [docs/TRACEABILITY.md](docs/TRACEABILITY.md): the REQ table (Result and Evidence blank) and a table mapping each item in the product brief to its REQs and ACs.
- [docs/ai/AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md): one entry appended.

**Things I filled in beyond what you decided, which need your call (Open questions in SPEC):**
- **OQ-01:** I added a FAILED rule, `NO_EVIDENCE`. Without it, a model that invents values on a noise image would still put them in a LOW row. The rule hides the primary's values when the second read is available and none of vendor, date or total matches the OCR text or the second read.
- **Severity levels:** findings are `fail`, `hard`, `soft` or `info`, and the band follows from them. Duplicates are `info`, so they don't change the band (OQ-02).
- **Extra fields:** the primary is also asked for discount, service charge, rounding, paid, change, tax rate and the rows of the tax summary table. The arithmetic and tax checks you specified need these.
- **Caching:** OCR lines and image quality metrics are stored inside the primary's cache record, so `--offline` never re-runs OCR. The "date in the future" check compares against the record's `created_at`, so offline output doesn't change with the clock.
- **OQ-07:** `eval --live` writes to its own folder and leaves `cache/` unchanged. This is an exception to "never re-read a cached image".
- **OQ-15:** a `.pdf` in the input folder gets a FAILED row instead of being skipped silently.

**Not settled yet:**
- `samples/receipts/` isn't in the repo, so the ACs use hand-written fixtures under `tests/fixtures/`. ACs that need sample file names wait on OQ-11.
- The Gemini model id, how RapidOCR behaves on Windows, the exact `claude -p` command and the crop thresholds are left to spike C0.
````

### 2026-12-05 19:45:37 · SESSION END · session b27d52ab → transcripts/b27d52ab-e6fa-4f89-849f-242222c2efa6.jsonl

### 2026-12-05 19:57:09 · PROMPT · session b27d52ab

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\docs\ai\AI_LOG_RAW.md in the IDE. This may or may not be related to the current task.</ide_opened_file>


<pasted_content id="0dcf">
Reviewed DESIGN/SPEC/TASKS. Direction is right, but scope is too big for an MVP. Changes:

Scope
- Move to the cut list: HTML report, Anthropic API backend, tall-image splitting, date-aware tax rules.
- Drop low-value tests (byte-identical PNGs, timing-based concurrency, code scans, README checks). Replace the hand-made fixture files with one small Python fixture builder.
- Max 4 tasks per batch; merge where it makes sense.

Rule fixes
- NO_EVIDENCE must apply even when the second read is unavailable. An invented value on a noise image must never show up as LOW.
- Line arithmetic: allow lines where the unit price excludes tax and the amount includes 6% tax.
- Duplicates: the later copy goes to LOW (possible double submission), and its line items aren't counted twice.

Open questions
- Accept your severity levels, extra fields, OCR-in-cache, future-date check and the separate eval --live folder.
- No default currency. No tax comparison between the two reads.
- Targets: 100% of HIGH correct on the golden set; at most 1 false flag among clean receipts.
- Resolve the rest with the simplest option and note each one.

Record every change in SPEC Â§Revisions, update TRACEABILITY, add an AI log entry, then give me the new REQ/AC/task counts.
</pasted_content id="0dcf">
````

### 2026-12-05 20:04:03 · REPLY · session b27d52ab

````text
All your review changes are in SPEC (Revisions Rev-01 to Rev-13), TASKS and TRACEABILITY. I also edited DESIGN so it matches. A script confirms every requirement still has at least one acceptance criterion, and every criterion appears in both TRACEABILITY and TASKS.

**New counts**

| | Before | After |
|---|---|---|
| Requirements (REQs) | 59 (5 on the cut list) | **54** (1 on the cut list: the change check) |
| Acceptance criteria (ACs) | 65 | **54** (49 automated, 3 checked by you in review, 1 manual, plus the change-check one) |
| Tasks | 37 | **20**, plus one human step (golden labelling) |
| Open questions | 15 | **0** |

Tasks per batch: A 3, B 4, C 4, D 3, E 4, F 2. Planned live `claude -p` calls are unchanged at â‰¤ 64.

**What changed**
- **Scope:**
  - The HTML report, the Anthropic API backend, tall-image splitting and date-aware tax rules are now deferred on the cut list. Their requirements, tests, tasks and config constants are gone.
  - The change â‰ˆ paid âˆ’ total check is the only planned item still on the cut list.
- **Tests:**
  - Dropped: byte-identical PNGs, the timing-based concurrency test, the code scans and the README test.
  - All test inputs now come from one module, `tests/builders.py`. It builds a few clean receipt layouts and named variations of them.
- **Rules:**
  - `NO_EVIDENCE` now applies even when the second read is unavailable. A real receipt where OCR also finds nothing therefore becomes FAILED rather than LOW (Rev-05).
  - A line item passes the arithmetic check if amount â‰ˆ quantity Ã— unit price, or â‰ˆ quantity Ã— unit price Ã— 1.06.
  - The later copy of a duplicate is LOW, and its line items are left out of `line_items.csv`.
- **Targets:** 100 % of HIGH golden receipts correct, and at most 1 false flag among clean receipts. Both are asserted in the golden regression test. Per-field accuracy is now reported only, so `eval/baseline.json` is gone.

**Choices I made that you may want to check** (all listed in the AI log):
- I renumbered the REQ and AC ids instead of leaving gaps. Nothing referenced the old ids yet.
- Three requirements lost their tests but I kept them, now checked by you in review: model access only through `extractors/`, constants only in `config.py`, and the README contents.
- For the parallelism rule, I swapped the timing test for a simple check that the worker pool is created with 2 workers.
- I kept the planted-error targets as drafted: P1â€“P4 must always be caught, and P5 (changed tax) must always be at least flagged.
- A duplicate of a FAILED file stays FAILED.
- The remaining open questions each got the simplest option. The resolution table is in SPEC Â§12.
````

### 2026-12-05 20:16:47 · PROMPT · session b27d52ab

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\docs\SPEC.md in the IDE. This may or may not be related to the current task.</ide_opened_file>
Add a case `ocr_unavailable_second_agrees` to AC-31's family (OCR unavailable; second read agrees on vendor, date and total) expecting band MEDIUM with codes exactly [OCR_UNAVAILABLE], and record it as a SPEC Â§13 Revisions row.
````

### 2026-12-05 20:17:24 · REPLY · session b27d52ab

````text
I added the case to AC-31 and recorded it as Rev-14 in SPEC Â§13. Your expectation (MEDIUM, codes exactly [`OCR_UNAVAILABLE`]) already follows from the current rules, so I changed no rules.

- **AC-31 ([SPEC.md:424](docs/SPEC.md#L424)):** the new case is a counter-case to the four FAILED ones. Its expectation reads: built from `clean_exclusive`, OCR unavailable, second read agrees on vendor, date and total â†’ band MEDIUM, codes exactly [`OCR_UNAVAILABLE`], with no `NO_EVIDENCE` or `TOTAL_UNSUPPORTED`, and the value cells are filled.
- **Rev-14 (Â§13):** records the new case. Its reason is to pin the boundary of the wider `NO_EVIDENCE` rule from Rev-05.
- **Other files:** in TRACEABILITY I only changed the header's revision range to Rev-01â€“Rev-14, since AC-31's mapping is the same. I appended an AI log entry.

The case starts from `clean_exclusive` so that the second read also agrees on currency. Without that, a `CURRENCY_DISAGREES` finding would break "codes exactly".

Counts are unchanged: 54 REQs, 54 ACs, 20 tasks.
````

### 2026-12-05 20:22:31 · PROMPT · session b27d52ab

````text
Rename the sample input folder from samples/receipts/ to data/receipts/ everywhere (SPEC, DESIGN, TASKS, config, CLI defaults) and record it as a SPEC Revisions row.
````

### 2026-12-05 20:23:11 · REPLY · session b27d52ab

````text
I changed the folder name in SPEC and recorded it as Rev-15 in Â§13. I also updated the TRACEABILITY header and appended an AI log entry.

**Where `data/receipts/` replaced `samples/receipts/` in SPEC:**
- Â§1.1 config table: the `SAMPLES_DIR` default. I kept the constant's name and changed only its value.
- A-01: where the sample set lives.
- Â§9.1: the golden file's `file` field ("file name in data/receipts/").
- AC-53: the command `uv run tallyproof run data/receipts --out out/ --offline`.

**Nothing to change elsewhere in your list:**
- DESIGN and TASKS use "samples" only as a word, never as the path.
- `config.py` and the CLI aren't written yet, so their defaults exist only as SPEC text (Â§1.1, covered above).
- `run` takes the input folder as a required argument, so there was no CLI default to change.

**Still saying `samples/`:** these files weren't in your list, so I left them alone.
- [CLAUDE.md:32](CLAUDE.md#L32): the run command. Future sessions follow this file, so it will contradict SPEC until it's updated.
- [docs/PRODUCT_BRIEF.md:27](docs/PRODUCT_BRIEF.md#L27): where the sample set lives.
- [.gitignore:21](.gitignore#L21): a "Keep:" comment only, so it has no effect.

Should I update these three too?
````

### 2026-12-05 20:36:12 · PROMPT · session b27d52ab

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\eval\golden\X00016469671.json in the IDE. This may or may not be related to the current task.</ide_opened_file>
Make the suggested changes as well.
In SPEC Â§9.1 add a required golden key "verified_by" (string: who checked the labels against the image; "labelled_by" may be "claude-draft"), update AC-42's golden() builder and loader cases to match, state that any other unknown key is rejected, and add a Â§13 Revisions row for it.
````

### 2026-12-05 20:37:40 · REPLY · session b27d52ab

````text
Both changes are in, and the 10 golden files in `eval/golden/` already match the new rules.

**Folder path.** `samples/` is now `data/` in [CLAUDE.md:32](CLAUDE.md#L32) (the run command), [PRODUCT_BRIEF.md:27](docs/PRODUCT_BRIEF.md#L27) and the [.gitignore:21](.gitignore#L21) comment. The only `samples/` left in the docs is the history text in Rev-15. The old `samples/receipts/` folder still exists on disk next to `data/receipts/`; I didn't touch it.

**Golden `verified_by` (Rev-16):**
- **Â§9.1:** `verified_by` is a required key and must name the person who checked the labels against the image. `labelled_by` may be `claude-draft`. A file has exactly the 12 keys shown and each line item exactly its 4 keys; any other key is rejected, at the top level or inside a line item.
- **REQ-43:** the loader also rejects an unknown key and an empty or `claude-draft` `verified_by`.
- **AC-42:**
  - `golden()` and `golden(labelled_by="ana")` load.
  - Eight variants must each fail with the file and field named: `verified_by` missing, empty or `claude-draft`; `total` missing or written as a number; a non-ISO date; an unknown top-level key; an unknown line-item key.
- **Â§11 builder:** `golden()` now defaults to `labelled_by="claude-draft"` and `verified_by="tester"`, uses a `MISSING` marker to remove a key, and has `line_item_overrides` for line-item keys.

**Decisions for you:**
- **`verified_by` can't be `claude-draft`.** You didn't ask for this; I added it so a draft can't count as its own check. Remove it if you don't want it.
- **Conflicting text I updated.** A-11 and the TASKS labelling step said labels are never pre-filled by a model, which contradicts `claude-draft`. Both now say Claude may draft and a person verifies, and DESIGN says "person-verified" instead of "hand-labelled".
- **New risk.** I added a DESIGN risk row: labels drafted by Claude can repeat a Claude misread and steer the person checking them. If that happens, HIGH precision would be overstated. The mitigation is that a person checks every value against the image.

Counts are unchanged: 54 REQs, 54 ACs, 20 tasks. I've appended an AI log entry.
````

### 2026-12-05 20:41:12 · PROMPT · session b27d52ab

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\.gitignore in the IDE. This may or may not be related to the current task.</ide_opened_file>


<pasted_content id="0dcf">
Implement Batch A from docs/TASKS.md (A1, A2, A3), following docs/SPEC.md and the process in CLAUDE.md. Do not start Batch B.

For each task, in order:
1. Write the tests for its gate ACs (A1: AC-51, AC-40 help part; A2: AC-49, AC-27 parse_date table; A3: AC-09, AC-32 schema part), run them and show me the failing output.
2. Implement until they pass, then run the full `uv run pytest` and show the output.

Include the amount formats that actually appear on our receipts in the money tests: "RM5.35", "RM 263.02", "1,234.50", "-0.42", "3.00-", "(.00)", ".65"; "53.50*2" must not parse as an amount.

When all three tasks are done: update the Batch A rows in docs/TRACEABILITY.md, append the AI log entry, list every file you created or changed, and then STOP. I'll review the batch before we move on.
</pasted_content id="0dcf">
````

### 2026-12-05 20:49:28 · SESSION END · session 998ab78c → transcripts/998ab78c-d4a0-4dc0-9c58-0ff782019cf8.jsonl

### 2026-12-05 20:49:32 · REPLY · session b27d52ab

````text
Batch A is finished (A1, A2, A3), and I've stopped before Batch B as you asked. The full `uv run pytest` passes: **144 passed in 1.31s**. No network and no `claude` calls were made.

| Task | Failing run (before the code) | After |
|---|---|---|
| A1 Scaffold | 11 failed, 1 passed (no guards, no live-marker config, no CLI) | 12 passed |
| A2 Money and dates | stopped at import (`tallyproof.money` / `tallyproof.dates` missing) | 94 passed |
| A3 Models, parsing, builder | stopped at import (`builders` missing) | 38 passed |

- **Money:** every format you listed is tested. `"RM5.35"`, `"RM 263.02"`, `"1,234.50"`, `"-0.42"`, `"3.00-"`, `"(.00)"` and `".65"` parse and keep their printed decimal places. `"53.50*2"` is rejected.
- **Builder:** it has the 11 clean layouts from SPEC Â§11. A throwaway script confirmed each one adds up under the Â§6.3 arithmetic rules, so Batch B's "clean layouts have no findings" check starts from correct numbers.

**Decisions to review**
- **`(.00)` prints as `0.00`, not `-0.00`.** SPEC doesn't say how to print negative zero.
- **Accepted beyond SPEC's wording:**
  - a minus sign before or after the currency marker;
  - a space before a quantity's unit (`0.456 KG`).
- **Rejected:**
  - two signs on one amount, e.g. `(-3.00)`;
  - lower-case currency markers.
- **Field values:** extra whitespace is collapsed, and an empty value counts as invalid model output.
- **`Evidence`** holds either the primary extraction or the reason it failed, so Batch B can report extraction failures. `DocumentResult` is left for batch D.
- **CLI:** `run` and `eval` print "not implemented yet" and exit 1.

**One gap in TASKS:** I haven't added RapidOCR as a dependency, because spike C0 is meant to settle its package name. But C1's file list doesn't include `pyproject.toml` or `uv.lock`, so C1 can't add it. Proposed fix: add `pyproject.toml, uv.lock` to C1's Files in TASKS.

**TRACEABILITY:** Result and Evidence are filled for REQ-10, REQ-50 and REQ-52, and marked "Partial" for REQ-28, REQ-33 and REQ-41, whose other ACs belong to later tasks. Each summary line is pasted from its own test run. I've appended an AI log entry.

**Files created:** `pyproject.toml`, `uv.lock`, `tallyproof/__init__.py`, `tallyproof/config.py`, `tallyproof/cli.py`, `tallyproof/money.py`, `tallyproof/dates.py`, `tallyproof/models.py`, `tallyproof/parsing.py`, `tests/conftest.py`, `tests/builders.py`, `tests/test_scaffold.py`, `tests/test_money.py`, `tests/test_dates.py`, `tests/test_models.py`

**Files changed:** `.gitignore` (adds `spikes/`), `docs/TRACEABILITY.md`, `docs/ai/AI_LOG_RAW.md`
````

### 2026-12-05 20:49:38 · SESSION END · session 5e61ae5f → transcripts/5e61ae5f-e324-49a6-8032-b7e9fb37d738.jsonl

### 2026-12-05 20:54:15 · PROMPT · session 4a8033d0

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\.gitignore in the IDE. This may or may not be related to the current task.</ide_opened_file>


<pasted_content id="a047">
Review fixes for Batch A, test-first, then STOP (don't commit):
1. parse_quantity: a trailing unit must come from a closed list QUANTITY_UNITS in config.py (KG, G, L, ML, PC, PCS, EA, UNIT, UNITS; case-insensitive). "1O", "12.5O" and "2Q" must raise ParseError. "0.456kg" and "2 PCS" still parse.
2. parse_amount: accept currency markers case-insensitively ("rm 3.00" â†’ 3.00), consistent with the Â§5.4 currency rule.
3. TASKS C1 Files: add pyproject.toml and uv.lock.
4. SPEC Revisions: one row each for the decisions that go beyond SPEC (zero never signed; sign on either side of the marker; space before unit; QUANTITY_UNITS; case-insensitive markers).
Show the failing tests before the fix, then the full pytest run. Update TRACEABILITY and the AI log.
</pasted_content id="a047">
````

### 2026-12-05 20:57:35 · REPLY · session 4a8033d0

````text
The Batch A review fixes are in and nothing is committed. The full `uv run pytest` run passes.

**Before the fix** (`tests/test_money.py`): `12 failed, 74 passed in 0.27s`
- 5 Ã— `test_parse_amount_marker_any_case`: `rm 3.00`, `Rm3.00`, `3.00 rm`, `myr 10.00`, `rM-0.42`
- 1 Ã— `test_quantity_units_are_the_closed_list`: `QUANTITY_UNITS` didn't exist yet
- 6 Ã— `test_parse_quantity_rejects_unlisted_unit`: `1O`, `12.5O`, `2Q`, `2 BOX`, `3kgs`, `1 O`

**After the fix**
```
collected 171 items

tests\test_dates.py ...................................                  [ 20%]
tests\test_models.py ......................................              [ 42%]
tests\test_money.py .................................................... [ 73%]
..................................                                       [ 92%]
tests\test_scaffold.py ............                                      [100%]

============================= 171 passed in 1.34s =============================
```

**Changed files**
- [config.py](tallyproof/config.py): added `QUANTITY_UNITS`.
- [money.py](tallyproof/money.py): trailing units must be on that list, and currency markers match in any case.
- [test_money.py](tests/test_money.py): new tests. The ones for sign placement cover existing behaviour, so they passed before the fix too.
- [TASKS.md](docs/TASKS.md): added `pyproject.toml` and `uv.lock` to C1's Files.
- [SPEC.md](docs/SPEC.md): added Â§13 rows Rev-17 to Rev-21 (zero sign, sign placement, space before unit, unit list, marker case).
- [TRACEABILITY.md](docs/TRACEABILITY.md): updated the header and the REQ-50 result.
- [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md): appended one entry.

**For you to check**
- **SPEC body text:** I only added the revision rows. Â§5.4 still says "a trailing unit of letters", and the Â§1.1 table doesn't list `QUANTITY_UNITS`. I can update both if you like.
- **Other units:** anything off the list, such as `BOX`, `PKT` or `NOS`, now fails to parse. The non-null quantities in your golden files are plain numbers, but I didn't check the units printed on the receipt images.
- **Lowercase `l`:** `2l` parses as 2 litres, so a `1` misread as `l` after a digit would be dropped as a unit.

One hiccup: my first edit command hung on a stray `cat` I had left in it. I stopped it, confirmed it had changed nothing, and reran the edits.
````

### 2026-12-05 20:59:34 · PROMPT · session 4a8033d0

````text
<ide_opened_file>The user opened the file e:\projects\<parent>\tallyproof\docs\ai\AI_LOG_RAW.md in the IDE. This may or may not be related to the current task.</ide_opened_file>


<pasted_content id="a047">
Small follow-ups, test-first, then STOP:
1. Update SPEC Â§5.4 wording and the Â§1.1 config table to match Rev-17..21.
2. Add PKT, NOS, BOX to QUANTITY_UNITS.
3. Litre units (L, ML) only match uppercase or after a space: "2l" and "1l" must raise ParseError; "2L", "2 l", "500ML" parse.
Full pytest, TRACEABILITY + AI log, Revisions row for item 3.
</pasted_content id="a047">
````

### 2026-12-05 21:00:24 · REPLY · session 4a8033d0

````text
All three follow-ups are done, the full `uv run pytest` run passes, and nothing is committed.

**Before the fix** (`tests/test_money.py`): `9 failed, 90 passed in 0.27s`
- `PKT`, `NOS` and `BOX` didn't parse (3 tests).
- The closed-list check didn't match (1 test).
- `2l`, `1l`, `500ml`, `500mL` and `500Ml` didn't raise (5 tests).

**After the fix**
```
collected 184 items

tests\test_dates.py ...................................                  [ 19%]
tests\test_models.py ......................................              [ 39%]
tests\test_money.py .................................................... [ 67%]
...............................................                          [ 93%]
tests\test_scaffold.py ............                                      [100%]

============================= 184 passed in 1.30s =============================
```

**Changed files**
- [config.py](tallyproof/config.py): three new units and `LITRE_UNITS`.
- [money.py](tallyproof/money.py): the litre rule.
- [test_money.py](tests/test_money.py): new and updated tests.
- [SPEC.md](docs/SPEC.md): Â§1.1 and Â§5.4 now match Rev-17 to Rev-22, and there's a new Rev-22 row.
- [TRACEABILITY.md](docs/TRACEABILITY.md) and [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md): updated.

**Please check**
- **Existing tests changed:** your new rules contradicted some of them.
  - `L` and `ML` moved out of the "any case" test into dedicated litre tests.
  - `2 BOX` is now valid, so `2 BTL` replaces it as a rejected example.
  - The closed-list check includes the new units.
- **Attached millilitres:** I read "uppercase" as the whole unit, so `500ml` and the common `500mL` now fail to parse when there's no space. If `mL` should be accepted, that's a one-line change.
- **Revision row:** the `PKT`, `NOS` and `BOX` addition is noted inside Rev-22 rather than in its own row.
````

### 2026-12-05 21:01:15 · PROMPT · session 4a8033d0

````text
<pasted_content id="a047">
Do Batch B tasks B1, B2 and B3 from docs/TASKS.md in order. Skip B4 (CUT-1) for now.
For each task: write the tests first, run them and show they fail, implement, then run the full suite.
- Every SPEC Â§6 code gets at least one VARIANTS/CASES entry that triggers it and one that shows it N/A (inputs missing â†’ no finding). The test asserts the exact code set, not "contains".
- Hand-check each variant's numbers in the builders.py docstring, as you did for the clean layouts.
- Messages state the actual numbers (Â§6.1 example). Test at least one message per check.
- validate(evidence) is pure: it uses evidence.reference_date, never the clock, never I/O. B3's purity test should prove it (same input twice gives an equal result; no clock or file access).
- Fail-only rule (Â§6.1): with a fail finding, the list is only that finding, plus DUPLICATE if applicable.
- Constants only from config.py. If a rule in SPEC is ambiguous, pick one, add a Revisions row, and list it in your report.
Update TRACEABILITY with real pytest results and append one AI log entry per task. Don't commit. STOP after B3 and report: files, decisions, pytest summary.
</pasted_content id="a047">
````

### 2026-12-05 21:09:54 · REPLY · session 4a8033d0

````text
B1, B2 and B3 are done, B4 is skipped, and nothing is committed.

**Pytest**

| Task | Failing run before the code | Full suite after |
|---|---|---|
| B1 | 2 collection errors (no `tallyproof.validate`) | 230 passed |
| B2 | 2 collection errors; case harness 13 failed, 23 passed | 309 passed |
| B3 | 2 collection errors; harness and purity 42 failed, 76 passed | **435 passed in 2.00s** (184 before Batch B) |

**Files**
- **Code, in [tallyproof/validate/](tallyproof/validate/):** `__init__.py`, `findings.py`, `grounding.py`, `arithmetic.py`, `plausibility.py`, `agreement.py`, `completeness.py`.
- **Tests, in [tests/validate/](tests/validate/):** `test_cases.py`, `test_grounding.py`, `test_arithmetic.py`, `test_plausibility.py`, `test_agreement.py`, `test_completeness.py`, `test_purity.py`.
- **Fixtures:** [builders.py](tests/builders.py) has 46 new variants with hand-checked numbers, plus a `COVERAGE` table giving each built code a triggering case and a not-applicable case.
- **Docs:** [SPEC.md](docs/SPEC.md) Â§13, [TRACEABILITY.md](docs/TRACEABILITY.md), and three entries in [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md).

**Decisions for you to review (new Revisions rows; SPEC body unchanged)**
- **Rev-23:** if a discount, service charge, tax or rounding is printed but can't be parsed, the sums that need it are skipped rather than treating it as 0.
- **Rev-24:** tax-summary rows are only summed against the tax when every value parses.
- **Rev-25:** tax-summary rates count as printed rates. A tax formula with a missing input is left out.
- **Rev-26:** line-item and tax-summary values are included in the combined illegible and unparseable findings.
- **Rev-27:** a vendor name that normalises to nothing matches nothing.
- **Rev-28:** only MYR markers exist, so `CURRENCY_DISAGREES` can't happen on real input. Its test adds an `SGD` marker temporarily.
- **Rev-29:** for numbers, the grounding check doesn't apply OCR character swaps to the model's value, so `S$12.50` doesn't become `512.50`.

**Where following SPEC literally may be wrong**
- **Weak grounding:** a decimal point counts as a boundary, so a total of `50` or `12` is "grounded" by a line reading `12.50`. This could let a wrong value through to HIGH, so I'd tighten it.
- **Illegible tax or service charge:** it counts as 0, which can mark a correct receipt LOW with a false mismatch.
- **Unparseable total:** `12,50` gets `TOTAL_UNCONFIRMED` as well as `AMOUNT_UNPARSEABLE`.

**Process notes**
- **File outside B2's list:** I edited `validate/__init__.py` during B2 to connect the new checks.
- **Test I corrected:** one B1 test I had just written (total `2.50`) contradicted Â§6.2. I made the second read agree so it still tests the digit boundary.
- **Constants not in `config.py`:** the "first 3 named" limit, the rounding step for amounts in messages and the OCR character-swap table are in their modules. I can move them if you count them as constants.
- **`CHANGE_MISMATCH`:** it's listed in the catalogue, but nothing emits it.
- **Log error:** the B2 log entry says 13 variants, but there are 14. I didn't edit the entry.
- **Still for D1:** band assertions and CSV cell checks, so several TRACEABILITY rows are marked Partial.
````

### 2026-12-05 21:18:38 · PROMPT · session 4a8033d0

````text
<pasted_content id="a047">
Two review changes to the validator, test-first, then STOP (don't commit):
1. A line item whose amount is null with null_reason "not_printed" is a row printed without an amount: count it as 0 in L and leave it out of LINE_AMOUNT_MISSING. Only illegible, partly_legible or unparseable amounts are missing. Add a variant with two such rows that still reconciles (no findings), and one with an illegible amount (LINE_AMOUNT_MISSING).
2. CURRENCY_NOT_PRINTED severity becomes info: a missing marker is a fact about the document, not a doubtful read. Update the catalogue test.
Add a SPEC Revisions row for each, update TRACEABILITY, add an AI log entry, and show the full pytest run.
</pasted_content id="a047">
````

### 2026-12-05 21:19:46 · REPLY · session 4a8033d0

````text
Both review changes are in and nothing is committed.

**Before the fix:** `6 failed, 436 passed`
- The two `rows_without_amount` arithmetic tests, plus its case and purity runs.
- The catalogue severity test and `test_currency_not_printed`.

**After the fix**
```
collected 442 items

tests\test_dates.py ...................................                  [  7%]
tests\test_models.py ......................................              [ 16%]
tests\test_money.py .................................................... [ 28%]
...............................................                          [ 38%]
tests\test_scaffold.py ............                                      [ 41%]
tests\validate\test_agreement.py ...................                     [ 45%]
tests\validate\test_arithmetic.py ....................................   [ 54%]
tests\validate\test_cases.py ........................................... [ 63%]
.................                                                        [ 67%]
tests\validate\test_completeness.py .........................            [ 73%]
tests\validate\test_grounding.py ........................                [ 78%]
tests\validate\test_plausibility.py ..................................   [ 86%]
tests\validate\test_purity.py .......................................... [ 95%]
..................                                                       [100%]

============================= 442 passed in 1.91s =============================
```

**Changes**
- [arithmetic.py](tallyproof/validate/arithmetic.py): a `not_printed` line amount counts as 0 and isn't reported as missing.
- [findings.py](tallyproof/validate/findings.py): `CURRENCY_NOT_PRINTED` is now `info`.
- [builders.py](tests/builders.py): the new `rows_without_amount` variant (two rows with no amount, no findings).
- [SPEC.md](docs/SPEC.md): Rev-30 and Rev-31, with [TRACEABILITY.md](docs/TRACEABILITY.md) and [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md) updated.

**Existing expectations I changed**
- **Illegible variant:** `line_amount_missing` used a `not_printed` amount, so it now uses an illegible one. Its codes are `LINE_AMOUNT_MISSING` and `FIELD_ILLEGIBLE`, since an illegible value also triggers the latter.
- **Currency band:** the `currency_not_printed` case goes from `MEDIUM` to `HIGH`. No test checks bands until D1.
- **Severity assertion:** `test_plausibility.py` now expects `info`, in addition to the catalogue test you mentioned.

**Please check**
- **No amounts at all:** if no line has a printed amount, the lines add up to 0 and the receipt can be marked LOW with `LINES_MISMATCH`. If that case should be skipped instead, it's a small change.
- **HIGH without currency:** a receipt can now be HIGH with an empty currency cell.
- **SPEC body:** I added only the revision rows, so the Â§6 tables still show the old wording.
````

### 2026-12-05 21:20:40 · PROMPT · session 4a8033d0

````text
<pasted_content id="a047">
Two small follow-ups, test-first, then STOP:
1. If every line amount is null with not_printed (no printed amounts at all), the lines-vs-subtotal check is N/A: no LINES_MISMATCH. Add that variant.
2. Update the SPEC Â§6 tables to match Rev-30 and Rev-31.
Revisions row for item 1, TRACEABILITY, AI log, full pytest.
</pasted_content id="a047">
````

### 2026-12-05 21:21:20 · REPLY · session 4a8033d0

````text
Both follow-ups are done and nothing is committed.

**Before the fix:** `4 failed, 442 passed`. These were the two new arithmetic tests, plus the `no_printed_amounts` case and purity runs.

**After the fix**
```
collected 446 items

tests\test_dates.py ...................................                  [  7%]
tests\test_models.py ......................................              [ 16%]
tests\test_money.py .................................................... [ 28%]
...............................................                          [ 38%]
tests\test_scaffold.py ............                                      [ 41%]
tests\validate\test_agreement.py ...................                     [ 45%]
tests\validate\test_arithmetic.py ...................................... [ 54%]
                                                                         [ 54%]
tests\validate\test_cases.py ........................................... [ 63%]
..................                                                       [ 67%]
tests\validate\test_completeness.py .........................            [ 73%]
tests\validate\test_grounding.py ........................                [ 78%]
tests\validate\test_plausibility.py ..................................   [ 86%]
tests\validate\test_purity.py .......................................... [ 95%]
...................                                                      [100%]

============================= 446 passed in 1.81s =============================
```

**Changes**
- [arithmetic.py](tallyproof/validate/arithmetic.py): the lines check is skipped when no line has a printed amount. `TOTAL_MISMATCH` still applies.
- [builders.py](tests/builders.py): the new `no_printed_amounts` variant (no findings).
- [SPEC.md](docs/SPEC.md): the Â§6.3 and Â§6.4 tables now match Rev-30 to Rev-32, and there's a new Rev-32 row. I also updated two sentences in Â§6.1 (the definition of L and the note on `info`) that contradicted Rev-30 and Rev-31.
- [TRACEABILITY.md](docs/TRACEABILITY.md) and [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md): updated.

**Still open:** Rev-23 to Rev-29 are in Â§13 marked "to be reviewed by project owner", and the Â§5 and Â§6 wording doesn't reflect them yet.
````
