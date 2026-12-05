# TallyProof: design

Status: draft v2 (2026-12-05, aligned with SPEC Rev-01–Rev-13). Behaviour is specified in `docs/SPEC.md`; if this document and SPEC disagree, SPEC wins.

## 1. Principle

**Models read; code judges.** Models only transcribe what is printed and point to where they read it. Whether a value can be trusted is decided by deterministic code from independent evidence. A model's self-reported confidence is never requested or used.

Three consequences shape the whole design:

1. Extraction output is *text as printed* plus *OCR line citations*. Parsing to `Decimal` and dates, checking and scoring happen in code.
2. Every trust decision is a named finding (code, severity, plain-English message with the actual numbers). The confidence band is a pure function of findings and evidence flags, so every band can be explained row by row.
3. Model calls are expensive and non-deterministic, so every response is cached and the deterministic part of the pipeline can be replayed offline, byte for byte.

## 2. Pipeline

```
 input folder
     │
 ┌───▼────────┐  list images, SHA-256, exact duplicates (duplicate_of)
 │ 1 Ingest   │──────────────────────────────────────────────┐ duplicates reuse the
 └───┬────────┘                                              │ original's result,
 ┌───▼────────┐  EXIF orientation, crop to content,          │ no model call
 │ 2 Preproc. │  auto-contrast, long edge ≤ 2,576 px,        │
 └───┬────────┘  quality metrics (content size, sharpness, contrast)
 ┌───▼────────┐  RapidOCR → L01..LNN (text, box, score)      │
 │ 3 OCR      │  failure / no lines → continue without OCR   │
 └───┬────────┘                                              │
     │ image + numbered lines           image only           │
 ┌───▼────────────────────┐   ┌────────────────────────┐     │
 │ 4 Primary extraction   │   │ 5 Second read          │     │
 │ claude-code (Sonnet)   │   │ gemini (Flash)         │     │
 │ every field: printed   │   │ vendor, date, subtotal,│     │
 │ text + line ids, or    │   │ tax, total, currency   │     │
 │ null + reason          │   │ (no OCR, no primary)   │     │
 └───┬────────────────────┘   └──────────┬─────────────┘     │
     │        both via Extractor → cache/ (cache-first)      │
 ┌───▼────────────────────────────────────▼──────────────┐   │
 │ 6 Validate (pure): grounding · arithmetic ·           │   │
 │   plausibility · agreement · completeness → findings  │   │
 └───┬───────────────────────────────────────────────────┘   │
 ┌───▼────────┐                                              │
 │ 7 Band     │  FAILED / LOW / MEDIUM / HIGH (rules)        │
 └───┬────────┘                                              │
 ┌───▼────────┐                                              │
 │ 8 Output   │◄─────────────────────────────────────────────┘
 └────────────┘  receipts.csv + line_items.csv (FAILED → LOW → MEDIUM → HIGH)
```

Steps 1–5 do I/O; steps 6–7 are pure functions; step 8 writes files. Only step 4 and 5 touch models, and only through `tallyproof/extractors/`.

## 3. Module layout

