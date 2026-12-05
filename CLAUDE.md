# TallyProof: rules for every Claude Code session

## What this project is
A command-line tool that extracts vendor, date, line items, subtotal, tax, total and currency from receipt and invoice images, validates its own output, assigns an evidence-based confidence band to each document, and writes a review CSV for finance reviewers.
- Product need: `docs/PRODUCT_BRIEF.md`
- Architecture and design decisions: `docs/DESIGN.md`
- **Source of truth for behaviour: `docs/SPEC.md`**
- Plan: `docs/TASKS.md` · Mapping: `docs/TRACEABILITY.md`

## How we work (spec first, test first)
1. **No behaviour without a spec id.** Every function serves a REQ/AC in `docs/SPEC.md`. Do not add fields, checks, CSV columns, CLI options or dependencies that SPEC does not describe. If SPEC is missing something or is wrong, **stop and propose the exact text for SPEC §Revisions**. Do not edit SPEC.md unless I ask.
2. **Tests before code** for every task marked test-first in TASKS.md: write the tests, run them, show me the failing output, then implement, then show the passing output. Name the AC id in each test (docstring or `# AC-xx`).
3. **Never weaken, delete, skip or xfail a test to make it pass.** If you think a test is wrong, say so separately with the reason, and wait.
4. **Only the current batch.** Do only the tasks I name, and touch only the files those tasks list.
5. **Traceability:** when you add code or tests for a REQ, update that REQ's Implementation and Tests cells in `docs/TRACEABILITY.md`. Fill the Result column only from an actual `uv run pytest` run, pasted verbatim.
6. When unsure, ask. Keep answers brief and factual, without self-praise.

## Domain rules (non-negotiable)
- **Money is `decimal.Decimal`, never `float`.** Model output amounts are strings; parse them only with `tallyproof/money.py`.
- **Never invent values.** If a value isn't clearly printed, it is `null` with a reason. Never compute a missing value and present it as extracted.
- **Models read; code judges.** Only `tallyproof/extractors/` talks to models. Validation and confidence are pure, deterministic functions with no I/O. A model's self-reported confidence is never used.
- **Tests never call the network or the `claude` CLI.** Use cached responses and fixtures. Live checks are marked `@pytest.mark.live` and skipped by default.
- Every model response is cached in `cache/`; a cached image is never re-read; `--offline` must reproduce all outputs from the cache alone.
- The `claude-code` backend runs `claude -p` as a subprocess with `TALLYPROOF_EXTRACTION_SUBPROCESS=1`, only the Read tool, model `sonnet`. Usage is limited: keep these calls to a minimum (parallelism 2).
- Prompts live in `tallyproof/prompts/` and are versioned. Changing one means bumping its version.
- Model ids, thresholds and tolerances live in `tallyproof/config.py` only.
- Logs go to stderr. Keys come only from the environment (`GEMINI_API_KEY`, optional `ANTHROPIC_API_KEY`). `.env` is gitignored. **This repository is public**: never commit keys or private data.

## Commands
- Install: `uv sync`
- Tests: `uv run pytest` (live: `uv run pytest -m live`)
- Run: `uv run tallyproof run samples/receipts --out out/` · from cache only: add `--offline`
- Evaluate: `uv run tallyproof eval` (cached) · `uv run tallyproof eval --live`
- Environment: Windows 11, PowerShell. Use `pathlib`; never hard-code path separators.

## Definition of done for a batch
Tests written first and shown failing; implementation; full `uv run pytest` passes (output shown); TRACEABILITY cells updated; AI log entry appended; list of changed files. I run the tests myself and commit.

## AI usage log (applies to every session)
Prompts and final replies are also logged automatically by `.claude/hooks/log_interaction.py`. Do not edit `docs/ai/INTERACTIONS.md` or `transcripts/`.

After completing each task I give you, append ONE entry to `docs/ai/AI_LOG_RAW.md` in this format:

### <YYYY-MM-DD HH:MM> — <batch/task id or short title>
- **Model/session:** <model name>, <new or continued session>
- **Prompt excerpt:** <1–3 key lines of my request, quoted exactly; do not paraphrase>
- **What you produced:** <files created/changed and a 2–4 line factual summary, including test counts before/after>
- **Uncertainties / assumptions you made:** <list, or "none">
- **Verification:** TODO (human)
- **Corrections:** TODO (human)

Rules:
- Be factual and brief. Do not evaluate your own work, claim it is correct, or invent problems.
- Never edit or delete earlier entries.
- Never fill in the Verification or Corrections fields; those are written by me.
