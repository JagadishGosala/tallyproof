"""Grounding findings (REQ-24; SPEC §6.2). Gate: AC-21, AC-22."""

import pytest

from builders import case, cited, evidence_with, primary_with, second_with
from tallyproof.models import Severity
from tallyproof.validate import grounding


def codes(evidence):
    return sorted(f.code for f in grounding.check(evidence))


def only(evidence):
    findings = grounding.check(evidence)
    assert len(findings) == 1, findings
    return findings[0]


def test_confusables_are_grounded():
    """AC-21: OCR 'TOTAL RM 1O.5O' grounds 10.50; 'STAT1ONERY' grounds the vendor."""
    assert codes(case("grounding_confusables")) == []


def test_digit_boundary():
    """AC-21: 12.50 is not grounded by a line that says 112.50."""
    finding = only(case("grounding_boundary"))
    assert (finding.code, finding.field, finding.severity) == ("NOT_GROUNDED", "total", Severity.SOFT)
    assert finding.message == "Total '12.50' was not found on the cited OCR line(s) L07."


def test_bad_citation_names_the_line():
    """AC-21: a cited line id that does not exist is named in the message."""
    finding = only(case("bad_citation"))
    assert (finding.code, finding.field) == ("NOT_GROUNDED", "vendor")
    assert finding.message == (
        "Vendor 'SANYU STATIONERY SHOP' was not found on the cited OCR line(s) L99 (no such line)."
    )


def test_no_citation():
    """SPEC §6.2: a value with no valid cited line is not grounded."""
    evidence = primary_with(date=cited("05/03/2018"))(case("clean_exclusive"))
    assert only(evidence).message == "Date '05/03/2018' was not found: no OCR line was cited."


def test_one_valid_cited_line_is_enough():
    """SPEC §6.2: the value only has to match one valid cited line; missing ids are ignored."""
    evidence = primary_with(total=cited("12.50", "L99", "L02", "L07"))(case("clean_exclusive"))
    assert codes(evidence) == []


def test_total_unsupported_when_unconfirmed():
    """AC-22: ungrounded total and null second total."""
    finding = only(case("ungrounded_total_unconfirmed"))
    assert (finding.code, finding.severity) == ("TOTAL_UNSUPPORTED", Severity.HARD)
    assert finding.message == "Total '12.50' was not found in the OCR text and the second read did not confirm it."


def test_total_unsupported_without_second_read():
    """SPEC §6.2: an unavailable second read does not confirm the total."""
    evidence = evidence_with(second=None)(case("ungrounded_total_unconfirmed"))
    assert codes(evidence) == ["TOTAL_UNSUPPORTED"]


def test_total_that_differs_from_second_read_is_not_unsupported():
    """SPEC §6.2: TOTAL_UNSUPPORTED and NOT_GROUNDED (total) are N/A when the totals differ."""
    evidence = second_with(total="99.00")(case("ungrounded_total_unconfirmed"))
    assert codes(evidence) == []


def test_ocr_unavailable():
    """SPEC §6.2: without OCR no field is checked; a confirmed total is not unsupported."""
    finding = only(case("ocr_unavailable_second_agrees"))
    assert (finding.code, finding.severity) == ("OCR_UNAVAILABLE", Severity.SOFT)
    assert finding.message == "OCR found no text, so no value could be checked against the printed text."


def test_ocr_unavailable_and_total_unconfirmed():
    findings = grounding.check(case("ocr_unavailable_total_unconfirmed"))
    assert [f.code for f in findings] == ["OCR_UNAVAILABLE", "TOTAL_UNSUPPORTED"]
    assert findings[1].message == (
        "Total '12.50' could not be checked (no OCR text) and the second read did not confirm it."
    )


def test_line_item_message():
    """SPEC §6.2: one finding naming the line and the ungrounded value."""
    finding = only(case("line_item_not_grounded"))
    assert finding.message == (
        "Line item values were not found on their cited OCR lines: line 1 (PEN BLUE: amount '3.00')."
    )


def test_line_items_message_names_three():
    """SPEC §6.2: first 3 named, then 'and N more'."""
    message = only(case("many_items_not_grounded")).message
    assert "line 1 (ITEM A" in message and "line 3 (ITEM C" in message
    assert "line 4" not in message
    assert message.endswith("and 2 more.")