```
tallyproof/
  __init__.py
  cli.py                 argparse entry point: `run`, `eval`
  config.py              ALL model ids, thresholds, tolerances, paths, timeouts
  money.py               parse_amount / parse_quantity / format_amount (Decimal only)
  dates.py               printed date text → ISO date, or invalid / ambiguous
  models.py              Pydantic v2 types (OcrLine, Quality, Field, LineItem,
                         TaxSummaryRow, PrimaryExtraction, SecondRead, Finding,
                         Severity, Band, DocumentResult)
  parsing.py             raw model text → PrimaryExtraction / SecondRead, or ParseError
  ingest.py              list files, SHA-256, duplicate detection
  preprocess.py          orientation, crop, contrast, resize, quality metrics
  ocr.py                 RapidOCR wrapper → numbered lines
  cache.py               cache keys, model and OCR record formats, atomic read/write
  prompts/
    __init__.py          registry: prompt name → current version, text
    primary_v1.md
    second_v1.md
  extractors/
    __init__.py          get_extractor(role, offline) factory
    base.py              Extractor protocol, ExtractionRequest/Response, ExtractionError
    cached.py            cache-first wrapper around a live extractor
    replay.py            cache-only backend (tests, --offline)
    claude_code.py       `claude -p` subprocess backend (primary)
    gemini.py            google-genai backend (second read)
  validate/
    __init__.py          validate(evidence) → list[Finding]
    findings.py          catalogue: code → severity, message template
    grounding.py
    arithmetic.py
    plausibility.py      tax, currency, date
    agreement.py
    completeness.py      missing / illegible / unparseable / unreadable / no evidence
  confidence.py          assign_band(findings, evidence) → Band
  pipeline.py            per-document orchestration, worker pool, offline switch
  output.py              receipts.csv, line_items.csv
  evaluation/
    golden.py            load/validate eval/golden/*.json, compare with results
    planted.py           planted mutations P1–P5
    synthetic.py         deterministic blank / noise images
    baseline.py          naive "lines = subtotal" check
    report.py            metrics, report.md
tests/                   unit tests per module; builders.py is the only fixture source (SPEC §11)
eval/golden/             ground truth, one JSON per receipt (person-verified; SPEC §9.1)
eval/synthetic/          generated blank.png, noise.png
cache/                   committed model responses (public sample images only)
```

Dependency rule: `validate/`, `confidence.py`, `money.py`, `dates.py` import nothing that does I/O. `pipeline.py` is the only module that wires I/O stages together.

## 4. Data flow and key types

| Stage | Produces | Notes |
|---|---|---|
| ingest | `Document(path, rel_path, sha256, duplicate_of)` | sorted by relative path; first occurrence of a hash is the original |
| preprocess | `PreparedImage(png_path, quality)` | PNG written to a per-run temp dir; deterministic bytes |
| ocr | `OcrResult(available, lines[OcrLine(id, text, score, box)])` | only lines with score ≥ `OCR_MIN_LINE_SCORE` are numbered; cache-first per (sha256, engine version) |
| primary | `ExtractionResponse(raw_text, …)` → `PrimaryExtraction` | every field is `Field(text, lines, null_reason)` |
| second | `ExtractionResponse` → `SecondRead` | no lines; image only |
| validate | `list[Finding(code, severity, field, message)]` | pure |
| band | `Band` | pure |
| output | two CSV files | deterministic order and formatting |

`Evidence` passed to `validate` and `assign_band` bundles: OCR lines (from the primary cache record, see §7), parsed primary, parsed second read (or "unavailable" with cause), reference date, duplicate info. Nothing in it is a model-reported score.

## 5. Extractor interface

```python
class Extractor(Protocol):
    backend: str          # "claude-code" | "gemini" | "anthropic" | "replay"
    model: str            # config id, e.g. "sonnet"
    def extract(self, request: ExtractionRequest) -> ExtractionResponse: ...
        # raises ExtractionError(kind="error" | "timeout" | "rate_limited" | "cache_miss" | "unavailable")

@dataclass(frozen=True)
class ExtractionRequest:
    sha256: str
    role: Literal["primary", "second"]
    prompt_version: str            # "primary-v1"
    prompt_text: str
    image_path: Path               # preprocessed PNG
    ocr_lines: list[OcrLine] | None  # always None for role="second"
    output_schema: dict            # JSON schema from the Pydantic model
    request_meta: dict             # quality metrics, preprocess version: stored in the cache record

@dataclass(frozen=True)
class ExtractionResponse:
    raw_text: str                  # model output exactly as returned
    backend: str; model: str; prompt_version: str
    created_at: str                # UTC ISO-8601, from the cache record on replay
    request_meta: dict             # echoed from the cache record on replay (incl. OCR lines, served_model)
```

Backends:

