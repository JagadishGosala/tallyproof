# C0 spike findings

Run 2026-12-05 on Windows 11, i7-12700H (14 cores, 20 threads), Python 3.12.14, `claude` 2.1.274, `google-genai` 3.7.0, `rapidocr` 3.10.0 with `onnxruntime` 1.32.0. Scratch scripts are in `spikes/` (gitignored, so they are not in the repository).

**Note:** the `.gitignore` pattern was `spikes/`, which also ignored this file; it is now `/spikes/`. The proposals below were accepted with edits; SPEC §13 Rev-33–Rev-39 is the binding text.

Calls used: **`claude -p` 3 of 3, Gemini 5 of 5** (one model listing, four generations, one of which failed with 503).

Most results are from a single call or a few images. They show what works, not how accurate or fast it is on average.

## Summary

| Q | Answer |
|---|---|
| 1 | The invocation works. The result is in `structured_output`. Adding `--safe-mode` and running outside the project cut wall time from 51.6 s to 17.0 s. |
| 2 | Recommended model `gemini-3.5-flash-lite`. Latency varied from 4.8 s to 144 s across models, plus one 503. A 429 was not observed. |
| 3 | `rapidocr` installs and runs offline. It is slow by default (20–49 s per image); capping threads gave 7 s on a small receipt. |
| 4 | Delta 60, fraction 0.005, margin 0.02 work, but only with two steps REQ-04 does not describe (ignore page edges, median filter). |
| 5 | Both services accepted the schemas as generated. No error occurred, so no `$ref` inlining is needed. |
| 6 | Yes. `INTERACTIONS.md` and `transcripts/` were unchanged. |

## Q1. `claude -p` invocation

### Command

```
claude -p --model sonnet --tools Read --allowedTools Read --output-format json
       --json-schema <compact JSON of primary_schema()>
       --add-dir <temp image dir> --no-session-persistence --strict-mcp-config --safe-mode
```

- Environment: `TALLYPROOF_EXTRACTION_SUBPROCESS=1`.
- Working directory: the temp dir that holds `receipt.png`.
- The prompt goes on **stdin**. It names the absolute PNG path and lists the OCR lines. (Passing it as an argument was not tried.)
- Run from Python with `subprocess.run([...], input=prompt, capture_output=True, encoding="utf-8", timeout=180)`; `shutil.which("claude")` finds `claude.exe`.
- The spike removed the surrounding Claude Code session's `CLAUDE*` variables first, to behave like a plain terminal.
- The spike also passed `--debug-file`, only to inspect hooks.

### Where the result is

`structured_output` is a JSON object (dict). `result` holds the same data as a string. Failure indicators in the envelope: `is_error`, `subtype`, `api_error_status`, `permission_denials`. No failing call was observed.

Envelope keys:

```
api_error_status, duration_api_ms, duration_ms, fast_mode_disabled_reason, fast_mode_state,
first_content_frame_ms, is_error, modelUsage, num_turns, permission_denials, queued_turn_count,
result, result_index, session_id, stop_reason, structured_output, subagent_stats, subtype,
terminal_reason, time_to_request_ms, total_cost_usd, ttft_ms, ttft_stream_ms, type, usage, uuid
```

### Observed, same receipt (X00016469671, cropped to 407×756, 41 OCR lines)

| Call | Setup | Schema | Wall | Cache-creation tokens | Output tokens | `total_cost_usd` |
|---|---|---|---|---|---|---|
| A | cwd = project, no `--safe-mode` | primary | 51.6 s | 17 874 | 4 643 | 0.122 |
| B | cwd = temp dir, `--safe-mode` | primary | 17.0 s | 2 950 | 1 676 | 0.033 |
| C | cwd = temp dir, `--safe-mode` | second | 9.3 s | 7 385 | 691 | 0.039 |

All three: `subtype: success`, `is_error: False`, `num_turns: 3`, `stop_reason: tool_use`, `permission_denials: []`, and the output parsed with our pydantic models.

- `modelUsage` lists `claude-sonnet-5` and also `claude-haiku-4-5-20251001` (a call the CLI makes itself).
- A and B differ in two things at once (cwd and `--safe-mode`) and in cache state, so the saving cannot be split between them.
- Date text differed between runs: A `02/01/2019 2:47:14 PM`, B `02/01/2019`. `parse_date` ignores a trailing time.
- `--safe-mode` disables CLAUDE.md, hooks, plugins, skills and MCP servers. Its log says managed settings-file hooks still run.

