"""Arithmetic findings (REQ-25; SPEC §6.3). Gate: AC-23, AC-24."""

import pytest

from builders import LAYOUTS, case, cited, primary_with
from tallyproof.models import Field, Severity
from tallyproof.validate import arithmetic


def codes(evidence):
    return sorted(f.code for f in arithmetic.check(evidence))


def only(evidence):
    findings = arithmetic.check(evidence)
    assert len(findings) == 1, findings
    return findings[0]


def null(reason="not_printed"):
    return Field(text=None, lines=[], null_reason=reason)


@pytest.mark.parametrize("name", list(LAYOUTS))
def test_clean_layouts_reconcile(name):
    """AC-23: every clean layout, including price_excl_amount_incl, has no arithmetic finding."""
    assert codes(case(name)) == []


def test_total_mismatch():
    """AC-24."""
    finding = only(case("total_mismatch"))
    assert (finding.code, finding.severity) == ("TOTAL_MISMATCH", Severity.HARD)
    assert finding.message == "Subtotal 11.79 + tax 0.71 = 12.50 but the total says 12.60."


def test_total_mismatch_message_lists_every_term():
    evidence = primary_with(
        discount=cited("-1.00", "L05"), service_charge=cited("2.00", "L05"), rounding=cited("0.01", "L05")
    )(case("clean_exclusive"))
    messages = {f.code: f.message for f in arithmetic.check(evidence)}
    assert messages["TOTAL_MISMATCH"] == (
        "Subtotal 11.79 - discount 1.00 + service charge 2.00 + tax 0.71 + rounding 0.01 = 13.51 "
        "but the total says 12.50."
    )


@pytest.mark.parametrize(
    "updates",
    [
        {"discount": "1.00", "total": "11.50"},  # discount subtracted
        {"discount": "-1.00", "total": "11.50"},  # |discount|
        {"discount": "1.00", "total": "12.50"},  # discount already among the lines (d = 0)
        {"total": "11.79"},  # tax-inclusive prices with a printed tax (t = 0)
        {"total": "12.51"},  # within AMOUNT_TOLERANCE
    ],
)
def test_total_combinations_that_reconcile(updates):
    """SPEC §6.3: d ∈ {D, 0}, t ∈ {T, 0}."""
    evidence = primary_with(**{k: cited(v, "L07") for k, v in updates.items()})(case("clean_exclusive"))
    assert codes(evidence) == []


def test_lines_mismatch_message():
    """AC-24: the exact message."""
    finding = only(case("lines_mismatch"))
    assert (finding.code, finding.severity) == ("LINES_MISMATCH", Severity.HARD)
    assert finding.message == "Line items add up to 45.00 but the subtotal says 46.00 and the total says 47.70."


def test_lines_mismatch_without_subtotal_uses_the_total():
    evidence = primary_with(subtotal=null(), total=cited("13.00", "L07"))(case("clean_exclusive"))
    assert only(evidence).message == "Line items add up to 11.79 but the total says 13.00."


def test_lines_mismatch_without_total_uses_the_subtotal():
    evidence = primary_with(total=null(), subtotal=cited("13.00", "L05"))(case("clean_exclusive"))
    assert only(evidence).message == "Line items add up to 11.79 but the subtotal says 13.00."


@pytest.mark.parametrize(
    "updates",
    [
        {"subtotal": null(), "total": null()},  # nothing to compare with
        {"subtotal": cited("11,79", "L05"), "total": null()},  # unparseable counts as missing (Rev-23)
    ],
)
def test_lines_mismatch_not_applicable(updates):
    assert codes(primary_with(**updates)(case("clean_exclusive"))) == []


@pytest.mark.parametrize("name", ["discount", "service_charge", "tax", "rounding"])
def test_unparseable_term_makes_sums_not_applicable(name):
    """Rev-23: a printed term that cannot be parsed is not treated as 0."""
    evidence = primary_with(**{name: cited("1,5", "L06"), "total": cited("99.00", "L07")})(
        case("clean_exclusive")
    )
    assert codes(evidence) == []


def test_line_amount_mismatch():
    """AC-24: names the line and the numbers."""
    finding = only(case("line_amount_mismatch"))
    assert (finding.code, finding.severity) == ("LINE_AMOUNT_MISMATCH", Severity.SOFT)
    assert finding.message == "Line 1 (NASI LEMAK): 2 × 3.50 = 7.00 but the printed amount is 6.50."


def test_line_amount_mismatch_not_applicable_without_quantities():
    """SPEC §6.3: N/A when quantity or unit price is missing on every line."""
    assert codes(case("no_quantities")) == []


def test_line_amount_missing():
    finding = only(case("line_amount_missing"))
    assert (finding.code, finding.severity) == ("LINE_AMOUNT_MISSING", Severity.SOFT)
    assert finding.message == (
        "1 of 2 line items have no readable amount (line 1: PEN BLUE), so line totals cannot be checked."
    )


def test_rounding_too_large():
    """AC-24."""
    finding = only(case("rounding_too_large"))
    assert (finding.code, finding.severity) == ("ROUNDING_TOO_LARGE", Severity.HARD)
    assert finding.message == "Rounding adjustment 0.12 is larger than 0.05."


def test_rows_printed_without_amount_reconcile():
    """Rev-30: a not_printed amount counts as 0 in L and is not a missing amount."""
    assert codes(case("rows_without_amount")) == []


def test_rows_printed_without_amount_do_not_hide_a_line_mismatch():
    """Rev-30: LINES_MISMATCH still applies, with those rows as 0."""
    evidence = primary_with(subtotal=cited("13.00", "L07"), total=cited("13.71", "L09"))(case("rows_without_amount"))
    messages = {f.code: f.message for f in arithmetic.check(evidence)}
    assert messages == {
        "LINES_MISMATCH": "Line items add up to 11.79 but the subtotal says 13.00 and the total says 13.71."
    }


@pytest.mark.parametrize(
    "value", [null("illegible"), null("partly_legible"), cited("8,79", "L04")], ids=["illegible", "partly", "unparseable"]
)
def test_unreadable_line_amount_is_missing(value):
    """Rev-30: illegible, partly legible and unparseable amounts are missing, and L is not computed."""
    evidence = case("clean_exclusive")
    rows = list(evidence.primary.line_items)
    rows[1] = rows[1].model_copy(update={"amount": value})
    evidence = primary_with(line_items=rows, subtotal=cited("99.00", "L05"), total=cited("99.71", "L07"))(evidence)
    assert codes(evidence) == ["LINE_AMOUNT_MISSING"]


def test_no_printed_line_amounts_is_not_applicable():
    """Rev-32: with every amount not_printed there is nothing to add up: no LINES_MISMATCH."""
    evidence = case("no_printed_amounts")
    assert all(row.amount.null_reason == "not_printed" for row in evidence.primary.line_items)
    assert codes(evidence) == []


def test_no_printed_line_amounts_still_checks_subtotal_against_total():
    """Rev-32 turns off only the lines check."""
    evidence = primary_with(total=cited("99.00", "L07"))(case("no_printed_amounts"))
    assert codes(evidence) == ["TOTAL_MISMATCH"]
