"""Money parsing and formatting (REQ-50, REQ-39; SPEC §5.4). Gate: AC-49."""

from decimal import Decimal

import pytest

from tallyproof import config
from tallyproof.money import ParseError, format_amount, parse_amount, parse_quantity, parse_rate


# AC-49: the SPEC table, plus formats that appear on our receipts.
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # SPEC AC-49 table
        ("12.50", "12.50"),
        ("RM 1,234.50", "1234.50"),
        ("3.00-", "-3.00"),
        ("(3.00)", "-3.00"),
        ("-0.02", "-0.02"),
        ("12", "12"),
        # formats seen on the sample receipts
        ("RM5.35", "5.35"),
        ("RM 263.02", "263.02"),
        ("1,234.50", "1234.50"),
        ("-0.42", "-0.42"),
        (".65", "0.65"),
        # currency marker as suffix, other marker from CURRENCY_MARKERS
        ("12.50 RM", "12.50"),
        ("MYR 10.00", "10.00"),
        ("1,234,567.00", "1234567.00"),
    ],
)
def test_parse_amount_accepts(text, expected):
    """AC-49: accepted amount formats parse to Decimal with the printed scale kept."""
    value = parse_amount(text)
    assert isinstance(value, Decimal)
    assert value == Decimal(expected)
    assert value.as_tuple().exponent == Decimal(expected).as_tuple().exponent  # printed scale kept


def test_parse_amount_parenthesised_zero():
    """AC-49: "(.00)" (seen on receipts) is zero with 2 decimal places."""
    value = parse_amount("(.00)")
    assert value == Decimal("0")
    assert value.as_tuple().exponent == -2
    assert format_amount(value) == "0.00"  # REQ-39: no "-0.00"


@pytest.mark.parametrize(
    ("text", "expected"),
    [("rm 3.00", "3.00"), ("Rm3.00", "3.00"), ("3.00 rm", "3.00"), ("myr 10.00", "10.00"), ("rM-0.42", "-0.42")],
)
def test_parse_amount_marker_any_case(text, expected):
    """AC-49 / Rev-21: currency markers are case-insensitive, like the §5.4 currency rule."""
    assert str(parse_amount(text)) == expected


@pytest.mark.parametrize("text", ["-RM3.00", "RM-3.00", "RM 3.00-", "3.00- RM", "(RM3.00)", "RM(3.00)"])
def test_parse_amount_sign_either_side_of_marker(text):
    """AC-49 / Rev-18: the sign may be written on either side of the currency marker."""
    assert str(parse_amount(text)) == "-3.00"


@pytest.mark.parametrize(
    "text",
    [
        "12,50",  # comma decimal
        "1.2.3",  # more than one point
        "12.5O",  # letter O for zero
        "",  # empty
        "   ",  # blank
        "53.50*2",  # quantity expression, not an amount
        "1,23",  # invalid thousands group
        "12,3456.00",  # invalid thousands group
        "USD 5.00",  # marker not in CURRENCY_MARKERS
        "RM",  # marker only
        "-",  # sign only
        "(3.00",  # unbalanced parenthesis
    ],
)
def test_parse_amount_rejects(text):
    """AC-49: anything else is a ParseError."""
    with pytest.raises(ParseError):
        parse_amount(text)


@pytest.mark.parametrize("value", [12.5, 12, Decimal("12.50"), None])
def test_parse_amount_rejects_non_str(value):
    """AC-49: non-str input (e.g. float) raises TypeError."""
    with pytest.raises(TypeError):
        parse_amount(value)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("0.456kg", "0.456"),
        ("0.456 KG", "0.456"),
        ("2", "2"),
        ("x2", "2"),
        ("X2", "2"),
        ("-1", "-1"),
        ("1.000", "1.000"),
    ],
)
def test_parse_quantity_accepts(text, expected):
    """AC-49: quantities allow a trailing unit and a leading x."""
    value = parse_quantity(text)
    assert value == Decimal(expected)
    assert value.as_tuple().exponent == Decimal(expected).as_tuple().exponent


