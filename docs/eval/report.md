# TallyProof evaluation report

## 1. How to read this

- The golden set is 10 receipts, and HIGH covers vendor, date and total only, not line items.
- Figures come from cached model responses; no model was called.
- "95% lower bound" is the lower end of the Wilson interval: with this few receipts, the true rate may be that low.

## 2. Per-band precision on key values

A receipt counts as right only if vendor, date and total are all right.

| Band | Golden receipts (n) | Key values right |
|---|---|---|
| HIGH | 4 | 4/4 (100 %), 95% lower bound 51.0 % |
| MEDIUM | 6 | 6/6 (100 %), 95% lower bound 61.0 % |
| LOW | 0 | 0/0 (not measured) |
| FAILED | 0 | 0/0 (not measured) |

HIGH is measured on n = 4 golden receipts; treat it as an early signal, not a rate.

## 3. Per-field accuracy

n is the number of golden receipts compared. Currency is compared only where the label has one. A FAILED receipt counts as wrong unless the label is empty.

| Field | n | Right |
|---|---|---|
| vendor | 10 | 10/10 (100 %), 95% lower bound 72.2 % |
| date | 10 | 10/10 (100 %), 95% lower bound 72.2 % |
| currency | 7 | 7/7 (100 %), 95% lower bound 64.6 % |
| subtotal | 10 | 7/10 (70 %), 95% lower bound 39.7 % |
| tax | 10 | 9/10 (90 %), 95% lower bound 59.6 % |
| total | 10 | 10/10 (100 %), 95% lower bound 72.2 % |
| line_items | 10 | 8/10 (80 %), 95% lower bound 49.0 % |

## 4. HIGH rows outside the golden set

11 HIGH rows have no golden label, so nothing here says whether they are right.

- X51005230605.jpg: not measured
- X51005230616.jpg: not measured
- X51005361912.jpg: not measured
- X51005433548.jpg: not measured
- X51005442322.jpg: not measured
- X51005442334.jpg: not measured
- X51005444044.jpg: not measured
- X51005444046.jpg: not measured
- X51005447842.jpg: not measured
- X51005447859.jpg: not measured
- X51005568866.jpg: not measured

## 5. Planted errors

Each error is planted in a golden receipt's extraction; the OCR lines are unchanged. P1–P5 change the primary read only. P6 changes the second read in the same way, as if both had misread the same digit. An error applies only to receipts that are MEDIUM or HIGH beforehand. Detected: the band becomes LOW or FAILED. Flagged: a finding appears that was not there before.

| Mutation | What changes | Applicable | Detected | Flagged | Not applicable |
|---|---|---|---|---|---|
| P1 | one digit of the total changed | 10 | 10 | 10 | 0 |
| P2 | subtotal and total swapped | 3 | 3 | 3 | 7 |
| P3 | a line item removed | 7 | 7 | 7 | 3 |
| P4 | total multiplied by 10 | 10 | 10 | 10 | 0 |
| P5 | tax raised by 0.10 | 8 | 7 | 8 | 2 |
| P6 | same digit of the total changed in both reads | 10 | 10 | 10 | 0 |

## 6. Do bands separate right from wrong?

15 receipts are HIGH on the cache. Each error of section 5 that applies is planted in each of them, and the band of the changed copy is counted.

| Mutation | Changes the total | Applicable | Stay HIGH | To MEDIUM | To LOW | To FAILED | Dropped from HIGH |
|---|---|---|---|---|---|---|---|
| P1 | yes | 15 | 0 | 0 | 15 | 0 | 15/15 (100 %), 95% lower bound 79.6 % |
| P2 | yes | 4 | 0 | 0 | 4 | 0 | 4/4 (100 %), 95% lower bound 51.0 % |
| P3 | no | 10 | 0 | 0 | 10 | 0 | 10/10 (100 %), 95% lower bound 72.2 % |
| P4 | yes | 15 | 0 | 0 | 15 | 0 | 15/15 (100 %), 95% lower bound 79.6 % |
| P5 | no | 12 | 0 | 1 | 11 | 0 | 12/12 (100 %), 95% lower bound 75.8 % |
| P6 | yes | 15 | 0 | 0 | 15 | 0 | 15/15 (100 %), 95% lower bound 79.6 % |

- Total changed in the primary read only (P1, P2, P4): 34/34 (100 %), 95% lower bound 89.8 % dropped from HIGH.
- Same wrong total in both reads (P6): 15/15 (100 %), 95% lower bound 79.6 % dropped from HIGH; 0 stay HIGH. Only grounding and arithmetic can catch this.
- Mutations that leave the total as it was (P3, P5): 22/22 (100 %), 95% lower bound 85.1 % dropped from HIGH. HIGH does not claim that line items are right.
- The golden set has no wrong key values, so it cannot by itself show HIGH is more reliable than MEDIUM.

What this does not show:

- No planted error changes the vendor or date.
- In P1, P2, P4 the second read is left unchanged, so the new total disagrees with it by construction.
- P6 is one shared error only: one digit of the total, with the OCR still right. A misread that the OCR makes too is not simulated.
- 11 of these 15 receipts have no golden label, so their original values are assumed, not checked.

## 7. Naive baseline and false flags

- Clean golden receipts (vendor, date and total read correctly): 10 of 10.
- The naive check (line amounts = subtotal) would flag 6 of 10.
- TallyProof puts 0 of 10 in LOW or FAILED (false flags).
- TallyProof sends 6 of 10 to review (MEDIUM or worse).

## 8. Synthetic blank and noise images

- blank.png: not measured (no cached response)
- noise.png: not measured (no cached response)

## 9. Disclosure

Parsing and grounding rules were changed (Rev-52, Rev-55–58, Rev-60, Rev-62–64) after inspecting results on these same 45 images, including the 10 golden receipts. These figures are not a blind test; a fresh labelled set is needed for an unbiased estimate.