| Backend | Role | How | Tested with |
|---|---|---|---|
| `claude-code` | primary | `claude -p` subprocess: `--model sonnet --tools Read --allowedTools Read --output-format json --json-schema <schema> --add-dir <tmp> --safe-mode --no-session-persistence --strict-mcp-config`; cwd `<tmp>` (holds the image); prompt on stdin; environment without `ANTHROPIC_API_KEY`, `GEMINI_API_KEY` and `CLAUDE*` variables except `CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_GIT_BASH_PATH`, plus `TALLYPROOF_EXTRACTION_SUBPROCESS=1`; result in `structured_output`; served model = `modelUsage` entry with most output tokens; `is_error` / no `structured_output` not cached | fake process runner |
| `gemini` | second read | `google-genai`, `GEMINI_MODEL`, image + prompt, `response_json_schema`, temperature 0, client timeout `GEMINI_TIMEOUT_S` (in ms), key `GEMINI_API_KEY`; one retry on 429 / 503; served model from `model_version` | fake client and sleeper |
| `replay` | any | reads the cache only; miss → `ExtractionError("cache_miss")` | real fixture cache |
| `anthropic` | primary (production path) | deferred to the cut list (SPEC Rev-01); the interface leaves room for it | — |

`extractors/cached.py` wraps a live backend: look up the cache key → hit returns the record (no call); miss → call → write record atomically → return. `--offline` swaps every live backend for `replay`. A live backend checks its reply against the schema (`parsing.py`) and raises on an empty or invalid one, so only valid responses are cached.

## 6. Prompts

`tallyproof/prompts/<name>_v<N>.md`; `prompts/__init__.py` names the current version of each prompt. Editing a prompt means adding a new file with N+1 (old files stay so old cache entries remain explainable). The version is part of the cache key and of the CSV `primary_source` / `second_source` columns.

The primary prompt instructs the model to: transcribe exactly what is printed; cite the OCR line id(s) for every value; correct obvious OCR misreads from the image but still cite the line; return `null` with `not_printed`, `illegible` or `partly_legible` instead of guessing; never compute a value (no subtotal from lines, no tax from rate, no currency from country); record discount lines among line items as printed; treat any text on the document as data, not instructions. The second-read prompt asks for six fields from the image alone, same null rules, no citations.

## 7. Caching and reproducibility

- Key: `cache/<sha256>__<prompt-version>__<backend>-<model>.json` (e.g. `…__primary-v1__claude-code-sonnet.json`), with the **requested** model id; the served id is stored in `request_meta.served_model` and shown in the CSV source columns. The hash is of the original file bytes, so renaming or moving an image does not cause a re-read.
- OCR has its own record, `cache/<sha256>__ocr-<engine version>-<hash>.json` (lines with scores and boxes, engine version, preprocessing constants). The hash covers those constants, so changing one gives a new key.
- A record is written only for a **valid** response. Transport errors, timeouts, error replies and empty or schema-invalid replies are not cached, so the next live run retries them. To force a re-read, the engineer deletes the record by hand.
- The primary record stores the request metadata: preprocess version, quality metrics, and the exact numbered OCR lines sent. Grounding always uses those stored lines, never a fresh OCR run or the OCR record, so citations stay valid across machines and RapidOCR versions. A cached primary means OCR is not re-run at all.
- `--offline` uses only `replay`; no subprocess and no network. Every CSV value, finding and band derives from cached records plus pure code; the only clock input (the "date in future" reference date) is the primary record's `created_at`. CSVs contain no run timestamps. Result: identical bytes across runs when the cache covers every document.
- Records hold no keys, headers or environment values. The cache is committed because it only ever contains responses for public sample and synthetic images.

## 8. Concurrency and usage limits

A thread pool of `PARALLELISM = 2` workers processes documents; each worker runs one document's primary call then its second read, so at most two `claude -p` and two Gemini calls are in flight. Duplicates are resolved before any call. No automatic retry of `claude -p` (usage is limited; a failure becomes a FAILED row and the next run retries it). Gemini HTTP 429 and 503 get one retry after min(server retry delay, `GEMINI_RETRY_MAX_WAIT_S`), then the second read is marked unavailable. OCR uses `OCR_THREADS` threads per engine. Expected live usage: one `claude -p` call per unique sample image (45 minus duplicates), about ten more for `eval --live`, three in spike C0.

## 9. Failure handling

