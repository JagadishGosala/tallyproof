"""receipts.csv and line_items.csv (REQ-31, REQ-36–REQ-40; SPEC §8).

A value cell holds only what the primary printed and code could parse; unknown is empty, never 0.
Text cells that a spreadsheet would read as a formula get a leading apostrophe; amount, quantity
and date cells are produced by code and are left as they are.
"""

import csv
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from tallyproof.dates import Ambiguous, parse_date
from tallyproof.models import Band, Evidence, Field, Finding, LineItem, PrimaryExtraction, Quality, Severity
from tallyproof.money import ParseError, format_amount, parse_amount, parse_quantity
from tallyproof.validate.agreement import parsed_date
from tallyproof.validate.grounding import is_grounded
from tallyproof.validate.plausibility import currency_code

_AMOUNT_COLUMNS = ("subtotal", "discount", "service_charge", "tax", "rounding", "total")
_BRIEF_FIELDS = ("vendor", "date", "currency", "subtotal", "tax", "total")

RECEIPT_COLUMNS = (
    "review_priority", "band", "review_reasons", "file", "vendor", "date", "currency", *_AMOUNT_COLUMNS,
    "line_item_count", "missing_values", "finding_count", "finding_codes", "duplicate_of", "date_printed",
    "currency_printed", "ocr_lines", "content_size", "sharpness", "contrast", "sha256", "primary_source",
    "second_source",
)
LINE_COLUMNS = (
    "review_priority", "band", "file", "line_no", "description", "quantity", "unit_price", "amount", "grounded", "sha256",
)
# Columns holding text that comes from a document, a file name or a service.
_TEXT_COLUMNS = frozenset(
    {
        "review_reasons", "file", "vendor", "description", "missing_values", "duplicate_of", "date_printed",
        "currency_printed", "primary_source", "second_source",
    }
)
_FORMULA_STARTS = ("=", "+", "@", "-")

# Also the `review_priority` cell, so a plain ascending sort puts the work first (§8.3, Rev-73).
_REVIEW_PRIORITY = {Band.FAILED: 1, Band.LOW: 2, Band.MEDIUM: 3, Band.HIGH: 4}
_SEVERITY_RANK = {Severity.FAIL: 0, Severity.HARD: 1, Severity.SOFT: 2, Severity.INFO: 3}
_NULL_REASONS = {"not_printed": "not printed", "illegible": "illegible", "partly_legible": "partly legible"}


@dataclass(frozen=True)
class DocumentResult:
    """Everything the two CSV files say about one input document."""

    rel_path: str
    sha256: str
    band: Band
    findings: list[Finding]
    evidence: Evidence | None = None  # None when the file never reached extraction
    duplicate_of: str | None = None
    quality: Quality | None = None
    primary_source: str = ""
    second_source: str = ""


def _amount_cell(value: Field, parser=parse_amount) -> str:
    if value.text is None:
        return ""
    try:
        return format_amount(parser(value.text))
    except ParseError:
        return ""


def _value_cells(primary: PrimaryExtraction) -> dict[str, str]:
    day = parsed_date(primary.date)
    cells = {
        "vendor": primary.vendor.text or "",
        "date": day.isoformat() if day else "",
        "currency": currency_code(primary.currency) or "",
    }
    cells.update({name: _amount_cell(getattr(primary, name)) for name in _AMOUNT_COLUMNS})
    return cells


def _why_empty(name: str, value: Field) -> str:
    if value.text is None:
        return _NULL_REASONS[value.null_reason]
    if name == "currency":
        return f"currency marker not recognised ('{value.text}')"
    if name == "date":
        kind = "ambiguous date order" if isinstance(parse_date(value.text), Ambiguous) else "invalid date"
        return f"{kind} ('{value.text}')"
    return f"could not be parsed ('{value.text}')"


def _sorted_findings(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: _SEVERITY_RANK[f.severity])  # stable within a severity


def _receipt_row(result: DocumentResult) -> dict[str, str]:
    row = dict.fromkeys(RECEIPT_COLUMNS, "")
    findings = _sorted_findings(result.findings)
    primary = result.evidence.primary if result.evidence else None
    row.update(
        review_priority=str(_REVIEW_PRIORITY[result.band]),
        band=result.band.value,
        review_reasons=" | ".join(f.message for f in findings),
        file=result.rel_path,
        finding_count=str(len(findings)),
        finding_codes=";".join(f.code for f in findings),
        duplicate_of=result.duplicate_of or "",
        sha256=result.sha256,
        primary_source=result.primary_source,
        second_source=result.second_source,
    )
    if result.quality:
        quality = result.quality
        row.update(
            content_size=f"{quality.content_width}x{quality.content_height}",
            sharpness=f"{quality.sharpness:.1f}",
            contrast=f"{quality.contrast:.1f}",
        )
    if primary is not None:
        row["ocr_lines"] = str(len(result.evidence.ocr_lines or []))
    if result.band == Band.FAILED or primary is None:
        row["missing_values"] = "; ".join(f"{name}: withheld (document failed)" for name in _BRIEF_FIELDS)
        return row
    row.update(_value_cells(primary))
    row.update(
        line_item_count=str(len(primary.line_items)),
        missing_values="; ".join(
            f"{name}: {_why_empty(name, getattr(primary, name))}" for name in _BRIEF_FIELDS if not row[name]
        ),
        date_printed=primary.date.text or "",
        currency_printed=primary.currency.text or "",
    )
    return row


def _grounded(evidence: Evidence, item: LineItem) -> str:
    if not evidence.ocr_available:
        return ""
    kinds = {"description": "text", "quantity": "number", "unit_price": "number", "amount": "number"}
    return (
        "yes"
        if all(
            is_grounded(evidence.ocr_lines, value, kind)
            for name, kind in kinds.items()
            if (value := getattr(item, name)).text is not None
        )
        else "no"
    )


def _line_rows(result: DocumentResult) -> list[dict[str, str]]:
    """No rows for FAILED documents or duplicates, so no line is counted twice (REQ-37)."""
    if result.band == Band.FAILED or result.duplicate_of or result.evidence is None:
        return []
    return [
        {
            "review_priority": str(_REVIEW_PRIORITY[result.band]),
            "band": result.band.value,
            "file": result.rel_path,
            "line_no": str(number),
            "description": item.description.text or "",
            "quantity": _amount_cell(item.quantity, parse_quantity),
            "unit_price": _amount_cell(item.unit_price),
            "amount": _amount_cell(item.amount),
            "grounded": _grounded(result.evidence, item),
            "sha256": result.sha256,
        }
        for number, item in enumerate(result.evidence.primary.line_items, start=1)
    ]


def _safe(column: str, value: str) -> str:
    return "'" + value if column in _TEXT_COLUMNS and value.startswith(_FORMULA_STARTS) else value


def _write(path: Path, columns: tuple[str, ...], rows: Iterable[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
        writer.writerow(columns)
        writer.writerows([_safe(column, row[column]) for column in columns] for row in rows)


def write_csvs(results: list[DocumentResult], out_dir: Path) -> tuple[Path, Path]:
    """Write both files (§8.3 order) and return their paths. Nothing depends on the time of the run."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ordered = sorted(results, key=lambda r: (_REVIEW_PRIORITY[r.band], -len(r.findings), r.rel_path))
    receipts, lines = out_dir / "receipts.csv", out_dir / "line_items.csv"
    _write(receipts, RECEIPT_COLUMNS, [_receipt_row(r) for r in ordered])
    _write(lines, LINE_COLUMNS, [row for r in ordered for row in _line_rows(r)])
    return receipts, lines
