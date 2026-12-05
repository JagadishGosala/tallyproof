"""Confidence bands (REQ-33–REQ-35; SPEC §7). Gate: AC-32 (signature), AC-33, AC-34, AC-35."""

import inspect

import pytest

from builders import CASES, PATCHED_MARKERS, case, cited, evidence_with, primary_with, second_with
from tallyproof import config
from tallyproof.confidence import assign_band
from tallyproof.models import Band, Field, Finding, Severity
from tallyproof.validate import validate


def finding(severity):
    return Finding(code="X", severity=severity, message="m")


def test_signature():
    """AC-32: nothing but findings and evidence goes into a band."""
    assert list(inspect.signature(assign_band).parameters) == ["findings", "evidence"]


@pytest.mark.parametrize("name", list(CASES))
def test_case_band_matches_its_findings(name, monkeypatch):
    """AC-33, AC-34 / REQ-35: every band is explained by a finding of the deciding severity."""
    for marker, iso in PATCHED_MARKERS.get(name, {}).items():
        monkeypatch.setitem(config.CURRENCY_MARKERS, marker, iso)
    evidence = case(name)
    findings = validate(evidence)
    band = assign_band(findings, evidence)
    assert band == CASES[name].band
    severities = {f.severity for f in findings}
    if band == Band.HIGH:
        assert severities <= {Severity.INFO}
    elif band == Band.MEDIUM:
        assert Severity.SOFT in severities and not severities & {Severity.HARD, Severity.FAIL}
    elif band == Band.LOW:
        assert Severity.HARD in severities and Severity.FAIL not in severities
    else:
        assert Severity.FAIL in severities


def test_smoke_shaped_cases():
    """Soft findings beside info give MEDIUM; info alone does not stop HIGH."""
    medium, high = case("smoke_like_medium"), case("smoke_like_info_only")
    assert {f.severity for f in validate(medium)} == {Severity.INFO, Severity.SOFT}
    assert assign_band(validate(medium), medium) == Band.MEDIUM
    assert {f.severity for f in validate(high)} == {Severity.INFO}
    assert assign_band(validate(high), high) == Band.HIGH


@pytest.mark.parametrize(
    ("severities", "band"),
    [
        ([Severity.SOFT, Severity.HARD, Severity.FAIL], Band.FAILED),
        ([Severity.INFO, Severity.SOFT, Severity.HARD], Band.LOW),
        ([Severity.SOFT], Band.MEDIUM),
        ([Severity.INFO], Band.HIGH),
        ([], Band.HIGH),
    ],
)
def test_first_match_wins(severities, band):
    assert assign_band([finding(s) for s in severities], case("clean_exclusive")) == band


def _null():
    return Field(text=None, lines=[], null_reason="not_printed")


def _date_both(text):
    return lambda e: primary_with(date=cited(text, "L02"))(second_with(date=text)(e))


@pytest.mark.parametrize(
    "change",
    [
        evidence_with(ocr_lines=None),  # H1
        primary_with(vendor=_null()),  # H2
        primary_with(date=_null()),
        primary_with(total=_null()),
        primary_with(vendor=cited("SANYU STATIONERY SHOP", "L07")),  # key field ungrounded
        primary_with(date=cited("05/03/2018", "L07")),
        primary_with(total=cited("12.50", "L02")),
        _date_both("31/02/2018"),  # date not valid
        primary_with(total=cited("12,50", "L07")),  # total not parsed
        evidence_with(second=None),  # H3
        second_with(total=None),
        second_with(total="12.60"),
        second_with(date=None),
        second_with(date="06/03/2018"),
    ],
)
def test_high_conditions_are_checked_from_the_evidence(change):
    """AC-35: H1–H3 hold even with no findings at all."""
    evidence = change(case("clean_exclusive"))
    assert assign_band([], evidence) == Band.MEDIUM


def test_agreement_tolerance_is_used():
    evidence = second_with(total="12.51")(case("clean_exclusive"))
    assert assign_band([], evidence) == Band.MEDIUM  # AGREE_AMOUNT_TOLERANCE is 0.00


def test_vendor_agreement_is_not_a_high_condition():
    """§7: it acts through its soft finding only."""
    evidence = second_with(vendor="SOMEONE ELSE")(case("clean_exclusive"))
    assert assign_band([], evidence) == Band.HIGH
    assert assign_band(validate(evidence), evidence) == Band.MEDIUM


@pytest.mark.parametrize(
    "name", ["line_item_not_grounded", "many_items_not_grounded", "tax_summary_not_grounded"]
)
def test_minor_grounding_does_not_block_high(name):
    """Rev-63."""
    evidence = case(name)
    findings = validate(evidence)
    assert [f.severity for f in findings] == [Severity.INFO]
    assert assign_band(findings, evidence) == Band.HIGH


@pytest.mark.parametrize(
    ("field", "value", "band"),
    [
        ("discount", "0.00", Band.HIGH), ("paid", "88.88", Band.HIGH), ("change", "4.44", Band.HIGH),
        ("subtotal", "11.79", Band.MEDIUM), ("tax", "0.71", Band.MEDIUM),  # cited on the wrong line
        ("vendor", "SANYU STATIONERY SHOP", Band.MEDIUM),
    ],
)
def test_band_follows_the_field(field, value, band):
    """Rev-63: H2 still requires the key values to be grounded."""
    evidence = primary_with(**{field: cited(value, "L04")})(case("clean_exclusive"))
    assert assign_band(validate(evidence), evidence) == band


def test_arithmetic_still_blocks_high():
    evidence = case("line_amount_mismatch")
    assert assign_band(validate(evidence), evidence) == Band.MEDIUM