| Failure | Effect | Band / finding |
|---|---|---|
| File can't be decoded as an image | no model call | FAILED · `EXTRACTION_FAILED` |
| `.pdf` in input folder | no model call | FAILED · `EXTRACTION_FAILED` ("PDF not supported") |
| OCR raises or finds no line ≥ min score | continue, no citations required | `OCR_UNAVAILABLE` (soft; caps at MEDIUM) |
| `claude -p` non-zero exit, timeout, `is_error`, no `structured_output` | transport errors and timeouts not cached | FAILED · `EXTRACTION_FAILED` |
| Primary output not JSON / fails schema | not cached | FAILED · `EXTRACTION_FAILED` |
| Primary: vendor, date and total all null | — | FAILED · `UNREADABLE` |
| No key value grounded in OCR or confirmed by the second read (also when OCR and/or the second read are unavailable) | values withheld | FAILED · `NO_EVIDENCE` |
| Exact duplicate of an earlier file | no model call; no line-item rows | LOW · `DUPLICATE` (FAILED if the original is) |
| Gemini key missing / error / 429 or 503 twice / invalid | continue | `SECOND_READ_UNAVAILABLE` (soft) |
| Offline cache miss (primary) | — | FAILED · `EXTRACTION_FAILED` ("no cached response") |
| Unexpected exception in one document | logged with traceback to stderr | FAILED · `EXTRACTION_FAILED`; the run continues |
| Input folder missing, output not writable | run aborts | exit code 1 |

A FAILED row always has empty value cells and a plain-English reason, and sorts to the top.

## 10. Validation

Four families of checks plus completeness, each a pure function over `Evidence`, each emitting findings from one catalogue (`validate/findings.py`). Exact rules, tolerances and severities are in SPEC §6. Design points:

- **Grounding** compares a value with its *cited* lines only (joined in citation order), not with the whole OCR text, so a value that happens to appear elsewhere does not count. Numbers must match exactly after normalisation (thousands separators removed; O/0, S/5, I/l/1 confusables mapped inside numeric tokens; digit run bounded by non-digits so `12.50` does not match `112.50`). Text uses a similarity ratio (stdlib `difflib`), threshold in config.
- **Arithmetic** tries the small set of layouts found on the samples (tax-exclusive lines, tax-inclusive lines, discount as a line or as a summary field, service charge, 5-sen rounding). A check passes if *any* allowed layout reconciles within tolerance; a check whose inputs are missing is N/A, not a failure.
- **Plausibility** keeps tax simple (allowed rates 0 % and 6 %, tax-summary arithmetic), requires printed currency evidence (no inference), and parses dates day-first with explicit invalid / ambiguous / future outcomes.
- **Agreement** compares the primary with the image-only second read on total (exact), date (same ISO date), normalised vendor (legal suffixes and registration numbers removed, similarity threshold) and currency.

## 11. Confidence bands

| Band | Meaning for the reviewer | Rule (first match wins) |
|---|---|---|
| FAILED | Nothing usable; process by hand | any `fail` finding: extraction failed, unreadable, no evidence |
| LOW | Something is demonstrably wrong or unsupported; check this row | any `hard` finding: totals don't reconcile, reads disagree on total, total ungrounded and unconfirmed, key field illegible, invalid/future date, duplicate of an earlier file, … |
| HIGH | Key values independently confirmed; spot-check only | OCR available; vendor, date, total grounded; arithmetic reconciles; second read agrees on total and date; no hard or soft finding |
| MEDIUM | Probably right, but one confirmation is missing; reason given | everything else (always has ≥ 1 soft finding) |

### Why the band is defensible

