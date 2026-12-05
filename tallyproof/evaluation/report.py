"""`tallyproof eval`: run the pipeline over the golden and synthetic images and write report.md.

A live run writes its report into its own run folder, never into the committed report folder.

REQ-42, REQ-45–REQ-49; SPEC §9. Every number in the report is computed here from the results.
Without `live`, only the cache is used, and the report has no time stamps, so two runs give the
same bytes.
"""

import shutil
import tempfile
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from math import sqrt
from pathlib import Path

from tallyproof import config
from tallyproof.evaluation.baseline import naive_check_flags
from tallyproof.evaluation.golden import (
    FIELDS,
    GoldenDoc,
    GoldenError,
    key_values_right,
    load_golden_set,
    score,
)
from tallyproof.evaluation.planted import CHANGES_TOTAL, MUTATIONS, SHARED_MISREAD, spread, tally
from tallyproof.ingest import list_documents
from tallyproof.models import Band
from tallyproof.output import DocumentResult
from tallyproof.pipeline import run_pipeline
from tallyproof.validate.agreement import parsed_date
from tallyproof.validate.findings import amount
from tallyproof.validate.plausibility import currency_code

_NO_RECORD = "no cached response"
_BAND_ORDER = (Band.HIGH, Band.MEDIUM, Band.LOW, Band.FAILED)


def wilson_lower_bound(successes: int, n: int) -> float:
    """Lower end of the 95 % Wilson score interval for a proportion (0.0 when n is 0)."""
    if n == 0:
        return 0.0
    z2 = config.WILSON_Z**2
    p = successes / n
    centre = p + z2 / (2 * n)
    spread = config.WILSON_Z * sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, (centre - spread) / (1 + z2 / n))


def format_ratio(successes: int, n: int) -> str:
    """"k/n (p %), 95% lower bound x %"; the only way a precision or accuracy figure is printed."""
    if n == 0:
        return "0/0 (not measured)"
    percent = f"{100 * successes / n:.1f}".removesuffix(".0")
    return f"{successes}/{n} ({percent} %), 95% lower bound {100 * wilson_lower_bound(successes, n):.1f} %"


def band_precision(pairs: list[tuple[Band, bool]]) -> dict[Band, tuple[int, int]]:
    """Band → (documents with the key values right, documents in the band)."""
    return {
        band: (sum(right for b, right in pairs if b == band), sum(b == band for b, _ in pairs))
        for band in Band
    }


def field_accuracy(scores: list[dict]) -> dict[str, tuple[int, int]]:
    """Field → (right, compared)."""
    result = {}
    for name in FIELDS:
        compared = [s[name] for s in scores if s[name] is not None]
        result[name] = (sum(compared), len(compared))
    return result


@dataclass(frozen=True)
class Measured:
    """What the report is computed from."""

    golden: list[tuple[GoldenDoc, DocumentResult]]
    samples: list[DocumentResult]  # every sample document, from the cache
    synthetic: list[DocumentResult]
    live_run: str | None = None  # where a `--live` run put its responses


def _extraction_scores(doc: GoldenDoc, result: DocumentResult) -> dict:
    """Scores of what was extracted, even if the band is FAILED and the values are withheld."""
    return score(doc, replace(result, band=Band.MEDIUM))


def _values_empty(result: DocumentResult) -> bool:
    if result.band == Band.FAILED:
        return True
    primary = result.evidence.primary
    return (
        primary.vendor.text is None
        and parsed_date(primary.date) is None
        and currency_code(primary.currency) is None
        and all(
            amount(getattr(primary, name)) is None
            for name in ("subtotal", "discount", "service_charge", "tax", "rounding", "total")
        )
    )


def _table(header: tuple[str, ...], rows: list[tuple]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows]
    return lines


def _how_to_read(m: Measured) -> list[str]:
    source = (
        f"Golden and synthetic figures come from a live run; its responses are in `{m.live_run}/`."
        if m.live_run
        else "Figures come from cached model responses; no model was called."
    )
    return [
        "## 1. How to read this",
        "",
        f"- The golden set is {len(m.golden)} receipts, and HIGH covers vendor, date and total only, "
        "not line items.",
        f"- {source}",
        "- \"95% lower bound\" is the lower end of the Wilson interval: with this few receipts, the true "
        "rate may be that low.",
    ]


def _bands(m: Measured) -> list[str]:
    pairs = [(result.band, key_values_right(score(doc, result))) for doc, result in m.golden]
    precision = band_precision(pairs)
    rows = [(band.value, precision[band][1], format_ratio(*precision[band])) for band in _BAND_ORDER]
    return [
        "## 2. Per-band precision on key values",
        "",
        "A receipt counts as right only if vendor, date and total are all right.",
        "",
        *_table(("Band", "Golden receipts (n)", "Key values right"), rows),
        "",
        f"HIGH is measured on n = {precision[Band.HIGH][1]} golden receipts; treat it as an early signal, "
        "not a rate.",
    ]


