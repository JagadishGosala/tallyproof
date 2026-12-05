"""Completeness, FAILED rules and the fail-only list (REQ-30–REQ-32; SPEC §6.1, §6.6). Gate: AC-29–AC-31."""

import pytest

from builders import CASES, COVERAGE, case, cited, evidence_with, primary_with, second_with
from tallyproof.models import Field, Severity
from tallyproof.validate import completeness, validate
from tallyproof.validate.findings import CATALOGUE


def null(reason="not_printed"):
    return Field(text=None, lines=[], null_reason=reason)


def codes(evidence):
    return [f.code for f in validate(evidence)]


def only(evidence):
    findings = validate(evidence)
    assert len(findings) == 1, findings
    return findings[0]


def test_every_code_has_a_trigger_and_a_not_applicable_case():
    """SPEC §6: every built code is triggered by one case and absent from another."""
    assert set(COVERAGE) == set(CATALOGUE) - {"CHANGE_MISMATCH"}  # CUT-1, task B4
    for code, (trigger, not_applicable) in COVERAGE.items():
        assert code in CASES[trigger].codes, code
        assert code not in CASES[not_applicable].codes, code


@pytest.mark.parametrize(
    ("name", "code", "severity", "field", "message"),
    [
        ("key_field_illegible", "FIELD_ILLEGIBLE", Severity.HARD, "date", "Date is only partly legible."),
        ("other_fields_illegible", "FIELD_ILLEGIBLE", Severity.SOFT, None,
         "Illegible or partly legible: paid, change."),
        ("total_not_printed", "KEY_FIELD_MISSING", Severity.HARD, "total",
         "Total is not printed on the document."),
        ("date_not_printed", "KEY_FIELD_MISSING", Severity.SOFT, "date", "Date is not printed on the document."),
        ("vendor_not_printed", "KEY_FIELD_MISSING", Severity.SOFT, "vendor",
         "Vendor is not printed on the document."),
        ("other_amount_unparseable", "AMOUNT_UNPARSEABLE", Severity.SOFT, None, "Could not be parsed: tax '0,71'."),
        ("extraction_failed", "EXTRACTION_FAILED", Severity.FAIL, None,
         "Extraction failed: claude exited with code 1."),
        ("blank_page", "UNREADABLE", Severity.FAIL, None,
         "No vendor, date or total could be read (vendor: not printed; date: not printed; total: not printed)."),
        ("no_evidence_hallucination", "NO_EVIDENCE", Severity.FAIL, None,
         "Nothing supports the extracted values (vendor 'SANYU STATIONERY SHOP', date '05/03/2018', "
         "total '12.50'): not found by OCR or the second read."),
        ("duplicate", "DUPLICATE", Severity.HARD, None,
         "Same file as a.png (identical contents): possible double submission."),
    ],
)
def test_messages(name, code, severity, field, message):
    finding = only(case(name))
    assert (finding.code, finding.severity, finding.field, finding.message) == (code, severity, field, message)


def test_unparseable_total():
    """AC-29."""
    finding = next(f for f in validate(case("amount_unparseable")) if f.code == "AMOUNT_UNPARSEABLE")
    assert (finding.severity, finding.field) == (Severity.HARD, "total")
    assert finding.message == "Total '12,50' could not be parsed as an amount."


def test_combined_findings_cover_items_and_tax_rows():
    """Rev-26: line item and tax summary values are among the 'other' fields."""
    evidence = case("zero_rated_mix")
    first = evidence.primary.line_items[0]
    row = evidence.primary.tax_summary[0]
    evidence = primary_with(
        line_items=[
            first.model_copy(update={"quantity": cited("2 BTL", "L03"), "unit_price": null("illegible")}),
            evidence.primary.line_items[1],
        ],
        tax_summary=[
            row.model_copy(update={"base": null("partly_legible"), "rate": cited("SR", "L08")}),
            evidence.primary.tax_summary[1],
        ],
    )(evidence)
    messages = [f.message for f in completeness.check(evidence)]
    assert messages == [
        "Illegible or partly legible: line 1 unit price, tax summary row 1 base.",
        "Could not be parsed: line 1 quantity '2 BTL', tax summary row 1 rate 'SR'.",
    ]


def test_each_key_field_gets_its_own_finding():
    evidence = primary_with(vendor=null("illegible"), date=null("illegible"))(case("clean_exclusive"))
    findings = completeness.check(evidence)
    assert [(f.code, f.field, f.severity) for f in findings] == [
        ("FIELD_ILLEGIBLE", "vendor", Severity.HARD),
        ("FIELD_ILLEGIBLE", "date", Severity.HARD),
    ]


@pytest.mark.parametrize("name", ["no_evidence_no_second", "ocr_unavailable_no_second"])
def test_no_evidence_without_second_read(name):
    """AC-31: only the fail finding is reported."""
    assert codes(case(name)) == ["NO_EVIDENCE"]


def test_ocr_unavailable_but_second_agrees():
    """AC-31 counter-case."""
    assert codes(case("ocr_unavailable_second_agrees")) == ["OCR_UNAVAILABLE"]


@pytest.mark.parametrize(
    "confirmed",
    [{"total": "12.50"}, {"date": "05/03/2018"}, {"vendor": "Sanyu Stationery Shop"}],
)
def test_one_confirmed_value_is_evidence(confirmed):
    """SPEC §6.6: any one of total, date or vendor confirmed by the second read is enough."""
    evidence = second_with(**confirmed)(case("no_evidence_hallucination"))
    assert "NO_EVIDENCE" not in codes(evidence)


@pytest.mark.parametrize(("line_number", "text"), [(1, "SANYU STATIONERY SHOP"), (2, "05/03/2018"), (7, "12.50")])
def test_one_grounded_value_is_evidence(line_number, text):
    evidence = case("no_evidence_no_second")
    lines = [
        ocr.model_copy(update={"text": text}) if number == line_number else ocr
        for number, ocr in enumerate(evidence.ocr_lines, start=1)
    ]
    assert "NO_EVIDENCE" not in codes(evidence_with(ocr_lines=lines)(evidence))


def test_fail_finding_is_the_only_finding_apart_from_duplicate():
    """SPEC §6.1: other problems are not reported; UNREADABLE comes before NO_EVIDENCE."""
    evidence = primary_with(tax=cited("0,71", "L06"), total=cited("99.00", "L07"))(
        case("no_evidence_no_second")
    )
    assert codes(evidence) == ["NO_EVIDENCE"]
    assert codes(case("duplicate_unreadable")) == ["UNREADABLE", "DUPLICATE"]
    failed = evidence_with(duplicate_of="a.png")(case("extraction_failed"))
    assert codes(failed) == ["EXTRACTION_FAILED", "DUPLICATE"]


def test_nothing_is_filled_in_or_changed():
    """AC-30 (validation part): validate does not alter the evidence or borrow second-read values."""
    for name in ("second_fills_gap", "member_discount"):
        evidence = case(name)
        before = evidence.model_dump()
        assert validate(evidence) == []
        assert evidence.model_dump() == before
    assert case("second_fills_gap").primary.subtotal.text is None
    assert case("member_discount").primary.line_items[1].quantity.text is None