def test_tax_summary_is_one_finding():
    finding = only(case("tax_summary_not_grounded"))
    assert (finding.code, finding.field) == ("NOT_GROUNDED", "tax_summary")
    assert finding.message == (
        "Tax summary value(s) '6%', '10.00', '0.60' were not found on their cited OCR lines."
    )


@pytest.mark.parametrize(
    ("field", "value", "line_id"),
    [
        ("total", "RM 12.50", "L07"),  # marker not part of the digits form
        ("currency", "rm", "L07"),  # marker, any case
        ("tax_rate", "6 %", "L06"),
        ("date", "05-03-2018", "L02"),  # separators ignored
        ("vendor", "sanyu  stationery", "L01"),  # substring after normalisation
        ("vendor", "SANYU STATIONARY SHOP", "L01"),  # one letter off: ratio match
    ],
)
def test_grounded_forms(field, value, line_id):
    """SPEC §6.2 matching rules."""
    evidence = primary_with(**{field: cited(value, line_id)})(case("clean_exclusive"))
    assert [f for f in grounding.check(evidence) if f.field == field] == []


@pytest.mark.parametrize(
    ("field", "value", "line_id"),
    [
        ("total", "2.50", "L07"),  # digit immediately before
        ("total", "12.5", "L07"),  # digit immediately after
        ("currency", "M", "L07"),  # preceded by a letter
        ("date", "5/03/2018", "L02"),  # digit immediately before
        ("vendor", "KEDAI RUNCIT", "L01"),
    ],
)
def test_not_grounded_forms(field, value, line_id):
    evidence = primary_with(**{field: cited(value, line_id)})(case("clean_exclusive"))
    if field == "total":  # an ungrounded total is only NOT_GROUNDED when the second read confirms it
        evidence = second_with(total=value)(evidence)
    assert [f.field for f in grounding.check(evidence) if f.code == "NOT_GROUNDED"] == [field]


def test_wrapped_description_is_grounded():
    """Rev-52: the cited lines are joined with single spaces, in citation order."""
    assert codes(case("wrapped_description")) == []


@pytest.mark.parametrize(
    "line_ids",
    [
        ("L01", "L02"),  # unrelated lines
        ("L04", "L03"),  # the right lines in the wrong order
        ("L03",),  # only part of it
        ("L04",),
    ],
)
def test_wrapped_description_needs_the_right_lines_in_order(line_ids):
    evidence = case("wrapped_description")
    row = evidence.primary.line_items[0].model_copy(
        update={"description": cited("KINGS SAFETY SHOES KWD 805", *line_ids)}
    )
    assert codes(primary_with(line_items=[row])(evidence)) == ["LINE_ITEMS_NOT_GROUNDED"]


def test_missing_ids_are_skipped_when_joining():
    evidence = case("wrapped_description")
    row = evidence.primary.line_items[0].model_copy(
        update={"description": cited("KINGS SAFETY SHOES KWD 805", "L03", "L99", "L04")}
    )
    assert codes(primary_with(line_items=[row])(evidence)) == []


def test_joining_does_not_merge_digits_across_lines():
    """The single space keeps two lines apart: "12." and "50" are not 12.50."""
    evidence = case("clean_exclusive")
    lines = [
        ocr.model_copy(update={"text": {"L06": "TOTAL RM 12.", "L07": "50"}.get(ocr.id, ocr.text)})
        for ocr in evidence.ocr_lines
    ]
    evidence = evidence.model_copy(update={"ocr_lines": lines})
    evidence = primary_with(total=cited("12.50", "L06", "L07"))(evidence)
    assert "NOT_GROUNDED" in [f.code for f in grounding.check(evidence) if f.field == "total"]


# --- Rev-58: a value without digits is matched as text ---


@pytest.mark.parametrize(
    ("value", "line_text", "grounded"),
    [
        ("ZR/OS/EZ", "ZR/OS/EZ", True),
        ("SR @ A", "sr @ a  0.00", True),
        ("ZR", "ZR 3.00 0.00", True),  # the line has digits; the value is still found
        ("ZR/OS/EZ", "SR 6.00", False),
        ("SR @ A", "SR @ B", False),  # exact, not approximate
    ],
)
def test_rate_without_digits(value, line_text, grounded):
    lines = [case("clean_exclusive").ocr_lines[0].model_copy(update={"text": line_text})]
    assert grounding.is_grounded(lines, cited(value, "L01"), "number") is grounded


