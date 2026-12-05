# AI usage log

### 2026-12-05 19:42 — Design documents (DESIGN, SPEC, TASKS, TRACEABILITY)
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), new session
- **Prompt excerpt:** "We're starting TallyProof. This session produces the design documents only. Do NOT write any code." / "Every requirement in PRODUCT_BRIEF.md must map to at least one REQ and AC. Don't add scope beyond the above; put anything you think is missing under Open questions."
- **What you produced:** Created `docs/DESIGN.md` (pipeline, module layout, Extractor interface, caching, failure handling, band rationale, decisions/alternatives, risks), `docs/SPEC.md` (59 REQs incl. 5 cut-list REQs, data model, findings tables, band rules, CSV contracts, golden format, CLI, 65 ACs, 15 open questions), `docs/TASKS.md` (batches A–F, 37 tasks incl. spike C0 and cut-list tasks, usage budget ≤ 64 `claude -p` calls), `docs/TRACEABILITY.md` (REQ table + product-brief coverage table). No code written; no tests exist (0 before / 0 after). Read `claude --help` (v2.1.274) to confirm flag names; no model calls made.
- **Uncertainties / assumptions you made:**
  - Added `NO_EVIDENCE` FAILED rule (withhold values when no key value is grounded or confirmed) to satisfy "blank/noise never contains invented values" (OQ-01).
  - Added a `fail`/`hard`/`soft`/`info` severity scale; duplicates are `info` (OQ-02).
  - Currency not printed → soft finding and empty cell, no default (OQ-03).
  - Primary prompt also asks for discount, service charge, rounding, paid, change, tax rate and tax-summary rows, needed for the arithmetic/tax checks in the brief.
  - OCR lines and quality metrics stored inside the primary cache record so offline replay needs no OCR; failed transport calls not cached; invalid outputs cached.
  - "Date in future" reference date = primary record's `created_at` (keeps offline output stable).
  - `eval --live` writes to a separate folder and leaves `cache/` unchanged (OQ-07).
  - `.pdf` files get a FAILED row (OQ-15); added audit columns (sha256, sources, quality metrics) to receipts.csv.
  - `samples/receipts/` is not in the repo yet, so ACs use hand-written fixtures; sample file names pending (OQ-11).
  - Gemini model id, RapidOCR behaviour on Windows and exact `claude -p` invocation left to spike C0.
- **Verification:** Reviewed the spec and tasks files
- **Corrections:** Remove some items from scope and restrict to what's required. answered some open questions