## Q2. Gemini

### Model ids

`client.models.list()` returned these Flash text models: `gemini-2.5-flash`, `2.5-flash-lite`, `3.1-flash-lite`, `3.5-flash`, `3.5-flash-lite`, `3.6-flash`, `3.7-flash`, `3.8-flash` (plus image and preview variants).

The key is read from `GEMINI_API_KEY`. The calls succeeded with it, but nothing in the responses says whether the key is on the free tier. **Please confirm that in AI Studio.**

### Call

```python
client = genai.Client(http_options=types.HttpOptions(timeout=300_000))  # milliseconds
client.models.generate_content(
    model=model,
    contents=[types.Part.from_bytes(data=jpeg_bytes, mime_type="image/jpeg"), prompt],
    config=types.GenerateContentConfig(
        temperature=0, response_mime_type="application/json", response_json_schema=schema),
)
```

The uncropped JPEG of X00016469671 was used.

| Call | Requested model | Schema, config field | Thinking | Result | Served `model_version` | Time | Tokens in / out / thoughts |
|---|---|---|---|---|---|---|---|
| 2 | `gemini-3.8-flash` | second, `response_json_schema` | default | OK | `gemini-3.8-flash` | **144.1 s** | 1132 / 103 / 803 |
| 3 | `gemini-3.8-flash` | primary, `response_json_schema` | low | **503** | – | 37.2 s | – |
| 4 | `gemini-3.5-flash` | primary, `response_json_schema` | low | OK | **`gemini-3.6-flash`** | 4.8 s | 1147 / 422 / none |
| 5 | `gemini-3.5-flash-lite` | primary, `response_schema` | default | OK | `gemini-3.5-flash-lite` | 7.8 s | 1147 / 619 / none |

Call 3 error, verbatim:

```
ServerError code=503 status=UNAVAILABLE
{"error": {"code": 503, "message": "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later.", "status": "UNAVAILABLE"}}
```

- Call 2 was made without an explicit timeout and took 144.1 s. `GEMINI_TIMEOUT_S = 60` would have cut it off.
- Asking for `gemini-3.5-flash` was served by `gemini-3.6-flash`. A cache key or `second_source` column built from the requested id would then name the wrong model.

### 429 behaviour (read from the SDK source, **not observed**)

- A 429 should raise `google.genai.errors.ClientError` (a subclass of `APIError`) with `.code == 429`; 5xx raises `ServerError`.
- With no `retry_options`, the SDK makes one attempt (`stop_after_attempt(1)`), so the single retry in REQ-15 must be ours.
- Whether the response carries a retry delay was not checked.

### Recommendation

`GEMINI_MODEL = "gemini-3.5-flash-lite"`: it was served under the id requested and answered in 7.8 s. This rests on one call with the primary schema; it was not tried with the second schema, and accuracy was not compared between models.

## Q3. RapidOCR

### Install

```
uv venv --python 3.12 <scratch venv>
uv pip install --python <scratch venv> rapidocr onnxruntime
```

This resolved 21 packages, including `opencv-python-headless` 5.1.0.95 (45.6 MiB). The project's `pyproject.toml` and `uv.lock` were not touched.

The models ship inside the wheel (`PP-OCRv6_det_small.onnx`, `PP-OCRv6_rec_small.onnx`, `ch_ppocr_mobile_v2.0_cls_mobile.onnx`). It ran with `socket.connect` and `getaddrinfo` blocked.

### Output format

```python
from rapidocr import RapidOCR
result = RapidOCR(params={"Global.log_level": "error"})(bgr_array)   # RapidOCROutput
result.boxes   # ndarray (N, 4, 2) float32: four corners, e.g. [[111,48],[332,48],[332,97],[111,97]]
result.txts    # tuple[str]
result.scores  # tuple[float]
```

A blank image gives `boxes is None` and `txts is None`. This is the "keeps zero lines" case of REQ-08.

### Time

Engine import and init: 2.2 s. Default settings, second run on each image:

| Image | Size used | Lines | Min score | Time (run 1 / run 2) |
|---|---|---|---|---|
| X00016469671 | 463×776 | 41 | 0.81 | 25.2 / 23.6 s |
| X51005361908 (A4 scan) | 1654×2339 | 56 | 0.84 | 39.5 / 49.0 s |
| X51005361923 (A4 scan) | 1822×2576 | 33 | 0.52 | 24.4 / 38.9 s |

Thread settings on X00016469671, separate run:

| Setting | Total | det / cls / rec |
|---|---|---|
| default | 19.85 s | 0.79 / 1.00 / 15.10 s |
| `intra_op_num_threads=4`, `inter_op=1` | 8.53 s | 1.69 / 0.53 / 4.30 s |
| `intra_op_num_threads=6`, `inter_op=1` | 6.96 s | 1.47 / 0.39 / 3.07 s |
| 6 threads, no orientation classifier | 6.65 s | 1.97 / – / 3.13 s |

The parameter is `EngineConfig.onnxruntime.intra_op_num_threads`. The machine was in normal use (34 % CPU load when sampled), so treat the times as rough. Two workers running OCR at once was not measured, nor were the large images with capped threads.

### Quality

- X00016469671 and X51005361908: vendor, date, amounts and total read correctly. Misreads seen: `4560O` for `45600`, `SE SAN` over a stamp, `SIMPLIFI` for the white-on-black heading.
- X51005361923 (faint): amounts and total correct; `SDNBHD` without a space, `GST @ø% Included In Totst`, `(X0) 5006 60`, and a spurious `TA ICE` line.
- No line on the three receipts scored below `OCR_MIN_LINE_SCORE` (0.50).

## Q4. Crop thresholds

REQ-04 does not define "dark pixel". The spike used: grey value < (median grey of the image − `CROP_DARK_DELTA`).

Grid: delta 40 / 60 / 90, row or column fraction 0.002 / 0.005 / 0.01, with and without ignoring a 1 % edge strip and a 3×3 median filter (margin 0.01 in the grid).

Without the two extra steps the A4 scans are barely cropped:

- Thin black scan lines along page edges make an edge row or column fully "dark".
- The dotted grey background of X51005361908 counts as content (kept width 0.99).

Chosen: **delta 60, fraction 0.005, margin 0.02, edge ignore 0.01, median 3×3** (the median is used only to find the box; the crop is taken from the unfiltered image).

| Image | Size | Kept box | Visual check |
|---|---|---|---|
| X51005361923 (A4, receipt left of centre) | 2481×3508 | 1929×1663 | all receipt text kept; scan artefacts to the right also kept |
| X51005361908 (A4, receipt centred) | 1654×2339 | 676×1592 | all text and stamp kept |
| X51005361906 (A4, receipt centred) | 1654×2339 | 649×1781 | all text kept |
| X51005568855 (tall thermal) | 936×3521 | 936×3521 | not cropped (already tight) |
| X00016469671 | 463×776 | 407×756 | all text kept |

Over all 45 samples 5 were left uncropped. The five smallest crops (25–45 % of the width) were also viewed: receipt text is kept, and handwritten reference numbers above the receipt are partly cut off. The remaining 35 samples, including 4 of the 5 uncropped ones, were not viewed.

## Q5. Schemas

`primary_schema()` is 1874 characters and `second_schema()` 846. Both use `$defs`/`$ref`, `anyOf` with null, and an `enum`.

| Consumer | Schema | Result |
|---|---|---|
| `claude --json-schema` | primary (calls A, B) | accepted; output parses |
| `claude --json-schema` | second (call C) | accepted; output parses |
| Gemini `response_json_schema` | second (call 2) | accepted; output parses |
| Gemini `response_json_schema` | primary (call 4) | accepted; output parses |
| Gemini `response_schema` | primary (call 5) | accepted; output parses |
| Gemini `response_schema` | second | **not sent to the server**; builds client-side |

Offline check of what the SDK sends (`spikes/c0_schema_offline.py`, no network):

```
primary response_schema: request built; $ref in body: False; $defs: False; anyOf: False; nullable: True; 11842 chars
primary response_json_schema: request built; $ref in body: True; $defs: True; anyOf: True; nullable: False; 2206 chars
second response_schema: request built; $ref in body: False; $defs: False; anyOf: False; nullable: True; 3193 chars
second response_json_schema: request built; $ref in body: True; $defs: True; anyOf: True; nullable: False; 1085 chars
```

