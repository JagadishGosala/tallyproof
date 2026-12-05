# TallyProof: traceability

Updated for SPEC draft v2 (Rev-01–Rev-53; REQ/AC ids renumbered in Rev-12). Implementation and test paths are planned; they become actual when a task lands. **Result** is filled only from an actual `uv run pytest` run, pasted verbatim (e.g. `tests/test_money.py::test_parse_amount_table PASSED`); for *(review)* ACs the human records the review outcome. **Evidence** points to that run (date, AI-log entry or output file). A cut item that is not built gets `cut` in Result. Full suite after Rev-53: `600 passed, 1 deselected in 7.23s`. The `v1` records written by the live smoke were deleted afterwards (Rev-53); `cache/` holds the two OCR records only. Live smoke (`uv run pytest -m live tests/live/test_live_smoke.py -s`, 2026-12-05 22:24): `1 passed in 74.58s (0:01:14)`.

All fixtures come from `tests/builders.py`. Implementation paths are under `tallyproof/` unless they start with `tests/`, `eval/` or are repo-root files.

## 1. Requirements

| REQ | Summary | Implementation (planned; "done" when landed) | ACs · tests (planned; "done" when landed) | Result | Evidence |
|---|---|---|---|---|---|
| REQ-01 | List input files; pdf → FAILED row; others skipped | `ingest.py` (done, C1), `pipeline.py` | AC-01 · `tests/test_ingest.py` (ingest part, done, C1), `tests/test_pipeline.py` | Partial (ingest part): `tests/test_ingest.py`: 6 passed in 0.30s | uv run pytest 2026-12-05 22:20; AI log 2026-12-05 22:20 (C1) |
| REQ-02 | SHA-256 per document | `ingest.py` (done, C1), `output.py` | AC-02 · `tests/test_ingest.py` (done, C1) | Partial (column is D1): `tests/test_ingest.py`: 6 passed in 0.30s | uv run pytest 2026-12-05 22:20; AI log 2026-12-05 22:20 (C1) |
| REQ-03 | Exact duplicate: no model call, `DUPLICATE` hard (LOW), no line-item rows | `ingest.py` (`duplicate_of` done, C1), `pipeline.py`, `validate/completeness.py` (finding done, B3), `output.py` | AC-02 · `tests/test_ingest.py` (done, C1), `tests/test_pipeline.py` | Partial (ingest part): `tests/test_ingest.py`: 6 passed in 0.30s | uv run pytest 2026-12-05 22:20; AI log 2026-12-05 22:20 (C1) |
| REQ-04 | Orientation, crop, contrast, ≤ 2,576 px | `preprocess.py`, `config.py` (done, C1) | AC-03 · `tests/test_preprocess.py` (done, C1) | `tests/test_preprocess.py`: 18 passed in 5.20s | uv run pytest 2026-12-05 22:23; AI log 2026-12-05 22:25 |
| REQ-05 | Quality metrics recorded | `preprocess.py` (done, C1) | AC-04 · `tests/test_preprocess.py` (done, C1) | `tests/test_preprocess.py`: 18 passed in 5.20s | uv run pytest 2026-12-05 22:23; AI log 2026-12-05 22:25 |
| REQ-06 | Undecodable image → FAILED, no call | `preprocess.py` (done, C1), `pipeline.py` | AC-05 · `tests/test_preprocess.py` (decode error, done, C1), `tests/test_pipeline.py` | Partial (decode error): `tests/test_preprocess.py`: 18 passed in 5.20s | uv run pytest 2026-12-05 22:23; AI log 2026-12-05 22:25 |
| REQ-07 | OCR lines filtered, sorted, numbered | `ocr.py`, `config.py` (done, C1), `cache.py` (done, C2) | AC-06, AC-55 · `tests/test_ocr.py` (done, C1), `tests/extractors/test_cache.py` (done) | `tests/test_ocr.py`: 13 passed in 0.34s | uv run pytest 2026-12-05 22:20; AI log 2026-12-05 22:20 (C1) |
| REQ-08 | OCR failure → continue, `OCR_UNAVAILABLE` | `ocr.py` (done, C1), `validate/grounding.py` (done, B1), `extractors/claude_code.py` (done, C2) | AC-07 · `tests/test_ocr.py` (OCR part, done, C1), `tests/test_pipeline.py` | Partial (OCR part): `tests/test_ocr.py`: 13 passed in 0.34s | uv run pytest 2026-12-05 22:20; AI log 2026-12-05 22:20 (C1) |
| REQ-09 | Primary request: image + numbered lines + prompt + schema | `extractors/claude_code.py`, `extractors/base.py`, `prompts/primary_v1.md` (request text done, C2), `pipeline.py` | AC-08 · `tests/extractors/test_claude_code.py` (backend part, done), `tests/test_pipeline.py` | Partial (backend part): `tests/extractors/test_claude_code.py`: 28 passed in 1.27s | uv run pytest 2026-12-05 22:04; AI log 2026-12-05 22:04 |
| REQ-10 | Primary response validity (schema, text/reason invariant) | `models.py`, `parsing.py` (done, A3) | AC-09 · `tests/test_models.py` (done, A3) | `tests/test_models.py -k "not schemas_have_no_confidence"`: 36 passed, 2 deselected in 0.17s | uv run pytest 2026-12-05 20:48; AI log 2026-12-05 20:50 (Batch A) |
| REQ-11 | `claude -p` subprocess contract | `extractors/claude_code.py` (done), `config.py`, `prompts/primary_v1.md` | AC-10 · `tests/extractors/test_claude_code.py` (done), `tests/live/test_live_smoke.py` | `tests/extractors/test_claude_code.py`: 32 passed in 0.39s; live smoke: 1 passed in 74.58s | uv run pytest 2026-12-05 22:10 and live 22:24; AI log 2026-12-05 22:25; `cache/` |
| REQ-12 | Worker pool of `PARALLELISM` workers | `pipeline.py` | AC-11 · `tests/test_pipeline.py` | | |
| REQ-13 | Primary failure → FAILED row, run continues | `pipeline.py`, `extractors/claude_code.py` | AC-12 · `tests/extractors/test_claude_code.py`, `tests/test_pipeline.py` | | |
| REQ-14 | Second read: image only, six fields | `extractors/gemini.py` (done, C3), `pipeline.py`, `prompts/second_v1.md` (done) | AC-08, AC-13 · `tests/extractors/test_gemini.py` (backend part, done), `tests/live/test_live_smoke.py` (done, C3), `tests/test_pipeline.py` | Partial (backend part): `tests/extractors/test_gemini.py`: 29 passed in 1.37s; live smoke: 1 passed in 74.58s | uv run pytest 2026-12-05 22:04 and live 22:24; AI log 2026-12-05 22:25; `cache/` |
| REQ-15 | Second read unavailable → soft finding, continue | `extractors/gemini.py` (done, C3), `validate/agreement.py` (done, B3) | AC-13, AC-28 · `tests/extractors/test_gemini.py` (done), `tests/validate/test_agreement.py` (done, B3) | `tests/extractors/test_gemini.py`: 29 passed in 1.37s | uv run pytest 2026-12-05 22:04; AI log 2026-12-05 22:04 |
| REQ-16 | (review) Model access only via `extractors/` | `extractors/` | AC-14 · code review (batches C, D) | | |
| REQ-17 | Cache record written for every completed response | `cache.py`, `extractors/cached.py` (done, C2), `extractors/claude_code.py`, `extractors/gemini.py` (only valid replies) | AC-10, AC-13, AC-15, AC-55 · `tests/extractors/test_cache.py`, `test_claude_code.py`, `test_gemini.py` (module parts, done), `tests/test_pipeline.py` | Partial (module parts): `tests/extractors/test_cache.py`: 41 passed in 0.26s; `tests/extractors/test_claude_code.py`: 32 passed in 0.39s | uv run pytest 2026-12-05 22:10; AI log 2026-12-05 22:10 |
| REQ-18 | Cache-first; stored OCR lines reused | `extractors/cached.py`, `cache.py` (done, C2), `pipeline.py` | AC-16, AC-55 · `tests/extractors/test_cache.py` (module part, done, C2), `tests/test_pipeline.py` | Partial (module parts): `tests/extractors/test_cache.py`: 25 passed in 0.40s | uv run pytest 2026-12-05 21:56; AI log 2026-12-05 21:56 (C2) |
| REQ-19 | `--offline`: replay only, misses → FAILED / unavailable | `extractors/replay.py`, `extractors/__init__.py` (done, C2), `pipeline.py`, `cli.py` | AC-17, AC-55 · `tests/extractors/test_cache.py` (replay part, done, C2), `tests/test_pipeline.py` | Partial (replay part): `tests/extractors/test_cache.py`: 25 passed in 0.40s | uv run pytest 2026-12-05 21:56; AI log 2026-12-05 21:56 (C2) |
| REQ-20 | Byte-identical CSVs from a full cache | `output.py`, `pipeline.py` | AC-18, AC-53 · `tests/test_pipeline.py`, manual D3 | | |
| REQ-21 | Versioned prompts in key and CSV | `prompts/__init__.py`, `prompts/*_v1.md`, `*_v2.md` (current: v2), `cache.py` (done), `output.py` | AC-19 · `tests/extractors/test_cache.py` (key part and prompt hash pins, done), `tests/test_pipeline.py` | Partial (AC-19 key part): `tests/extractors/test_cache.py`: 45 passed in 0.38s | uv run pytest 2026-12-05 22:31; AI log 2026-12-05 22:31 |
| REQ-22 | Keys only from env; never in cache/logs/outputs | `config.py`, `extractors/*` | AC-15 · `tests/test_pipeline.py` | | |
| REQ-23 | `validate` pure; finding structure | `validate/__init__.py` (done, B3), `validate/findings.py` (done, B1) | AC-20 · `tests/validate/test_purity.py` (done, B3), `tests/validate/test_cases.py` (done, B1) | `tests/validate/test_purity.py`: 61 passed in 0.19s; `tests/validate/test_cases.py`: 61 passed in 0.16s | uv run pytest 2026-12-05 21:21; AI log 2026-12-05 21:21 (Batch B follow-ups) |
| REQ-24 | Grounding rules | `validate/grounding.py` (done, B1; Rev-52) | AC-21, AC-22 · `tests/validate/test_grounding.py`, `tests/validate/test_cases.py` (done) | `tests/validate/test_grounding.py`: 31 passed in 0.27s; `tests/validate/test_cases.py`: 63 passed in 0.27s | uv run pytest 2026-12-05 22:29; AI log 2026-12-05 22:29 |
| REQ-25 | Arithmetic rules (incl. tax-inclusive line amounts) | `validate/arithmetic.py` (done, B2; `CHANGE_MISMATCH` is REQ-54, not built) | AC-23, AC-24 · `tests/validate/test_arithmetic.py`, `tests/validate/test_cases.py` (done, B2; AC bands come in D1) | `tests/validate/test_arithmetic.py`: 38 passed in 0.20s | uv run pytest 2026-12-05 21:21; AI log 2026-12-05 21:21 (Batch B follow-ups) |
| REQ-26 | Tax plausibility | `validate/plausibility.py` (done, B2) | AC-25 · `tests/validate/test_plausibility.py` (done, B2) | `tests/validate/test_plausibility.py`: 34 passed in 0.17s | uv run pytest 2026-12-05 21:19; AI log 2026-12-05 21:19 (Batch B review changes) |
| REQ-27 | Currency plausibility; printed evidence only, no default | `validate/plausibility.py` (done, B2), `validate/findings.py` (severity), `output.py` | AC-26 · `tests/validate/test_plausibility.py` (findings done, B2), `tests/test_output.py` | Partial (AC-26 findings): `tests/validate/test_plausibility.py`: 34 passed in 0.17s | uv run pytest 2026-12-05 21:19; AI log 2026-12-05 21:19 (Batch B review changes) |
| REQ-28 | Date parse / invalid / ambiguous / future | `dates.py` (done, A2), `validate/plausibility.py` (done, B2) | AC-27 · `tests/test_dates.py` (done, A2), `tests/validate/test_plausibility.py` (done, B2) | Partial (empty date cell is D1): `tests/test_dates.py`: 35 passed in 0.04s; `tests/validate/test_plausibility.py`: 34 passed | uv run pytest 2026-12-05 21:07; AI log 2026-12-05 21:07 (B2) |
| REQ-29 | Agreement with second read | `validate/agreement.py` (done, B3) | AC-22, AC-28 · `tests/validate/test_agreement.py` (done, B3) | `tests/validate/test_agreement.py`: 19 passed in 0.14s | uv run pytest 2026-12-05 21:09; AI log 2026-12-05 21:09 (B3) |
| REQ-30 | Missing / illegible / unparseable findings | `validate/completeness.py` (done, B3) | AC-29 · `tests/validate/test_completeness.py` (done, B3) | Partial (AC-29 findings; cells and `missing_values` are D1): `tests/validate/test_completeness.py`: 25 passed in 0.15s | uv run pytest 2026-12-05 21:09; AI log 2026-12-05 21:09 (B3) |
| REQ-31 | Never invent: cells only from parsed printed text | `output.py`, `validate/completeness.py` (validation part done, B3) | AC-30 · `tests/validate/test_completeness.py` (validation part, done, B3), `tests/test_output.py` | Partial (AC-30 validation part): `tests/validate/test_completeness.py`: 25 passed in 0.15s | uv run pytest 2026-12-05 21:09; AI log 2026-12-05 21:09 (B3) |
| REQ-32 | FAILED: extraction failed, unreadable, no evidence | `validate/completeness.py` (done, B3), `pipeline.py`, `output.py` | AC-31, AC-05, AC-12 · `tests/validate/test_completeness.py` (validation part, done, B3), `tests/test_pipeline.py` | Partial (AC-31 validation part): `tests/validate/test_completeness.py`: 25 passed in 0.15s | uv run pytest 2026-12-05 21:09; AI log 2026-12-05 21:09 (B3) |
| REQ-33 | No model self-confidence | `models.py` (done, A3), `confidence.py` | AC-32 · `tests/test_models.py` (schema part, done, A3), `tests/test_confidence.py` | Partial (AC-32 schema part): `tests/test_models.py -k schemas_have_no_confidence`: 2 passed, 36 deselected in 0.12s | uv run pytest 2026-12-05 20:48; AI log 2026-12-05 20:50 (Batch A) |
| REQ-34 | Band rules (§7) | `confidence.py` | AC-33, AC-35 · `tests/test_confidence.py`, `tests/validate/test_cases.py` | | |
| REQ-35 | Every non-HIGH band explained by a finding | `confidence.py`, `validate/` | AC-34 · `tests/test_confidence.py` | | |
| REQ-36 | `receipts.csv`: one row per document, §8.1 columns | `output.py` | AC-01, AC-36 · `tests/test_output.py`, `tests/test_pipeline.py` | | |
| REQ-37 | `line_items.csv`: §8.2 columns; no FAILED or duplicate rows | `output.py` | AC-02, AC-36 · `tests/test_output.py`, `tests/test_pipeline.py` | | |
| REQ-38 | Sort FAILED → LOW → MEDIUM → HIGH, findings, file | `output.py` | AC-38 · `tests/test_output.py` | | |
| REQ-39 | UTF-8 BOM, CRLF, ISO dates, empty never 0 | `output.py`, `money.py` | AC-37 · `tests/test_output.py` | | |
| REQ-40 | Plain-English `review_reasons`, `missing_values` | `output.py`, `validate/findings.py` | AC-39, AC-26, AC-29 · `tests/test_output.py` | | |
| REQ-41 | `run` CLI, stdout/stderr, exit codes | `cli.py` (parser stub, A1), `pyproject.toml` (console script) | AC-40 · `tests/test_scaffold.py` (help part, done, A1), `tests/test_cli.py` | Partial (AC-40 help part): `tests/test_scaffold.py -k help`: 4 passed, 8 deselected in 0.34s | uv run pytest 2026-12-05 20:48; AI log 2026-12-05 20:50 (Batch A) |
| REQ-42 | `eval` CLI | `cli.py`, `evaluation/report.py` | AC-41 · `tests/evaluation/test_eval_cli.py` | | |
| REQ-43 | Golden file format and validation (incl. `verified_by`, closed key set) | `evaluation/golden.py` | AC-42 · `tests/evaluation/test_golden.py` | | |
| REQ-44 | Golden regression: HIGH precision 100 %, ≤ 1 clean false flag | `tests/test_golden_regression.py`, `config.py` | AC-43 · `tests/test_golden_regression.py` | | |
| REQ-45 | Per-field accuracy, per-band precision (reported) | `evaluation/golden.py`, `evaluation/report.py` | AC-41, AC-44 · `tests/evaluation/test_golden.py` | | |
| REQ-46 | `eval --live` writes to a separate folder | `cli.py`, `evaluation/report.py` | AC-45 · `tests/evaluation/test_eval_cli.py` | | |
| REQ-47 | Planted mutations P1–P5 and detection rates | `evaluation/planted.py` | AC-46 · `tests/evaluation/test_planted.py`, `tests/test_golden_regression.py` | | |
| REQ-48 | Blank / noise → FAILED or LOW, no values | `evaluation/synthetic.py`, `validate/completeness.py` | AC-31, AC-47 · `tests/validate/test_completeness.py`, `tests/test_golden_regression.py` | | |
| REQ-49 | Naive "lines = subtotal" baseline vs false flags | `evaluation/baseline.py` | AC-48 · `tests/evaluation/test_baseline.py` | | |
| REQ-50 | Money is `Decimal` via `money.py` | `money.py` (done, A2) | AC-49 · `tests/test_money.py` (done, A2) | `tests/test_money.py`: 99 passed in 0.17s | uv run pytest 2026-12-05 21:00; AI log 2026-12-05 21:00 (Batch A follow-ups) |
| REQ-51 | (review) Constants only in `config.py` | `config.py` | AC-50 · code review | | |
| REQ-52 | Tests offline; `live` marker deselected | `tests/conftest.py`, `pyproject.toml` (done, A1) | AC-51 · `tests/test_scaffold.py` (done, A1) | `tests/test_scaffold.py -k "not help"`: 8 passed, 4 deselected in 0.82s | uv run pytest 2026-12-05 20:48; AI log 2026-12-05 20:50 (Batch A) |
| REQ-53 | (review) README incl. reviewer guide and privacy | `README.md` | AC-52 · human check | | |
| REQ-54 | [CUT-1] `CHANGE_MISMATCH` | `validate/arithmetic.py` | AC-54 · `tests/validate/test_arithmetic.py` | | |