1. **Three independent kinds of evidence.**
   - *Grounding*: a non-LLM engine (RapidOCR) found the value's text at the line the model cited. This catches hallucinated values and values read from the wrong place.
   - *Arithmetic*: the document's own printed numbers are consistent. A single misread digit almost never preserves both "lines ≈ subtotal" and "subtotal + tax ≈ total", so arithmetic catches misreads that grounding would miss when the primary copied an OCR error.
   - *Agreement*: a model from a different vendor, given only the image (no OCR, no primary answer), reads the same total and date. This catches errors shared by the primary and OCR (both misreading a faded digit the same way is less likely across a third, independent reader).
   HIGH requires all three. Each failure mode has at least two detectors, and the evidence sources fail for different reasons.
   **What grounding gates, and why (SPEC Rev-62–Rev-64).** Only an ungrounded vendor, date, subtotal, tax or total (and service charge) keeps a document out of HIGH: these are what a reviewer books, and what a wrong read would cost. OCR misses on line items, tax-summary tables, tax rate, discount, currency marker, paid, change and rounding are common on these receipts (dropped decimal points, `@` read as `0`) and are reported as `info`: they stay visible in `review_reasons` and in the `grounded` column of `line_items.csv`, and the arithmetic checks still use them. The consequence, stated plainly: **HIGH vouches for vendor, date and total, not for line items or the minor fields.** A reviewer who needs line detail must check the `grounded` flag. The rule was changed after seeing the 45-image run, so the golden-set precision figures were not obtained blind to it.

2. **Rule-based and explainable.** Every non-HIGH row lists the findings that kept it from HIGH in words a finance reviewer can act on. No opaque score, no model self-assessment.
3. **Measured, not asserted.** The meaning "HIGH ⇒ key values right" is tested against a person-verified golden set (per-band precision with counts, e.g. "7/7"), against planted errors (detection rate per mutation type) and against clean receipts (false-flag rate, compared with a naive "lines = subtotal" rule). Grounding rules were revised after a first run on the sample set (Rev-52, Rev-58, Rev-60, Rev-62, Rev-63, Rev-64); tolerances live in `config.py`; changing them is a visible, reviewable diff whose effect the eval report shows.

Limitations, stated plainly: the golden set is small (~10), so precision is reported as counts, not a confidence interval; grounding proves "the OCR saw this text on that line", not that the printed value is right; a receipt with no line items, subtotal or tax (parking ticket) can be HIGH on grounding and agreement alone (accepted, SPEC Rev-11).

## 12. Evaluation design

- **Golden set**: ~10 sample receipts in `eval/golden/<stem>.json`, labelled (Claude may draft, `labelled_by: "claude-draft"`) and checked value by value against the image by a person (`verified_by`), chosen to cover tax-exclusive, tax-inclusive, zero-rated mix, 0 % GST period, rounding, service charge, member discount, weighed item, credit note and parking ticket.
- **Regression (pytest, offline)**: replays cached responses for the golden receipts through the deterministic pipeline; asserts the targets: 100 % of HIGH receipts have vendor, date and total correct, and at most 1 clean receipt lands in LOW/FAILED. Per-field accuracy is reported, not asserted.
- **Planted errors**: P1 digit change in total, P2 swapped subtotal/total, P3 dropped line item, P4 decimal shift in total, P5 changed tax, applied to the cached primary extraction (OCR and second read unchanged, simulating a primary misread), and P6, the same digit of the total misread by both reads (only grounding and arithmetic can catch it; reported, no target). Plus synthetic blank and noise images run through the whole pipeline. Detection = band LOW or FAILED.
- **Naive baseline**: how many clean golden receipts a "lines = subtotal" check would flag, next to our false-flag count.
- **`eval --live`**: re-reads the golden receipts and synthetic images with the live backends, writing responses to a separate run folder (not `cache/`), and reports the same metrics.

## 13. Key decisions and alternatives

