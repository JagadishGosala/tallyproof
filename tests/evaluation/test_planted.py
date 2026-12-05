"""Planted mutations P1–P6 (REQ-47; SPEC §9.3). Gate: AC-46 (builder part)."""

import pytest

from builders import LAYOUTS, case, cited, primary_with, second_with
from tallyproof import config
from tallyproof.confidence import assign_band
from tallyproof.evaluation.planted import MUTATIONS, apply, mutate, plant, spread, tally
from tallyproof.models import Band
from tallyproof.validate import validate


def texts(primary):
    return (primary.subtotal.text, primary.tax.text, primary.total.text, len(primary.line_items))


def test_the_six_mutations():
    assert list(MUTATIONS) == ["P1", "P2", "P3", "P4", "P5", "P6"]


def test_exact_mutations_on_clean_exclusive():
    """AC-46: total 12.60; swapped; first item removed; total 125.00; tax 0.81."""
    primary = case("clean_exclusive").primary
    assert texts(mutate("P1", primary)) == ("11.79", "0.71", "12.60", 2)
    swapped = mutate("P2", primary)
    assert (swapped.subtotal, swapped.total) == (primary.total, primary.subtotal)  # text and citations
    assert mutate("P3", primary).line_items == primary.line_items[1:]
    assert texts(mutate("P4", primary)) == ("11.79", "0.71", "125.00", 2)
    assert texts(mutate("P5", primary)) == ("11.79", "0.81", "12.50", 2)
    for name in ("P1", "P4"):
        assert mutate(name, primary).total.lines == primary.total.lines  # citation kept


@pytest.mark.parametrize(
    ("name", "total", "expected"),
    [
        ("P1", "12.90", "12.00"), ("P1", "RM 12.50", "RM 12.60"), ("P1", "1,234", "1,235"), ("P1", "19", "10"),
        ("P4", "12", "120"), ("P4", "RM 1,234.50", "12345.00"), ("P4", "3.00-", "-30.00"),
    ],
)
def test_mutation_of_printed_text(name, total, expected):
    primary = primary_with(total=cited(total, "L07"))(case("clean_exclusive")).primary
    assert mutate(name, primary).total.text == expected


def test_remove_skips_zero_amounts():
    """P3: the first line item with a non-zero amount."""
    evidence = case("clean_exclusive")
    rows = list(evidence.primary.line_items)
    zero = rows[0].model_copy(update={"amount": cited("0.00", "L03")})
    primary = primary_with(line_items=[zero, rows[1]])(evidence).primary
    assert mutate("P3", primary).line_items == [zero]


@pytest.mark.parametrize(
    ("name", "updates"),
    [
        ("P1", {"total": cited("12,50", "L07")}),
        ("P2", {"subtotal": cited("12.50", "L05")}),  # equal to the total
        ("P2", {"subtotal": cited("x", "L05")}),
        ("P4", {"total": cited("12,50", "L07")}),
        ("P5", {"tax": cited("0,71", "L06")}),
        ("P3", {"line_items": []}),
    ],
)
def test_not_applicable_values(name, updates):
    primary = primary_with(**updates)(case("clean_exclusive")).primary
    assert mutate(name, primary) is None


def test_only_medium_or_high_documents_are_mutated():
    for name in ("total_mismatch", "blank_page"):
        assert plant("P1", case(name)) is None
    outcome = plant("P1", case("clean_exclusive"))
    assert (outcome.detected, outcome.flagged) == (True, True)


def test_ocr_and_second_read_are_unchanged():
    evidence = case("clean_exclusive")
    mutated = plant("P1", evidence).evidence
    assert (mutated.ocr_lines, mutated.second, mutated.reference_date) == (
        evidence.ocr_lines, evidence.second, evidence.reference_date)
    assert mutated.primary.total.text == "12.60"


