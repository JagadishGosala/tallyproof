# TallyProof

Extracts structured data from receipt and invoice images, checks its own work, and tells you which documents need a human.

Status: in development. See `docs/PRODUCT_BRIEF.md`.

## Published results

The CSVs of the final sample run are committed as `results/receipts.csv` and `results/line_items.csv`. Run outputs under `out/` are not committed.

To publish after a run (PowerShell):

```powershell
uv run tallyproof run data/receipts --out out/ --offline
New-Item -ItemType Directory -Force results | Out-Null
Copy-Item out/receipts.csv, out/line_items.csv results/
```

To check them, run the first command again and compare with `Get-FileHash`: the files must be identical byte for byte.
