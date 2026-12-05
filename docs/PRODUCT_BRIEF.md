# TallyProof: product brief

## The problem
Our finance operations team receives receipts and invoices as images: flatbed scans, phone photos, faded thermal slips, receipts scanned in the middle of an A4 page, some with handwritten notes or stamps on them. Today someone keys every document into a spreadsheet by hand: vendor, date, line items, subtotal, tax, total, currency. It's slow, and the errors that slip through (a misread digit, a total copied into the subtotal column, the same receipt submitted twice) are only caught later in reconciliation, if at all.

We don't need a tool that is always right. We need one that **knows when it might be wrong and says so**, so people spend their time only on the documents that need it.

## Who uses it
- **Finance reviewers.** They open one spreadsheet per batch, sort it, and check only the flagged rows. They are not engineers: every flag must say in plain words what is wrong ("line items add up to 45.00 but the total says 46.00").
- **The engineer who runs batches.** They run one command over a folder and need the run to be repeatable and auditable.

## What it must do
1. Take a folder of receipt/invoice images and, for each document, extract: **vendor name, date, line items (description, quantity, unit price, amount), subtotal, tax, total, currency**.
2. **Validate its own output** with deterministic checks: do line items add up to the subtotal? Do subtotal and tax add up to the total? Is the currency plausible for the document? Is the date real?
3. Give every document a **confidence band** whose meaning is defined and measured, and clearly flag documents that failed validation, were ambiguous, or could not be read.
4. Write a **CSV a reviewer can open, sort by confidence, and work through from the top**, plus a line-items CSV.
5. **Never invent values.** If something can't be read, the cell is empty and the row says why. A document that can't be processed at all still gets a row, marked as failed, at the top of the queue.
6. Detect exact duplicate documents.

## What good looks like
- When a document is marked HIGH confidence, its key values are right. We measure this against a hand-checked set of receipts and report it per band.
- Planted errors (a changed digit, a swapped subtotal and total, a dropped line item, a blank or noise image) are caught.
- Clean receipts are not drowned in false flags.
- Anyone can re-run the batch from saved model responses and get the identical spreadsheet, without accounts or keys.

## What the sample data looks like
The sample set (`samples/receipts/`) is 45 real receipts from Malaysian retailers and restaurants, 2017–2019, priced in Malaysian Ringgit (RM/MYR). They include prices that already include 6% GST, zero-rated items mixed with taxed ones, 0% GST periods, 5-sen rounding adjustments, 10% service charges, member discounts as negative lines, weighed items with fractional quantities, a credit note, a parking ticket with no line items, and an exact duplicate.

## Out of scope for the first version
A review web UI (the CSV is the interface; a static HTML view of flagged rows is a nice-to-have), multi-page PDFs, currency conversion, accounting-system integration, and training custom models.

## Constraints
- Runs on a developer laptop (Windows) with Python. No paid API credits for now: model access is through the Claude Code CLI on the engineer's plan and the Gemini API free tier. A paid Anthropic API backend is the planned production path.
- The sample images are public. No private documents go through free-tier services.
- Ship a focused MVP: finish the core end to end before any extras, and keep a cut list.
