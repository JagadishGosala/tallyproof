# TallyProof: tasks

Status: draft v2 (2026-12-05, after design review; SPEC Rev-39). Behaviour: `docs/SPEC.md`. Mapping: `docs/TRACEABILITY.md`.

Each task lists the files it may touch. Every task may also update `docs/TRACEABILITY.md` (its REQ rows), extend `tests/builders.py` with the cases its tests need, and append one entry to `docs/ai/AI_LOG_RAW.md`. **TF** = test-first: write the tests, run them, show the failing output, implement, show the passing output. At most 4 tasks per batch.

## Rules for every Claude Code session (from CLAUDE.md)

1. **Only the current batch.** Do only the tasks named in the prompt and touch only the files those tasks list.
2. **No behaviour without a spec id.** Every function serves a REQ/AC. Missing or wrong in SPEC → stop and propose exact text for SPEC §13 Revisions; do not edit SPEC.md unless asked.
3. **Test-first** for TF tasks; name the AC id in each test (`# AC-xx` or docstring).
4. **Never weaken, delete, skip or xfail a test** to make it pass. If a test looks wrong, say why separately and wait.
5. **Traceability:** update the REQ's Implementation and Tests cells. Fill Result only from an actual `uv run pytest` run, pasted verbatim. *(review)* ACs get their Result from the human.
6. **Domain rules:** `Decimal` money via `money.py`; never invent values; only `tallyproof/extractors/` talks to models; validation and banding are pure; no model self-confidence; constants only in `config.py`; prompts versioned in `tallyproof/prompts/`.
7. **Tests never call the network or `claude`.** Live checks are `@pytest.mark.live`, skipped by default. All fixtures come from `tests/builders.py`.
8. **Usage is limited.** `claude -p` only in tasks marked *live*, within the stated call budget, parallelism 2, cache-first.
9. **Public repo.** Never commit keys or private data; keys only from the environment.
10. **Definition of done (per batch):** tests shown failing first; implementation; full `uv run pytest` passing (output shown); TRACEABILITY cells updated; AI log entry appended; list of changed files. The human runs the tests and commits.
11. When unsure, ask. Brief, factual answers.

## Batch A: scaffold, money, models (3 tasks)

**A1 Scaffold** · TF · depends on: none
- Files: `pyproject.toml`, `uv.lock`, `tallyproof/__init__.py`, `tallyproof/config.py`, `tallyproof/cli.py` (argparse stub: `run`, `eval`, `--help`), `tests/conftest.py`, `tests/test_scaffold.py`, `.gitignore` (spike scratch dir).
- Done when: `uv sync` works; `uv run tallyproof --help` exits 0; `conftest.py` blocks sockets and `claude` subprocesses; `live` marker deselected by default; `config.py` holds every SPEC §1.1 constant known now.
- Gate: AC-51, AC-40 (help part).

**A2 Money and dates** · TF · depends on: A1
- Files: `tallyproof/money.py`, `tallyproof/dates.py`, `tests/test_money.py`, `tests/test_dates.py`.
- Done when: `parse_amount`, `parse_quantity`, `parse_rate`, `format_amount`, `parse_date` per SPEC §5.4.
- Gate: AC-49, AC-27 (`parse_date` table part).

**A3 Models, parsing, fixture builder** · TF · depends on: A2
- Files: `tallyproof/models.py`, `tallyproof/parsing.py`, `tests/builders.py`, `tests/test_models.py`.
- Done when: Pydantic types of SPEC §5 and DESIGN §4 (incl. `Evidence`, `Finding`); text/null_reason invariant enforced; extra keys dropped; JSON schemas exported; raw text → `PrimaryExtraction` / `SecondRead` or `ParseError`; `builders.py` has the clean layouts, `case()`, `CASES`, `primary_json()`, `second_json()`.
- Gate: AC-09, AC-32 (schema part).

## Batch B: validator (findings), all test-first (4 tasks)

**B1 Findings catalogue and grounding** · TF · depends on: A3
- Files: `tallyproof/validate/__init__.py`, `tallyproof/validate/findings.py`, `tallyproof/validate/grounding.py`, `tests/validate/test_cases.py`, `tests/validate/test_grounding.py`, `tests/builders.py`.
- Done when: every SPEC §6 code in the catalogue with severity and message template; SPEC §6.2; the case harness asserts `CASES` codes exactly.
- Gate: AC-21, AC-22.

**B2 Arithmetic and plausibility** · TF · depends on: B1
- Files: `tallyproof/validate/arithmetic.py`, `tallyproof/validate/plausibility.py`, `tests/validate/test_arithmetic.py`, `tests/validate/test_plausibility.py`, `tests/builders.py`.
- Done when: SPEC §6.3 (except `CHANGE_MISMATCH`) and §6.4.
- Gate: AC-23, AC-24, AC-25, AC-26, AC-27.