def test_number_matching_is_unchanged_for_misread_digits():
    """The OCR really lacks these values, so they stay ungrounded."""
    for value, line_text in [("7.74", "774"), ("9.61", "196"), ("@6%", "S=GST 06%:"), ("20.38", "20 38")]:
        lines = [case("clean_exclusive").ocr_lines[0].model_copy(update={"text": line_text})]
        assert not grounding.is_grounded(lines, cited(value, "L01"), "number"), value


# --- Rev-60: a listed tax code is removed before the O/S confusables are mapped ---


@pytest.mark.parametrize(
    ("value", "line_text", "grounded"),
    [
        ("67.67", "TOTAL 67.67S", True),
        ("67.67 S", "TOTAL 67.67S", True),
        ("67.67", "67.67SR 1", True),
        ("9.35", "9.35ZR", True),
        ("67.67", "RM67.67S", True),
        ("67.675", "TOTAL 67.67S", False),  # the S is a code, not a 5
        ("12.5", "TOTAL 12.5S", False),  # not two decimals: the S stays and reads as 5
        ("12.55", "TOTAL 12.5S", True),
        ("10.50", "TOTAL 1O.5O", True),  # confusables still work
    ],
)
def test_tax_code_on_the_ocr_line(value, line_text, grounded):
    lines = [case("clean_exclusive").ocr_lines[0].model_copy(update={"text": line_text})]
    assert grounding.is_grounded(lines, cited(value, "L01"), "number") is grounded


# --- Rev-62: a date printed straight against the time ---


@pytest.mark.parametrize(
    ("value", "line_text", "grounded"),
    [
        ("18/01/2018", "ORD #90 -REG #19- 18/01/201817:09:21", True),
        ("22 Mar 18", "22 Mar 1812:44:00 PM", True),
        ("20/08/17", "20/08/1712:48", True),
        ("14/02/2018", "14/02/20185:3744PM", True),
        ("23/2/2018", "Date:23/2/201820:04:08", True),
        ("2018-01-18", "2018-01-1809:00", True),
        ("30/01/2018", "30/01/20181448:23", False),  # not a readable time
        ("18/01/2018", "18/01/20181", False),
        ("18/01/2018", "18/01/201899:99", False),  # not a time of day
        ("18/01/20", "18/01/201817:09:21", False),  # a shorter year is not the printed date
        ("8/01/2018", "18/01/201817:09", False),  # digit before
        ("28/04/2017", "20/04/201711:01:38AM", False),
    ],
)
def test_date_followed_by_time(value, line_text, grounded):
    lines = [case("clean_exclusive").ocr_lines[0].model_copy(update={"text": line_text})]
    assert grounding.is_grounded(lines, cited(value, "L01"), "date") is grounded


def test_time_rule_is_for_dates_only():
    lines = [case("clean_exclusive").ocr_lines[0].model_copy(update={"text": "12.5017:00"})]
    assert not grounding.is_grounded(lines, cited("12.50", "L01"), "number")


# --- Rev-63: how much an ungrounded value matters ---

UNGROUNDED = {
    "vendor": "KEDAI LAIN", "date": "09/09/2017", "subtotal": "55.55", "tax": "5.55",
    "service_charge": "7.77", "tax_rate": "9%", "discount": "3.33", "currency": "MYR",
    "paid": "88.88", "change": "4.44", "rounding": "0.03",
}


@pytest.mark.parametrize(
    ("field", "severity"),
    [
        ("vendor", Severity.SOFT), ("date", Severity.SOFT), ("subtotal", Severity.SOFT), ("tax", Severity.SOFT),
        ("service_charge", Severity.SOFT),  # in neither list: stays soft
        ("tax_rate", Severity.INFO),  # Rev-64
        ("discount", Severity.INFO), ("currency", Severity.INFO), ("paid", Severity.INFO),
        ("change", Severity.INFO), ("rounding", Severity.INFO),
    ],
)
def test_not_grounded_severity_by_field(field, severity):
    evidence = primary_with(**{field: cited(UNGROUNDED[field], "L04")})(case("clean_exclusive"))
    found = [f for f in grounding.check(evidence) if f.field == field]
    assert [(f.code, f.severity) for f in found] == [("NOT_GROUNDED", severity)]


def test_total_is_soft_and_tax_summary_and_lines_are_info():
    assert only(case("grounding_boundary")).severity == Severity.SOFT  # total
    assert only(case("tax_summary_not_grounded")).severity == Severity.INFO
    assert only(case("line_item_not_grounded")).severity == Severity.INFO
    assert only(case("ungrounded_total_unconfirmed")).severity == Severity.HARD  # unchanged
