"""Command-line entry point `tallyproof` (SPEC §10).

Batch A provides the argument parser only (AC-40, help part). `run` is implemented in
task D2 and `eval` in task E3; until then they report that and exit 1.
"""

import argparse
import sys
from pathlib import Path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tallyproof",
        description="Extract receipt/invoice data from images, validate it, and write a review CSV.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="process a folder of images and write receipts.csv and line_items.csv")
    run.add_argument("input_dir", type=Path, metavar="INPUT_DIR", help="folder of receipt/invoice images")
    run.add_argument("--out", type=Path, required=True, metavar="OUT_DIR", help="folder for the CSV files")
    run.add_argument("--offline", action="store_true", help="use cached model responses only")

    ev = sub.add_parser("eval", help="evaluate against the golden set and synthetic images")
    ev.add_argument("--live", action="store_true", help="re-read golden images with the live models")
    ev.add_argument("--out", type=Path, default=Path("out") / "eval", metavar="OUT_DIR", help="report folder (default: out/eval)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    task = {"run": "D2", "eval": "E3"}[args.command]
    print(f"tallyproof {args.command}: not implemented yet (task {task})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