### 2026-12-05 20:03 — Design review changes (SPEC v2, Rev-01–Rev-13)
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), continued session
- **Prompt excerpt:** "Reviewed DESIGN/SPEC/TASKS. Direction is right, but scope is too big for an MVP." / "NO_EVIDENCE must apply even when the second read is unavailable. An invented value on a noise image must never show up as LOW." / "Record every change in SPEC §Revisions, update TRACEABILITY, add an AI log entry, then give me the new REQ/AC/task counts."
- **What you produced:** Rewrote `docs/SPEC.md` (draft v2: 54 REQs incl. 1 cut-list REQ, 54 ACs incl. 3 review and 1 manual, all open questions resolved, Revisions Rev-01–Rev-13), `docs/TASKS.md` (20 tasks + 1 human labelling step, ≤ 4 per batch), `docs/TRACEABILITY.md` (renumbered REQ table and brief coverage); edited `docs/DESIGN.md` to match (deferred items, NO_EVIDENCE, duplicates, targets, cut list). Was 59 REQs / 65 ACs / 37 tasks. No code; 0 tests before / 0 after.
- **Uncertainties / assumptions you made:**
  - Renumbered REQ/AC ids (no code or tests referenced them yet) instead of leaving gaps.
  - Kept REQ-16 (model access via extractors), REQ-51 (constants in config) and REQ-53 (README) as requirements checked by human review, since their tests were dropped.
  - Replaced the timing concurrency test with an executor-factory check of `max_workers` (AC-11) instead of dropping REQ-12's test entirely.
  - Expected-CSV fixture files replaced by cell assertions plus run-to-run byte identity.
  - Duplicate of a FAILED original stays FAILED (fail outranks hard); duplicate rows in receipts.csv still show the original's values.
  - `info` severity kept but no v1 code uses it.
  - Kept `PLANTED_MIN_DETECTION` (P1–P4 detected 100 %, P5 flagged 100 %) since the review did not change it; dropped `eval/baseline.json` field-accuracy floors as the simplest reading of the new targets.
  - "Simplest option" choices: HIGH allowed without applicable arithmetic; no free-tier code guard; no blank-image call skipping; quality metrics not in band; keep {0, 6} tax rates; no service-charge check; keep FAILED row for PDFs.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 20:17 — SPEC Rev-14: case `ocr_unavailable_second_agrees`
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), continued session
- **Prompt excerpt:** "Add a case `ocr_unavailable_second_agrees` to AC-31's family (OCR unavailable; second read agrees on vendor, date and total) expecting band MEDIUM with codes exactly [OCR_UNAVAILABLE], and record it as a SPEC §13 Revisions row."
- **What you produced:** `docs/SPEC.md`: AC-31 gains the counter-case (MEDIUM, codes exactly [`OCR_UNAVAILABLE`], values shown); §13 row Rev-14. `docs/TRACEABILITY.md`: header revision range now Rev-01–Rev-14 (AC-31 mapping unchanged). Counts unchanged: 54 REQs, 54 ACs, 20 tasks. No code; 0 tests before / 0 after.
- **Uncertainties / assumptions you made:**
  - Case built from `clean_exclusive`, so the second read's currency also agrees (otherwise `CURRENCY_DISAGREES` would be added).
  - Checked against §6–§7 that no rule change is needed: grounding is N/A without OCR, the second read confirms total so `TOTAL_UNSUPPORTED` and `NO_EVIDENCE` don't fire, and H1 fails so the band is MEDIUM.
- **Verification:** TODO (human)
- **Corrections:** Added one more test to cover failures

### 2026-12-05 20:22 — SPEC Rev-15: sample folder `samples/receipts/` → `data/receipts/`
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), continued session
- **Prompt excerpt:** "Rename the sample input folder from samples/receipts/ to data/receipts/ everywhere (SPEC, DESIGN, TASKS, config, CLI defaults) and record it as a SPEC Revisions row."
- **What you produced:** `docs/SPEC.md`: path changed in §1.1 (`SAMPLES_DIR` default), A-01, §9.1 golden `file` description, AC-53 command; §13 row Rev-15. `docs/TRACEABILITY.md`: header revision range now Rev-01–Rev-15. DESIGN.md and TASKS.md contain no occurrence of the path, so they were not changed. Counts unchanged: 54 REQs, 54 ACs, 20 tasks. No code; 0 tests before / 0 after.
- **Uncertainties / assumptions you made:**
  - Kept the constant name `SAMPLES_DIR`; only its value changed.
  - "Config" and "CLI defaults" exist only as SPEC text (no code yet); `run` takes a required `INPUT_DIR`, so no CLI default changed.
  - Did not edit `CLAUDE.md` (line 32 run command), `docs/PRODUCT_BRIEF.md` (line 27) or the `.gitignore` comment (line 21), which still say `samples/`; they were not in the named file list.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 20:37 — data/ path in CLAUDE.md, brief, .gitignore; SPEC Rev-16: golden `verified_by`
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), continued session
- **Prompt excerpt:** "Make the suggested changes as well." / "In SPEC §9.1 add a required golden key "verified_by" (string: who checked the labels against the image; "labelled_by" may be "claude-draft"), update AC-42's golden() builder and loader cases to match, state that any other unknown key is rejected, and add a §13 Revisions row for it."
- **What you produced:** `CLAUDE.md` (run command), `docs/PRODUCT_BRIEF.md` (sample set path), `.gitignore` (Keep comment): `samples/` → `data/`. `docs/SPEC.md`: §9.1 example and rules (`verified_by` required, `labelled_by` may be `claude-draft`, closed top-level and line-item key sets), A-11, REQ-43, §11 `golden()` builder (`MISSING`, `line_item_overrides`), AC-42 (2 loading + 8 rejecting cases), §13 Rev-16. `docs/DESIGN.md` (golden-set wording, new risk row), `docs/TASKS.md` (labelling step), `docs/TRACEABILITY.md` (header, REQ-43 summary). Checked the 10 existing `eval/golden/*.json`: all have exactly the 12 top-level and 4 line-item keys, `labelled_by: claude-draft`, `verified_by` set. Counts unchanged: 54 REQs, 54 ACs, 20 tasks. No code; 0 tests before / 0 after.
- **Uncertainties / assumptions you made:**
  - Added that `verified_by` must be non-empty and not `claude-draft` (so a draft can't verify itself); not stated in the request.
  - Applied "unknown key is rejected" to line-item objects as well as the top level.
  - Changed A-11 and the TASKS labelling step, which said labels are not pre-filled by a model and conflicted with `claude-draft`; added a DESIGN risk row on model-drafted labels anchoring the verifier.
  - Rev-15 row left as written (it says SPEC-only); the CLAUDE.md/brief/.gitignore path edits are recorded here, not in SPEC, since those files are outside SPEC.
  - `samples/receipts/` still exists on disk alongside `data/receipts/`; not touched.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)