Deferred to the cut list (SPEC Rev-01), no REQ: static HTML report, `anthropic` backend, tall-image tiling, date-aware tax regimes.

## 2. Product brief coverage

| Brief item | REQs | ACs |
|---|---|---|
| Must 1: extract vendor, date, line items, subtotal, tax, total, currency from a folder of images | REQ-01, REQ-09–REQ-14, REQ-36, REQ-37 | AC-01, AC-08, AC-09, AC-36 |
| Must 2: deterministic self-validation (lines → subtotal, subtotal + tax → total, currency plausible, date real) | REQ-23–REQ-30 | AC-20–AC-29 |
| Must 3: defined, measured confidence band; flag failed, ambiguous, unreadable | REQ-28, REQ-32, REQ-34, REQ-35, REQ-44, REQ-45 | AC-27, AC-31, AC-33–AC-35, AC-43, AC-44 |
| Must 4: CSV sortable by confidence, worked from the top, plus line-items CSV | REQ-36–REQ-40 | AC-36–AC-39 |
| Must 5: never invent; empty cell with reason; unprocessable document still gets a FAILED row at the top | REQ-06, REQ-13, REQ-31, REQ-32, REQ-38, REQ-40 | AC-05, AC-12, AC-26, AC-29, AC-30, AC-31, AC-38 |
| Must 6: detect exact duplicates | REQ-02, REQ-03, REQ-37 | AC-02 |
| Reviewers: plain-English flags with the numbers | REQ-23, REQ-40 | AC-24, AC-39 |
| Engineer: one command, repeatable, auditable | REQ-17, REQ-20, REQ-21, REQ-36 (sha256, source columns), REQ-41 | AC-15, AC-18, AC-19, AC-40, AC-53 |
| Good 1: HIGH ⇒ key values right, measured per band on a hand-checked set | REQ-44, REQ-45 | AC-43, AC-44 |
| Good 2: planted errors caught (digit, swap, dropped line, blank/noise) | REQ-47, REQ-48 | AC-31, AC-46, AC-47 |
| Good 3: clean receipts not drowned in false flags | REQ-44 (≤ 1 false flag), REQ-49, REQ-28 (day-first dates) | AC-23, AC-43, AC-48 |
| Good 4: identical spreadsheet from saved responses, no accounts or keys | REQ-18, REQ-19, REQ-20 | AC-16, AC-17, AC-18, AC-53 |
| Constraint: Windows laptop, Python | REQ-52 (A-07) | AC-51 |
| Constraint: Claude Code CLI + Gemini free tier now; paid Anthropic API later | REQ-11, REQ-14, REQ-16 (Anthropic backend deferred, Rev-01) | AC-10, AC-13, AC-14 |
| Constraint: no private documents through free-tier services | REQ-53 (A-08) | AC-52 |
| Constraint: focused MVP with a cut list | TASKS cut list; REQ-54 `[CUT-1]` | AC-54 |
| Nice-to-have: static HTML view of flagged rows | deferred to the cut list (Rev-01) | — |
