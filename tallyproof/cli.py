"""Command-line entry point `tallyproof` (SPEC §10).

`run` writes both CSVs and `eval` writes report.md: stdout gets one line, everything else goes
to stderr. Exit codes: 0 written, 1 fatal (for `eval` also an invalid golden file), 2 usage
(argparse).
"""

import argparse
import logging
import sys
from collections import Counter
from pathlib import Path

from tallyproof.models import Band

log = logging.getLogger("tallyproof")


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
    where = ev.add_mutually_exclusive_group()  # a live report stays in its run folder (Rev-74)
    where.add_argument(
        "--live", action="store_true", help="re-read golden images with the live models; report goes to the run folder"
    )
    where.add_argument("--out", type=Path, metavar="OUT_DIR", help="report folder (default: docs/eval)")
    return parser


def _run(input_dir: Path, out_dir: Path, offline: bool) -> int:
    # Imported here so that `--help` stays quick.
    from tallyproof.output import write_csvs
    from tallyproof.pipeline import run_pipeline

    if not input_dir.is_dir():
        log.error("error: input folder not found: %s", input_dir)
        return 1
    try:  # fail before any document is processed
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        log.error("error: cannot write to %s (%s)", out_dir, type(exc).__name__)
        return 1
    try:
        results = run_pipeline(input_dir, offline=offline)
    except OSError as exc:
        log.error("error: cannot read %s (%s)", input_dir, type(exc).__name__)
        return 1
    try:
        receipts, lines = write_csvs(results, out_dir)
    except OSError as exc:  # e.g. the CSV is open in a spreadsheet
        log.error("error: cannot write to %s (%s)", out_dir, type(exc).__name__)
        return 1
    counts = Counter(result.band for result in results)
    bands = ", ".join(f"{band.value} {counts[band]}" for band in Band)
    print(f"{len(results)} documents: {bands}. Wrote {receipts.as_posix()} and {lines.as_posix()}")
    return 0


def _eval(out_dir: Path | None, live: bool) -> int:
    from tallyproof import config
    from tallyproof.evaluation.golden import GoldenError
    from tallyproof.evaluation.report import evaluate

    if out_dir is None and not live:
        out_dir = config.EVAL_REPORT_DIR
    try:
        report = evaluate(out_dir, live=live)
    except GoldenError as exc:
        log.error("error: invalid golden file: %s", exc)
        return 1
    except OSError as exc:  # missing sample folder, unwritable output
        log.error("error: evaluation failed (%s: %s)", type(exc).__name__, exc)
        return 1
    print(f"Wrote {report.as_posix()}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(message)s"))
    previous = (log.level, log.propagate)
    log.addHandler(handler)
    log.setLevel(logging.INFO)
    log.propagate = False
    try:
        if args.command == "eval":
            return _eval(args.out, args.live)
        return _run(args.input_dir, args.out, args.offline)
    finally:
        log.removeHandler(handler)
        log.setLevel(previous[0])
        log.propagate = previous[1]


if __name__ == "__main__":
    sys.exit(main())