### 2026-12-05 20:50 — Batch A (A1 scaffold, A2 money and dates, A3 models, parsing, fixture builder)
- **Model/session:** Claude Opus 5.5 (claude-opus-5-5), continued session
- **Prompt excerpt:** "Implement Batch A from docs/TASKS.md (A1, A2, A3), following docs/SPEC.md and the process in CLAUDE.md. Do not start Batch B." / "Include the amount formats that actually appear on our receipts in the money tests: "RM5.35", "RM 263.02", "1,234.50", "-0.42", "3.00-", "(.00)", ".65"; "53.50*2" must not parse as an amount."
- **What you produced:** A1: `pyproject.toml`, `uv.lock`, `tallyproof/__init__.py`, `tallyproof/config.py`, `tallyproof/cli.py` (parser stub), `tests/conftest.py` (socket/DNS and `claude` guards), `tests/test_scaffold.py`, `.gitignore` (`spikes/`). A2: `tallyproof/money.py`, `tallyproof/dates.py`, `tests/test_money.py`, `tests/test_dates.py`. A3: `tallyproof/models.py`, `tallyproof/parsing.py`, `tests/builders.py` (11 clean layouts, `case()`, `CASES`, `primary_json()`, `second_json()`), `tests/test_models.py`. Also `docs/TRACEABILITY.md` (REQ-10, 28, 33, 41, 50, 52 rows). Tests: 0 before; failing runs shown per task (A1 11 failed/1 passed; A2 and A3 import errors); 144 passed after.
- **Uncertainties / assumptions you made:**
  - `format_amount` prints zero without a sign ("(.00)" → "0.00", not "-0.00"); SPEC §5.4/REQ-39 do not say this explicitly.
  - Accepted forms beyond the SPEC wording: leading-dot amounts (".65", per the request), a sign before or after the currency marker, and a unit after a space ("0.456 KG"). Rejected: more than one sign (e.g. "(-3.00)"), currency markers in lower case.
  - `Field.text` collapses whitespace and rejects empty text (SPEC §5.1 "whitespace collapsed"; empty text treated as invalid output).
  - `Evidence` holds `primary` or `primary_error` (exactly one), so B3 can report `EXTRACTION_FAILED` from it; `DocumentResult` (DESIGN §3) not created yet, left for D1/D2.
  - Dependencies added now: pydantic, pillow, numpy, google-genai (dev: pytest). RapidOCR not added: its package name/install is spike C0's question, and C1's file list does not include `pyproject.toml`/`uv.lock`, so a TASKS revision is needed for C1 (or C0) to add it.
  - `cli.py` `run`/`eval` print "not implemented yet (task D2/E3)" to stderr and exit 1.
  - Config paths are absolute from the project root (`PROJECT_ROOT`); `GEMINI_MODEL` and crop constants are `None` until C0/C1.
  - The live-marker test runs pytest in a subprocess on a temp file with the project's `pyproject.toml`.
- **Verification:** RAN pytest and verified.
- **Corrections:** Proposed some changes

