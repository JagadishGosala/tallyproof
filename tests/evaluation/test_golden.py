"""Currency scoring against golden labels (SPEC §9.2, Rev-61). The golden loader is task E1."""

import pytest

from tallyproof.evaluation.golden import currency_matches


@pytest.mark.parametrize(
    ("golden", "read", "expected"),
    [
        ("MYR", "MYR", True),
        ("MYR", "RM", True),
        ("MYR", " rm ", True),
        ("MYR", "$", False),
        ("MYR", "USD", False),
        ("MYR", "", False),
        ("MYR", None, False),
        ("USD", "$", False),  # "$" does not say which dollar
        (None, "MYR", None),  # no golden currency: not compared
        (None, "$", None),
        (None, None, None),
    ],
)
def test_currency_matches(golden, read, expected):
    assert currency_matches(golden, read) is expected