**No error occurred, so no fix is proposed.** Pass the schemas as generated; use `response_json_schema` for Gemini (smaller, and it sends what we wrote). The text-or-reason rule is not part of the JSON schema, so `parsing.py` must still validate every response.

## Q6. Logging hook

Call A ran with cwd = project, so `.claude/settings.json` applied, with `TALLYPROOF_EXTRACTION_SUBPROCESS=1`:

```
INTERACTIONS.md sha256 before: ff89aca6c213a874 size 45167
INTERACTIONS.md sha256 after:  ff89aca6c213a874 size 45167 | unchanged: True
transcripts/ unchanged: True (1 files)
[DEBUG] SessionEnd:other [python "${CLAUDE_PROJECT_DIR}/.claude/hooks/log_interaction.py"] completed with status 0
```

The hook ran and wrote nothing. The debug log shows only the `SessionEnd` run; it does not show whether `UserPromptSubmit` or `Stop` fired.

Control without a model call (`spikes/c0_hook.py`, fake events, temp project root):

```
flag=1    UserPromptSubmit exit=0 log written: False
flag=1    Stop             exit=0 log written: False
flag=1    SessionEnd       exit=0 log written: False
flag=None UserPromptSubmit exit=0 log written: True
flag=None Stop             exit=0 log written: True
flag=None SessionEnd       exit=0 log written: True
```

Calls B and C (`--safe-mode`) also left both unchanged. The variable should stay set even with `--safe-mode` (REQ-11).

## Proposed SPEC and config changes (not applied)

Text for SPEC §13, for the owner to accept, edit or reject:

| Id | Where | Proposed change | Reason |
|---|---|---|---|
| Rev-33 | REQ-04, §1.1 | A pixel is dark when its grey value is below the image's median grey − `CROP_DARK_DELTA`. The content box is found on a 3×3 median-filtered copy and ignores an outer strip of `CROP_EDGE_IGNORE_FRACTION` on each side; the crop is taken from the unfiltered image. Constants: `CROP_DARK_DELTA` 60, `CROP_MIN_DARK_FRACTION` 0.005, `CROP_MARGIN_FRACTION` 0.02, `CROP_EDGE_IGNORE_FRACTION` 0.01. | Scan edge lines and dotted backgrounds defeat the plain rule |
| Rev-34 | REQ-11, AC-10 | The `claude-code` backend also passes `--safe-mode`, `--no-session-persistence` and `--strict-mcp-config`, runs with a temp dir holding the image as working directory (`--add-dir` the same), sends the prompt on stdin, and reads `structured_output`; `is_error` or a missing `structured_output` is a primary failure. | Keeps project instructions and user customizations out of extraction; faster and fewer tokens |
| Rev-35 | §1.1, REQ-14 | `GEMINI_MODEL` = `gemini-3.5-flash-lite`. The request uses `response_json_schema`, temperature 0, and a client timeout of `GEMINI_TIMEOUT_S`. | Spike result; the SDK was run without a default time limit |
| Rev-36 | REQ-07, §1.1 | OCR uses the `rapidocr` package with `onnxruntime`; `OCR_THREADS` = 6 sets `intra_op_num_threads` (`inter_op` 1). | Default threading was about three times slower |
| Rev-37 | REQ-15, AC-13 | The single retry applies to HTTP 429 and 503. | A 503 "high demand" occurred in one of four generation calls |
| Rev-38 | REQ-17 | The cache record's `request_meta` also stores the served model id (`served_model`). | One request was served by a different model version |

Config only, once accepted: the crop constants above (task C1), `GEMINI_MODEL`, `OCR_THREADS`. `CLAUDE_TIMEOUT_S` 180 and `GEMINI_TIMEOUT_S` 60 need no change.

Not a SPEC change: task C1 adds `rapidocr` and `onnxruntime` to `pyproject.toml` (already in its Files list). `DESIGN.md` §5 should follow Rev-34.

## Not covered

- A real 429, a `claude` failure or timeout, and an invalid-schema error.
- OCR time and memory with two workers.
- Whether the Read tool can be confined to the temp dir.
- Accuracy of either model against the golden set.