### 2026-12-05 20:57 — Batch A review fixes (parse_quantity units, marker case, TASKS C1, SPEC Rev-17–21)
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "Review fixes for Batch A, test-first, then STOP (don't commit)" / "parse_quantity: a trailing unit must come from a closed list QUANTITY_UNITS in config.py" / "parse_amount: accept currency markers case-insensitively"
- **What you produced:** `tallyproof/config.py` (`QUANTITY_UNITS`), `tallyproof/money.py` (closed unit list, case-insensitive markers), `tests/test_money.py` (new tests), `docs/TASKS.md` (C1 Files), `docs/SPEC.md` (§13 Rev-17–Rev-21), `docs/TRACEABILITY.md` (header, REQ-50). Tests: 144 before; failing run of `tests/test_money.py` 12 failed / 74 passed; 171 passed after.
- **Uncertainties / assumptions you made:**
  - Added §13 rows only; the §1.1 constants table and §5.4 wording were not edited.
  - The sign-either-side tests (Rev-18) pin existing behaviour and passed before the fix.
  - A first edit command hung on a stray `cat` and was stopped; it had changed none of the checked files.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:00 — Batch A follow-ups (SPEC §1.1/§5.4 wording, PKT/NOS/BOX, litre units, Rev-22)
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "Add PKT, NOS, BOX to QUANTITY_UNITS." / "Litre units (L, ML) only match uppercase or after a space: "2l" and "1l" must raise ParseError; "2L", "2 l", "500ML" parse."
- **What you produced:** `tallyproof/config.py` (3 units, `LITRE_UNITS`), `tallyproof/money.py` (litre rule), `tests/test_money.py`, `docs/SPEC.md` (§1.1, §5.4, §13 Rev-22), `docs/TRACEABILITY.md` (header, REQ-50). Tests: 171 before; failing run of `tests/test_money.py` 9 failed / 90 passed; 184 passed after.
- **Uncertainties / assumptions you made:**
  - Changed existing test expectations that contradicted the request: `L`/`ML` removed from the any-case unit test (covered by new litre tests), "2 BOX" in the reject list replaced by "2 BTL", closed-list assertion extended.
  - "Uppercase" read as the whole unit: attached `500ml`, `500mL`, `500Ml` raise.
  - The PKT/NOS/BOX addition is recorded inside the Rev-22 row, not in a separate row.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:05 — B1 Findings catalogue and grounding
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "Do Batch B tasks B1, B2 and B3 from docs/TASKS.md in order. Skip B4 (CUT-1) for now." / "The test asserts the exact code set, not "contains"."
- **What you produced:** `tallyproof/validate/__init__.py`, `findings.py`, `grounding.py`; `tests/validate/test_cases.py`, `test_grounding.py`; `tests/builders.py` (change helpers, 9 grounding variants); `docs/TRACEABILITY.md`. Tests: 184 before; failing run: 2 collection errors (no `tallyproof.validate`); 230 passed after.
- **Uncertainties / assumptions you made:**
  - `CHANGE_MISMATCH` is in the catalogue (B1 lists every §6 code) but nothing emits it (B4 skipped).
  - Number forms are the value's digits and points, without confusable replacement; the line is normalised.
  - The 'first 3 named' limit is a named constant in `grounding.py`, not `config.py`.
  - One new test (`total` `2.50` in `test_not_grounded_forms`) was wrong against §6.2 and was corrected after the first run by making the second read agree.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:07 — B2 Arithmetic and plausibility
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "Do Batch B tasks B1, B2 and B3 from docs/TASKS.md in order." / "Hand-check each variant's numbers in the builders.py docstring" / "Messages state the actual numbers (§6.1 example). Test at least one message per check."
- **What you produced:** `tallyproof/validate/arithmetic.py`, `plausibility.py`; `validate/__init__.py` (wired both; this file is not in B2's TASKS list); `tests/validate/test_arithmetic.py`, `test_plausibility.py`; `tests/builders.py` (13 variants); `docs/TRACEABILITY.md`. Tests: 230 before; failing runs: 2 collection errors, and `test_cases.py` 13 failed / 23 passed; 309 passed after.
- **Uncertainties / assumptions you made:**
  - Printed but unparseable discount/SC/tax/rounding makes the sums not applicable; null stays 0 (Rev-23, added with B3).
  - Tax-summary row sum compared only when tax and every row tax parse (Rev-24).
  - Printed rates include tax-summary rates; a tax formula with a missing input is left out (Rev-25).
  - A cent quantum used to format expected values in messages is in `plausibility.py`.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:09 — B3 Agreement, completeness, FAILED rules, purity
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "validate(evidence) is pure: it uses evidence.reference_date, never the clock, never I/O." / "Fail-only rule (§6.1): with a fail finding, the list is only that finding, plus DUPLICATE if applicable." / "If a rule in SPEC is ambiguous, pick one, add a Revisions row, and list it in your report."
- **What you produced:** `tallyproof/validate/agreement.py`, `completeness.py`, `__init__.py` (fail-only rule); `tests/validate/test_agreement.py`, `test_completeness.py`, `test_purity.py`; `tests/builders.py` (23 variants, `COVERAGE`); `docs/SPEC.md` §13 Rev-23–Rev-29; `docs/TRACEABILITY.md`. Tests: 309 before; failing runs: 2 collection errors, and `test_cases.py` + `test_purity.py` 42 failed / 76 passed; 435 passed after.
- **Uncertainties / assumptions you made:**
  - Rev-23–Rev-29 are choices made in B2/B3 and need owner review.
  - Followed SPEC literally: an illegible tax or service charge counts as 0 in sums; an unparseable but grounded total also gets `TOTAL_UNCONFIRMED`.
  - Codes with no N/A condition in SPEC use a case where the condition does not hold in `COVERAGE`.
  - `CHANGE_MISMATCH` is excluded from `COVERAGE` (B4 skipped).
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:19 — Batch B review changes (rows without amount; CURRENCY_NOT_PRINTED info)
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "A line item whose amount is null with null_reason "not_printed" is a row printed without an amount: count it as 0 in L and leave it out of LINE_AMOUNT_MISSING." / "CURRENCY_NOT_PRINTED severity becomes info"
- **What you produced:** `tallyproof/validate/arithmetic.py`, `findings.py`; `tests/builders.py` (new `rows_without_amount`); `tests/validate/test_arithmetic.py`, `test_cases.py`, `test_plausibility.py`; `docs/SPEC.md` §13 Rev-30, Rev-31; `docs/TRACEABILITY.md`. Tests: 435 before; failing run 6 failed / 436 passed; 442 passed after.
- **Uncertainties / assumptions you made:**
  - Changed existing expectations that contradicted the request: `line_amount_missing` now uses an illegible amount (codes `LINE_AMOUNT_MISSING`, `FIELD_ILLEGIBLE`); `currency_not_printed` band MEDIUM → HIGH; severity assertion in `test_plausibility.py` soft → info.
  - `CASES` bands are not asserted by any test until D1.
  - If no line has a printed amount, L is 0 and `LINES_MISMATCH` can fire against the subtotal or total.
  - Added Revisions rows only; the §6 table wording was not edited.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

### 2026-12-05 21:21 — Batch B follow-ups (no printed line amounts; SPEC §6 tables)
- **Model/session:** Claude Sonnet 5.5 (claude-sonnet-5-5), continued session
- **Prompt excerpt:** "If every line amount is null with not_printed (no printed amounts at all), the lines-vs-subtotal check is N/A: no LINES_MISMATCH. Add that variant." / "Update the SPEC §6 tables to match Rev-30 and Rev-31."
- **What you produced:** `tallyproof/validate/arithmetic.py`; `tests/builders.py` (`no_printed_amounts`), `tests/validate/test_arithmetic.py`; `docs/SPEC.md` (§6.1, §6.3, §6.4 wording; §13 Rev-32); `docs/TRACEABILITY.md`. Tests: 442 before; failing run 4 failed / 442 passed; 446 passed after.
- **Uncertainties / assumptions you made:**
  - Also edited the two §6.1 sentences (L definition; use of `info`), which are outside the tables.
  - AC-24 and AC-26 wording not edited.
- **Verification:** TODO (human)
- **Corrections:** TODO (human)
