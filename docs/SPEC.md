# TallyProof: specification

Status: draft v2 (2026-12-05, after design review; see §13). **This document is the source of truth for behaviour.** Changes go through §13 Revisions.
Related: `docs/PRODUCT_BRIEF.md` (need), `docs/DESIGN.md` (why), `docs/TASKS.md` (plan), `docs/TRACEABILITY.md` (mapping).

## 1. Overview and stack

TallyProof is a CLI that reads a folder of receipt/invoice images, extracts vendor, date, line items, subtotal, tax, total and currency, validates its own output with deterministic checks, assigns each document a confidence band (FAILED, LOW, MEDIUM, HIGH) and writes `receipts.csv` and `line_items.csv` for finance reviewers. Models read; code judges.

Stack: Python 3.12, uv, Pydantic v2, Pillow, numpy, RapidOCR (ONNX), google-genai, pytest. Console script `tallyproof`. Primary extraction: Claude Sonnet via `claude -p`. Second read: Gemini Flash (free tier).

### 1.1 Configuration constants (`tallyproof/config.py`, the only place they live)

| Name | Value (v1) | Used by |
|---|---|---|
| `IMAGE_EXTENSIONS` | `.jpg .jpeg .png .tif .tiff .webp` | REQ-01 |
| `MAX_LONG_EDGE` | 2576 px | REQ-04 |
| `PREPROCESS_VERSION` | `pp1` | REQ-04, REQ-17 |
| `CROP_DARK_DELTA` / `CROP_MIN_DARK_FRACTION` | 60 grey levels / 0.005 | REQ-04 |
| `CROP_MARGIN_FRACTION` / `CROP_EDGE_IGNORE_FRACTION` | 0.02 / 0.01 | REQ-04 |
| `OCR_MIN_LINE_SCORE` | 0.50 | REQ-07 |
| `OCR_THREADS` | 6 | REQ-07 |
| `PRIMARY_BACKEND` / `CLAUDE_MODEL` | `claude-code` / `sonnet` | REQ-11 |
| `SECOND_BACKEND` / `GEMINI_MODEL` | `gemini` / `gemini-3.5-flash-lite` | REQ-14 |
| `PARALLELISM` | 2 | REQ-12 |
| `CLAUDE_TIMEOUT_S` / `GEMINI_TIMEOUT_S` | 180 / 60 | REQ-11, REQ-14 |
| `GEMINI_RETRY_MAX_WAIT_S` | 30 | REQ-15 |
| `CACHE_DIR` | `cache/` | REQ-17 |
| `SAMPLES_DIR` / `GOLDEN_DIR` / `SYNTHETIC_DIR` | `data/receipts/` / `eval/golden/` / `eval/synthetic/` | REQ-42–REQ-49 |
| `AMOUNT_TOLERANCE` | 0.01 | §6 arithmetic |
| `LINE_TOLERANCE` | 0.01 | §6 `LINE_AMOUNT_MISMATCH` |
| `ROUNDING_MAX` | 0.05 | §6 `ROUNDING_TOO_LARGE` |
| `TAX_TOLERANCE` | 0.02 | §6 tax |
| `ALLOWED_TAX_RATES` | {0, 6} (percent) | §6 tax, `LINE_AMOUNT_MISMATCH` |
| `AGREE_AMOUNT_TOLERANCE` | 0.00 | §6 agreement |
| `GROUND_TEXT_MIN_RATIO` | 0.80 | §6 grounding |
| `VENDOR_MATCH_MIN_RATIO` | 0.80 | §6 agreement, §9 scoring |
| `VENDOR_STOPWORDS` | `SDN BHD BERHAD BHD (M)` and parenthesised registration numbers | vendor normalisation |
| `CURRENCY_MARKERS` | `{"RM": "MYR", "MYR": "MYR", "$": "$"}` | §5.4 amounts, §6 currency |
| `TAX_CODE_SUFFIXES` | `* S Z SR ZR E T` | §5.4 `parse_amount` |
| `ZERO_RATE_CODE` | `ZR` | §5.4 `parse_rate` |
| `QUANTITY_UNITS` | `KG G L ML PC PCS EA UNIT UNITS PKT NOS BOX` | §5.4 `parse_quantity` |
| `LITRE_UNITS` | `L ML` (uppercase or after a space only) | §5.4 `parse_quantity` |
| `DATE_ORDER` | `DMY` | §6 date |
| `FUTURE_DATE_SLACK_DAYS` | 1 | §6 date |
| `HIGH_MIN_PRECISION` | 1.0 (100 % of HIGH golden receipts correct) | REQ-44 |
| `MAX_CLEAN_FALSE_FLAGS` | 1 | REQ-44 |
| `PLANTED_MIN_DETECTION` | P1–P4 detected 1.0; P5 flagged 1.0; none for P6 (reported only) | REQ-47 |
| `WILSON_Z` | 1.959963984540054 (95 %) | REQ-45 |
| `SYNTHETIC_SEED` / `SYNTHETIC_SIZE` | 20261205 / 800 × 1100 | REQ-48 |
| `EVAL_REPORT_DIR` | `docs/eval/` | REQ-42 |
| `EVAL_LIVE_DIR` | `out/eval-live/` | REQ-46 |

## 2. Goals and non-goals

Goals
- G1. Extract the brief's fields from each image in a folder, never inventing values.
- G2. Validate every extraction with deterministic, explainable checks.
- G3. Give each document a band whose meaning is defined here and measured on a hand-labelled set.
- G4. Produce a reviewer CSV sorted so the documents needing attention come first, plus a line-items CSV.
- G5. Make every run reproducible offline from cached model responses, with no accounts or keys.
- G6. Detect exact duplicate files and flag the later copy as a possible double submission.

Non-goals (v1): review web UI or static HTML report, paid Anthropic API backend, splitting very tall images, date-aware tax regimes (all on the deferred cut list, TASKS), multi-page PDFs, currency conversion, accounting-system integration, custom model training, near-duplicate detection, private documents through free-tier services.

## 3. Assumptions

- **A-01** The sample set is 45 public receipt images from Malaysian retailers and restaurants (2017–2019, MYR) and will live at `data/receipts/`. No automated test depends on it (Rev-11).
- **A-02** Numeric dates on the samples are day-first (DD/MM/YYYY or DD/MM/YY); two-digit years mean 20YY.
- **A-03** Amounts use `.` as decimal separator and `,` as thousands separator.
- **A-04** One image = one document; no multi-page documents.
- **A-05** The engineer's machine has Claude Code CLI ≥ 2.1 installed and logged in; `claude -p` supports `--json-schema`, `--tools`, `--allowedTools`, `--add-dir`, `--model`, `--no-session-persistence` (present in 2.1.274 help; behaviour confirmed in spike C0).
- **A-06** A Gemini Flash model on the free tier accepts an image and returns JSON matching a response schema (model id fixed in C0).
- **A-07** RapidOCR installs from pip on Windows 11 / Python 3.12 and runs on CPU without system dependencies (confirmed in C0).
- **A-08** Only public images (samples, synthetic) are processed in v1. Keeping private documents away from free-tier services is the operator's responsibility, stated in the README; there is no code guard (Rev-11).
- **A-09** Amounts are kept with the sign as printed; credit notes are not sign-normalised.
- **A-10** Tax rates are simplified to 0 % and 6 %. SST 10 % sales-tax receipts get a soft `TAX_RATE_IMPLAUSIBLE` (Rev-11).
- **A-11** Golden labels may be drafted by Claude from the image (`labelled_by: "claude-draft"`), but every value is checked against the image by a person, recorded in `verified_by` (Rev-16).
- **A-12** Parallelism 2 stays within the Claude plan's and Gemini free tier's limits for a 45-image run.

## 4. Requirements

Each requirement is one testable statement. `(review)` marks requirements verified by code review rather than an automated test (Rev-03).

### Ingest and preprocessing
- **REQ-01** `run` processes, in ascending order of relative path, every file directly inside the input folder (non-recursive) whose lower-cased extension is in `IMAGE_EXTENSIONS`; a `.pdf` file gets a FAILED row (`EXTRACTION_FAILED`, "PDF files are not supported in this version"); any other file is skipped with one stderr log line.
- **REQ-02** Each document's SHA-256 of the file bytes is computed and written to the `sha256` column.
- **REQ-03** A document whose SHA-256 equals that of an earlier document (by REQ-01 order) is not sent to any model; it gets `duplicate_of` = the earlier document's relative path, the earlier document's values and findings plus a `DUPLICATE` hard finding (so it is LOW, or FAILED if the original is FAILED), and no rows in `line_items.csv`.
- **REQ-04** Preprocessing applies, in order: EXIF orientation; crop to the content bounding box; auto-contrast; downscale so the long edge ≤ `MAX_LONG_EDGE` (never upscale); output PNG. For the crop, a pixel is dark when its grey value is below the image's median grey − `CROP_DARK_DELTA`; the box spans the rows and columns whose dark-pixel fraction ≥ `CROP_MIN_DARK_FRACTION`, found on a 3×3 median-filtered grayscale copy with an outer strip of `CROP_EDGE_IGNORE_FRACTION` on each side ignored; `CROP_MARGIN_FRACTION` margin is added and the crop is taken from the unfiltered image; no crop if no box is found.
- **REQ-05** Quality metrics are recorded per document: content size (cropped width × height, px), sharpness (variance of a 3×3 Laplacian on the grayscale image), contrast (standard deviation of grayscale values), each rounded to 1 decimal.
- **REQ-06** A file that cannot be decoded as an image gets a FAILED row (`EXTRACTION_FAILED`, "could not be opened as an image") and no model call.

### OCR
- **REQ-07** OCR runs RapidOCR (the `rapidocr` package with `onnxruntime`, `intra_op_num_threads` = `OCR_THREADS`, `inter_op_num_threads` = 1) on the preprocessed image and keeps lines with score ≥ `OCR_MIN_LINE_SCORE`, ordered top-to-bottom by box top edge (ties left-to-right), numbered `L01`, `L02`, … zero-padded to max(2, digits of the line count), each with text, score and box. The result is cached per image (REQ-17); when a cached OCR result is present it is used and OCR is not run.
- **REQ-08** If OCR raises or keeps zero lines, the document continues without OCR: `ocr_available` is false, the primary request says no OCR lines are available, and an `OCR_UNAVAILABLE` finding is added.