**B3 Agreement, completeness, FAILED rules, purity** · TF · depends on: B1, B2
- Files: `tallyproof/validate/agreement.py`, `tallyproof/validate/completeness.py`, `tallyproof/validate/__init__.py`, `tests/validate/test_agreement.py`, `tests/validate/test_completeness.py`, `tests/validate/test_purity.py`, `tests/builders.py`.
- Done when: SPEC §6.5, §6.6, §6.1 (fail-only list, at most one fail finding); `validate` pure.
- Gate: AC-20, AC-28, AC-29, AC-30 (validation part), AC-31 (validation part).

**B4 [CUT-1] Change check** · TF · depends on: B2
- Files: `tallyproof/validate/arithmetic.py`, `tests/validate/test_arithmetic.py`, `tests/builders.py`.
- Gate: AC-54.

## Batch C: preprocess, OCR, extractors, cache (spike first; 4 tasks)

**C0 Spike** · not TF · *live* (budget: ≤ 3 `claude -p` calls, ≤ 5 Gemini calls) · depends on: A1
- Files: `spikes/` (scratch scripts, not part of the package), `docs/spikes/C0_findings.md`.
- Questions to answer, with commands and observed output:
  1. Exact `claude -p` invocation that reads a PNG via the Read tool only, with `--json-schema` structured output, `--model sonnet`, `TALLYPROOF_EXTRACTION_SUBPROCESS=1`, image in a temp dir (`--add-dir`?); where the structured result sits in `--output-format json`; wall time per call.
  2. Gemini Flash model id on the free tier; image + response-schema call with `google-genai`; 429 behaviour.
  3. RapidOCR install on Windows/py3.12; output format (boxes, scores); time per image; result on 3 sample receipts.
  4. Crop thresholds that work on 5 sample images (incl. a receipt centred on an A4 scan).
- Done when: findings note written; any SPEC/config changes proposed as §13 Revisions text (not applied).
- Gate: human review of the note. **Passed 2026-12-05** (project owner; decisions in SPEC Rev-33–Rev-39).

**C1 Ingest, preprocess, OCR** · TF · depends on: A3, C0
- Files: `tallyproof/ingest.py`, `tallyproof/preprocess.py`, `tallyproof/ocr.py`, `tallyproof/config.py` (`CROP_*` constants incl. `CROP_EDGE_IGNORE_FRACTION`, `OCR_THREADS`), `tests/test_ingest.py`, `tests/test_preprocess.py`, `tests/test_ocr.py`, `tests/builders.py`, `pyproject.toml`, `uv.lock` (add `rapidocr`, `onnxruntime`).
- Done when: REQ-01–REQ-08 at module level; crop per Rev-33; `rapidocr` with `OCR_THREADS`; OCR engine injectable and exposes its engine version (the OCR cache itself is C2).
- Gate: AC-01 and AC-02 (ingest-level asserts), AC-03, AC-04, AC-06, AC-07 (OCR part).

**C2 Cache, replay, prompts, claude-code backend** · TF · depends on: A3, C0
- Files: `tallyproof/cache.py`, `tallyproof/extractors/__init__.py`, `tallyproof/extractors/base.py`, `tallyproof/extractors/replay.py`, `tallyproof/extractors/cached.py`, `tallyproof/extractors/claude_code.py`, `tallyproof/prompts/__init__.py`, `tallyproof/prompts/primary_v1.md`, `tallyproof/prompts/second_v1.md`, `tests/extractors/test_cache.py`, `tests/extractors/test_claude_code.py`, `tests/builders.py`.
- Done when: key format with the requested model id, atomic write, record schema incl. `served_model` (REQ-17); OCR record read/write at `<sha256>__ocr-<engine version>-<hash>.json` (Rev-39, Rev-43); cache-first wrapper; replay miss → `ExtractionError("cache_miss")`; `claude -p` backend with injectable process runner per REQ-11 (Rev-34, Rev-40–Rev-42).
- Gate: AC-10, AC-12 (backend part), AC-15 (module part), AC-16 (module part), AC-19 (key part), AC-55 (cache-module part); AC-14 *(review)*.

**C3 Gemini backend and live smoke** · TF (backend) · *live* (smoke budget: ≤ 2 `claude -p`, ≤ 2 Gemini calls) · depends on: C1, C2
- Files: `tallyproof/extractors/gemini.py`, `tallyproof/config.py` (`GEMINI_MODEL`), `tests/extractors/test_gemini.py`, `tests/live/test_live_smoke.py` (`@pytest.mark.live`), `cache/` (model and OCR records for 2 sample images).
- Done when: Gemini backend per REQ-14/15 (Rev-35, Rev-37) with a fake client and sleeper, recording `served_model`; live smoke produces valid primary and second-read records for two sample images, reviewed by the human.
- Gate: AC-13, AC-08 (second-read request part), AC-15 (Gemini served id); `uv run pytest -m live tests/live/test_live_smoke.py` output shown.

## Batch D: confidence, CSVs, CLI, offline end-to-end (3 tasks)

