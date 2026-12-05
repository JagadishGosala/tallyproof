"""Missing, illegible and unparseable values, and the document-level rules (REQ-30–REQ-32; SPEC §6.6). Pure."""

from collections.abc import Iterator
from functools import partial

from tallyproof.models import Evidence, Field, Finding, PrimaryExtraction
from tallyproof.money import ParseError, parse_amount, parse_quantity, parse_rate
from tallyproof.validate.agreement import parsed_date, vendor_match
from tallyproof.validate.findings import KEY_FIELDS, LABELS, amount, make, same_amount
from tallyproof.validate.grounding import is_grounded, kind_of

_OTHER_FIELDS = (
    "currency", "subtotal", "discount", "service_charge", "tax", "rounding", "paid", "change", "tax_rate",
)
_PARSERS = {
    "subtotal": parse_amount,
    "discount": parse_amount,
    "service_charge": parse_amount,
    "tax": parse_amount,
    "rounding": parse_amount,
    "paid": parse_amount,
    "change": parse_amount,
    "tax_rate": parse_rate,
    "quantity": parse_quantity,
    "unit_price": parse_amount,
    "amount": parse_amount,
    "rate": partial(parse_rate, zero_code=True),  # tax-summary rows only
    "base": parse_amount,
}


def _other_values(primary: PrimaryExtraction) -> Iterator[tuple[str, str, Field]]:
    """(name for messages, field key, value) for every non-key value, incl. items and tax rows (Rev-26)."""
    for name in _OTHER_FIELDS:
        yield LABELS[name].lower(), name, getattr(primary, name)
    for number, row in enumerate(primary.line_items, start=1):
        for name in ("description", "quantity", "unit_price", "amount"):
            yield f"line {number} {name.replace('_', ' ')}", name, getattr(row, name)
    for number, row in enumerate(primary.tax_summary, start=1):
        for name in ("rate", "base", "tax"):
            yield f"tax summary row {number} {name}", name, getattr(row, name)


def _unreadable(value: Field) -> bool:
    return value.null_reason in ("illegible", "partly_legible")


def _rejected(parser, value: Field) -> bool:
    if value.text is None:
        return False
    try:
        parser(value.text)
    except ParseError:
        return True
    return False


def _nothing_supports(evidence: Evidence) -> bool:
    """NO_EVIDENCE: no non-null key value is grounded or confirmed by the second read."""
    primary, second = evidence.primary, evidence.second
    for name in KEY_FIELDS:
        value = getattr(primary, name)
        if value.text is None:
            continue
        if is_grounded(evidence.ocr_lines, value, kind_of(name)):
            return False
        if second is None:
            continue
        other = getattr(second, name)
        if name == "total":
            a, b = amount(value), amount(other)
            confirmed = a is not None and b is not None and same_amount(a, b)
        elif name == "date":
            day = parsed_date(value)
            confirmed = day is not None and day == parsed_date(other)
        else:
            confirmed = other.text is not None and vendor_match(value.text, other.text)
        if confirmed:
            return False
    return True


def fail_finding(evidence: Evidence) -> Finding | None:
    """The one `fail` finding, checked in the order EXTRACTION_FAILED, UNREADABLE, NO_EVIDENCE."""
    primary = evidence.primary
    if primary is None:
        return make("EXTRACTION_FAILED", error=evidence.primary_error.rstrip("."))
    keys = {name: getattr(primary, name) for name in KEY_FIELDS}
    if all(value.text is None for value in keys.values()):
        reasons = "; ".join(f"{name}: {value.null_reason.replace('_', ' ')}" for name, value in keys.items())
        return make("UNREADABLE", reasons=reasons)
    if _nothing_supports(evidence):
        values = ", ".join(f"{name} '{value.text}'" for name, value in keys.items() if value.text is not None)
        return make("NO_EVIDENCE", values=values)
    return None


def duplicate(evidence: Evidence) -> list[Finding]:
    if evidence.duplicate_of is None:
        return []
    return [make("DUPLICATE", original=evidence.duplicate_of)]


def _missing_and_illegible(primary: PrimaryExtraction) -> list[Finding]:
    findings = []
    for name in KEY_FIELDS:
        value = getattr(primary, name)
        if value.null_reason == "not_printed":
            findings.append(make("KEY_FIELD_MISSING", field=name, key=name == "total", label=LABELS[name]))
        elif _unreadable(value):
            how = "only partly legible" if value.null_reason == "partly_legible" else "illegible"
            findings.append(make("FIELD_ILLEGIBLE", field=name, key=True, detail=f"{LABELS[name]} is {how}."))
    others = [label for label, _, value in _other_values(primary) if _unreadable(value)]
    if others:
        findings.append(make("FIELD_ILLEGIBLE", detail=f"Illegible or partly legible: {', '.join(others)}."))
    return findings


def _unparseable(primary: PrimaryExtraction) -> list[Finding]:
    findings = []
    if _rejected(parse_amount, primary.total):
        detail = f"Total '{primary.total.text}' could not be parsed as an amount."
        findings.append(make("AMOUNT_UNPARSEABLE", field="total", key=True, detail=detail))
    others = [
        f"{label} '{value.text}'"
        for label, name, value in _other_values(primary)
        if name in _PARSERS and _rejected(_PARSERS[name], value)
    ]
    if others:
        findings.append(make("AMOUNT_UNPARSEABLE", detail=f"Could not be parsed: {', '.join(others)}."))
    return findings


def check(evidence: Evidence) -> list[Finding]:
    primary = evidence.primary
    return [*_missing_and_illegible(primary), *_unparseable(primary), *duplicate(evidence)]