def test_detected_and_flagged_definitions():
    for name in MUTATIONS:
        outcome = plant(name, case("clean_exclusive"))
        before = {f.code for f in validate(case("clean_exclusive"))}
        findings = validate(outcome.evidence)
        assert outcome.detected == (assign_band(findings, outcome.evidence) in (Band.LOW, Band.FAILED))
        assert outcome.flagged == bool({f.code for f in findings} - before)


def test_rates_over_the_clean_layouts():
    """AC-46 / PLANTED_MIN_DETECTION: P1–P4 detected, P5 flagged, for every applicable case."""
    result = tally([case(name) for name in LAYOUTS])
    for name, count in result.items():
        assert count.applicable + count.not_applicable == len(LAYOUTS), name
        assert count.applicable > 0
    assert sorted(config.PLANTED_MIN_DETECTION) == ["P1", "P2", "P3", "P4", "P5"]  # none for P6
    for name in config.PLANTED_MIN_DETECTION:
        count = result[name]
        reached = count.flagged if name == "P5" else count.detected
        assert reached / count.applicable >= config.PLANTED_MIN_DETECTION[name], (name, count)
    assert result["P3"].not_applicable >= 2  # parking_ticket, price_excl_amount_incl


def test_spread_counts_where_each_mutation_lands():
    """Rev-66: bands of the mutated copies; every applicable copy is counted once."""
    documents = [case("clean_exclusive"), case("parking_ticket")]
    result = spread(documents)
    assert list(result) == list(MUTATIONS)
    assert sum(result["P1"].values()) == 2 and result["P1"][Band.HIGH] == 0
    assert sum(result["P3"].values()) == 1  # the parking ticket has no line items
    assert sum(result["P2"].values()) == 1


# --- P6: the same misread in both reads (Rev-69) ---


def test_shared_misread_changes_both_reads_and_not_the_ocr():
    evidence = case("clean_exclusive")
    mutated = apply("P6", evidence)
    assert (mutated.primary.total.text, mutated.second.total.text) == ("12.60", "12.60")
    assert mutated.primary.total.lines == evidence.primary.total.lines
    assert mutated.ocr_lines == evidence.ocr_lines
    assert mutated.second.model_copy(update={"total": evidence.second.total}) == evidence.second
    assert mutated.primary.model_copy(update={"total": evidence.primary.total}) == evidence.primary


def test_shared_misread_keeps_each_reads_own_formatting():
    evidence = second_with(total="12.50")(primary_with(total=cited("RM 12.50", "L07"))(case("clean_exclusive")))
    mutated = apply("P6", evidence)
    assert (mutated.primary.total.text, mutated.second.total.text) == ("RM 12.60", "12.60")


@pytest.mark.parametrize(
    "change",
    [
        second_with(total=None),
        second_with(total="12,50"),
        second_with(total="99.00"),  # the reads already differ: nothing shared to misread
        lambda e: e.model_copy(update={"second": None}),
        primary_with(total=cited("12,50", "L07")),
    ],
    ids=["no-second-total", "unparseable", "different", "no-second-read", "primary-unparseable"],
)
def test_shared_misread_not_applicable(change):
    assert apply("P6", change(case("clean_exclusive"))) is None


def test_shared_misread_is_left_to_grounding_and_arithmetic():
    """The reads agree, so no disagreement finding can appear."""
    with_arithmetic = plant("P6", case("clean_exclusive"))
    codes = {f.code for f in validate(with_arithmetic.evidence)}
    assert "TOTAL_DISAGREES" not in codes and {"NOT_GROUNDED", "TOTAL_MISMATCH"} <= codes
    assert with_arithmetic.band == Band.LOW and with_arithmetic.detected

    nothing_to_add_up = plant("P6", case("parking_ticket"))
    assert [f.code for f in validate(nothing_to_add_up.evidence)] == ["NOT_GROUNDED"]
    assert nothing_to_add_up.band == Band.MEDIUM and not nothing_to_add_up.detected
    assert nothing_to_add_up.flagged
