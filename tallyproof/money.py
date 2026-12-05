"""Amount, quantity and rate parsing and amount formatting (REQ-50, REQ-39; SPEC §5.4).

Money is `decimal.Decimal` only; this module never converts through float. Model output
amounts are printed text and are parsed only here.
"""

import re
from decimal import Decimal

from tallyproof.config import (
    CURRENCY_MARKERS,
    LITRE_UNITS,
    QUANTITY_UNITS,
    TAX_CODE_SUFFIXES,
    ZERO_RATE_CODE,
)


class ParseError(ValueError):
    """Printed text is not an amount / quantity / rate in an accepted form."""


# Digits with optional valid thousands groups, optional fraction; at least one digit overall.
_NUMBER = re.compile(r"(?:\d{1,3}(?:,\d{3})+|\d+)?(?:\.\d+)?")
_PERCENT = re.compile(r"(?<![\d.,\-])(\d+(?:\.\d+)?)\s*%")
_PLAIN_RATE = re.compile(r"\d+(?:\.\d+)?")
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


def _markers() -> tuple[str, ...]:
    return tuple(sorted(CURRENCY_MARKERS, key=len, reverse=True))


def strip_tax_code(text: str) -> str:
    """Drop one trailing code from TAX_CODE_SUFFIXES ("3.80*", "67.67 S").

    A code made of letters is dropped only after a number with two decimals (an optional ")" or
    "-" between); a symbol code after any number (Rev-59).
    """
    codes = sorted(TAX_CODE_SUFFIXES, key=len, reverse=True)
    letters = "|".join(re.escape(code) for code in codes if code.isalpha())
    symbols = "|".join(re.escape(code) for code in codes if not code.isalpha())
    after_two_decimals = r"(?:(?<=\.\d\d)|(?<=\.\d\d[)\-]))"
    pattern = rf"{after_two_decimals}\s*(?:{letters})$|(?<=[\d)\-])\s*(?:{symbols})$"
    return re.sub(pattern, "", text.strip())


def leading_marker(text: str) -> str | None:
    """The currency marker written before the number, if any ("-RM3.00" → "RM")."""
    s = text.strip().lstrip("(- ")
    return next((marker for marker in _markers() if s[: len(marker)].upper() == marker), None)


def parse_amount(text: str) -> Decimal:
    """Parse a printed amount, keeping its printed scale ("12.50" → Decimal("12.50")).

    Accepts an optional currency marker from CURRENCY_MARKERS (prefix or suffix, any case), ","
    thousands separators in valid groups, "." decimal point, a sign written as a leading "-",
    a trailing "-" or parentheses, and one trailing tax code, which is dropped. Raises
    ParseError otherwise.
    """
    original = _require_str(text)
    return _signed(strip_tax_code(original), original, _markers())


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


def parse_rate(text: str, *, zero_code: bool = False) -> Decimal:
    """The percentage in printed rate text ("SR @ 6%" → Decimal("6")), or a bare number.

    With `zero_code` (a tax-summary row), text without any digit that names ZERO_RATE_CODE is 0.
    """
    original = _require_str(text)
    s = original.strip()
    if s.count("%") == 1:
        found = _PERCENT.findall(s)
        if len(found) == 1:
            return Decimal(found[0])
    elif "%" not in s:
        if _PLAIN_RATE.fullmatch(s):
            return Decimal(s)
        has_code = re.search(rf"(?<![A-Za-z]){ZERO_RATE_CODE}(?![A-Za-z])", s)
        if zero_code and has_code and not any(c.isdigit() for c in s):
            return Decimal("0")
    raise ParseError(f"not a rate: {original!r}")


def format_amount(value: Decimal) -> str:
    """Plain notation, printed scale, leading '-' for negatives, no thousands separator.
    Zero is never written with a sign ("(.00)" → "0.00")."""
    if not isinstance(value, Decimal):
        raise TypeError(f"expected Decimal, got {type(value).__name__}")
    if value == 0:
        value = value.copy_abs()
    return format(value, "f")
