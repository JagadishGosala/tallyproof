"""The case harness: every CASES entry gives exactly its finding codes; the catalogue (SPEC §6)."""

import pytest

from builders import CASES, PATCHED_MARKERS, case
from tallyproof import config
from tallyproof.confidence import assign_band
from tallyproof.models import Severity
from tallyproof.validate import validate
from tallyproof.validate.findings import CATALOGUE, make

HARD, SOFT, FAIL, INFO = Severity.HARD, Severity.SOFT, Severity.FAIL, Severity.INFO

# SPEC §6: code → (severity, severity when the finding is about a key field named in §6.6).
SPEC_SEVERITIES = {
    "OCR_UNAVAILABLE": SOFT,
    "NOT_GROUNDED": SOFT,
    "LINE_ITEMS_NOT_GROUNDED": INFO,
    "TOTAL_UNSUPPORTED": HARD,
    "LINE_AMOUNT_MISMATCH": SOFT,
    "LINE_AMOUNT_MISSING": SOFT,
    "LINES_MISMATCH": HARD,
    "TOTAL_MISMATCH": HARD,
    "ROUNDING_TOO_LARGE": HARD,
    "CHANGE_MISMATCH": SOFT,
    "TAX_SUMMARY_MISMATCH": HARD,
    "TAX_RATE_IMPLAUSIBLE": SOFT,
    "CURRENCY_NOT_PRINTED": INFO,
    "CURRENCY_UNRECOGNISED": SOFT,
    "DATE_INVALID": HARD,
    "DATE_AMBIGUOUS": SOFT,
    "DATE_IN_FUTURE": HARD,
    "SECOND_READ_UNAVAILABLE": SOFT,
    "TOTAL_DISAGREES": HARD,
    "TOTAL_UNCONFIRMED": SOFT,
    "DATE_DISAGREES": SOFT,
    "DATE_UNCONFIRMED": SOFT,
    "VENDOR_DISAGREES": SOFT,
    "CURRENCY_DISAGREES": SOFT,
    "KEY_FIELD_MISSING": SOFT,
    "FIELD_ILLEGIBLE": SOFT,
    "AMOUNT_UNPARSEABLE": SOFT,
    "EXTRACTION_FAILED": FAIL,
    "UNREADABLE": FAIL,
    "NO_EVIDENCE": FAIL,
    "DUPLICATE": HARD,
    "MARKER_IN_AMOUNT": INFO,
}


def test_catalogue_has_every_spec_code():
    """REQ-23: the catalogue holds exactly the SPEC §6 codes, with their severities."""
    assert {code: spec.severity for code, spec in CATALOGUE.items()} == SPEC_SEVERITIES
    assert all(spec.template for spec in CATALOGUE.values())


def test_make_formats_message_and_keeps_braces_in_values():
    """REQ-23: a finding has code, severity, field and a message with the actual values."""
    finding = make("CURRENCY_UNRECOGNISED", field="currency", text="{$}")
    assert (finding.code, finding.severity, finding.field) == ("CURRENCY_UNRECOGNISED", SOFT, "currency")
    assert "'{$}'" in finding.message


@pytest.mark.parametrize("name", list(CASES))
def test_case_codes(name, monkeypatch):
    """AC-21–AC-31: the finding codes of a case are exactly its CASES codes (duplicates counted)."""
    for marker, code in PATCHED_MARKERS.get(name, {}).items():
        monkeypatch.setitem(config.CURRENCY_MARKERS, marker, code)
    evidence = case(name)
    findings = validate(evidence)
    assert assign_band(findings, evidence) == CASES[name].band  # AC-33
    assert sorted(f.code for f in findings) == sorted(CASES[name].codes), [f.message for f in findings]
    for finding in findings:
        assert finding.message
        spec = CATALOGUE[finding.code]
        assert finding.severity in (spec.severity, spec.key_severity, spec.minor_severity)