**D1 Confidence and CSV output** · TF · depends on: B3
- Files: `tallyproof/confidence.py`, `tallyproof/output.py`, `tests/test_confidence.py`, `tests/test_output.py`, `tests/validate/test_cases.py` (band assertion added).
- Gate: AC-32 (signature part), AC-33, AC-34, AC-35, AC-36, AC-37, AC-38, AC-39, AC-30 (cell part), AC-26 and AC-29 (`missing_values` parts).

**D2 Pipeline, CLI `run`, offline e2e** · TF · depends on: C1–C3, D1
- Files: `tallyproof/pipeline.py`, `tallyproof/cli.py`, `tests/test_pipeline.py`, `tests/test_cli.py`, `tests/builders.py` (`e2e_folder`).
- Done when: full flow with fake/replay backends; worker pool; offline switch; failure isolation; duplicate handling.
- Gate: AC-01, AC-02, AC-05, AC-07 (pipeline part), AC-08, AC-11, AC-12, AC-15, AC-16, AC-17, AC-18, AC-19, AC-31 (CSV part), AC-40, AC-55 (pipeline part); AC-14 and AC-50 *(review, whole package)*.

**D3 Full sample run** · not TF · *live* (budget: one `claude -p` and one Gemini call per uncached unique sample image, ≤ 45) · depends on: D2
- Files: `cache/`, `results/receipts.csv`, `results/line_items.csv`, `README.md` (publishing step), `.gitattributes`.
- Done when: live run completes; then two `--offline` runs give byte-identical CSVs equal to the live output; band counts reported.
- Gate: AC-53 *(manual)*.

## Batch E: evaluation (4 tasks + 1 human step)

**E1 Golden format, synthetic images, scoring and report** · TF · depends on: A2, D1
- Files: `tallyproof/evaluation/__init__.py`, `tallyproof/evaluation/golden.py`, `tallyproof/evaluation/synthetic.py`, `tallyproof/evaluation/report.py`, `eval/synthetic/blank.png`, `eval/synthetic/noise.png`, `tests/evaluation/test_golden.py`, `tests/builders.py` (`golden`).
- Done when: loader per SPEC §9.1; scoring per §9.2; synthetic images generated once with a fixed seed and committed.
- Gate: AC-42, AC-44.

**Human step: golden labelling** · depends on: E1, samples present
- Files: `eval/golden/*.json` (~10; Claude may draft labels from the image with `labelled_by: "claude-draft"`; a person checks every value against the image and sets `verified_by`; SPEC §9.1, Rev-16). Status: 10 files present, all verified.

**E2 Planted errors and naive baseline** · TF · depends on: E1
- Files: `tallyproof/evaluation/planted.py`, `tallyproof/evaluation/baseline.py`, `tests/evaluation/test_planted.py`, `tests/evaluation/test_baseline.py`.
- Gate: AC-46 (builder part), AC-48.

**E3 `eval` command** · TF · depends on: E2, D2
- Files: `tallyproof/cli.py`, `tallyproof/evaluation/report.py`, `tests/evaluation/test_eval_cli.py`, `tests/builders.py`.
- Gate: AC-41, AC-45.

**E4 Live eval and golden regression test** · TF (regression test) · *live* (budget: ≤ 2 `claude -p` to cache the synthetic images via `run`, plus ≤ 12 for `eval --live`) · depends on: human labelling step, E3, D3
- Files: `cache/` (synthetic records), `docs/eval/**`, `tests/test_golden_regression.py`.
- Done when: `tallyproof run eval/synthetic --out out/synthetic` (live, once) and `tallyproof eval --live` complete; report reviewed by the human; regression test passes offline.
- Gate: AC-43, AC-46 (golden part), AC-47.

## Batch F: README and docs (2 tasks)

**F1 README** · not TF · depends on: D2, E3
- Files: `README.md`.
- Gate: AC-52 *(review)*.

**F2 Docs sync** · not TF · depends on: all chosen tasks
- Files: `docs/TRACEABILITY.md` (Result/Evidence from an actual `uv run pytest` run), `README.md` (eval summary), proposed SPEC §13 text (as a message, not an edit).
- Done when: every REQ row has Implementation, Tests and Result; a cut item not built is marked `cut`.

## Live usage budget (`claude -p` calls)

| Task | Calls |
|---|---|
| C0 spike | ≤ 3 |
| C3 smoke | ≤ 2 |
| D3 sample run | ≤ 45 (unique, uncached) |
| E4 synthetic + eval --live | ≤ 14 |
| **Total planned** | **≤ 64** |

## Cut list

**Deferred (on the cut list, not planned for the MVP; SPEC Rev-01):** static HTML review report · `anthropic` paid-API backend · splitting very tall images · date-aware tax regime checks (simple 0 %/6 % stays).

**Planned, cut next if needed:** **CUT-1** change ≈ paid − total (B4, done last in batch B). If cut, REQ-54 gets `cut` in TRACEABILITY.

## Never cut

Grounding (B1) · arithmetic (B2) · agreement (B3) · FAILED rows (B3, D2) · the never-invent rule (B3, D1) · cache/offline replay (C2, D2) · golden-set tests (E1, E4) · planted-error tests (E2, E4) · both CSVs (D1).