### Model extraction
- **REQ-09** The primary request contains the preprocessed image, the numbered OCR lines (format `L07: <text>`, one per line), the current `primary` prompt and the `PrimaryExtraction` JSON schema.
- **REQ-10** A primary response is valid only if it parses as JSON and validates against `PrimaryExtraction` (§5), including the rule that each field has exactly one of `text` and `null_reason`; anything else is invalid output.
- **REQ-11** The `claude-code` backend runs `claude -p` as a subprocess: model `CLAUDE_MODEL`; only the Read tool available and allowed; JSON-schema structured output with `--output-format json`; `--safe-mode`, `--no-session-persistence`, `--strict-mcp-config`; a temporary directory holding the image as working directory and `--add-dir`; the prompt on stdin; a `CLAUDE_TIMEOUT_S` timeout. Its environment is the parent environment without `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` and any `CLAUDE*` variable except `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_GIT_BASH_PATH`, plus `TALLYPROOF_EXTRACTION_SUBPROCESS=1`. All text sent to the model comes from the versioned `primary` prompt, a template filled with the image path and the OCR lines (or its no-OCR wording). The result is read from `structured_output`; `is_error` or a missing `structured_output` is a primary failure.
- **REQ-12** Documents are processed by a worker pool of `PARALLELISM` workers, each running one document's model calls in sequence.
- **REQ-13** A primary failure (non-zero exit, timeout, invalid output, offline cache miss) or any unexpected exception while processing one document gives that document a FAILED row whose message names the cause, and the run continues to completion.
- **REQ-14** The second-read request contains only the preprocessed image, the current `second` prompt and the `SecondRead` schema (vendor, date, subtotal, tax, total, currency): no OCR text and no primary output. It is sent to `GEMINI_MODEL` with the schema as `response_json_schema`, temperature 0 and a client timeout of `GEMINI_TIMEOUT_S`.
- **REQ-15** If the second read is unavailable (no `GEMINI_API_KEY`, error, HTTP 429 or 503 after one retry, invalid output, offline cache miss) the document continues with a `SECOND_READ_UNAVAILABLE` finding. The reason is logged to stderr, not written to the CSV (Rev-54). The single retry after a 429 or 503 waits min(server retry delay, `GEMINI_RETRY_MAX_WAIT_S`), or `GEMINI_RETRY_MAX_WAIT_S` when the server gives no delay.
- **REQ-16** (review) Only modules under `tallyproof/extractors/` import a model SDK or start the `claude` process; every model call goes through the `Extractor` interface (DESIGN §5).

### Cache and reproducibility
- **REQ-17** Every valid model response is written atomically to `CACHE_DIR/<sha256>__<prompt-version>__<backend>-<model>.json` before it is used, as a record with: `format` (1), `sha256`, `role`, `prompt_version`, `backend`, `model` (the requested id), `created_at` (UTC ISO-8601 seconds), `request_meta` (preprocess version, quality metrics, `served_model`, and for the primary the numbered OCR lines sent or `null`), `raw_text`; transport errors, timeouts, and replies that are empty or do not match the response schema (for `claude` also `is_error` or no `structured_output`) are not cached: they are primary failures, or for Gemini an unavailable second read. `served_model` is the model id the service reports: for `claude-code` the `modelUsage` entry with the most output tokens, for `gemini` the response's `model_version`; the requested id if the service reports none. The cache key always uses the requested id.
  OCR output is cached per image, written atomically to `CACHE_DIR/<sha256>__ocr-<engine version>-<hash>.json`, where `<hash>` is a short hash of the preprocessing and OCR constants (`PREPROCESS_*`, `CROP_*`, `MAX_LONG_EDGE`, `OCR_*` except `OCR_THREADS`), so changing one of them invalidates the cache, with: `format` (1), `sha256`, `engine_version`, `preprocessing` (preprocess version, the `CROP_*` constants, `MAX_LONG_EDGE`, `OCR_MIN_LINE_SCORE`), and `lines` (the kept lines of REQ-07, each with id, text, score and box; may be empty). An OCR run that raises is not cached.
- **REQ-18** If a cache record exists for (sha256, prompt version, backend, model), no model call is made for it, and the primary record's stored OCR lines and quality metrics are used instead of re-running OCR. Without a primary record, the OCR cache for (sha256, engine version, constants hash) supplies the lines when present.
- **REQ-19** With `--offline`, only the replay backend is used: no subprocess is started and no network connection is opened; a missing primary record gives a FAILED row ("no cached response for this image"), a missing second-read record gives `SECOND_READ_UNAVAILABLE`. OCR is never run for an image whose OCR output is cached.
- **REQ-20** Two runs over the same input files with a cache that holds a primary record for every non-duplicate document produce byte-identical `receipts.csv` and `line_items.csv`, whether run offline or live.
- **REQ-21** Prompts are files `tallyproof/prompts/<name>_v<N>.md`; the current version of each is declared in `tallyproof/prompts/__init__.py` and appears in the cache key and in the `primary_source` / `second_source` columns.
- **REQ-22** API keys are read only from the environment and never appear in cache records, logs or output files.

### Validation
- **REQ-23** `validate(evidence)` is a pure, deterministic function (no file, network, clock or randomness) returning findings, each with `code`, `severity` (`fail`, `hard`, `soft`, `info`), optional `field`, and a plain-English `message` that states the actual values involved.
- **REQ-24** Grounding findings follow §6.2.
- **REQ-25** Arithmetic findings follow §6.3.
- **REQ-26** Tax plausibility findings follow §6.4.
- **REQ-27** Currency findings follow §6.4; the currency cell is filled only from a printed, recognised marker (no default currency).
- **REQ-28** Date findings follow §6.4; the date cell is filled only from a valid, unambiguous day-first (or month-name) reading.
- **REQ-29** Agreement findings follow §6.5.
- **REQ-30** Missing, illegible and unparseable values produce the completeness findings in §6.6.
- **REQ-31** A value cell is non-empty only if the primary returned printed text for that field and code parsed it; no value is computed, defaulted or copied from the second read (no total from subtotal + tax, no currency from country, no quantity 1 when none is printed, no 0 for missing).
- **REQ-32** A document is FAILED with `EXTRACTION_FAILED`, `UNREADABLE` or `NO_EVIDENCE` as defined in §6.6; FAILED rows have all value cells empty and no line-item rows.
- **REQ-33** No model is asked for, and no code reads, a confidence or certainty score; `assign_band` takes only findings and evidence flags.

### Confidence bands
- **REQ-34** `assign_band` returns the band defined in §7.
- **REQ-35** Every non-HIGH document carries at least one finding of the severity that determined its band (FAILED: `fail`; LOW: `hard`; MEDIUM: `soft`).

### Output
- **REQ-36** `receipts.csv` has exactly one row per input document counted by REQ-01 (including FAILED and duplicate documents) with the columns of §8.1 in that order.
- **REQ-37** `line_items.csv` has one row per extracted line item of each document that is neither FAILED nor a duplicate, with the columns of §8.2.
- **REQ-38** Rows are sorted as in §8.3.
- **REQ-39** Both files are UTF-8 with BOM, CRLF line endings, comma-delimited, minimal quoting; dates are ISO `YYYY-MM-DD`; amounts are plain decimals with the printed number of decimal places and a leading `-` for negatives; unknown values are empty cells, never `0`. A text cell (`file`, `vendor`, `description`, `review_reasons`, `missing_values`, `duplicate_of`, `date_printed`, `currency_printed`, `primary_source`, `second_source`) that begins with `=`, `+`, `@` or `-` is prefixed with `'`; amount, quantity and date cells are not (Rev-54).
- **REQ-40** `review_reasons` lists finding messages ordered fail → hard → soft → info, joined by ` | `; `missing_values` names each empty brief field (vendor, date, currency, subtotal, tax, total) with its reason.

### CLI
- **REQ-41** `tallyproof run INPUT_DIR --out OUT_DIR [--offline]` writes both CSVs to `OUT_DIR` (created if missing), logs only to stderr, prints a one-line band summary to stdout, and exits 0 when the CSVs are written (even with FAILED rows), 1 on a fatal error (input folder missing, output not writable), 2 on usage errors.
- **REQ-42** `tallyproof eval [--out OUT_DIR | --live]` evaluates the golden set and synthetic images and writes `report.md`. Without `--live` it uses only the cache and writes to `OUT_DIR` (default `docs/eval`, Rev-68). With `--live` it writes into the run folder of REQ-46, takes no `--out` and never writes to `docs/eval/` (Rev-74).

### Evaluation
- **REQ-43** Golden files follow §9; the loader rejects a file with a missing key, an unknown key, an empty or `claude-draft` `verified_by`, a numeric (non-string) amount, or a non-ISO date, naming the file and the field or key.
- **REQ-44** A pytest regression test replays the cache for every golden receipt through the deterministic pipeline and asserts (a) HIGH precision ≥ `HIGH_MIN_PRECISION` (every HIGH golden receipt has vendor, date and total correct per §9.2) and (b) at most `MAX_CLEAN_FALSE_FLAGS` clean golden receipts are LOW or FAILED. A golden receipt is clean when its unmutated extraction has vendor, date and total correct.
- **REQ-45** The eval report gives per-field accuracy and per-band precision, each as `k/n (p %)`, using §9.2. Field accuracy is reported, not asserted.
- **REQ-46** `eval --live` calls the live backends for every golden and synthetic image regardless of cache, writes their records under `EVAL_LIVE_DIR/live-<UTC yyyymmddThhmmssZ>/cache/` (Rev-70), writes that run's `report.md` into `EVAL_LIVE_DIR/live-<UTC yyyymmddThhmmssZ>/` (Rev-74) and leaves `CACHE_DIR` unchanged. `docs/eval/live_check.md`, a short dated comparison of one live run with the committed cache, is also committed; it is not reproducible from the repository, and `eval` does not write it (Rev-72).
- **REQ-47** Planted mutations P1–P6 (§9.3) are applied to cached golden extractions; the report gives, per mutation, applicable / detected / flagged counts, and a pytest test asserts the rates in `PLANTED_MIN_DETECTION`.
- **REQ-48** The synthetic `eval/synthetic/blank.png` and `eval/synthetic/noise.png` end FAILED or LOW with every value cell empty.
- **REQ-49** The report states how many clean golden receipts a naive "Σ line amounts = subtotal" check (tolerance `AMOUNT_TOLERANCE`; missing subtotal counts as a flag) would flag, next to TallyProof's false-flag count (clean golden receipts in LOW or FAILED).

### Engineering
- **REQ-50** Money is `decimal.Decimal`: all amount text is parsed only by `tallyproof/money.py` (§5.4), which never uses `float`.
- **REQ-51** (review) Model ids, thresholds and tolerances are defined only in `tallyproof/config.py`.
- **REQ-52** The default `uv run pytest` opens no network connection and starts no `claude` process; tests needing either are marked `@pytest.mark.live` and deselected by default.
- **REQ-53** (review) README explains install, keys, `run`, `--offline`, `eval`, a reviewer's guide to the CSV and bands, and the privacy rule (public images only through free-tier services).

### Cut-list requirement (cut next if needed)
- **REQ-54** [CUT-1] When paid and change are both printed, `CHANGE_MISMATCH` follows §6.3.

## 5. Extraction data model

### 5.1 Field (primary)
```json
{ "text": "12.50", "lines": ["L18"], "null_reason": null }
{ "text": null,    "lines": [],      "null_reason": "illegible" }
```
- `text`: the value exactly as printed (whitespace collapsed), or `null`.
- `lines`: OCR line ids the value was read from; `[]` when no OCR lines were supplied. The model may correct an OCR misread from the image but must still cite the line.
- `null_reason`: `not_printed` | `illegible` | `partly_legible` | `null`.
- Invariant (schema-enforced, REQ-10): `text` is null ⇔ `null_reason` is not null. A partly legible value is `null` with `partly_legible`; the model never guesses characters.

### 5.2 PrimaryExtraction
| Key | Type | Meaning |
|---|---|---|
| `vendor` | Field | seller name as printed (key field) |
| `date` | Field | document date as printed, time ignored (key field) |
| `currency` | Field | printed currency marker, e.g. `RM` |
| `line_items` | list of LineItem | in printed order; discount lines printed among items are items |
| `subtotal`, `discount`, `service_charge`, `tax`, `rounding`, `total`, `paid`, `change` | Field | summary amounts as printed (`total` is a key field); `discount` only for a separately printed summary discount |
| `tax_rate` | Field | printed rate, e.g. `6%` |
| `tax_summary` | list of TaxSummaryRow | rows of a printed tax summary table |

