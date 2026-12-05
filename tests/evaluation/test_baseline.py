"""The naive "lines = subtotal" check (REQ-49). Gate: AC-48."""

import pytest

from builders import LAYOUTS, case, cited, primary_with
from tallyproof.confidence import assign_band
from tallyproof.evaluation.baseline import naive_check_flags
from tallyproof.models import Band
from tallyproof.validate import validate


def test_naive_check_over_the_clean_layouts():
    """AC-48: it flags tax-inclusive lines and the parking ticket; TallyProof flags no clean layout."""
    flagged = {name for name in LAYOUTS if naive_check_flags(case(name).primary)}
    assert {"clean_inclusive", "parking_ticket"} <= flagged
    assert "clean_exclusive" not in flagged
    for name in LAYOUTS:
        evidence = case(name)
        assert assign_band(validate(evidence), evidence) not in (Band.LOW, Band.FAILED), name


@pytest.mark.parametrize(
    ("subtotal", "flags"),
    [("11.79", False), ("11.80", False), ("11.78", False), ("11.81", True), (None, True), ("11,79", True)],
)
def test_tolerance_and_missing_subtotal(subtotal, flags):
    """REQ-49: tolerance AMOUNT_TOLERANCE; a missing (or unreadable) subtotal counts as a flag."""
    from tallyproof.models import Field

    value = Field(text=None, lines=[], null_reason="not_printed") if subtotal is None else cited(subtotal, "L05")
    assert naive_check_flags(primary_with(subtotal=value)(case("clean_exclusive")).primary) is flags
