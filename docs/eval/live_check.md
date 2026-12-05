# Live check

A one-off comparison of a live run with the committed cache. `eval --live` started 2026-12-05 18:34 UTC. Its responses are not committed, so these figures cannot be reproduced from the repository; `report.md` is the reproducible report.

## Models

| Backend | Requested | Served | Prompt | Live records |
|---|---|---|---|---|
| claude-code | sonnet | claude-sonnet-5 | primary-v2 | 12 |
| gemini | gemini-3.5-flash-lite | gemini-3.5-flash-lite | second-v2 | 12 |

## Calls made

| Step | `claude -p` | failed | Gemini | failed |
|---|---|---|---|---|
| `run eval/synthetic` | 2 | 0 | 2 | 2 |
| `eval --live` | 12 | 0 | 12 | 0 |
| Total | 14 | 0 | 14 | 2 |

## Golden receipts: cached vs live (n = 10)

Values are compared as written to the CSV, character for character.

- Same band: 9/10
- Same vendor: 9/10
- Same date: 10/10
- Same total: 10/10
- Same vendor, date and total together: 9/10

| Receipt | Differs in | Cached | Live |
|---|---|---|---|
| X51005230657.jpg | band | MEDIUM | LOW |
| X51005568855.jpg | vendor | `POPULAR BOOK` | `POPULAR BOOK CO. (M) SDN BHD` |

## Planted error P3: a line item removed

The target is detection on 100% of the receipts it applies to. The regression test asserts it on the committed cache; the live reads do not reach it.

| Reads | Detected / applicable | Not detected |
|---|---|---|
| Committed cache | 7/7 | none |
| Live run | 5/6 | X51005365187.jpg (stays MEDIUM) |

## Planted error P6: same digit of the total changed in both reads

P6 has no target: it is reported, not asserted.

| Reads | Detected / applicable | Not detected |
|---|---|---|
| Committed cache | 10/10 | none |
| Live run | 8/9 | X51005365187.jpg (stays MEDIUM) |

## Synthetic images

| Image | Live run | Committed cache |
|---|---|---|
| blank.png | FAILED, every value cell empty | FAILED, every value cell empty |
| noise.png | FAILED, every value cell empty | FAILED, every value cell empty |

## Gemini timeout

In `run eval/synthetic`, 2 of 2 Gemini calls timed out (after 60.2 s and 60.3 s; limit 60 s). The step was not rerun, so the committed cache holds 0 second reads for the synthetic images.
