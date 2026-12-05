# TallyProof

TallyProof reads a folder of receipt and invoice images and writes a spreadsheet: vendor, date, line items, subtotal, tax, total, currency.
It checks its own reading with code and puts each document in a confidence band: FAILED, LOW, MEDIUM or HIGH.
The documents that need a person come first, each with the reason in plain words.

- [Quickstart](#quickstart-no-accounts-needed)
- For finance staff: [For finance reviewers](#for-finance-reviewers)
- For engineers: [Why the confidence can be trusted](#why-the-confidence-can-be-trusted-and-how-far) · [Architecture](#architecture) · [Documents](#documents)

## Quickstart (no accounts needed)

### Install

You need [uv](https://docs.astral.sh/uv/). The first `uv sync` downloads Python 3.12 (if missing) and the packages.

```powershell
uv sync
```

### Offline replay

The model responses for the 45 sample receipts are saved in `cache/`, so this needs no accounts, keys or model calls:

```powershell
uv run tallyproof run data/receipts --offline --out out/
uv run tallyproof eval
```

The first command prints `45 documents: FAILED 0, LOW 2, MEDIUM 28, HIGH 15.` and writes `out/receipts.csv` and `out/line_items.csv`. The second rewrites [docs/eval/report.md](docs/eval/report.md) with the same content as the committed file (on Windows, git may list it as changed because of line endings only).

## Live use

Needed only to read images that are not in `cache/`.

### Keys

| Needed | How |
|---|---|
| Claude Code CLI, signed in | Install it and run `claude` once to sign in. TallyProof starts `claude -p` for the first read. |
| Gemini API key (free tier) | Set `GEMINI_API_KEY` in the environment: `$env:GEMINI_API_KEY = "..."` |

Keys are read from the environment only; a `.env` file is not loaded. `ANTHROPIC_API_KEY` is not used by this version. Without a Gemini key the run still finishes, but no document can be HIGH.

### Run

```powershell
uv run tallyproof run path\to\images --out out/
```

- Reads the images directly inside the folder (`.jpg .jpeg .png .tif .tiff .webp`), not subfolders. A PDF gets a FAILED row.
- Each new, distinct image costs one `claude -p` call and one Gemini call. An image already in `cache/` is not read again.
- Progress goes to stderr, one summary line to stdout. Exit code 0: written; 1: fatal; 2: wrong usage.

### Privacy: what gets sent where

**Use public images only.** Version 1 has no guard that stops a private document from being sent.

| Step | Runs | Receives |
|---|---|---|
| OCR (RapidOCR) | on your machine | the image |
| First read | Anthropic, through your Claude Code sign-in | the cleaned-up image (rotated, cropped, contrast-adjusted), the OCR text lines, the instructions |
| Second read | Google Gemini, free tier | the cleaned-up image and the instructions only |

- Free-tier terms can allow the provider to use what you send. Check them before sending anything.
- **The responses, including what was read from each image and the OCR text, are saved in `cache/`, which is committed to this repository.** Do not commit records for documents that are not public.

## For finance reviewers

Open `receipts.csv` (one row per document) and **work from the top**. The file is already in the right order. If you re-sort, get that order back by sorting ascending by `review_priority` (not by `band`, which sorts alphabetically).

### What each band means

| Band | Meaning | What to do |
|---|---|---|
| FAILED | Nothing usable: the file could not be processed or read, or nothing supports what was read. Value cells are empty. | Key it in by hand. |
| LOW | Something is wrong or unsupported: totals do not add up, the two reads give different totals, a bad date, a duplicate. | Check against the image before booking. |
| MEDIUM | A confirmation is missing. | Check what `review_reasons` names. |
| HIGH | Vendor, date and total are supported by independent evidence. | Spot-check. |

**HIGH means all of this:**

1. Vendor, date and total were each found by OCR on the line(s) the first read cited.
2. A second model, shown only the image, read the same total and the same date. A different vendor name from it would also prevent HIGH.
3. No check raised a problem. Where the receipt prints numbers that should add up, they do.

**HIGH does not cover line items.** Nor does it vouch for the discount, tax rate, tax table, currency mark, amount paid, change or rounding. Two further limits: a receipt with nothing to add up (a parking ticket showing only a total) can still be HIGH, and the second model does not have to return a vendor name.

**Duplicates:** an identical copy of a file in the same folder is marked LOW and says which file it repeats. A second photo or scan of the same paper is not detected.

### `receipts.csv` columns

| Column | Content |
|---|---|
| `review_priority` | `1` FAILED, `2` LOW, `3` MEDIUM, `4` HIGH. Lowest first is the order to work in. |
| `band` | `FAILED`, `LOW`, `MEDIUM` or `HIGH` |
| `review_reasons` | Every finding in plain words, most serious first, separated by ` \| `. Empty if there are none. |
| `file` | File name of the image |
| `vendor` | Seller name as printed |
| `date` | Document date, `YYYY-MM-DD`. Dates are read day first. |
| `currency` | `MYR` for `RM` / `MYR`; `$` stays `$`. Empty if none is printed. |
| `subtotal` | Printed subtotal |
| `discount` | Printed summary discount |
| `service_charge` | Printed service charge |
| `tax` | Printed total tax |
| `rounding` | Printed rounding adjustment |
| `total` | Amount payable |
| `line_item_count` | Number of line items read |
| `missing_values` | Why each of vendor, date, currency, subtotal, tax or total is empty |
| `finding_count` | Number of findings, including information-only ones |
| `finding_codes` | Short codes of the findings, in the order of `review_reasons` |
| `duplicate_of` | The file this one is an identical copy of |
| `date_printed` | The date exactly as read from the document |
| `currency_printed` | The currency mark exactly as read |
| `ocr_lines` | Number of text lines OCR found |
| `content_size` | Size of the cropped image in pixels, width x height |
| `sharpness` | Image sharpness; higher is sharper |
| `contrast` | Image contrast; higher is stronger |
| `sha256` | Fingerprint of the original file |
| `primary_source` | Model and instruction version of the first read |
| `second_source` | The same for the second read; empty if there was none |

### `line_items.csv` columns

One row per line item. FAILED documents and duplicates have no rows, so nothing is counted twice.

| Column | Content |
|---|---|
| `review_priority` | As in `receipts.csv`, for the document |
| `band` | Band of the document, not of this line |
| `file` | File name of the image |
| `line_no` | Position on the document, from 1 |
| `description` | Item text as printed |
| `quantity` | Quantity; empty if not printed |
| `unit_price` | Unit price |
| `amount` | Line amount |
| `grounded` | `yes`: every value on this line was found by OCR; `no`: at least one was not; empty: no OCR |
| `sha256` | Fingerprint of the original file |

### Order and format

- `receipts.csv`: FAILED, then LOW, MEDIUM, HIGH; within a band, most findings first, then file name.
- `line_items.csv`: documents in the same order, lines in printed order.
- An empty cell means the value is unknown. It never means zero, and no value is calculated or filled in.
- A text cell starting with `=`, `+`, `@` or `-` gets a leading `'` so a spreadsheet does not treat it as a formula.
- UTF-8 with BOM, comma-separated.

## Why the confidence can be trusted, and how far

Full figures: [docs/eval/report.md](docs/eval/report.md).

- **The models read; code decides.** No model is asked how confident it is. Every band follows from named checks, listed in the row.
- **Three kinds of evidence.** OCR (not a language model) must find the value where the first read said it was; a model from a different vendor, given only the image, must read the same total and date; the document's own numbers must add up.
- **Planted errors drop out of HIGH.** On the 15 HIGH receipts, every applicable change to the total, the tax or the line items removed HIGH: 34 of 34 total changes in the first read, 22 of 22 tax and line changes, and 15 of 15 where both reads were given the same wrong total.
- **Measured against receipts checked by a person.** HIGH: vendor, date and total right on 4 of 4. No clean receipt out of 10 was put in LOW or FAILED, where a simple "lines = subtotal" check would flag 6.
- **Repeatable.** With the saved responses, two runs give byte-identical CSVs.

### What these figures do not show

- **HIGH rests on 4 checked receipts.** 4 of 4 has a 95 % lower bound of 51.0 %. This is an early signal, not an accuracy rate.
- **The golden set contains no wrong vendor, date or total.** MEDIUM was right 6 of 6 as well, so these figures cannot show HIGH is more reliable than MEDIUM.
- **The rules were tuned on these images**, including the 10 checked receipts. This is not a blind test.
- **11 of the 15 HIGH rows have no checked label.** Whether they are right is not measured.
- **A shared misread is caught by the sums, not by the second read.** In the 15 of 15 above, OCR still held the right total and the arithmetic failed. On a receipt with nothing to add up it would only fall to MEDIUM. A misread that OCR also makes is not simulated, and no planted error changes the vendor or date.
- **Fresh model reads vary.** In [one live run](docs/eval/live_check.md), 9 of 10 checked receipts kept their band, one correct receipt became LOW, and a removed line item was caught on 5 of 6 instead of 7 of 7.
- **Much still goes to review.** 30 of the 45 sample rows are not HIGH, and 6 of the 10 correct checked receipts are MEDIUM.

## Evaluation

| Command | What it does |
|---|---|
| `uv run tallyproof eval` | Recomputes `docs/eval/report.md` from `cache/`. No model calls. |
| `uv run tallyproof eval --live` | Reads the 10 checked and 2 synthetic images again (12 `claude -p` and 12 Gemini calls). The responses and that run's `report.md` go to `out/eval-live/live-<time>/`; `docs/eval/` is not touched. Takes no `--out`. |
| `uv run pytest` | Tests. No network and no `claude` calls. |
| `uv run pytest -m live` | Live smoke test; makes real calls. |

Ground truth is one file per receipt in `eval/golden/`, each checked against the image by a person.

## Architecture

```mermaid
flowchart TD
    A["Folder of images"] --> B["Ingest: hash, find identical copies"]
    B --> C["Preprocess: rotate, crop, contrast, resize"]
    C --> D["OCR on this machine: numbered text lines"]
    D --> E["First read: Claude, image + OCR lines"]
    C --> F["Second read: Gemini, image only"]
    E <--> K[("cache/ saved responses")]
    F <--> K
    D --> G["Validate, code only: grounding, arithmetic, plausibility, agreement, completeness"]
    E --> G
    F --> G
    G --> H["Band: FAILED, LOW, MEDIUM, HIGH"]
    H --> I["receipts.csv and line_items.csv"]
    B -.->|identical copy, no model call| I
```

Only `tallyproof/extractors/` talks to models. Validation and banding are pure functions. Model ids, thresholds and tolerances are in `tallyproof/config.py`; instructions to the models are versioned in `tallyproof/prompts/`.

## Documents

| Document | Content |
|---|---|
| [docs/PRODUCT_BRIEF.md](docs/PRODUCT_BRIEF.md) | The need |
| [docs/SPEC.md](docs/SPEC.md) | Behaviour: the source of truth, with every revision |
| [docs/DESIGN.md](docs/DESIGN.md) | Why it is built this way |
| [docs/TASKS.md](docs/TASKS.md) | Plan, batches and cut list |
| [docs/TRACEABILITY.md](docs/TRACEABILITY.md) | Requirement → code → test → result |
| [docs/eval/report.md](docs/eval/report.md) · [live_check.md](docs/eval/live_check.md) | Evaluation; one live comparison |
| [docs/spikes/C0_findings.md](docs/spikes/C0_findings.md) | Early experiments with the models and OCR |
| AI log: [AI_LOG_RAW.md](docs/ai/AI_LOG_RAW.md) · [INTERACTIONS.md](docs/ai/INTERACTIONS.md) | How AI was used to build this; INTERACTIONS.md is the readable log of prompts and replies |

## Known limitations

- **Built around one kind of data:** 45 Malaysian receipts from 2017–2019. Day-first dates, `.` as the decimal point, `RM` / `MYR` currency, and tax rates of 0 % or 6 % (other rates are flagged).
- **One image is one document.** No PDFs, multi-page documents or subfolders; very tall receipts are not split.
- **Duplicates** are identical files within one run only.
- **Line items are weaker than key values.** On the checked set they were right on 8 of 10 receipts, subtotal on 7 of 10.
- **Amounts a model writes oddly are left empty.** In the live run one read gave `6 00` for `6.00`; those cells could not be parsed.
- **The vendor check is lenient** (a name contained in the other counts as a match).
- **A4 scans:** scanner marks can keep the crop large, leaving the receipt fewer pixels.
- **LOW and FAILED are little exercised on real receipts:** 2 LOW and 0 FAILED among the 45.
- **Not built:** the paid-amount/change check, a web or HTML review view, a paid API backend.
- Developed and tested on Windows only.
- Sample images are from the public ICDAR 2019 SROIE receipt dataset.

## What I would do next

1. Label a new set the rules have never seen, large enough to include wrong readings, and report the bands on it.
2. Label the 11 unchecked HIGH rows.
3. Require the second read to confirm the vendor before HIGH.
4. Detect the same receipt across batches and across different photos.
5. Move to a paid API with suitable data terms, and add a guard, before any private document is processed.

## Published results

The CSVs of the final sample run are committed as `results/receipts.csv` and `results/line_items.csv`. Run outputs under `out/` are not committed.

To publish after a run (PowerShell):

```powershell
uv run tallyproof run data/receipts --out out/ --offline
New-Item -ItemType Directory -Force results | Out-Null
Copy-Item out/receipts.csv, out/line_items.csv results/
```

To check them, run the first command again and compare with `Get-FileHash`: the files must be identical byte for byte.