LineItem: `description`, `quantity`, `unit_price`, `amount` (each a Field).
TaxSummaryRow: `rate`, `base`, `tax` (each a Field).
Unknown extra keys in a response are ignored. There is no confidence key.

Field definitions, carried identically by both prompts (Rev-48): values are written without their printed labels, and amounts without a currency marker (the marker goes in `currency`). `vendor` is the business name printed at the top, the brand name when both a brand and a registered company name are printed, without registration numbers; a name shown only as a logo or graphic is not the vendor name (the printed business name text is). `date` is the document date only, without the time, digits and separators as printed. `subtotal` is the first printed line that adds up the item amounts, with the same tax treatment as the items, before any discount, service charge, rounding or tax added on top; null with `not_printed` if the items are not summed on their own line. `tax` is the total tax amount printed, also when prices include it. `total` is the final amount payable after discount, service charge, tax and rounding, not the amount paid or the change. `currency` is the marker exactly as printed anywhere on the document. An unpriced row directly under a priced set/bundle item is a component, not a line item; any other unpriced row is a line item with amount `not_printed` (Rev-50). An item name printed on its own line, with its quantity and price on the next line, is one line item, not two, also when that line repeats the item name; this takes precedence over the unpriced-row rule (Rev-53).

### 5.3 SecondRead
Keys `vendor`, `date`, `subtotal`, `tax`, `total`, `currency`, each `{ "text": str | null, "null_reason": ... }` with the same invariant; no `lines`. `subtotal` and `tax` are recorded but never compared (Rev-09). The §5.2 field definitions apply (Rev-48).

### 5.4 Parsing rules (code)
- `parse_amount(text) → Decimal | ParseError`: accepts optional currency marker from `CURRENCY_MARKERS` (case-insensitive; prefix or suffix, with or without space), `,` thousands separators in valid groups, `.` decimal point, at most one sign, as leading `-`, trailing `-` or parentheses, on either side of the marker, and one trailing tax code from `TAX_CODE_SUFFIXES` (exact case, separated by a space or not; dropped: `3.80*`, `67.67 S`). A code made of letters is accepted only after a number with exactly two decimals (`67.67S`; `12.5S` and `12 S` are rejected). Keeps the printed scale (`"12.50"` → `Decimal("12.50")`). Rejects: comma decimals (`12,50`), more than one `.`, any other letters (including `O` for `0`), empty text. Rejects non-`str` input with `TypeError`.
- `parse_quantity(text)`: as `parse_amount` without currency markers, allowing one trailing unit from `QUANTITY_UNITS`, with or without space (`0.456kg` → `0.456`, `2 PCS` → `2`), and a leading `x`/`X` (`x2` → `2`). Units are case-insensitive, except that `LITRE_UNITS` must be all uppercase or follow a space (`2L`, `2 l`, `500ML` parse; `2l`, `500ml` do not). Any other letters → ParseError (`1O`, `2Q`).
- `parse_rate(text)`: the number before the one `%` in the text (`SR @ 6%` → 6), or a bare number → Decimal percent. For a tax-summary row only, text with no digit that contains `ZERO_RATE_CODE` → 0 (`ZR/OS/EZ`).
- `format_amount(Decimal) → str`: plain notation, printed scale, leading `-`, no thousands separator; zero is never signed (`"(.00)"` → `"0.00"`).
- `parse_date(text) → Valid(date) | Invalid | Ambiguous`: a trailing time (`14:22`, `2:22PM`, `14:22:05`) is ignored. Accepted forms: `D/M/Y` with separators `/ - . space` (Y 2 or 4 digits, 2-digit → 20YY), `Y-M-D` with 4-digit year first, `D MON Y`, `D-MON-Y`, `MON D, Y` (English month names or 3-letter abbreviations, any case). Numeric forms are read in `DATE_ORDER` (DMY). If the DMY reading is not a calendar date but the MDY reading is → `Ambiguous`; if neither is → `Invalid`.
- Vendor normalisation: NFKC, upper-case, drop parenthesised text containing a digit, drop punctuation, drop tokens in `VENDOR_STOPWORDS`, collapse spaces. `vendor_match(a, b)` is true when one normalised string contains the other or `difflib.SequenceMatcher` ratio ≥ `VENDOR_MATCH_MIN_RATIO`.
- Currency: marker text upper-cased and stripped, looked up in `CURRENCY_MARKERS`; `$` maps to itself, not to an ISO code.

## 6. Findings

### 6.1 General
- Severity: `fail` → FAILED; `hard` → LOW; `soft` → MEDIUM at best; `info` → no effect on band (v1: `CURRENCY_NOT_PRINTED`, `MARKER_IN_AMOUNT`, `LINE_ITEMS_NOT_GROUNDED`, and `NOT_GROUNDED` on a minor field).
- Key fields: vendor, date, total.
- If any `fail` finding exists, the document's finding list is that finding (plus `DUPLICATE` if applicable); no other checks are reported.
- A check is **N/A** (no finding) when its inputs are missing; missing inputs are reported only by §6.6.
- Amounts below: L = Σ line amounts, where a line amount that is `not_printed` counts as 0; D = |discount|; SC = service_charge; T = tax; R = rounding; each 0 when null. "≈" means absolute difference ≤ the stated tolerance.
- Messages state the numbers, e.g. "Line items add up to 45.00 but the subtotal says 46.00 and the total says 47.70."

### 6.2 Grounding (N/A for every field when OCR is unavailable)
A value is **grounded** when it matches its valid cited lines joined with single spaces, in citation order (Rev-52; cited ids that do not exist are ignored; a value with no valid cited line is not grounded). Line text is normalised: NFKC, upper-case, whitespace collapsed; inside tokens that contain a digit, `O`→`0`, `S`→`5`, `I`/`L`/`|`→`1`, and `,` between digits removed. Before that, a trailing tax code is removed from the token by the §5.4 rule (`67.67S` is read as `67.67`, not `67.675`).
- Amounts, quantities, rates: the value's unsigned digits-and-point form (e.g. `12.50`) occurs in the cited line with no digit immediately before or after it. A value with letters and no digit (rate `ZR`) is matched as exact normalised text with no letter or digit next to it.
- Dates: the value with `/ - .` removed between digits occurs in the cited line with those characters removed, with no digit immediately before it, and no digit immediately after it unless a time of day (`H:MM` / `HH:MM`) starts there (`18/01/201817:09:21` grounds `18/01/2018`; Rev-62).
- Text (vendor, description): the normalised value is a substring of the normalised line, or the best `difflib` ratio of the value against any same-length window of the line ≥ `GROUND_TEXT_MIN_RATIO`.
- Currency marker: occurs in the line not preceded by a letter.

| Code | Rule | Tolerance | Severity | N/A when |
|---|---|---|---|---|
| `OCR_UNAVAILABLE` | OCR raised or kept no line | — | soft | OCR available |
| `NOT_GROUNDED` | one finding per non-null summary field (vendor, date, currency, subtotal, discount, service_charge, tax, tax_rate, rounding, paid, change, tax_summary) not grounded; for total, only when total is confirmed by the second read | numbers exact after normalisation; text ratio `GROUND_TEXT_MIN_RATIO` | soft for vendor, date, subtotal, tax, total, service_charge; info for tax_summary, tax_rate, discount, currency, paid, change, rounding (Rev-63, Rev-64) | field null; OCR unavailable |
| `LINE_ITEMS_NOT_GROUNDED` | one finding listing the line items with any non-null value not grounded (first 3 named, then "and N more") | as above | info (Rev-63); each line is also marked in `line_items.csv` | no line items; OCR unavailable |
| `TOTAL_UNSUPPORTED` | total not grounded (or OCR unavailable) **and** not confirmed (second read unavailable, or its total null/unparseable) | — | hard | total null; `TOTAL_DISAGREES` present |

### 6.3 Arithmetic
| Code | Rule | Tolerance | Severity | N/A when |
|---|---|---|---|---|
| `LINE_AMOUNT_MISMATCH` | for some line, amount ≉ quantity × unit_price × (100 + r)/100 for every r ∈ `ALLOWED_TAX_RATES` (r = 0: plain; r = 6: unit price excludes tax, amount includes it); one finding listing the lines | `LINE_TOLERANCE` | soft | quantity, unit_price or amount null/unparseable on every line |
| `LINE_AMOUNT_MISSING` | ≥ 1 line item has amount `illegible`, `partly_legible` or unparseable, so line totals can't be checked (`not_printed` is not missing) | — | soft | no line items |
| `LINES_MISMATCH` | L ≉ subtotal **and** for every d ∈ {D, 0}, t ∈ {T, 0}: L − d + SC + t + R ≉ total | `AMOUNT_TOLERANCE` | hard | no line items; every line amount `not_printed`; any line amount `illegible`, `partly_legible` or unparseable; subtotal and total both null |
| `TOTAL_MISMATCH` | for every d ∈ {D, 0}, t ∈ {T, 0}: subtotal − d + SC + t + R ≉ total | `AMOUNT_TOLERANCE` | hard | subtotal or total null/unparseable |
| `ROUNDING_TOO_LARGE` | \|R\| > `ROUNDING_MAX` | — | hard | rounding null |
| `CHANGE_MISMATCH` [CUT-1] | paid − total ≉ change | `AMOUNT_TOLERANCE` | soft | paid, change or total null |

(t = 0 covers tax-inclusive prices with a printed tax amount; d = 0 covers a discount already printed among the line items.)

### 6.4 Plausibility
| Code | Rule | Tolerance | Severity | N/A when |
|---|---|---|---|---|
| `TAX_SUMMARY_MISMATCH` | a tax-summary row's tax ≉ base × r/100 and ≉ base × r/(100+r); or Σ row tax ≉ T | `TAX_TOLERANCE` | hard | no tax-summary rows (row parts null → that row N/A) |
| `TAX_RATE_IMPLAUSIBLE` | a printed rate ∉ `ALLOWED_TAX_RATES`; or (no summary, rate r printed, T ≠ 0) T ≉ (subtotal − D + SC) × r/100 and T ≉ (total − R) × r/(100+r); or (no summary, no rate) \|T\| > \|total − T − R\| × max(`ALLOWED_TAX_RATES`)/100 + tolerance | `TAX_TOLERANCE` | soft | tax null and no rate printed |
| `CURRENCY_NOT_PRINTED` | currency null with `not_printed` | — | info | — |
| `MARKER_IN_AMOUNT` | an amount value starts with a marker from `CURRENCY_MARKERS` (stripped when parsed); one finding listing them | — | info | no amount values |
| `CURRENCY_UNRECOGNISED` | printed marker not in `CURRENCY_MARKERS`; currency cell empty | — | soft | currency null |
| `DATE_INVALID` | printed date matches no accepted form, or is not a calendar date in DMY or MDY | — | hard | date null |
| `DATE_AMBIGUOUS` | DMY reading invalid but MDY reading valid (e.g. `05/25/2018`); date cell empty | — | soft | date null |
| `DATE_IN_FUTURE` | parsed date > reference date + `FUTURE_DATE_SLACK_DAYS`; reference date = date part of the primary record's `created_at` | — | hard | date null/invalid/ambiguous |