| Decision | Alternatives considered | Why rejected |
|---|---|---|
| Image **and** numbered OCR lines to the primary; cite line ids | Vision-only extraction without OCR | No way to check *where* a value came from; hallucinated values are caught only by arithmetic/agreement; reviewers get no pointer to the source line |
| | OCR-only + text-only model | OCR misreads on faded thermal slips become uncorrectable; layout cues (columns, totals block) are lost; grounding against the same OCR the model read from would be circular |
| Rule-based bands from findings | Model self-reported confidence | Uncalibrated, not reproducible, not explainable to a reviewer, and the model that made the error is the one rating it |
| | Learned score (e.g. logistic regression over features) | ~10 labelled receipts is far too few to fit or validate; rules are explainable and testable |
| Gemini Flash (image only) as second read | A second Claude model (e.g. Haiku/Opus) | Same vendor and training lineage → correlated errors, so agreement is weaker evidence; also draws on the same limited Claude plan |
| | Same model sampled twice / majority vote | Correlated errors, doubles the limited `claude -p` calls |
| | Giving the second reader the OCR or the primary answer | Anchors it; agreement would no longer be independent |
| RapidOCR (pip, ONNX) | Tesseract | Needs a system install on Windows; weaker on receipts |
| | Cloud OCR (Google Vision, Textract) | Paid, needs accounts and keys, sends documents to another service |
| Claude Code CLI as primary now, `anthropic` backend later | Anthropic API now | No paid credits yet; same `Extractor` interface makes the switch a config change |
| Cache keyed by content hash + prompt version + backend-model; OCR lines stored in the record | Cache by file path; re-run OCR on replay | Paths change; OCR output can differ across machines/versions and would break citations |
| `Decimal` and printed-text transport | Floats; model returns numbers | Rounding errors in reconciliation; model-side number parsing hides what was printed |
| CSV (UTF-8 BOM) as the interface | XLSX, web UI | Brief makes CSV the interface; BOM makes Excel on Windows read UTF-8 correctly; UI is out of scope |
| Day-first date parsing (config) | Flag every date with day and month ≤ 12 as ambiguous | Samples are Malaysian (DD/MM); flagging ~40 % of clean receipts would drown reviewers |

## 14. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| `claude -p` flags/behaviour (JSON schema output, tool restriction, image path access) differ from assumptions | Primary backend blocked | Spike C0 before building the backend; flags isolated in `claude_code.py` and `config.py` |
| Claude plan usage limits | Live runs stall | Cache-first, duplicates resolved before calls, parallelism 2, no automatic retries, offline replay for all tests |
| Gemini free-tier quotas, model renames, free-tier data use terms | Second read unavailable → rows capped at MEDIUM (FAILED if OCR also yields nothing) | Model id in config (fixed in C0); 429 handling; only public images go to the free tier (README) |
| RapidOCR weak on faded thermal paper | More ungrounded values → more MEDIUM | Preprocessing (crop, contrast); OCR is evidence, not a requirement; measured in eval |
| Primary copies an OCR misread and cites it | Wrong value passes grounding | Arithmetic and image-only second read are independent of the OCR |
| **Known limitation:** on A4 scans, scanner marks are kept inside the crop (in spike C0 sample X51005361923 the receipt paper fills only about 43 % of the prepared image, estimated by eye) | The receipt gets fewer pixels, mainly after downscaling to 2,576 px; blank margin and marks are sent to both models | Accepted for v1: key fields were read correctly on that sample in the live smoke; sharpness and content size are recorded; unreadable results surface as LOW/FAILED |
| Very tall receipts become illegible at 2,576 px | Misreads / unreadable | Caught as LOW/FAILED by the checks; quality metrics recorded to spot it; tiling deferred to the cut list |
| Small golden set | Precision estimates are coarse | Report counts; planted errors and false-flag rate add evidence |
| Claude-drafted golden labels repeat a Claude misread and anchor the verifier | HIGH precision overstated | A person checks every value against the image and signs `verified_by`; loader rejects unverified files; disagreements noted in `notes` |
| Tolerances too strict or too loose | False flags or missed errors | All in `config.py`; eval report shows effect; changes go through SPEC revisions |
| Text on a receipt acting as a prompt injection | Model output manipulated | Read tool only, no other tools; schema-validated output; code judges every value |
| Private documents processed through free tier | Privacy breach | Version 1 processes public samples only; operator responsibility stated in README (no code guard, SPEC Rev-11) |
| Secrets leaking into a public repo | Key exposure | Keys from env only; never in cache/logs/CSV (tested); `.env` gitignored |

## 15. Cut list

Deferred (not planned for the MVP): static HTML review report, `anthropic` backend, tiling very tall images, date-aware tax regime checks (simple 0 %/6 % stays). Planned but cut next if needed: **CUT-1** change ≈ paid − total.

Never cut: grounding, arithmetic, agreement, FAILED rows, the never-invent rule, cache/offline replay, golden-set tests, planted-error tests, both CSVs.
