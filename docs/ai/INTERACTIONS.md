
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