### 6.5 Agreement (primary vs second read)
| Code | Rule | Tolerance | Severity | N/A when |
|---|---|---|---|---|
| `SECOND_READ_UNAVAILABLE` | REQ-15 | — | soft | second read available |
| `TOTAL_DISAGREES` | both totals parsed and differ | `AGREE_AMOUNT_TOLERANCE` | hard | either total null/unparseable |
| `TOTAL_UNCONFIRMED` | second total null/unparseable; primary total grounded | — | soft | primary total null; second read unavailable |
| `DATE_DISAGREES` | both dates valid and different | exact | soft | either date null/invalid/ambiguous |
| `DATE_UNCONFIRMED` | primary date valid; second date null/invalid/ambiguous | — | soft | primary date not valid; second read unavailable |
| `VENDOR_DISAGREES` | both non-null and not `vendor_match` | `VENDOR_MATCH_MIN_RATIO` | soft | either null |
| `CURRENCY_DISAGREES` | both recognised and different codes | exact | soft | either null/unrecognised |

Subtotal and tax are not compared between the reads.

### 6.6 Completeness and document-level
| Code | Rule | Severity |
|---|---|---|
| `KEY_FIELD_MISSING` | key field null with `not_printed` | hard for total; soft for vendor, date |
| `FIELD_ILLEGIBLE` | field null with `illegible` or `partly_legible` (one finding per key field; one combined finding for other fields) | hard for key fields; soft otherwise |
| `AMOUNT_UNPARSEABLE` | printed amount text rejected by `money.py`; cell empty (one finding for total; one combined for others) | hard for total; soft otherwise |
| `EXTRACTION_FAILED` | REQ-01 (pdf), REQ-06, REQ-13 | fail |
| `UNREADABLE` | primary vendor, date and total all null | fail |
| `NO_EVIDENCE` | ≥ 1 of vendor/date/total non-null in the primary, and none of the non-null ones is grounded in OCR or confirmed by the second read (total equal; date equal; `vendor_match`). Applies whether or not OCR and the second read are available: with neither, nothing can be confirmed, so the document is FAILED. All values withheld. | fail |
| `DUPLICATE` | REQ-03; message: "Same file as `<original>` (identical contents): possible double submission." | hard |

At most one `fail` finding is reported, checked in the order `EXTRACTION_FAILED`, `UNREADABLE`, `NO_EVIDENCE`.

## 7. Confidence band rules

`assign_band(findings, evidence)`; first match wins:
1. **FAILED** if any `fail` finding.
2. **LOW** if any `hard` finding.
3. **HIGH** if all hold:
   - H1 OCR available;
   - H2 vendor, date and total are non-null, date valid, total parsed, and all three grounded;
   - H3 second read available, its total parsed and equal to the primary total, its date valid and equal to the primary date;
   - H4 no `soft` finding (arithmetic reconciles: no arithmetic finding of any severity).
4. **MEDIUM** otherwise.

Grounding gates the band by what a reviewer books (Rev-63): an ungrounded vendor, date, subtotal, tax or total is `soft` (or `hard` through `TOTAL_UNSUPPORTED`) and keeps a document out of HIGH; ungrounded line items, tax-summary rows, tax rate, discount, currency marker, paid, change and rounding are `info`. HIGH therefore does not vouch for those: line items carry their own `grounded` flag in `line_items.csv`. The arithmetic checks of §6.3 are unchanged and still apply to them.

`assign_band` checks H1–H3 from the evidence itself, not only from the absence of findings. Checks that are N/A do not block HIGH, so a receipt with no line items, subtotal or tax (parking ticket) can be HIGH on grounding plus agreement (Rev-11). By construction every failed H-condition also produces a soft or harder finding (REQ-35).

## 8. CSV contracts

### 8.1 `receipts.csv`
| # | Column | Content |
|---|---|---|
| 1 | `review_priority` | `1` FAILED, `2` LOW, `3` MEDIUM, `4` HIGH, so a plain ascending sort puts the work first (Rev-73) |
| 2 | `band` | `FAILED` / `LOW` / `MEDIUM` / `HIGH` |
| 3 | `review_reasons` | REQ-40; empty when no findings |
| 4 | `file` | path relative to the input folder, `/` separators |
| 5 | `vendor` | printed text, whitespace collapsed |
| 6 | `date` | ISO date |
| 7 | `currency` | ISO 4217 code via `CURRENCY_MARKERS`; `$` as printed |
| 8–13 | `subtotal`, `discount`, `service_charge`, `tax`, `rounding`, `total` | `format_amount` |
| 14 | `line_item_count` | integer; empty for FAILED |
| 15 | `missing_values` | `field: reason` for each empty brief field, joined by `; `. Reasons: `not printed`, `illegible`, `partly legible`, `could not be parsed ('<text>')`, `ambiguous date order ('<text>')`, `invalid date ('<text>')`, `currency marker not recognised ('<text>')`, `withheld (document failed)` |
| 16 | `finding_count` | number of findings, all severities |
| 17 | `finding_codes` | codes joined by `;`, same order as `review_reasons` |
| 18 | `duplicate_of` | relative path of the original, else empty |
| 19 | `date_printed` | primary date text as printed |
| 20 | `currency_printed` | primary currency text as printed |
| 21 | `ocr_lines` | number of numbered OCR lines (0 when unavailable); empty when no primary record |
| 22 | `content_size` | `WxH` |
| 23 | `sharpness` | 1 decimal |
| 24 | `contrast` | 1 decimal |
| 25 | `sha256` | lowercase hex |
| 26 | `primary_source` | `<backend>-<served model>/<prompt-version>`, e.g. `claude-code-claude-sonnet-5/primary-v1`; empty when no response |
| 27 | `second_source` | same for the second read; empty when unavailable |

FAILED rows: columns 5–13, 14, 19, 20 empty.

### 8.2 `line_items.csv`
Rows only for documents that are neither FAILED nor duplicates (REQ-37), so no line is counted twice.

| # | Column | Content |
|---|---|---|
| 1 | `review_priority` | `1` FAILED, `2` LOW, `3` MEDIUM, `4` HIGH, so a plain ascending sort puts the work first (Rev-73) |
| 2 | `band` | document band |
| 3 | `file` | as receipts.csv |
| 4 | `line_no` | 1-based printed order |
| 5 | `description` | printed text |
| 6 | `quantity` | Decimal as printed scale; empty if not printed |
| 7 | `unit_price` | `format_amount` |
| 8 | `amount` | `format_amount` |
| 9 | `grounded` | `yes` if every non-null value of the line is grounded, `no` otherwise, empty when OCR unavailable; this is the per-line record behind the `info` finding `LINE_ITEMS_NOT_GROUNDED` |
| 10 | `sha256` | as receipts.csv |

### 8.3 Sort and format
- `receipts.csv`: band rank FAILED < LOW < MEDIUM < HIGH; then `finding_count` descending; then `file` ascending (ordinal string compare).
- `line_items.csv`: documents in `receipts.csv` order, then `line_no` ascending.
- Both files carry `review_priority`, which rises in that order, so sorting a spreadsheet by it ascending keeps the work first (Rev-73).
- Header row always written, also for an empty input folder. No timestamps in either file.
- Text cells that a spreadsheet would read as a formula are prefixed with `'` (REQ-39, Rev-54).

## 9. Golden-set file format

### 9.1 `eval/golden/<file-stem>.json`

Labels follow the field definitions of §5.2 (Rev-48).
```json
{
  "file": "<file name in data/receipts/>",
  "labelled_by": "<person> | claude-draft",
  "verified_by": "<person>",
  "labelled_on": "YYYY-MM-DD",
  "vendor": "SANYU STATIONERY SHOP",
  "date": "2018-03-05",
  "currency": "MYR",
  "subtotal": "11.79",
  "tax": "0.71",
  "total": "12.50",
  "line_items": [
    {"description": "PEN BLUE", "quantity": "2", "unit_price": "1.50", "amount": "3.00"}
  ],
  "notes": "free text"
}
```
- **Keys.** Exactly the 12 top-level keys shown, all required; each line item has exactly `description`, `quantity`, `unit_price`, `amount`. Any other (unknown) key, at top level or in a line item, is rejected.
- **Provenance.** `labelled_by` (string): who wrote the labels; may be `claude-draft` when Claude drafted them from the image. `verified_by` (non-empty string, not `claude-draft`): the person who checked every label against the image. A file is part of the golden set only once `verified_by` is set.
- **Values.** Amounts and quantities are strings parsed with `money.py` (or `null` when not printed); `date` is ISO or `null`; `currency` is an ISO code or `null`.

### 9.2 Scoring
- vendor: `vendor_match`; date: equal; subtotal, tax, total: equal Decimal; both empty counts as correct.
- currency: compared only when the golden value is non-null: the read marker is mapped through `CURRENCY_MARKERS` (`RM` / `MYR` → `MYR`) and must equal it; any other marker, or none, is a mismatch.
- line_items: same count and, position by position, amount equal, quantity and unit_price equal where the golden value is non-null, description ratio ≥ `GROUND_TEXT_MIN_RATIO`.
- Key values right = vendor, date and total correct.
- Field accuracy = correct / golden documents (FAILED documents count as incorrect unless the golden value is null).
- Band precision = documents in the band with key values right / documents in the band.
- Every precision and accuracy figure is printed as `k/n (p %)` followed by the lower bound of its 95 % Wilson score interval, e.g. `4/4 (100 %), 95% lower bound 51.0 %`; `p` drops a trailing `.0`, the bound keeps one decimal; with `n` = 0: `0/0 (not measured)` (Rev-65).

### 9.3 Planted mutations (applied to the parsed primary extraction; OCR lines unchanged; second read unchanged except in P6)
| Id | Mutation | Applicable when |
|---|---|---|
| P1 | total: first digit after the decimal point d → (d+1) mod 10 (units digit if no decimal point); citation kept | total parsed |
| P2 | swap subtotal and total (text and citations) | both parsed and different |
| P3 | remove the first line item with non-zero amount | ≥ 2 line items |
| P4 | total × 10, printed scale kept (`12.50` → `125.00`) | total parsed |
| P5 | tax + 0.10 | tax parsed |
| P6 | the P1 change made identically to the total of both the primary and the second read (Rev-69) | both totals parsed and equal |

A mutation is applicable only if the unmutated document is MEDIUM or HIGH. **Detected** = mutated band LOW or FAILED. **Flagged** = mutated document has ≥ 1 finding code not present unmutated.

## 10. CLI
```
tallyproof run INPUT_DIR --out OUT_DIR [--offline]
tallyproof eval [--out OUT_DIR]                   # cached; default OUT_DIR: docs/eval
tallyproof eval --live                            # report.md in out/eval-live/live-<ts>/
tallyproof --help | run --help | eval --help
```
- stdout (run): `<n> documents: FAILED a, LOW b, MEDIUM c, HIGH d. Wrote <out>/receipts.csv and <out>/line_items.csv`
- stderr: logs (one line per document: file, band, finding count, `cache hit` / `called <backend>`).
- Exit: 0 written; 1 fatal; 2 usage. `eval` exits 1 if a golden file is invalid (REQ-43).
- Report (`report.md`), sections in this order (Rev-66): How to read this; Per-band precision on key values; Per-field accuracy; HIGH rows outside the golden set (not measured); Planted errors; Do bands separate right from wrong?; Naive baseline and false flags (with the number of correct golden receipts sent to review); Synthetic blank and noise images; Disclosure.

## 11. Acceptance criteria

All ACs run under default `uv run pytest` without network or `claude`, except those marked *(review)* (checked by the human in code review) or *(manual)*.

