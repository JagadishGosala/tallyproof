"""Golden files and scoring (REQ-43, REQ-45; SPEC §9.1, §9.2)."""

import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from difflib import SequenceMatcher
from pathlib import Path

from tallyproof import config
from tallyproof.models import Band
from tallyproof.money import ParseError, parse_amount, parse_quantity
from tallyproof.output import DocumentResult
from tallyproof.validate.agreement import parsed_date, vendor_match

FIELDS = ("vendor", "date", "currency", "subtotal", "tax", "total", "line_items")
KEY_FIELDS = ("vendor", "date", "total")
_KEYS = (
    "file", "labelled_by", "verified_by", "labelled_on", "vendor", "date", "currency", "subtotal", "tax",
    "total", "line_items", "notes",
)
_LINE_KEYS = ("description", "quantity", "unit_price", "amount")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_ISO_CURRENCY = re.compile(r"[A-Z]{3}")


class GoldenError(Exception):
    """A golden file that breaks §9.1; the message names the file and the field or key."""


@dataclass(frozen=True)
class GoldenLine:
    description: str | None
    quantity: Decimal | None
    unit_price: Decimal | None
    amount: Decimal | None


@dataclass(frozen=True)
class GoldenDoc:
    file: str
    labelled_by: str
    verified_by: str
    vendor: str | None
    date: str | None
    currency: str | None
    subtotal: Decimal | None
    tax: Decimal | None
    total: Decimal | None
    line_items: tuple[GoldenLine, ...]


class _Checker:
    def __init__(self, path: Path):
        self.path = path

    def fail(self, where: str, problem: str):
        raise GoldenError(f"{self.path.name}: {where}: {problem}")

    def keys(self, data: object, wanted: tuple[str, ...], where: str) -> dict:
        if not isinstance(data, dict):
            self.fail(where, "expected an object")
        for key in wanted:
            if key not in data:
                self.fail(f"{where}{key}", "missing key")
        for key in data:
            if key not in wanted:
                self.fail(f"{where}{key}", "unknown key")
        return data

    def text(self, value: object, where: str, *, optional: bool = False) -> str | None:
        if value is None and optional:
            return None
        if not isinstance(value, str) or (not value.strip() and not optional):
            self.fail(where, "expected a non-empty string")
        return value

    def number(self, value: object, where: str, parser=parse_amount) -> Decimal | None:
        if value is None:
            return None
        if not isinstance(value, str):
            self.fail(where, "amounts and quantities are strings, not numbers")
        try:
            return parser(value)
        except ParseError:
            self.fail(where, f"could not be parsed: {value!r}")

    def iso_date(self, value: object, where: str, *, optional: bool) -> str | None:
        if value is None and optional:
            return None
        if isinstance(value, str) and _ISO_DATE.fullmatch(value):
            try:
                date.fromisoformat(value)
                return value
            except ValueError:
                pass
        self.fail(where, f"not an ISO date: {value!r}")


def load_golden(path: Path) -> GoldenDoc:
    path = Path(path)
    check = _Checker(path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise GoldenError(f"{path.name}: not readable JSON ({type(exc).__name__})") from exc
    data = check.keys(raw, _KEYS, "")
    verified = check.text(data["verified_by"], "verified_by")
    if verified.strip() == "claude-draft":
        check.fail("verified_by", "a person must verify the labels")
    currency = data["currency"]
    if currency is not None and not (isinstance(currency, str) and _ISO_CURRENCY.fullmatch(currency)):
        check.fail("currency", f"not an ISO code: {currency!r}")
    check.iso_date(data["labelled_on"], "labelled_on", optional=False)
    check.text(data["notes"], "notes", optional=True)
    if not isinstance(data["line_items"], list):
        check.fail("line_items", "expected a list")
    lines = []
    for number, row in enumerate(data["line_items"], start=1):
        where = f"line_items[{number}]."
        row = check.keys(row, _LINE_KEYS, where)
        lines.append(
            GoldenLine(
                description=check.text(row["description"], f"{where}description", optional=True),
                quantity=check.number(row["quantity"], f"{where}quantity", parse_quantity),
                unit_price=check.number(row["unit_price"], f"{where}unit_price"),
                amount=check.number(row["amount"], f"{where}amount"),
            )
        )
    return GoldenDoc(
        file=check.text(data["file"], "file"),
        labelled_by=check.text(data["labelled_by"], "labelled_by"),
        verified_by=verified,
        vendor=check.text(data["vendor"], "vendor", optional=True),
        date=check.iso_date(data["date"], "date", optional=True),
        currency=currency,
        subtotal=check.number(data["subtotal"], "subtotal"),
        tax=check.number(data["tax"], "tax"),
        total=check.number(data["total"], "total"),
        line_items=tuple(lines),
    )


def load_golden_set(folder: Path) -> list[GoldenDoc]:
    """Every `*.json` in the folder, in name order. Any invalid file stops the load."""
    return [load_golden(path) for path in sorted(Path(folder).glob("*.json"))]


def currency_matches(golden: str | None, read: str | None) -> bool | None:
    """None when there is no golden currency (not compared; Rev-61).

    `read` is a printed marker or the currency cell. Only markers that map to the golden ISO code
    match: RM and MYR give MYR; anything else, including "$" or nothing, is a mismatch.
    """
    if golden is None:
        return None
    return config.CURRENCY_MARKERS.get((read or "").strip().upper()) == golden


def _parsed(value, parser=parse_amount) -> Decimal | None:
    if value is None or value.text is None:
        return None
    try:
        return parser(value.text)
    except ParseError:
        return None


def _vendor_right(golden: str | None, read: str | None) -> bool:
    if not golden or not read:
        return not golden and not read
    return vendor_match(golden, read)


def _description_right(golden: str | None, read: str | None) -> bool:
    if not golden or not read:
        return not golden and not read
    a, b = (" ".join(text.upper().split()) for text in (golden, read))
    return SequenceMatcher(None, a, b).ratio() >= config.GROUND_TEXT_MIN_RATIO


def _lines_right(golden: tuple[GoldenLine, ...], read: list) -> bool:
    if len(golden) != len(read):
        return False
    for expected, row in zip(golden, read):
        if _parsed(row.amount) != expected.amount:
            return False
        if expected.quantity is not None and _parsed(row.quantity, parse_quantity) != expected.quantity:
            return False
        if expected.unit_price is not None and _parsed(row.unit_price) != expected.unit_price:
            return False
        if not _description_right(expected.description, row.description.text):
            return False
    return True


def score(golden: GoldenDoc, result: DocumentResult) -> dict[str, bool | None]:
    """Field → right or wrong (None: not compared). A FAILED document has no values at all."""
    primary = None
    if result.band != Band.FAILED and result.evidence is not None:
        primary = result.evidence.primary
    day = parsed_date(primary.date) if primary else None
    return {
        "vendor": _vendor_right(golden.vendor, primary.vendor.text if primary else None),
        "date": golden.date == (day.isoformat() if day else None),
        "currency": currency_matches(golden.currency, primary.currency.text if primary else None),
        "subtotal": golden.subtotal == _parsed(primary.subtotal if primary else None),
        "tax": golden.tax == _parsed(primary.tax if primary else None),
        "total": golden.total == _parsed(primary.total if primary else None),
        "line_items": _lines_right(golden.line_items, list(primary.line_items) if primary else []),
    }


def key_values_right(scores: dict[str, bool | None]) -> bool:
    return all(scores[name] for name in KEY_FIELDS)