def _fields(m: Measured) -> list[str]:
    accuracy = field_accuracy([score(doc, result) for doc, result in m.golden])
    rows = [(name, accuracy[name][1], format_ratio(*accuracy[name])) for name in FIELDS]
    return [
        "## 3. Per-field accuracy",
        "",
        "n is the number of golden receipts compared. Currency is compared only where the label has one. "
        "A FAILED receipt counts as wrong unless the label is empty.",
        "",
        *_table(("Field", "n", "Right"), rows),
    ]


def _outside(m: Measured) -> list[str]:
    labelled = {doc.file for doc, _ in m.golden}
    outside = sorted(r.rel_path for r in m.samples if r.band == Band.HIGH and r.rel_path not in labelled)
    listed = [f"- {name}: not measured" for name in outside] or ["None."]
    return [
        "## 4. HIGH rows outside the golden set",
        "",
        f"{len(outside)} HIGH rows have no golden label, so nothing here says whether they are right.",
        "",
        *listed,
    ]


def _planted(m: Measured) -> list[str]:
    counts = tally([result.evidence for _, result in m.golden if result.evidence is not None])
    unusable = len(m.golden) - sum(result.evidence is not None for _, result in m.golden)
    rows = [
        (name, MUTATIONS[name][0], c.applicable, c.detected, c.flagged, c.not_applicable + unusable)
        for name, c in counts.items()
    ]
    return [
        "## 5. Planted errors",
        "",
        "Each error is planted in a golden receipt's extraction; the OCR lines are unchanged. P1–P5 change "
        f"the primary read only. {SHARED_MISREAD} changes the second read in the same way, as if both had "
        "misread the same digit. "
        "An error applies only to receipts that are MEDIUM or HIGH beforehand. Detected: the band becomes LOW or "
        "FAILED. Flagged: a finding appears that was not there before.",
        "",
        *_table(("Mutation", "What changes", "Applicable", "Detected", "Flagged", "Not applicable"), rows),
    ]


def _separation(m: Measured) -> list[str]:
    high = [r for r in m.samples if r.band == Band.HIGH and r.evidence is not None]
    labelled = {doc.file for doc, _ in m.golden}
    unlabelled = sum(r.rel_path not in labelled for r in high)
    counts = spread([r.evidence for r in high])
    rows = []
    for name, bands in counts.items():
        applicable = sum(bands.values())
        rows.append(
            (
                name,
                "yes" if name in (*CHANGES_TOTAL, SHARED_MISREAD) else "no",
                applicable,
                bands[Band.HIGH],
                bands[Band.MEDIUM],
                bands[Band.LOW],
                bands[Band.FAILED],
                format_ratio(applicable - bands[Band.HIGH], applicable),
            )
        )

    def dropped(names) -> str:
        applicable = sum(sum(counts[name].values()) for name in names)
        stayed = sum(counts[name][Band.HIGH] for name in names)
        return format_ratio(applicable - stayed, applicable)

    others = [name for name in MUTATIONS if name not in (*CHANGES_TOTAL, SHARED_MISREAD)]
    wrong = sum(
        not key_values_right(_extraction_scores(doc, result))
        for doc, result in m.golden
        if result.evidence is not None and result.evidence.primary is not None
    )
    if wrong:
        golden_line = f"The golden set has {wrong} receipt{'' if wrong == 1 else 's'} with a wrong key value."
    else:
        golden_line = (
            "The golden set has no wrong key values, so it cannot by itself show HIGH is more reliable "
            "than MEDIUM."
        )
    header = (
        "Mutation", "Changes the total", "Applicable", "Stay HIGH", "To MEDIUM", "To LOW", "To FAILED",
        "Dropped from HIGH",
    )
    return [
        "## 6. Do bands separate right from wrong?",
        "",
        f"{len(high)} receipts are HIGH on the cache. Each error of section 5 that applies is planted in each "
        "of them, and the band of the changed copy is counted.",
        "",
        *_table(header, rows),
        "",
        f"- Total changed in the primary read only ({', '.join(CHANGES_TOTAL)}): {dropped(CHANGES_TOTAL)} "
        "dropped from HIGH.",
        f"- Same wrong total in both reads ({SHARED_MISREAD}): {dropped([SHARED_MISREAD])} dropped from HIGH; "
        f"{counts[SHARED_MISREAD][Band.HIGH]} stay HIGH. Only grounding and arithmetic can catch this.",
        f"- Mutations that leave the total as it was ({', '.join(others)}): {dropped(others)} dropped from HIGH. "
        "HIGH does not claim that line items are right.",
        f"- {golden_line}",
        "",
        "What this does not show:",
        "",
        "- No planted error changes the vendor or date.",
        f"- In {', '.join(CHANGES_TOTAL)} the second read is left unchanged, so the new total disagrees with it "
        "by construction.",
        f"- {SHARED_MISREAD} is one shared error only: one digit of the total, with the OCR still right. A "
        "misread that the OCR makes too is not simulated.",
        f"- {unlabelled} of these {len(high)} receipts have no golden label, so their original values are "
        "assumed, not checked.",
    ]


