"""Printed date text → Valid / Invalid / Ambiguous (REQ-28; SPEC §5.4). Pure, no clock."""

import re
from dataclasses import dataclass
from datetime import date

from tallyproof.config import DATE_ORDER


@dataclass(frozen=True)
class Valid:
    value: date


@dataclass(frozen=True)
class Invalid:
    text: str


@dataclass(frozen=True)
class Ambiguous:
    """The configured order (DMY) gives no calendar date but the other order (MDY) does."""

    text: str


_MONTHS = {
    name: number
    for number, full in enumerate(
        ["january", "february", "march", "april", "may", "june", "july",
         "august", "september", "october", "november", "december"],
        start=1,
    )
    for name in (full, full[:3])
}

_YEAR = r"(\d{4}|\d{2})"
_TRAILING_TIME = re.compile(r"\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AaPp][Mm])?$")
_YMD = re.compile(r"(\d{4})[/\-. ](\d{1,2})[/\-. ](\d{1,2})")
_NUMERIC = re.compile(r"(\d{1,2})[/\-. ](\d{1,2})[/\-. ]" + _YEAR)
_D_MON_Y = re.compile(r"(\d{1,2})(?:\s+|-)([A-Za-z]+)(?:\s+|-)" + _YEAR)
_MON_D_Y = re.compile(r"([A-Za-z]+)\s+(\d{1,2}),\s*" + _YEAR)


def _year(text: str) -> int:
    return 2000 + int(text) if len(text) == 2 else int(text)


def _make(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_date(text: str) -> Valid | Invalid | Ambiguous:
    if not isinstance(text, str):
        raise TypeError(f"expected printed text (str), got {type(text).__name__}")
    s = _TRAILING_TIME.sub("", text.strip())

    if m := _YMD.fullmatch(s):
        d = _make(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        return Valid(d) if d else Invalid(text)

    if m := _NUMERIC.fullmatch(s):
        a, b, year = int(m.group(1)), int(m.group(2)), _year(m.group(3))
        day, month = (a, b) if DATE_ORDER == "DMY" else (b, a)
        preferred = _make(year, month, day)
        if preferred:
            return Valid(preferred)
        return Ambiguous(text) if _make(year, day, month) else Invalid(text)

    for pattern, day_group, month_group in ((_D_MON_Y, 1, 2), (_MON_D_Y, 2, 1)):
        if m := pattern.fullmatch(s):
            month = _MONTHS.get(m.group(month_group).lower())
            d = _make(_year(m.group(3)), month, int(m.group(day_group))) if month else None
            return Valid(d) if d else Invalid(text)

    return Invalid(text)