**Fixture builder (Rev-04).** All test inputs come from one module, `tests/builders.py`; there are no hand-made fixture files. It provides:
- `case(name)`: an `Evidence` built from a clean layout plus the named change. Clean layouts: `clean_exclusive`, `clean_inclusive`, `zero_rated_mix`, `gst_zero_period`, `rounding_adj`, `service_charge`, `member_discount`, `weighed_item`, `credit_note`, `parking_ticket`, `price_excl_amount_incl`. Each case has its expected band and codes in one table, `CASES`, in the same module.
- `primary_json(case)` / `second_json(case)`: response text for parsing and cache tests.
- `image(kind, size)`: Pillow images (`receipt`, `blank`, `noise`, `page_with_block`, `page_with_edge_line`, `exif6`).
- `e2e_folder(tmp)`: writes `a.png`, `b.png`, `c.png`, `dup_of_a.png` (copy of `a.png`), `corrupt.png`, `notes.txt`, `scan.pdf`, plus cache records for `a.png` and `b.png` only.
- `golden(**overrides)`: a valid golden JSON file per §9.1 (default `labelled_by="claude-draft"`, `verified_by="tester"`); an override sets or adds a key, the sentinel `MISSING` removes it, and `line_item_overrides` does the same for the first line item.

### Ingest, preprocessing, OCR
- **AC-01** (REQ-01, REQ-36) `run <e2e_folder> --offline` writes 6 rows (a, b, c, corrupt, dup_of_a, scan.pdf); `notes.txt` produces one stderr line and no row; `scan.pdf` is FAILED with "PDF files are not supported".
- **AC-02** (REQ-02, REQ-03, REQ-37) In the e2e run, `dup_of_a.png` has `duplicate_of` = `a.png`, a `DUPLICATE` finding, band LOW, the same sha256 and values as `a.png`, and no rows in `line_items.csv`; with a counting fake backend in live mode, exactly one primary call is made for the pair.
- **AC-03** (REQ-04) `image("exif6")` comes out rotated (width and height swapped); `image("page_with_block")` (2480×3508 white with a centred 600×1800 dark block) is cropped to the block ± margin, and so is `image("page_with_edge_line")` (the same page with a thin black line along one edge); a 1000×6000 image comes out with long edge 2576; an 800×600 image keeps its size.
- **AC-04** (REQ-05) `image("blank")` gives contrast 0.0 and sharpness 0.0; content size equals the output size.
- **AC-05** (REQ-06) `corrupt.png` is FAILED with "could not be opened as an image"; the fake backend records no call for it.
- **AC-06** (REQ-07) A fake OCR engine returning boxes out of order plus one line with score 0.3 yields lines sorted top-to-bottom, the low-score line dropped, ids `L01…`; 105 kept lines are numbered `L001…L105`. The default engine factory, given a fake `RapidOCR` class, passes `OCR_THREADS` as `intra_op_num_threads` and 1 as `inter_op_num_threads`.
- **AC-07** (REQ-08) A fake OCR engine that raises, and one returning `[]`, each give `OCR_UNAVAILABLE`, and the primary request text states that no OCR lines are available.

### Extraction and backends
- **AC-08** (REQ-09, REQ-14) For one e2e image, the primary `ExtractionRequest` has the PNG path, OCR lines rendered `L01: …`, prompt version `primary-v1`; the second-read request has `ocr_lines` None and its prompt text contains no OCR line text and no primary value.
- **AC-09** (REQ-10) `primary_json(case("clean_exclusive"))` parses; a response with both `text` and `null_reason` set and the text `not json` are invalid output; a response with an extra `confidence` key parses and the key is dropped.
- **AC-10** (REQ-11) With a fake process runner, the `claude-code` backend's argv contains `-p`, `--model sonnet`, `--tools Read`, `--allowedTools Read`, `--output-format json`, `--json-schema`, `--add-dir`, `--safe-mode`, `--no-session-persistence`, `--strict-mcp-config`; the working directory is the `--add-dir` directory holding the image; the prompt is passed on stdin; env has `TALLYPROOF_EXTRACTION_SUBPROCESS=1` and, of the parent's `CLAUDE*` variables, only `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_GIT_BASH_PATH`; env has neither `ANTHROPIC_API_KEY` nor `GEMINI_API_KEY`; timeout = `CLAUDE_TIMEOUT_S`. The result text comes from `structured_output`; `is_error: true`, a missing `structured_output` and one that does not match `PrimaryExtraction` are each a failure and are not cached.
- **AC-11** (REQ-12) The pipeline creates its worker pool through an injectable executor factory with `max_workers == PARALLELISM` (no timing).
- **AC-12** (REQ-13) Fake runner returning exit code 1, raising timeout, and returning non-JSON: each document is FAILED with a message naming the cause ("exited with code 1", "timed out after 180 s", "invalid output"), and both CSVs are still written.
- **AC-13** (REQ-14, REQ-15) Gemini backend with a fake client and sleeper: the call uses `GEMINI_MODEL`, `response_json_schema`, temperature 0 and timeout `GEMINI_TIMEOUT_S`; no `GEMINI_API_KEY` → `SECOND_READ_UNAVAILABLE`; one 429, and one 503, then success → one retry, read available; 429 twice, and 503 twice → `SECOND_READ_UNAVAILABLE`; an empty or schema-invalid reply → unavailable and not cached; the wait is min(server delay, `GEMINI_RETRY_MAX_WAIT_S`).
- **AC-14** *(review)* (REQ-16) Code review of batches C and D confirms no module outside `tallyproof/extractors/` imports `google.genai` or `subprocess`.

### Cache and reproducibility
- **AC-15** (REQ-17, REQ-22) After a fake live run with `GEMINI_API_KEY=test-key-123`, `cache/<sha>__primary-v1__claude-code-sonnet.json` exists with every REQ-17 key, the OCR lines sent and `served_model` (from a fake `modelUsage` that also lists a helper model with fewer output tokens; a fake Gemini `model_version` that differs from the requested id for the second record); the string `test-key-123` occurs in no cache file, CSV or captured log.
- **AC-16** (REQ-18) A second live run over the same images, with a fake backend and a fake OCR engine that fail the test if called, produces the same CSVs.
- **AC-17** (REQ-19) `run <e2e_folder> --offline` with the socket and subprocess guards active: `c.png` is FAILED "no cached response for this image"; `b.png`'s value cells equal its builder case values.
- **AC-18** (REQ-20) Two offline e2e runs produce byte-identical files; a live run with the fake backend over a full cache produces the same bytes.
- **AC-19** (REQ-21) With the registry patched to `primary-v2`, the offline e2e run finds no primary records (all non-duplicate images FAILED), a fake live run writes keys containing `__primary-v2__` and `claude-code-sonnet`, and `primary_source` reads `claude-code-claude-sonnet-5/primary-v2` for a fake served id `claude-sonnet-5`.
- **AC-55** (REQ-07, REQ-17, REQ-18, REQ-19) A run with a fake OCR engine writes `cache/<sha>__ocr-<engine version>-<hash>.json` with every REQ-17 OCR key; a later run with no primary record (registry patched to `primary-v2`) and an OCR engine that fails the test if called sends the cached lines in the primary request; an `--offline` run with that engine does not call it; a different engine version or a changed constant does not use the file; an engine that raises writes none.

### Validation (every case also checks its `CASES` codes exactly)
- **AC-20** (REQ-23) `validate` on every case twice returns equal findings, with `socket.socket`, `open` and `datetime.now` patched to raise.
- **AC-21** (REQ-24) `grounding_confusables` (OCR `TOTAL 1O.5O`, value `10.50`; OCR `SANYU STAT1ONERY SHOP`) → grounded, HIGH; `grounding_boundary` (total `12.50` citing a line `112.50`, second read agrees) → `NOT_GROUNDED` (total), MEDIUM; `bad_citation` (vendor cites `L99`) → `NOT_GROUNDED` whose message names `L99`.
- **AC-22** (REQ-24, REQ-29) `ungrounded_total_unconfirmed` (vendor and date grounded; total cites a wrong line; second total null) → `TOTAL_UNSUPPORTED`, LOW.
- **AC-23** (REQ-25) Every clean layout, including `price_excl_amount_incl` (2 × 10.00 printed as 21.20), → no arithmetic or plausibility finding, HIGH.
- **AC-24** (REQ-25) `total_mismatch` → `TOTAL_MISMATCH` whose message contains `11.79`, `0.71` and `12.60`, LOW; `lines_mismatch` → `LINES_MISMATCH` with message "Line items add up to 45.00 but the subtotal says 46.00 and the total says 47.70.", LOW; `line_amount_mismatch` → `LINE_AMOUNT_MISMATCH` naming the line and `2 × 3.50 = 7.00`, printed `6.50`, MEDIUM; `rounding_too_large` → `ROUNDING_TOO_LARGE`, LOW.
- **AC-25** (REQ-26) `tax_summary_mismatch` → `TAX_SUMMARY_MISMATCH`, LOW; `tax_rate_implausible` (tax 10 % of subtotal, no summary) → `TAX_RATE_IMPLAUSIBLE`, MEDIUM.
- **AC-26** (REQ-27) `currency_not_printed` → `CURRENCY_NOT_PRINTED`, currency cell empty, `missing_values` contains `currency: not printed`; `currency_unrecognised` (`€`) → `CURRENCY_UNRECOGNISED`, currency empty, `currency_printed` = `€`.
- **AC-27** (REQ-28) `date_invalid` (`31/02/2018`) → `DATE_INVALID`, LOW; `date_future` → `DATE_IN_FUTURE`, LOW; `date_ambiguous` (`05/25/2018`) → `DATE_AMBIGUOUS`, date empty, MEDIUM; `clean_exclusive` (`05/03/2018`) → date `2018-03-05`. A `parse_date` table test covers every accepted form in §5.4.
- **AC-28** (REQ-29) `total_disagrees` → `TOTAL_DISAGREES`, LOW; `date_disagrees` → `DATE_DISAGREES`, MEDIUM; `vendor_suffix_agree` (`SANYU STATIONERY SHOP SDN BHD (123456-X)` vs `Sanyu Stationery Shop`) → no vendor finding; `vendor_disagrees` → `VENDOR_DISAGREES`; `currency_disagrees` → `CURRENCY_DISAGREES`; `second_read_unavailable` → `SECOND_READ_UNAVAILABLE`, MEDIUM; `total_unconfirmed` → `TOTAL_UNCONFIRMED`, MEDIUM.
- **AC-29** (REQ-30) `key_field_illegible` (date `partly_legible`) → `FIELD_ILLEGIBLE` hard, LOW; `total_not_printed` → `KEY_FIELD_MISSING` hard, LOW; `amount_unparseable` (total `12,50`) → `AMOUNT_UNPARSEABLE`, total empty, `missing_values` contains `total: could not be parsed ('12,50')`, LOW.
- **AC-30** (REQ-31) For every case, every non-empty value cell equals the formatted parse of the primary's printed text for that field; in `member_discount` the discount line has no quantity → `quantity` cell empty; `second_fills_gap` (primary subtotal null, second subtotal `11.79`) → subtotal cell empty.
- **AC-31** (REQ-32, REQ-48) `blank_page` → `UNREADABLE`, FAILED; `no_evidence_hallucination` (noise-like OCR, primary invents vendor/date/total, second read all null) → `NO_EVIDENCE`, FAILED; `no_evidence_no_second` (same, second read unavailable) → `NO_EVIDENCE`, FAILED; `ocr_unavailable_no_second` → `NO_EVIDENCE`, FAILED; in all four, every value cell is empty and there are no line-item rows. Counter-case `ocr_unavailable_second_agrees` (`clean_exclusive` with OCR unavailable; second read agrees on vendor, date and total) → band MEDIUM, codes exactly [`OCR_UNAVAILABLE`] (no `NO_EVIDENCE`, no `TOTAL_UNSUPPORTED`), value cells filled. An invalid primary response → `EXTRACTION_FAILED`.
- **AC-32** (REQ-33) The JSON schemas of `PrimaryExtraction` and `SecondRead` contain no property whose name contains `confiden` or `certain`; `assign_band`'s parameters are exactly `findings` and `evidence`.

