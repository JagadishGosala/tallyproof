"""Agreement with the second read (REQ-29; SPEC §6.5). Gate: AC-28."""

import pytest

from builders import PATCHED_MARKERS, case, evidence_with, second_with
from tallyproof import config
from tallyproof.models import Severity
from tallyproof.validate import agreement


@pytest.mark.parametrize(
    ("name", "code", "severity", "message"),
    [
        ("total_disagrees", "TOTAL_DISAGREES", Severity.HARD,
         "Total differs between the reads: 12.50 and 12.80."),
        ("date_disagrees", "DATE_DISAGREES", Severity.SOFT,
         "Date differs between the reads: 2018-03-05 and 2018-03-06."),
        ("vendor_disagrees", "VENDOR_DISAGREES", Severity.SOFT,
         "Vendor differs between the reads: 'SANYU STATIONERY SHOP' and 'KEDAI RUNCIT AH HOCK'."),
        ("currency_disagrees", "CURRENCY_DISAGREES", Severity.SOFT,
         "Currency differs between the reads: 'RM' (MYR) and 'SGD' (SGD)."),
        ("second_read_unavailable", "SECOND_READ_UNAVAILABLE", Severity.SOFT,
         "The second read is unavailable (no GEMINI_API_KEY), so values are not independently confirmed."),
        ("total_unconfirmed", "TOTAL_UNCONFIRMED", Severity.SOFT,
         "The second read could not confirm the total '12.50' (it read nothing)."),
        ("date_unconfirmed", "DATE_UNCONFIRMED", Severity.SOFT,
         "The second read could not confirm the date 2018-03-05 (it read nothing)."),
    ],
)
def test_agreement_findings(name, code, severity, message, monkeypatch):
    """AC-28: code, severity and a message with both values."""
    for marker, iso in PATCHED_MARKERS.get(name, {}).items():
        monkeypatch.setitem(config.CURRENCY_MARKERS, marker, iso)
    findings = agreement.check(case(name))
    assert [(f.code, f.severity, f.message) for f in findings] == [(code, severity, message)]


def test_vendor_suffix_agrees():
    """AC-28: registration number and company suffix are ignored."""
    assert agreement.check(case("vendor_suffix_agree")) == []


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ("SANYU STATIONERY SHOP SDN BHD (123456-X)", "Sanyu Stationery Shop", True),
        ("MYDIN MOHAMED HOLDINGS (M) BERHAD", "MYDIN MOHAMED HOLDINGS", True),
        ("AEON BIG", "AEON BIG (M) SDN. BHD.", True),
        ("SANYU STATIONARY SHOP", "SANYU STATIONERY SHOP", True),  # ratio
        ("KEDAI RUNCIT AH HOCK", "SANYU STATIONERY SHOP", False),
        ("SDN BHD", "SANYU STATIONERY SHOP", False),  # normalises to nothing (Rev-27)
    ],
)
def test_vendor_match(a, b, expected):
    """SPEC §5.4 vendor normalisation and matching."""
    assert agreement.vendor_match(a, b) is expected


def test_unparseable_second_total_is_unconfirmed():
    findings = agreement.check(second_with(total="12,50")(case("clean_exclusive")))
    assert findings[0].message == "The second read could not confirm the total '12.50' (it read '12,50')."


def test_ungrounded_total_is_not_unconfirmed():
    """SPEC §6.5: TOTAL_UNCONFIRMED needs a grounded primary total."""
    assert agreement.check(case("ungrounded_total_unconfirmed")) == []
    evidence = evidence_with(ocr_lines=None)(case("total_unconfirmed"))
    assert agreement.check(evidence) == []


@pytest.mark.parametrize("currency", [None, "€"])
def test_currency_not_compared_when_not_recognised(currency):
    assert agreement.check(second_with(currency=currency)(case("clean_exclusive"))) == []


def test_subtotal_and_tax_are_not_compared():
    """Rev-09."""
    assert agreement.check(second_with(subtotal="99.00", tax="9.00")(case("clean_exclusive"))) == []
