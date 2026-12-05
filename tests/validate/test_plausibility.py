"""Tax, currency and date plausibility (REQ-26, REQ-27, REQ-28; SPEC §6.4). Gate: AC-23, AC-25–AC-27."""

from datetime import date

import pytest

from builders import LAYOUTS, case, cited, evidence_with, primary_with
from tallyproof.models import Field, Severity, TaxSummaryRow
from tallyproof.validate import plausibility


def codes(evidence):
    return sorted(f.code for f in plausibility.check(evidence))


def only(evidence):
    findings = plausibility.check(evidence)
    assert len(findings) == 1, findings
    return findings[0]


def null(reason="not_printed"):
    return Field(text=None, lines=[], null_reason=reason)


def row(rate, base, tax):
    return TaxSummaryRow(
        rate=cited(rate, "L08") if rate else null(),
        base=cited(base, "L08") if base else null(),
        tax=cited(tax, "L08") if tax else null(),
    )


@pytest.mark.parametrize("name", list(LAYOUTS))
def test_clean_layouts_are_plausible(name):
    """AC-23."""
    assert codes(case(name)) == []


def test_tax_summary_mismatch():
    """AC-25."""
    finding = only(case("tax_summary_mismatch"))
    assert (finding.code, finding.severity) == ("TAX_SUMMARY_MISMATCH", Severity.HARD)
    assert finding.message == (
        "Tax summary does not add up: row 1: tax 0.90 is not 6% of 10.00; "
        "the rows add up to 0.90 but the tax says 0.60."
    )


@pytest.mark.parametrize(
    "rows",
    [
        [row("6%", "10.60", "0.60")],  # base includes tax: 10.60 × 6/106 = 0.60
        [row("6%", None, "0.60")],  # a missing part makes the row N/A
        [row("6%", "10.00", None), row("0%", "3.00", "0.00")],  # sum N/A: a row tax is missing (Rev-24)
    ],
)
def test_tax_summary_rows_that_pass(rows):
    assert codes(primary_with(tax_summary=rows)(case("zero_rated_mix"))) == []


def test_tax_summary_sum_not_applicable_without_tax():
    """Rev-24: no printed tax, nothing to compare the row sum with."""
    assert codes(primary_with(tax=null())(case("zero_rated_mix"))) == []


def test_tax_rate_implausible_without_rate():
    """AC-25: tax is 10 % of the subtotal."""
    finding = only(case("tax_rate_implausible"))
    assert (finding.code, finding.severity) == ("TAX_RATE_IMPLAUSIBLE", Severity.SOFT)
    assert finding.message == "Tax 1.18 is more than 6% of the 11.79 before tax."


def test_tax_rate_not_allowed():
    assert only(case("tax_rate_not_allowed")).message == "Printed tax rate 10% is not one of 0%, 6%."


def test_tax_rate_in_summary_row_not_allowed():
    """Rev-25: a tax-summary rate is a printed rate."""
    evidence = primary_with(tax_summary=[row("10%", "6.00", "0.60")])(case("zero_rated_mix"))
    assert only(evidence).message == "Printed tax rate 10% is not one of 0%, 6%."


def test_tax_does_not_match_printed_rate():
    evidence = primary_with(tax=cited("1.00", "L06"))(case("clean_exclusive"))
    assert only(evidence).message == "Tax 1.00 does not match the printed rate 6% (expected 0.71 or 0.71)."


@pytest.mark.parametrize(
    "updates",
    [
        {"subtotal": null()},  # only the inclusive formula is computable and it holds (Rev-25)
        {"total": null()},  # only the exclusive formula is computable and it holds
        {"subtotal": null(), "total": null()},  # nothing computable
        {"discount": cited("1,0", "L05")},  # unparseable term (Rev-23)
    ],
)
def test_tax_rate_formulas_with_missing_inputs(updates):
    assert codes(primary_with(**updates)(case("clean_exclusive"))) == []


def test_tax_rate_not_applicable_without_tax_or_rate():
    assert codes(case("parking_ticket")) == []


def test_currency_not_printed():
    """AC-26 (finding part)."""
    finding = only(case("currency_not_printed"))
    assert (finding.code, finding.severity) == ("CURRENCY_NOT_PRINTED", Severity.INFO)
    assert finding.message == "No currency marker is printed on the document."


def test_currency_unrecognised():
    """AC-26 (finding part)."""
    finding = only(case("currency_unrecognised"))
    assert (finding.code, finding.message) == ("CURRENCY_UNRECOGNISED", "Currency marker '€' is not recognised.")


def test_currency_marker_any_case():
    assert codes(primary_with(currency=cited(" rm ", "L07"))(case("clean_exclusive"))) == []
    assert plausibility.currency_code(case("clean_exclusive").primary.currency) == "MYR"
    assert plausibility.currency_code(case("currency_unrecognised").primary.currency) is None


@pytest.mark.parametrize(
    ("name", "code", "severity", "message"),
    [
        ("date_invalid", "DATE_INVALID", Severity.HARD, "Date '31/02/2018' is not a valid date."),
        ("date_future", "DATE_IN_FUTURE", Severity.HARD,
         "Date 2027-03-05 is later than the reading date 2026-12-05."),
        ("date_ambiguous", "DATE_AMBIGUOUS", Severity.SOFT,
         "Date '05/25/2018' is not a valid day-first date but is valid month-first, so it is left empty."),
    ],
)
def test_date_findings(name, code, severity, message):
    """AC-27."""
    finding = only(case(name))
    assert (finding.code, finding.severity, finding.message) == (code, severity, message)


@pytest.mark.parametrize(("reference", "expected"), [(date(2018, 3, 4), []), (date(2018, 3, 3), ["DATE_IN_FUTURE"])])
def test_future_slack_uses_the_reference_date(reference, expected):
    """SPEC §6.4: later than reference date + FUTURE_DATE_SLACK_DAYS (receipt date 2018-03-05)."""
    assert codes(evidence_with(reference_date=reference)(case("clean_exclusive"))) == expected


def test_date_not_applicable_when_null():
    assert codes(primary_with(date=null())(case("clean_exclusive"))) == []


def test_dollar_is_a_recognised_marker_kept_as_printed():
    """Rev-57: no ISO code is guessed for "$"."""
    value = cited("$", "L07")
    assert plausibility.currency_code(value) == "$"
    assert codes(primary_with(currency=value)(case("clean_exclusive"))) == []


def test_marker_in_amount():
    """Rev-57: one info finding listing every amount read with a leading marker."""
    finding = only(case("marker_in_amount"))
    assert (finding.code, finding.severity) == ("MARKER_IN_AMOUNT", Severity.INFO)
    assert finding.message == "A currency marker inside an amount was ignored: total 'RM12.50'."
    evidence = case("clean_exclusive")
    rows = list(evidence.primary.line_items)
    rows[0] = rows[0].model_copy(update={"amount": cited("$3.00", "L03"), "unit_price": cited("RM1.50", "L03")})
    evidence = primary_with(line_items=rows, tax=cited("$0.71", "L06"))(evidence)
    assert only(evidence).message == (
        "A currency marker inside an amount was ignored: tax '$0.71', line 1 unit price 'RM1.50', "
        "line 1 amount '$3.00'."
    )


def test_zr_summary_row_is_zero_rated():
    """Rev-56."""
    assert codes(case("rate_without_digits")) == []
    evidence = primary_with(tax_summary=[row("ZR/OS/EZ", "10.00", "0.60")])(case("zero_rated_mix"))
    assert codes(evidence) == ["TAX_SUMMARY_MISMATCH"]