@pytest.mark.parametrize("text", ["RM2", "53.50*2", "", "kg", "2x3"])
def test_parse_quantity_rejects(text):
    """AC-49: no currency markers or expressions in quantities."""
    with pytest.raises(ParseError):
        parse_quantity(text)


@pytest.mark.parametrize("unit", ["KG", "G", "PC", "PCS", "EA", "UNIT", "UNITS", "PKT", "NOS", "BOX"])
def test_parse_quantity_listed_units_any_case(unit):
    """AC-49 / Rev-20: every non-litre unit is accepted, in any case, with or without space."""
    for text in (f"2{unit}", f"2 {unit}", f"2{unit.lower()}", f"2 {unit.title()}"):
        assert parse_quantity(text) == Decimal("2"), text


def test_quantity_units_are_the_closed_list():
    """AC-49 / Rev-20, REQ-51: the unit list lives in config.py."""
    assert config.QUANTITY_UNITS == {"KG", "G", "L", "ML", "PC", "PCS", "EA", "UNIT", "UNITS", "PKT", "NOS", "BOX"}
    assert config.LITRE_UNITS == {"L", "ML"}


@pytest.mark.parametrize("text", ["1O", "12.5O", "2Q", "2 BTL", "3kgs", "1 O"])
def test_parse_quantity_rejects_unlisted_unit(text):
    """AC-49 / Rev-20: letters outside QUANTITY_UNITS (e.g. O misread for 0) are a ParseError."""
    with pytest.raises(ParseError):
        parse_quantity(text)


@pytest.mark.parametrize(("text", "expected"), [("6%", "6"), ("0%", "0"), ("6", "6"), ("6.0 %", "6.0")])
def test_parse_rate_accepts(text, expected):
    """SPEC §5.4: a rate is a number with an optional %."""
    assert parse_rate(text) == Decimal(expected)


@pytest.mark.parametrize("text", ["SR 6%", "6%%", "", "%"])
def test_parse_rate_rejects(text):
    """SPEC §5.4: anything else is a ParseError."""
    with pytest.raises(ParseError):
        parse_rate(text)


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (Decimal("-3.00"), "-3.00"),  # AC-49
        (Decimal("12.50"), "12.50"),
        (Decimal("1234.50"), "1234.50"),  # no thousands separator
        (Decimal("12"), "12"),
        (Decimal("0.65"), "0.65"),
        (Decimal("1E+2"), "100"),  # plain notation
    ],
)
def test_format_amount(value, expected):
    """AC-49 / REQ-39: plain notation, printed scale, leading '-', no thousands separator."""
    assert format_amount(value) == expected


def test_format_amount_rejects_float():
    """REQ-50: formatting takes Decimal only."""
    with pytest.raises(TypeError):
        format_amount(12.5)


def test_round_trip_keeps_printed_text():
    """REQ-39: a parsed amount formats back to its printed digits."""
    for text, out in [("RM 263.02", "263.02"), ("3.00-", "-3.00"), (".65", "0.65"), ("1,234.50", "1234.50")]:
        assert format_amount(parse_amount(text)) == out


@pytest.mark.parametrize("text", ["2L", "2 L", "2 l", "500ML", "500 ML", "500 ml", "500 mL"])
def test_parse_quantity_litre_units_accepted(text):
    """AC-49 / Rev-22: L and ML are accepted in uppercase, or in any case after a space."""
    assert parse_quantity(text) == Decimal(text.split()[0].rstrip("LMlm"))


@pytest.mark.parametrize("text", ["2l", "1l", "500ml", "500mL", "500Ml"])
def test_parse_quantity_litre_units_rejected(text):
    """AC-49 / Rev-22: an attached L or ML that is not all uppercase is a ParseError."""
    with pytest.raises(ParseError):
        parse_quantity(text)