def _baseline(m: Measured) -> list[str]:
    clean = [
        result for doc, result in m.golden
        if result.evidence is not None and result.evidence.primary is not None
        and key_values_right(_extraction_scores(doc, result))
    ]
    naive = sum(naive_check_flags(result.evidence.primary) for result in clean)
    ours = sum(result.band in (Band.LOW, Band.FAILED) for result in clean)
    review = sum(result.band != Band.HIGH for result in clean)
    return [
        "## 7. Naive baseline and false flags",
        "",
        f"- Clean golden receipts (vendor, date and total read correctly): {len(clean)} of {len(m.golden)}.",
        f"- The naive check (line amounts = subtotal) would flag {naive} of {len(clean)}.",
        f"- TallyProof puts {ours} of {len(clean)} in LOW or FAILED (false flags).",
        f"- TallyProof sends {review} of {len(clean)} to review (MEDIUM or worse).",
    ]


def _synthetic(m: Measured) -> list[str]:
    lines = ["## 8. Synthetic blank and noise images", ""]
    for result in m.synthetic:
        if any(_NO_RECORD in finding.message for finding in result.findings):
            lines.append(f"- {result.rel_path}: not measured ({_NO_RECORD})")
            continue
        values = "every value cell empty" if _values_empty(result) else "VALUES PRESENT"
        lines.append(f"- {result.rel_path}: {result.band.value}, {values}")
    return lines


def _disclosure(m: Measured) -> list[str]:
    return [
        "## 9. Disclosure",
        "",
        "Parsing and grounding rules were changed (Rev-52, Rev-55–58, Rev-60, Rev-62–64) after inspecting "
        f"results on these same {len(m.samples)} images, including the {len(m.golden)} golden receipts. These "
        "figures are not a blind test; a fresh labelled set is needed for an unbiased estimate.",
    ]


def render(measured: Measured) -> str:
    sections = (
        _how_to_read, _bands, _fields, _outside, _planted, _separation, _baseline, _synthetic, _disclosure,
    )
    blocks = ["# TallyProof evaluation report"] + ["\n".join(part(measured)) for part in sections]
    return "\n\n".join(blocks) + "\n"


def _live(golden: list[GoldenDoc], run_dir: Path) -> tuple[list[DocumentResult], list[DocumentResult]]:
    """Read every golden and synthetic image again into an empty cache of this run (REQ-46)."""
    cache_dir = run_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=False)  # never reuse another run's responses
    with tempfile.TemporaryDirectory(prefix="tallyproof-eval-", ignore_cleanup_errors=True) as folder:
        for doc in golden:
            shutil.copyfile(config.SAMPLES_DIR / doc.file, Path(folder) / doc.file)
        results = run_pipeline(Path(folder), offline=False, cache_dir=cache_dir)
    return results, run_pipeline(config.SYNTHETIC_DIR, offline=False, cache_dir=cache_dir)


def evaluate(out_dir: Path | None, *, live: bool, now: datetime | None = None) -> Path:
    """Write report.md and return its path: into `out_dir`, or with `live` into the run folder
    under `EVAL_LIVE_DIR`, where `out_dir` is not used (Rev-74).

    Raises GoldenError for an invalid golden file or one without a sample image.
    """
    golden = load_golden_set(config.GOLDEN_DIR)
    present = {document.rel_path for document in list_documents(config.SAMPLES_DIR)}
    for doc in golden:
        if doc.file not in present:
            raise GoldenError(f"{doc.file}: no such image in {config.SAMPLES_DIR}")
    if not live:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)

    samples = run_pipeline(config.SAMPLES_DIR, offline=True, cache_dir=config.CACHE_DIR)
    live_run = None
    if live:
        run_dir = config.EVAL_LIVE_DIR / f"live-{(now or datetime.now(UTC)):%Y%m%dT%H%M%SZ}"  # ignored by git
        read, synthetic = _live(golden, run_dir)
        out_dir = run_dir
        cache_dir = run_dir / "cache"
        inside = cache_dir.is_relative_to(config.PROJECT_ROOT)
        live_run = (cache_dir.relative_to(config.PROJECT_ROOT) if inside else cache_dir).as_posix()
    else:
        read, synthetic = samples, run_pipeline(config.SYNTHETIC_DIR, offline=True, cache_dir=config.CACHE_DIR)
    by_name = {result.rel_path: result for result in read}
    measured = Measured(
        golden=[(doc, by_name[doc.file]) for doc in golden],
        samples=samples,
        synthetic=synthetic,
        live_run=live_run,
    )
    path = out_dir / "report.md"
    path.write_text(render(measured), encoding="utf-8", newline="\n")
    return path
