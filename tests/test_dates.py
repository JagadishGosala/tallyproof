"""Printed-date parsing (REQ-28; SPEC §5.4). Gate: AC-27, `parse_date` table part."""

from datetime import date

import pytest

from tallyproof.dates import Ambiguous, Invalid, Valid, parse_date


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # D/M/Y with separators / - . space, 4-digit year (DATE_ORDER = DMY)
        ("05/03/2018", date(2018, 3, 5)),
        ("05-03-2018", date(2018, 3, 5)),
        ("05.03.2018", date(2018, 3, 5)),
        ("05 03 2018", date(2018, 3, 5)),
        # 2-digit year means 20YY; single-digit day and month
        ("5/3/18", date(2018, 3, 5)),
        ("31/12/17", date(2017, 12, 31)),
        # trailing time is ignored
        ("05/03/2018 14:22", date(2018, 3, 5)),
        ("05/03/2018 14:22:05", date(2018, 3, 5)),
        ("05/03/2018 2:22PM", date(2018, 3, 5)),
        ("05/03/2018 2:22 pm", date(2018, 3, 5)),
        # Y-M-D, 4-digit year first
        ("2018-03-05", date(2018, 3, 5)),
        ("2018/03/05", date(2018, 3, 5)),
        # D MON Y and D-MON-Y, English names or 3-letter abbreviations, any case
        ("5 MAR 2018", date(2018, 3, 5)),
        ("05 March 2018", date(2018, 3, 5)),
        ("5-Mar-18", date(2018, 3, 5)),
        ("05-MAR-2018", date(2018, 3, 5)),
        # MON D, Y
        ("Mar 5, 2018", date(2018, 3, 5)),
        ("MARCH 5, 2018", date(2018, 3, 5)),
        ("mar 05, 18", date(2018, 3, 5)),
        # surrounding whitespace
        ("  05/03/2018  ", date(2018, 3, 5)),
    ],
)
def test_parse_date_valid(text, expected):
    """AC-27: every accepted form in SPEC §5.4 gives Valid(date)."""
    result = parse_date(text)
    assert result == Valid(expected)


@pytest.mark.parametrize("text", ["05/25/2018", "12/31/2017", "1/13/19"])
def test_parse_date_ambiguous(text):
    """AC-27: DMY reading is not a calendar date but MDY is → Ambiguous."""
    assert isinstance(parse_date(text), Ambiguous)


@pytest.mark.parametrize(
    "text",
    [
        "31/02/2018",  # AC-27: Feb 31 in DMY; month 31 in MDY
        "13/13/2018",
        "00/03/2018",
        "2018-02-30",  # Y-M-D never ambiguous
        "31 FEB 2018",
        "Feb 30, 2018",
        "5 Sept 2018",  # neither full name nor 3-letter abbreviation
        "05/03",  # no year
        "05/03/218",  # 3-digit year
        "hello",
        "",
    ],
)
def test_parse_date_invalid(text):
    """AC-27: text matching no accepted form, or no calendar date in DMY or MDY, is Invalid."""
    assert isinstance(parse_date(text), Invalid)


def test_parse_date_rejects_non_str():
    """SPEC §5.4: input is printed text."""
    with pytest.raises(TypeError):
        parse_date(date(2018, 3, 5))