### Bands
- **AC-33** (REQ-34) For every case, `assign_band(validate(e), e)` equals its `CASES` band.
- **AC-34** (REQ-35) Over all cases: HIGH ⇒ no fail/hard/soft finding; MEDIUM ⇒ ≥ 1 soft and no hard/fail; LOW ⇒ ≥ 1 hard and no fail; FAILED ⇒ ≥ 1 fail.
- **AC-35** (REQ-34) `assign_band([], evidence)` returns MEDIUM when evidence has OCR unavailable, or a key field ungrounded, or the second read unavailable (H1–H3 checked directly).

### Output and CLI
- **AC-36** (REQ-36, REQ-37) Header rows equal the §8.1 and §8.2 column lists exactly.
- **AC-37** (REQ-39) The e2e `receipts.csv` starts with bytes `EF BB BF` and uses `\r\n`; in `credit_note` the total `12.50-` is written `-12.50`; a null subtotal is an empty cell, never `0`.
- **AC-38** (REQ-38) Results with bands {HIGH, FAILED, LOW, MEDIUM, LOW} and differing finding counts sort as FAILED, LOW (more findings), LOW, MEDIUM, HIGH, ties by file name; `line_items.csv` follows document order. `review_priority` is `1`/`2`/`3`/`4` for FAILED/LOW/MEDIUM/HIGH in both files, and a stable ascending sort by it leaves the rows as written (Rev-73).
- **AC-39** (REQ-40) For `total_mismatch` plus a soft finding, `review_reasons` lists the hard message first, joined by ` | `, and `finding_codes` uses the same order.
- **AC-40** (REQ-41) `tallyproof --help` and `run --help` exit 0; a missing input folder exits 1 with a stderr message; the e2e offline run prints exactly one stdout line matching §10 and every log line goes to stderr.
- **AC-41** (REQ-42, REQ-45) `tallyproof eval --out <tmp>`, with golden dir, samples dir and cache dir pointed at a builder-made mini set (3 golden files over e2e images), writes `report.md` containing per-field accuracy and per-band precision in `k/n (p %)` form, the planted table, the synthetic section and the naive-baseline line.

### Evaluation
- **AC-42** (REQ-43) `golden()` and `golden(labelled_by="ana")` load. Each of these raises an error naming the file and the field or key: `golden(verified_by=MISSING)`, `golden(verified_by="")`, `golden(verified_by="claude-draft")`, `golden(total=MISSING)`, `golden(total=12.5)` (number), `golden(date="05/03/2018")`, `golden(reviewer="x")` (unknown top-level key), `golden(line_item_overrides={"sku": "P004"})` (unknown line-item key).
- **AC-43** (REQ-44) `tests/test_golden_regression.py` replays `cache/` for every `eval/golden/*.json` and asserts HIGH precision = 100 % and ≤ 1 clean receipt in LOW/FAILED (needs the golden set and cache from batch E).
- **AC-44** (REQ-45) With 3 HIGH documents of which 2 have key values right, precision is reported `2/3 (66.7 %)`.
- **AC-45** (REQ-46) `eval --live` with fake backends writes records under `EVAL_LIVE_DIR/live-<ts>/cache/` and `report.md` under `EVAL_LIVE_DIR/live-<ts>/`; the default report folder and a hash of `CACHE_DIR` taken before and after are unchanged. `eval --live --out <dir>` exits 2 (Rev-74).
- **AC-46** (REQ-47) On `clean_exclusive`, P1–P5 produce exactly: total `12.60`; subtotal/total swapped; first item removed; total `125.00`; tax `0.81`. Over all clean layouts, P1–P4 are detected and P5 flagged for every applicable case; non-applicable ones are counted N/A. The golden regression test asserts the same rates on golden receipts.
- **AC-47** (REQ-48) With the committed cache (batch E), `eval/synthetic/blank.png` and `noise.png` are FAILED or LOW with every value cell empty.
- **AC-48** (REQ-49) Over the clean layouts, the naive check flags at least `clean_inclusive` (lines include tax; printed subtotal excludes it) and `parking_ticket` (no lines, no subtotal), while TallyProof puts no clean layout in LOW/FAILED; the report shows both counts.

### Engineering and docs
- **AC-49** (REQ-50) `parse_amount` table: `"12.50"`→`12.50`; `"RM 1,234.50"`→`1234.50`; `"3.00-"`→`-3.00`; `"(3.00)"`→`-3.00`; `"-0.02"`→`-0.02`; `"12"`→`12`; `"12,50"`, `"1.2.3"`, `"12.5O"`, `""` → ParseError; `12.5` (float) → TypeError; `parse_quantity("0.456kg")`→`0.456`; `format_amount(Decimal("-3.00"))`→`-3.00`.
- **AC-50** *(review)* (REQ-51) Code review confirms model ids, thresholds and tolerances appear only in `config.py`.
- **AC-51** (REQ-52) `conftest.py` makes `socket.socket.connect` and spawning `claude` raise; `pytest --collect-only -q` deselects tests marked `live` by default.
- **AC-52** *(review)* (REQ-53) The human checks README has: Install, Keys, Run, Offline replay, Evaluation, For finance reviewers, Privacy.
- **AC-53** *(manual)* (REQ-20) After the full live sample run (task D3), `uv run tallyproof run data/receipts --out out/ --offline` twice gives byte-identical CSVs equal to the committed `results/receipts.csv` and `results/line_items.csv` (Rev-71).

### Cut-list
- **AC-54** (REQ-54) `change_mismatch` (paid 50.00, total 12.50, change 37.00) → `CHANGE_MISMATCH`, MEDIUM.

## 12. Open questions

None open. All draft-v1 questions are resolved below; details in §13.

| OQ | Resolution | Rev |
|---|---|---|
| OQ-01 `NO_EVIDENCE` | Accepted and widened: applies even when the second read is unavailable | Rev-05 |
| OQ-02 Duplicates | Later copy is LOW (`DUPLICATE` hard) | Rev-07 |
| OQ-03 Default currency | None; empty cell + soft finding | Rev-09 |
| OQ-04 Compare tax between reads | No | Rev-09 |
| OQ-05 HIGH with no applicable arithmetic | Allowed (simplest) | Rev-11 |
| OQ-06 Targets | HIGH precision 100 %; ≤ 1 false flag among clean golden receipts; field accuracy reported only | Rev-10 |
| OQ-07 `eval --live` folder | Accepted | Rev-08 |
| OQ-08 Free-tier guard | No code guard; README privacy rule (simplest) | Rev-11 |
| OQ-09 Skip model calls for blank images | No (simplest) | Rev-11 |
| OQ-10 Quality metrics in band | No; recorded only (simplest) | Rev-11 |
| OQ-11 Samples not in repo | No automated test depends on them; needed only for D3 and batch E | Rev-11 |
| OQ-12 SST 10 % | Keep {0, 6}; 10 % gets a soft flag (simplest) | Rev-11 |
| OQ-13 Service-charge rate check | No (simplest) | Rev-11 |
| OQ-14 Duplicate line items | Excluded from `line_items.csv` | Rev-07 |
| OQ-15 PDF in folder | Keep FAILED row (simplest way to satisfy brief Must 5: no document silently dropped) | Rev-11 |

## 13. Revisions

