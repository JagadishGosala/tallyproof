"""Amount, quantity and rate parsing and amount formatting (REQ-50, REQ-39; SPEC §5.4).

Money is `decimal.Decimal` only; this module never converts through float. Model output
amounts are printed text and are parsed only here.
"""

import re
from decimal import Decimal

from tallyproof.config import CURRENCY_MARKERS, LITRE_UNITS, QUANTITY_UNITS


class ParseError(ValueError):
    """Printed text is not an amount / quantity / rate in an accepted form."""


# Digits with optional valid thousands groups, optional fraction; at least one digit overall.
_NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?")
_RATE = re.compile(r"(\d+(?:\.\d+)?)\s*%?")
_LEADING_X = re.compile(r"[xX]\s*(?=[\d.(\-])")
_TRAILING_UNIT = re.compile(r"\s*(?<![A-Za-z])([A-Za-z]+)$")


def _require_str(text) -> str:
    if not isinstance(text, str):
        raise TypeError(f"expected printed text (str), got {type(text).__name__}")
    return text


def _number(core: str, original: str) -> Decimal:
    if not core or not any(c.isdigit() for c in core) or not _NUMBER.fullmatch(core):
        raise ParseError(f"not an amount: {original!r}")
    return Decimal(core.replace(",", ""))


def _signed(text: str, original: str, markers: tuple[str, ...]) -> Decimal:
    """Peel parentheses, one leading/trailing '-', and at most one currency marker, then parse."""
    s = text.strip()
    signs = 0
    marker_seen = False
    changed = True
    while changed and s:
        changed = False
        if s.startswith("(") and s.endswith(")"):
            s, signs, changed = s[1:-1].strip(), signs + 1, True
        elif s.startswith("-"):
            s, signs, changed = s[1:].strip(), signs + 1, True
        elif s.endswith("-"):
            s, signs, changed = s[:-1].strip(), signs + 1, True
        elif not marker_seen:
            for marker in markers:
                if s[: len(marker)].upper() == marker:
                    s, marker_seen, changed = s[len(marker):].strip(), True, True
                    break
                if s[-len(marker):].upper() == marker:
                    s, marker_seen, changed = s[: -len(marker)].strip(), True, True
                    break
    if signs > 1:
        raise ParseError(f"more than one sign: {original!r}")
    value = _number(s, original)
    return -value if signs else value


def parse_amount(text: str) -> Decimal:
    """Parse a printed amount, keeping its printed scale ("12.50" → Decimal("12.50")).

    Accepts an optional currency marker from CURRENCY_MARKERS (prefix or suffix, any case), ","
    thousands separators in valid groups, "." decimal point, and a sign written as a
    leading "-", a trailing "-" or parentheses. Raises ParseError otherwise.
    """
    original = _require_str(text)
    markers = tuple(sorted(CURRENCY_MARKERS, key=len, reverse=True))
    return _signed(original, original, markers)


def parse_quantity(text: str) -> Decimal:
    """Parse a printed quantity: like parse_amount without currency markers, allowing a
    trailing unit from QUANTITY_UNITS ("0.456kg", "2 PCS") and a leading x ("x2").
    LITRE_UNITS must be uppercase or follow a space ("2L", "2 l"; not "2l")."""
    original = _require_str(text)
    s = original.strip()
    s = _LEADING_X.sub("", s, count=1) if _LEADING_X.match(s) else s
    unit = _TRAILING_UNIT.search(s)
    if unit and unit.group(1).upper() in QUANTITY_UNITS:
        name, spaced = unit.group(1), unit.group(0) != unit.group(1)
        if name.upper() not in LITRE_UNITS or name.isupper() or spaced:
            s = s[: unit.start()]
    return _signed(s, original, ())


def parse_rate(text: str) -> Decimal:
    """Parse a printed rate ("6%" → Decimal("6"), percent)."""
    original = _require_str(text)
    match = _RATE.fullmatch(original.strip())
    if not match:
        raise ParseError(f"not a rate: {original!r}")
    return Decimal(match.group(1))


def format_amount(value: Decimal) -> str:
    """Plain notation, printed scale, leading '-' for negatives, no thousands separator.
    Zero is never written with a sign ("(.00)" → "0.00")."""
    if not isinstance(value, Decimal):
        raise TypeError(f"expected Decimal, got {type(value).__name__}")
    if value == 0:
        value = value.copy_abs()
    return format(value, "f")
