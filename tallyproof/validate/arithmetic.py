"""Arithmetic checks (REQ-25; SPEC §6.3). Pure. CHANGE_MISMATCH (CUT-1) is not built.

A null discount, service charge, tax or rounding counts as 0. A printed value that cannot be
parsed is unknown, so the sums that need it are not applicable (Rev-23). A line printed
without an amount (`not_printed`) counts as 0 in L (Rev-30); if no line has a printed amount,
the lines are not compared (Rev-32).
"""

from decimal import Decimal
from itertools import product

from tallyproof import config
from tallyproof.models import Evidence, Finding, LineItem, PrimaryExtraction
from tallyproof.money import ParseError, format_amount, parse_quantity
from tallyproof.validate.findings import amount, make

_ZERO = Decimal("0")
_TERMS = ("discount", "service_charge", "tax", "rounding")


def terms(primary: PrimaryExtraction) -> dict[str, Decimal] | None:
    """D (as |discount|), SC, T and R; None if any printed one cannot be parsed."""
    values = {}
    for name in _TERMS:
        field = getattr(primary, name)
        value = amount(field)
        if value is None and field.text is not None:
            return None
        values[name] = _ZERO if value is None else value
    values["discount"] = abs(values["discount"])
    return values


def _totals(base: Decimal, t: dict[str, Decimal]) -> list[Decimal]:
    """base − d + SC + t + R for every d ∈ {D, 0}, t ∈ {T, 0}."""
    return [
        base - d + t["service_charge"] + tax + t["rounding"]
        for d, tax in product((t["discount"], _ZERO), (t["tax"], _ZERO))
    ]


def _close(a: Decimal, b: Decimal, tolerance: Decimal) -> bool:
    return abs(a - b) <= tolerance


def _quantity(row: LineItem) -> Decimal | None:
    if row.quantity.text is None:
        return None
    try:
        return parse_quantity(row.quantity.text)
    except ParseError:
        return None


def _in_sum(row: LineItem) -> Decimal | None:
    """The row's share of L: 0 if no amount is printed, None if one is printed but unreadable."""
    return _ZERO if row.amount.null_reason == "not_printed" else amount(row.amount)


def _line_amounts(primary: PrimaryExtraction) -> list[Finding]:
    wrong = []
    for number, row in enumerate(primary.line_items, start=1):
        quantity, price, printed = _quantity(row), amount(row.unit_price), amount(row.amount)
        if quantity is None or price is None or printed is None:
            continue
        plain = quantity * price
        if not any(
            _close(printed, plain * (100 + rate) / 100, config.LINE_TOLERANCE) for rate in config.ALLOWED_TAX_RATES
        ):
            shown = plain.quantize(Decimal(1).scaleb(min(printed.as_tuple().exponent, -2)))
            wrong.append(
                f"Line {number} ({row.description.text or 'no description'}): {format_amount(quantity)} × "
                f"{format_amount(price)} = {format_amount(shown)} but the printed amount is {format_amount(printed)}."
            )
    return [make("LINE_AMOUNT_MISMATCH", field="line_items", lines=" ".join(wrong))] if wrong else []


def _missing_amounts(primary: PrimaryExtraction) -> list[Finding]:
    missing = [
        f"line {number}: {row.description.text or 'no description'}"
        for number, row in enumerate(primary.line_items, start=1)
        if _in_sum(row) is None
    ]
    if not missing:
        return []
    return [
        make(
            "LINE_AMOUNT_MISSING",
            field="line_items",
            count=len(missing),
            total=len(primary.line_items),
            lines="; ".join(missing),
        )
    ]


def _lines_vs_summary(primary: PrimaryExtraction) -> list[Finding]:
    amounts = [_in_sum(row) for row in primary.line_items]
    subtotal, total, t = amount(primary.subtotal), amount(primary.total), terms(primary)
    if all(row.amount.null_reason == "not_printed" for row in primary.line_items):  # none printed, or no rows
        return []
    if None in amounts or t is None or (subtotal is None and total is None):
        return []
    lines = sum(amounts, _ZERO)
    if subtotal is not None and _close(lines, subtotal, config.AMOUNT_TOLERANCE):
        return []
    if total is not None and any(_close(x, total, config.AMOUNT_TOLERANCE) for x in _totals(lines, t)):
        return []
    claims = []
    if subtotal is not None:
        claims.append(f"the subtotal says {format_amount(subtotal)}")
    if total is not None:
        claims.append(f"the total says {format_amount(total)}")
    return [make("LINES_MISMATCH", field="line_items", lines=format_amount(lines), claims=" and ".join(claims))]


def _total(primary: PrimaryExtraction) -> list[Finding]:
    subtotal, total, t = amount(primary.subtotal), amount(primary.total), terms(primary)
    if subtotal is None or total is None or t is None:
        return []
    if any(_close(x, total, config.AMOUNT_TOLERANCE) for x in _totals(subtotal, t)):
        return []
    parts, expected = [f"Subtotal {format_amount(subtotal)}"], subtotal
    for name, sign, label in (
        ("discount", "-", "discount"),
        ("service_charge", "+", "service charge"),
        ("tax", "+", "tax"),
        ("rounding", "+", "rounding"),
    ):
        if getattr(primary, name).text is not None:
            parts.append(f"{sign} {label} {format_amount(t[name])}")
            expected += -t[name] if sign == "-" else t[name]
    return [
        make(
            "TOTAL_MISMATCH",
            field="total",
            sum=" ".join(parts),
            expected=format_amount(expected),
            total=format_amount(total),
        )
    ]


def _rounding(primary: PrimaryExtraction) -> list[Finding]:
    rounding = amount(primary.rounding)
    if rounding is None or abs(rounding) <= config.ROUNDING_MAX:
        return []
    return [
        make(
            "ROUNDING_TOO_LARGE",
            field="rounding",
            rounding=format_amount(rounding),
            limit=format_amount(config.ROUNDING_MAX),
        )
    ]


def check(evidence: Evidence) -> list[Finding]:
    primary = evidence.primary
    return [
        *_line_amounts(primary),
        *_missing_amounts(primary),
        *_lines_vs_summary(primary),
        *_total(primary),
        *_rounding(primary),
    ]
