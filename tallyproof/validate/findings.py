"""The finding catalogue (SPEC §6) and helpers shared by the checks (REQ-23). Pure."""

from decimal import Decimal
from typing import NamedTuple

from tallyproof import config
from tallyproof.models import Finding, Severity
from tallyproof.money import ParseError, parse_amount

KEY_FIELDS = ("vendor", "date", "total")

LABELS = {
    "vendor": "Vendor",
    "date": "Date",
    "currency": "Currency",
    "subtotal": "Subtotal",
    "discount": "Discount",
    "service_charge": "Service charge",
    "tax": "Tax",
    "tax_rate": "Tax rate",
    "rounding": "Rounding",
    "total": "Total",
    "paid": "Paid",
    "change": "Change",
}


class Spec(NamedTuple):
    severity: Severity
    template: str
    key_severity: Severity | None = None  # used where SPEC §6.6 raises the severity for a key field
    minor_severity: Severity | None = None  # used where SPEC §6.2 lowers it for a minor field


_FAIL, _HARD, _SOFT, _INFO = Severity.FAIL, Severity.HARD, Severity.SOFT, Severity.INFO

CATALOGUE: dict[str, Spec] = {
    # §6.2 grounding
    "OCR_UNAVAILABLE": Spec(_SOFT, "OCR found no text, so no value could be checked against the printed text."),
    "NOT_GROUNDED": Spec(_SOFT, "{detail}", minor_severity=_INFO),
    "LINE_ITEMS_NOT_GROUNDED": Spec(_INFO, "Line item values were not found on their cited OCR lines: {items}."),
    "TOTAL_UNSUPPORTED": Spec(_HARD, "Total '{total}' {reason} and the second read did not confirm it."),
    # §6.3 arithmetic
    "LINE_AMOUNT_MISMATCH": Spec(_SOFT, "{lines}"),
    "LINE_AMOUNT_MISSING": Spec(
        _SOFT, "{count} of {total} line items have no readable amount ({lines}), so line totals cannot be checked."
    ),
    "LINES_MISMATCH": Spec(_HARD, "Line items add up to {lines} but {claims}."),
    "TOTAL_MISMATCH": Spec(_HARD, "{sum} = {expected} but the total says {total}."),
    "ROUNDING_TOO_LARGE": Spec(_HARD, "Rounding adjustment {rounding} is larger than {limit}."),
    "CHANGE_MISMATCH": Spec(_SOFT, "Paid {paid} minus total {total} does not give the printed change {change}."),
    # §6.4 plausibility
    "TAX_SUMMARY_MISMATCH": Spec(_HARD, "Tax summary does not add up: {problems}."),
    "TAX_RATE_IMPLAUSIBLE": Spec(_SOFT, "{detail}"),
    "CURRENCY_NOT_PRINTED": Spec(_INFO, "No currency marker is printed on the document."),
    "MARKER_IN_AMOUNT": Spec(_INFO, "A currency marker inside an amount was ignored: {values}."),
    "CURRENCY_UNRECOGNISED": Spec(_SOFT, "Currency marker '{text}' is not recognised."),
    "DATE_INVALID": Spec(_HARD, "Date '{text}' is not a valid date."),
    "DATE_AMBIGUOUS": Spec(
        _SOFT, "Date '{text}' is not a valid day-first date but is valid month-first, so it is left empty."
    ),
    "DATE_IN_FUTURE": Spec(_HARD, "Date {date} is later than the reading date {reference}."),
    # §6.5 agreement
    "SECOND_READ_UNAVAILABLE": Spec(
        _SOFT, "The second read is unavailable{reason}, so values are not independently confirmed."
    ),
    "TOTAL_DISAGREES": Spec(_HARD, "Total differs between the reads: {primary} and {second}."),
    "TOTAL_UNCONFIRMED": Spec(_SOFT, "The second read could not confirm the total '{primary}' (it read {second})."),
    "DATE_DISAGREES": Spec(_SOFT, "Date differs between the reads: {primary} and {second}."),
    "DATE_UNCONFIRMED": Spec(_SOFT, "The second read could not confirm the date {primary} (it read {second})."),
    "VENDOR_DISAGREES": Spec(_SOFT, "Vendor differs between the reads: '{primary}' and '{second}'."),
    "CURRENCY_DISAGREES": Spec(_SOFT, "Currency differs between the reads: {primary} and {second}."),
    # §6.6 completeness and document-level
    "KEY_FIELD_MISSING": Spec(_SOFT, "{label} is not printed on the document.", _HARD),
    "FIELD_ILLEGIBLE": Spec(_SOFT, "{detail}", _HARD),
    "AMOUNT_UNPARSEABLE": Spec(_SOFT, "{detail}", _HARD),
    "EXTRACTION_FAILED": Spec(_FAIL, "Extraction failed: {error}."),
    "UNREADABLE": Spec(_FAIL, "No vendor, date or total could be read ({reasons})."),
    "NO_EVIDENCE": Spec(
        _FAIL, "Nothing supports the extracted values ({values}): not found by OCR or the second read."
    ),
    "DUPLICATE": Spec(_HARD, "Same file as {original} (identical contents): possible double submission."),
}


def make(code: str, *, field: str | None = None, key: bool = False, minor: bool = False, **values) -> Finding:
    """A finding from the catalogue; `key` / `minor` select the key-field or minor-field severity."""
    spec = CATALOGUE[code]
    severity = spec.key_severity if key else spec.minor_severity if minor else spec.severity
    return Finding(code=code, severity=severity, field=field, message=spec.template.format(**values))


def amount(value) -> Decimal | None:
    """The parsed amount of a primary or second-read value, or None if null or unparseable."""
    if value.text is None:
        return None
    try:
        return parse_amount(value.text)
    except ParseError:
        return None


def same_amount(a: Decimal, b: Decimal) -> bool:
    """Agreement between the two reads (§6.5)."""
    return abs(a - b) <= config.AGREE_AMOUNT_TOLERANCE