| Rev | Date | Section | Change | Reason | Approved by |
|---|---|---|---|---|---|
| Rev-01 | 2026-12-05 | §2, §4, §11, TASKS | Static HTML report, `anthropic` backend, tall-image tiling and date-aware tax regimes moved to the deferred cut list: draft-v1 REQ-56–59, AC-62–65, constants `ANTHROPIC_MODEL`, `TILE_*`, `TAX_REGIMES` and the optional `anthropic` dependency removed. `CHANGE_MISMATCH` stays as the only planned cut-list item (now CUT-1). | MVP scope | design review 2026-12-05 |
| Rev-02 | 2026-12-05 | §4, §11 | Draft-v1 REQ-05 (byte-identical preprocessed PNG) and AC-06 removed. | Low-value test; replay does not depend on it (OCR lines are cached) | design review 2026-12-05 |
| Rev-03 | 2026-12-05 | §4, §11 | Timing-based concurrency test replaced by an executor-factory check (AC-11); static code scans (draft-v1 AC-17, AC-57, float scan in AC-56) and README test (AC-59) replaced by *(review)* ACs (AC-14, AC-50, AC-52). REQ-12 reworded to the worker pool. | Low-value tests | design review 2026-12-05 |
| Rev-04 | 2026-12-05 | §11 | Hand-made fixture files (`tests/fixtures/cases/*.json`, `responses/`, `e2e/`, `golden/`, `eval/`, expected CSVs) replaced by one builder module `tests/builders.py`. Expected-CSV comparison replaced by cell assertions plus run-to-run byte identity. | Simpler fixtures | design review 2026-12-05 |
| Rev-05 | 2026-12-05 | §6.6, AC-31 | `NO_EVIDENCE` no longer requires an available second read. Consequence: a document with OCR unavailable and second read unavailable is FAILED (was LOW via `TOTAL_UNSUPPORTED`). New cases `no_evidence_no_second`, `ocr_unavailable_no_second`. | An invented value on a noise image must never show up as LOW | design review 2026-12-05 |
| Rev-06 | 2026-12-05 | §6.3, §1.1, AC-23 | `LINE_AMOUNT_MISMATCH` accepts amount ≈ quantity × unit_price × (100 + r)/100 for r ∈ `ALLOWED_TAX_RATES`. New clean layout `price_excl_amount_incl`. | Lines with tax-exclusive unit price and tax-inclusive amount | design review 2026-12-05 |
| Rev-07 | 2026-12-05 | REQ-03, REQ-37, §6.6, §8.2, AC-02 | `DUPLICATE` is `hard` (later copy LOW, or FAILED if the original is FAILED); duplicates get no `line_items.csv` rows. | Possible double submission; lines not counted twice | design review 2026-12-05 |
| Rev-08 | 2026-12-05 | §6.1, §5.2, REQ-17/18, §6.4, REQ-46 | Accepted as drafted: severity levels, extra extraction fields, OCR lines in the cache record, future-date reference = record `created_at`, separate `eval --live` folder. | Review decision | design review 2026-12-05 |
| Rev-09 | 2026-12-05 | REQ-27, §5.3, §6.5 | No default currency; subtotal/tax never compared between reads. | Review decision | design review 2026-12-05 |
| Rev-10 | 2026-12-05 | REQ-44, REQ-45, §1.1 | Targets: HIGH precision 100 % (`HIGH_MIN_PRECISION`), ≤ 1 clean golden receipt in LOW/FAILED (`MAX_CLEAN_FALSE_FLAGS`). `eval/baseline.json` accuracy floors removed; field accuracy reported only. | Review decision | design review 2026-12-05 |
| Rev-11 | 2026-12-05 | §3, §7, §12 | Remaining questions resolved with the simplest option (see §12 table: OQ-05, 08, 09, 10, 11, 12, 13, 15). | Review instruction | design review 2026-12-05 |
| Rev-12 | 2026-12-05 | §4, §11 | REQs and ACs renumbered after removals (no code or tests referenced the old ids). | Readability | design review 2026-12-05 |
| Rev-13 | 2026-12-05 | TASKS | Tasks merged to ≤ 4 per batch (20 tasks plus one human labelling step). | Review instruction | design review 2026-12-05 |
| Rev-14 | 2026-12-05 | §11 AC-31 | Added builder case `ocr_unavailable_second_agrees` (OCR unavailable; second read agrees on vendor, date and total): expected band MEDIUM, codes exactly [`OCR_UNAVAILABLE`], values shown. No rule change: confirms that `NO_EVIDENCE` and `TOTAL_UNSUPPORTED` do not fire when the second read confirms the key values. | Pin the boundary of the widened `NO_EVIDENCE` rule (Rev-05) | project owner 2026-12-05 |
| Rev-15 | 2026-12-05 | §1.1, A-01, §9.1, AC-53 | Sample input folder renamed from `samples/receipts/` to `data/receipts/`: `SAMPLES_DIR` default, assumption A-01, golden `file` field description, and the AC-53 command. Constant name `SAMPLES_DIR` unchanged; `run` has no default input folder, so no CLI default changes. | Project folder layout | project owner 2026-12-05 |
| Rev-16 | 2026-12-05 | §9.1, A-11, REQ-43, §11 builder, AC-42 | Golden files gain required key `verified_by` (person who checked every label against the image; non-empty, not `claude-draft`); `labelled_by` may be `claude-draft`. Golden key sets are now closed: any unknown top-level or line-item key is rejected. A-11 changed from "typed by a person, not pre-filled by a model" to "may be drafted by Claude, verified by a person". `golden()` builder gains `MISSING` and `line_item_overrides`; AC-42 cases updated. The 10 existing `eval/golden/*.json` files already match. | Record who verified model-drafted labels; catch typos in key names | project owner 2026-12-05 |
| Rev-17 | 2026-12-05 | §5.4, REQ-39 | `format_amount` never writes zero with a sign (`"(.00)"` → `"0.00"`). | No `-0.00` in output | project owner 2026-12-05 |
| Rev-18 | 2026-12-05 | §5.4 | In `parse_amount` the sign (leading `-`, trailing `-` or parentheses) may be on either side of the currency marker (`-RM3.00`, `RM-3.00`). At most one sign. | Both placements are unambiguous | project owner 2026-12-05 |
| Rev-19 | 2026-12-05 | §5.4 | In `parse_quantity` a space is allowed between the number and the unit (`2 PCS`, `0.456 KG`). | Same printed quantity with or without space | project owner 2026-12-05 |
| Rev-20 | 2026-12-05 | §1.1, §5.4 | `parse_quantity` accepts a trailing unit only from the closed list `QUANTITY_UNITS` in `config.py` (`KG G L ML PC PCS EA UNIT UNITS`, case-insensitive), replacing "a trailing unit of letters". Any other letters → ParseError. | A misread `O` or `Q` must not be dropped as a unit | project owner 2026-12-05 |
| Rev-21 | 2026-12-05 | §5.4 | Currency markers in `parse_amount` are case-insensitive (`rm 3.00` → `3.00`). | Consistent with the §5.4 currency rule | project owner 2026-12-05 |
| Rev-22 | 2026-12-05 | §1.1, §5.4 | `LITRE_UNITS` (`L`, `ML`) are accepted only when all uppercase or after a space: `2l`, `1l`, `500ml` → ParseError; `2L`, `2 l`, `500ML` parse. In the same change `PKT`, `NOS`, `BOX` were added to `QUANTITY_UNITS` (extends Rev-20). §1.1 and §5.4 wording brought in line with Rev-17–Rev-22. | A lowercase `l` attached to a number may be a misread digit `1` | project owner 2026-12-05 |
| Rev-23 | 2026-12-05 | §6.3, §6.4 | A discount, service charge, tax or rounding that is printed but cannot be parsed is not treated as 0: `LINES_MISMATCH`, `TOTAL_MISMATCH` and the amount formulas of `TAX_RATE_IMPLAUSIBLE` are N/A. A null one (any reason) is 0. In `LINES_MISMATCH` an unparseable subtotal or total counts as missing. | Avoid a hard mismatch built on an unknown term | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-24 | 2026-12-05 | §6.4 | `TAX_SUMMARY_MISMATCH` compares the row sum with T only when the printed tax and every row tax parse. | A missing value is not 0 here | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-25 | 2026-12-05 | §6.4 | `TAX_RATE_IMPLAUSIBLE`: tax-summary row rates are printed rates too; with a printed rate, a formula whose input is missing is left out and the finding needs every computable formula to fail; an unparseable rate counts as no rate. One finding per document. | §6.4 did not say | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-26 | 2026-12-05 | §6.6 | The 'other fields' of `FIELD_ILLEGIBLE` and `AMOUNT_UNPARSEABLE` include line-item and tax-summary values (descriptions for `FIELD_ILLEGIBLE` only). | §6.6 did not say | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-27 | 2026-12-05 | §5.4 | `vendor_match` is false when either vendor normalises to an empty string. | An empty string is contained in every string | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-28 | 2026-12-05 | §6.5, AC-28 | With the v1 `CURRENCY_MARKERS` (MYR only) `CURRENCY_DISAGREES` cannot occur on real input; the check is built and its test case adds a second marker for the duration of the test. | AC-28 needs two recognised codes | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-29 | 2026-12-05 | §6.2 | The value is normalised like the line for text, date and currency matching; for amounts, quantities and rates the digits-and-point form is taken from the value as given (NFKC), without confusable replacement. | §6.2 only described line normalisation; `S$12.50` must not become `512.50` | Claude, Batch B; reviewed and accepted by project owner 2026-12-05 |
| Rev-30 | 2026-12-05 | §6.3, AC-24 | A line item whose amount is null with `not_printed` is a row printed without an amount: it counts as 0 in L and is not listed by `LINE_AMOUNT_MISSING`. Only `illegible`, `partly_legible` or unparseable amounts are missing (they raise `LINE_AMOUNT_MISSING` and make `LINES_MISMATCH` N/A). The 0 is used in the sum only; the amount stays empty (REQ-31). | Receipts print rows with no amount; they are not doubtful reads | project owner 2026-12-05 |
| Rev-31 | 2026-12-05 | §6.1, §6.4, AC-26 | `CURRENCY_NOT_PRINTED` severity is `info` (was `soft`), so on its own it does not prevent HIGH. Replaces the §6.1 note that no v1 code uses `info`. | A missing marker is a fact about the document, not a doubtful read | project owner 2026-12-05 |
| Rev-32 | 2026-12-05 | §6.3 | If every line amount is null with `not_printed`, the lines-vs-subtotal check is N/A (no `LINES_MISMATCH`); `TOTAL_MISMATCH` is unaffected. §6.1 and the §6.3–§6.4 tables updated to match Rev-30–Rev-32. | With no printed amounts there is nothing to add up | project owner 2026-12-05 |
| Rev-33 | 2026-12-05 | REQ-04, §1.1, AC-03 | A pixel is dark when its grey value is below the image's median grey − `CROP_DARK_DELTA`. The content box is found on a 3×3 median-filtered copy and ignores an outer strip of `CROP_EDGE_IGNORE_FRACTION` on each side; the crop is taken from the unfiltered image. Constants: `CROP_DARK_DELTA` 60, `CROP_MIN_DARK_FRACTION` 0.005, `CROP_MARGIN_FRACTION` 0.02, `CROP_EDGE_IGNORE_FRACTION` 0.01. | Scan edge lines and dotted backgrounds defeat the plain rule (spike C0) | project owner 2026-12-05 |
| Rev-34 | 2026-12-05 | REQ-11, AC-10 | The `claude-code` backend also passes `--safe-mode`, `--no-session-persistence` and `--strict-mcp-config`, runs with a temp dir holding the image as working directory (`--add-dir` the same), sends the prompt on stdin, and reads `structured_output`; `is_error` or a missing `structured_output` is a primary failure. It removes `CLAUDE*` environment variables and keeps `TALLYPROOF_EXTRACTION_SUBPROCESS=1`. | Keeps project instructions, user customizations and a surrounding Claude Code session out of extraction | project owner 2026-12-05 |
| Rev-35 | 2026-12-05 | §1.1, REQ-14, AC-13 | `GEMINI_MODEL` = `gemini-3.5-flash-lite`. The request uses `response_json_schema`, temperature 0, and a client timeout of `GEMINI_TIMEOUT_S`. | Spike result; the SDK was run without a default time limit | project owner 2026-12-05 |
| Rev-36 | 2026-12-05 | REQ-07, §1.1, AC-06 | OCR uses the `rapidocr` package with `onnxruntime`; `OCR_THREADS` = 6 sets `intra_op_num_threads` (`inter_op` 1). | Default threading was about three times slower | project owner 2026-12-05 |
| Rev-37 | 2026-12-05 | REQ-15, AC-13 | The single retry applies to HTTP 429 and 503 and waits min(server retry delay, `GEMINI_RETRY_MAX_WAIT_S`); with no server delay it waits `GEMINI_RETRY_MAX_WAIT_S`. | A 503 "high demand" occurred in one of four generation calls | project owner 2026-12-05 |
| Rev-38 | 2026-12-05 | REQ-17, §8.1, AC-15, AC-19 | The cache record's `request_meta.served_model` stores the served model id for both backends (`claude-code`: the `modelUsage` key containing `CLAUDE_MODEL`, excluding the CLI's own helper model; `gemini`: `model_version`). The cache key keeps the requested id; the CSV `primary_source` / `second_source` columns show the served id, or the requested id when it is unknown. | One request was served by a different model version | project owner 2026-12-05 |
| Rev-39 | 2026-12-05 | REQ-07, REQ-17, REQ-18, REQ-19, AC-55 | OCR output is cached per image at `CACHE_DIR/<sha256>__ocr-<engine version>.json` (lines, scores, boxes, engine version, preprocessing constants). A run uses the cached OCR when present, and `--offline` never runs OCR when it is cached. A primary record's stored lines still take precedence. | OCR takes seconds to tens of seconds per image and differs across machines and versions | project owner 2026-12-05 |
| Rev-40 | 2026-12-05 | REQ-11, AC-10 | The `claude-code` environment keeps `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_GIT_BASH_PATH` and removes every other `CLAUDE*` variable (amends Rev-34). | Authentication, configuration location and Git Bash path must survive | project owner 2026-12-05 |
| Rev-41 | 2026-12-05 | REQ-13, REQ-17 | A `claude` reply with `is_error` or without `structured_output` is not cached; it is surfaced as a primary failure. | There is no model output to replay; the next run retries | project owner 2026-12-05 |
| Rev-42 | 2026-12-05 | REQ-17, §8.1, AC-15 | `served_model` for `claude-code` is the `modelUsage` entry with the most output tokens; for either backend it is the requested id when the service reports none (amends Rev-38). | Does not depend on how model ids are named | project owner 2026-12-05 |
| Rev-43 | 2026-12-05 | REQ-17, REQ-18, AC-55 | The OCR cache file name is `<sha256>__ocr-<engine version>-<hash>.json`, with a short hash of the preprocessing and OCR constants that affect the lines (amends Rev-39). | Changing a constant must not reuse stale OCR | project owner 2026-12-05 |
| Rev-44 | 2026-12-05 | REQ-15, REQ-17, AC-13 | An empty or invalid (not JSON, or not matching `SecondRead`) Gemini reply is not cached and not retried; the second read is unavailable. | Same treatment as failed `claude` replies; the next run retries | project owner 2026-12-05 |
| Rev-45 | 2026-12-05 | REQ-11, AC-10 | The `claude-code` environment also drops `ANTHROPIC_API_KEY` and `GEMINI_API_KEY`. | The subprocess needs neither; an Anthropic key would change billing | project owner 2026-12-05 |
| Rev-46 | 2026-12-05 | REQ-11, REQ-21 | The image-path and OCR-line wording is part of the `primary` prompt file (a template), so it is under the prompt version; the `claude-code` backend does only the primary read. A test pins each prompt version to the hash of its text; the cache key is unchanged (it holds the version). | All wording sent to the model is versioned | project owner 2026-12-05 |
| Rev-47 | 2026-12-05 | REQ-17, AC-55 | The constants hashed into the OCR cache key are `PREPROCESS_*`, `CROP_*`, `MAX_LONG_EDGE` and `OCR_*` except `OCR_THREADS`, collected from `config.py`. | Callers cannot forget a constant; threads do not change the lines | project owner 2026-12-05 |
| Rev-48 | 2026-12-05 | §5.2, §5.3, §9.1, `eval/golden/` | Both prompts carry the same field definitions: values without labels; amounts without currency markers; vendor is the brand name when both brand and registered name are printed, without registration numbers, and a name shown only as a logo or graphic is not the vendor name (use the printed business name text); date without time; subtotal is the first printed line that adds up the item amounts, with the same tax treatment as the items, before any discount, service charge, rounding or tax added on top, and null with `not_printed` if the items are not summed on their own line; tax also when included in prices; total is the final amount payable; currency is the marker printed anywhere. Golden labels follow these definitions. Golden changes (re-verified): `X51005365187` subtotal `30.68` → `31.90`; `X51005288570` subtotal `0.94` → `null` (no sum line); `X51005444040` vendor unchanged (the B.I.G. logo is not the vendor name). | Both reads and the labels must answer the same question | project owner 2026-12-05 |
| Rev-49 | 2026-12-05 | REQ-13, REQ-17, AC-10 | A `claude` structured output that does not match `PrimaryExtraction` is not cached and is a primary failure, as for Gemini. Only valid responses are cached. | Same treatment for both backends; the next run retries | project owner 2026-12-05 |
| Rev-50 | 2026-12-05 | §5.2 | Both prompts: an unpriced row directly under a priced set/bundle item is a component and is not a line item; any other unpriced row is a line item with amount `not_printed`. | Which rows become line items must be the same for both reads and the labels | project owner 2026-12-05 |
| Rev-51 | 2026-12-05 | REQ-04, REQ-05, REQ-17 | Quality metrics are measured on the cropped content before auto-contrast and downscaling. Transparent areas are placed on white, and only the first page of a multi-page image is used. `PREPROCESS_VERSION` (`config.py`) is part of the OCR cache key and the model records; it is bumped when the preprocessing code changes. | §4 did not say | project owner 2026-12-05 |
| Rev-52 | 2026-12-05 | §6.2, REQ-24 | A value cited from several OCR lines is matched against those lines joined with single spaces, in citation order (previously: against any one cited line). | Wrapped item names could never be grounded (live smoke) | project owner 2026-12-05 |
| Rev-53 | 2026-12-05 | §5.2, AC-15, AC-19, AC-55 | Prompts are `primary-v2` / `second-v2`. Both add: an item name printed on its own line, with its quantity and price on the next line, is one line item, not two — also when the quantity/price line repeats the item name; this takes precedence over the Rev-50 unpriced-row rule. AC examples that name `v1` or patch the registry to `v2` read as the current and next version. | The name row and the priced row were returned as two items (live smoke) | project owner 2026-12-05 |
| Rev-54 | 2026-12-05 | §8, REQ-39, REQ-15 | Text cells (`file`, `vendor`, `description`, `review_reasons`, `missing_values`, `duplicate_of`, `date_printed`, `currency_printed`, `primary_source`, `second_source`) that begin with `=`, `+`, `@` or `-` are prefixed with `'`; amount, quantity and date cells are not. The reason a second read is unavailable is logged, not written to the CSV. | Spreadsheets must not run document text as formulas; live and replayed runs must give the same bytes | project owner 2026-12-05 |
| Rev-55 | 2026-12-05 | §1.1, §5.4 | `parse_amount` accepts and drops one trailing tax code from `TAX_CODE_SUFFIXES` (`* S Z SR ZR E T`, exact case, separated or not). `53.50*2` is still rejected; quantities take no tax code. | Receipts print the tax code against the line amount (25-image run) | project owner 2026-12-05 |
| Rev-56 | 2026-12-05 | §1.1, §5.4 | `parse_rate` takes the percentage from the text around it (exactly one `%`). In a tax-summary row, text with no digit that contains `ZR` is 0 %. | Rate cells are printed as `SR @ 6%`, `GST @6%`, `ZR/OS/EZ` | project owner 2026-12-05 |
| Rev-57 | 2026-12-05 | §1.1, §5.4, §6.1, §6.4, §8.1, AC-26 | `$` is a recognised printed currency marker, kept as printed (no ISO code is assumed). An amount that starts with a marker is parsed without it and reported by a new `info` finding `MARKER_IN_AMOUNT`. AC-26 uses `€` as the unrecognised marker. `CURRENCY_DISAGREES` can now occur on real input (`$` against `RM`). | Dollar receipts were all LOW because their totals could not be parsed | project owner 2026-12-05 |
| Rev-58 | 2026-12-05 | §6.2 | A number-kind value with letters and no digit is grounded by exact normalised text on its cited lines. | Its digits-and-point form is empty, so it could never be grounded | project owner 2026-12-05 |
| Rev-59 | 2026-12-05 | §5.4 | A tax code made of letters is accepted by `parse_amount` only after a number with exactly two decimals (`12.5S` rejected, `67.67S` accepted). `*` is unchanged (amends Rev-55). | A misread digit must not be taken for a code | project owner 2026-12-05 |
| Rev-60 | 2026-12-05 | §6.2 | Line and value normalisation removes a trailing tax code (same rule) from a token before the O/S/I/L confusables are mapped. | `67.67S` was read as `67.675` | project owner 2026-12-05 |
| Rev-61 | 2026-12-05 | §9.2, REQ-45 | Currency is compared only when the golden value is non-null: `RM` / `MYR` → `MYR`; any other marker, or none, is a mismatch. | `$` is not an ISO code; a null golden currency says nothing to compare | project owner 2026-12-05 |
| Rev-62 | 2026-12-05 | §6.2 | A date value is grounded when it is directly followed by a time of day on its cited lines (`18/01/201817:09:21`). A date followed by any other digit is still not grounded; a time the OCR garbled (`1448:23`) does not count. Amounts are unchanged. | OCR joins date and time; 10 of 12 ungrounded dates in the 45-image run were of this kind | project owner 2026-12-05 |
| Rev-63 | 2026-12-05 | §6.1, §6.2, §7, §8.2 | `NOT_GROUNDED` is `soft` for vendor, date, subtotal, tax and total (also `service_charge` and `tax_rate`, which neither list names) and `info` for tax_summary, discount, currency, paid, change and rounding. `LINE_ITEMS_NOT_GROUNDED` is `info`; `line_items.csv` keeps the per-line `grounded` flag. Arithmetic checks are unchanged. | A band should reflect doubt about the values a reviewer books; minor unmatched values held back rows whose key values were confirmed | project owner 2026-12-05 |
| Rev-64 | 2026-12-05 | §6.2, §7 | `NOT_GROUNDED` on `tax_rate` is `info` (was `soft`; amends Rev-63). The tax arithmetic checks that use the rate are unchanged. | The rate is not a value a reviewer books | project owner 2026-12-05 |
| Rev-65 | 2026-12-05 | §9.2, REQ-45, §1.1, AC-44 | Every precision and accuracy figure is `k/n (p %)` followed by the 95 % Wilson score lower bound (`4/4 (100 %), 95% lower bound 51.0 %`); `n` = 0 prints `0/0 (not measured)`. | With about ten labelled receipts a bare percentage overstates what was measured | project owner 2026-12-05 |
| Rev-66 | 2026-12-05 | REQ-42, REQ-45, REQ-49, §10, AC-41 | `report.md` has, in order: How to read this; Per-band precision on key values; Per-field accuracy; HIGH rows outside the golden set (listed as not measured); Planted errors; Do bands separate right from wrong?; Naive baseline and false flags; Synthetic blank and noise images; Disclosure. All figures are computed. The new section plants every applicable mutation in every receipt that is HIGH on the cache and reports the bands of the copies with Wilson bounds. The baseline section also counts correct golden receipts sent to review (MEDIUM or worse). The disclosure names Rev-52, Rev-55–58, Rev-60 and Rev-62–64. | The report must not overstate what was measured | project owner 2026-12-05 |
| Rev-67 | 2026-12-05 | §1.1, REQ-51 | Constants added to `config.py`: `WILSON_Z`, `SYNTHETIC_SEED`, `SYNTHETIC_SIZE`. | Constants live only in `config.py` | project owner 2026-12-05 |
| Rev-68 | 2026-12-05 | REQ-42, §10, §1.1 | `eval` writes to `docs/eval` by default (`EVAL_REPORT_DIR`), so the report is committed while `out/` stays ignored. `cache/` is committed for offline replay. | The report and the cache are deliverables | project owner 2026-12-05 |
| Rev-69 | 2026-12-05 | §9.3, REQ-47, §10 | New planted mutation P6 "shared misread": the P1 digit change made identically to the total in both the primary and the second read, OCR unchanged; applicable when both totals parse and are equal. Reported in sections 5 and 6 like the others. It has no target in `PLANTED_MIN_DETECTION`: the result is reported, not asserted. | The only planted case that the second read cannot catch | project owner 2026-12-05 |
| Rev-70 | 2026-12-05 | REQ-46, AC-45, §1.1 | `eval --live` writes its run folders under `EVAL_LIVE_DIR` (`out/eval-live/`, ignored), not under the report folder; only `docs/eval/report.md` is committed. | Live responses of an evaluation run are not deliverables | project owner 2026-12-05 |
| Rev-71 | 2026-12-05 | AC-53, REQ-20 | The final CSVs are copied to `results/receipts.csv` and `results/line_items.csv` and committed (the copy is documented in the README); `out/` stays ignored. `.gitattributes` keeps their bytes unchanged. | AC-53 compared against an `out/` that is not committed | project owner 2026-12-05 |
| Rev-72 | 2026-12-06 | §1.1, REQ-46 | `docs/eval/live_check.md`, a short dated comparison of one live run with the committed cache, is also committed. It is not reproducible from the repository, and `eval` does not write it (amends Rev-70). | The live results stay on record next to the reproducible report | project owner 2026-12-06 |
| Rev-73 | 2026-12-06 | REQ-36–REQ-38, §8.1–§8.3, AC-38 | New first column `review_priority` in `receipts.csv` and `line_items.csv`: 1 FAILED, 2 LOW, 3 MEDIUM, 4 HIGH. | Sorting the `band` column alphabetically puts HIGH before LOW and MEDIUM | project owner 2026-12-06 |
| Rev-74 | 2026-12-06 | REQ-42, REQ-46, §10, AC-45 | `eval --live` writes `report.md` into its own `out/eval-live/live-<ts>/` folder and never touches `docs/eval/`; `--live` and `--out` cannot be combined (amends Rev-68, Rev-70). | A live run overwrote the committed, reproducible report | project owner 2026-12-06 |
