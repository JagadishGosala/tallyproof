"""Golden loader, scoring, figures and synthetic images (REQ-43, REQ-45, REQ-48; SPEC §9). Gate: AC-42, AC-44."""

from decimal import Decimal

import numpy as np
import pytest
from PIL import Image

from builders import MISSING, case, document_result, golden, golden_for
from tallyproof import config
from tallyproof.evaluation.golden import (
    FIELDS,
    GoldenError,
    currency_matches,
    key_values_right,
    load_golden,
    load_golden_set,
    score,
)
from tallyproof.evaluation.report import band_precision, field_accuracy, format_ratio
from tallyproof.evaluation.synthetic import write_synthetic
from tallyproof.models import Band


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


# --- Loader (REQ-43; AC-42) ---


def load(tmp_path, text, name="a.json"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return load_golden(path)


@pytest.mark.parametrize("text", [golden(), golden(labelled_by="ana"), golden(currency=None, subtotal=None, tax=None)])
def test_loads(tmp_path, text):
    document = load(tmp_path, text)
    assert (document.file, document.total, document.date) == ("a.png", Decimal("12.50"), "2018-03-05")
    assert document.line_items[0].quantity == Decimal("2")


@pytest.mark.parametrize(
    ("text", "names"),
    [
        (golden(verified_by=MISSING), "verified_by"),
        (golden(verified_by=""), "verified_by"),
        (golden(verified_by="claude-draft"), "verified_by"),
        (golden(total=MISSING), "total"),
        (golden(total=12.5), "total"),
        (golden(date="05/03/2018"), "date"),
        (golden(reviewer="x"), "reviewer"),
        (golden(line_item_overrides={"sku": "P004"}), "sku"),
        (golden(line_item_overrides={"amount": MISSING}), "amount"),
        (golden(line_item_overrides={"quantity": 2}), "quantity"),
        (golden(date="2018-02-30"), "date"),
        (golden(subtotal="11,79"), "subtotal"),
        (golden(currency="RM"), "currency"),
        (golden(notes=MISSING), "notes"),
        (golden(labelled_on="5 Dec"), "labelled_on"),
        (golden(line_items="none"), "line_items"),
        (golden(file=""), "file"),
    ],
)
def test_rejects(tmp_path, text, names):
    """AC-42: the error names the file and the field or key."""
    with pytest.raises(GoldenError) as caught:
        load(tmp_path, text, "bad-one.json")
    assert "bad-one.json" in str(caught.value) and names in str(caught.value)


@pytest.mark.parametrize("text", ["not json", "[1]"])
def test_rejects_non_objects(tmp_path, text):
    with pytest.raises(GoldenError, match="x.json"):
        load(tmp_path, text, "x.json")


def test_committed_golden_files_load():
    documents = load_golden_set(config.GOLDEN_DIR)
    assert len(documents) == len(list(config.GOLDEN_DIR.glob("*.json"))) > 0
    assert all(d.verified_by != "claude-draft" for d in documents)


# --- Scoring (SPEC §9.2) ---


def scored(tmp_path, evidence, text):
    return score(load(tmp_path, text), document_result(evidence, "a.png"))


def test_all_fields_right(tmp_path):
    result = scored(tmp_path, case("clean_exclusive"), golden())
    assert result == dict.fromkeys(FIELDS, True)
    assert key_values_right(result)


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"vendor": "KEDAI LAIN"}, "vendor"), ({"date": "2018-03-06"}, "date"), ({"currency": "USD"}, "currency"),
        ({"subtotal": "11.80"}, "subtotal"), ({"subtotal": None}, "subtotal"), ({"tax": "0.72"}, "tax"),
        ({"total": "12.60"}, "total"), ({"line_items": []}, "line_items"),
    ],
)
def test_one_field_wrong(tmp_path, override, field):
    result = scored(tmp_path, case("clean_exclusive"), golden(**override))
    assert result == {**dict.fromkeys(FIELDS, True), field: False}
    assert key_values_right(result) is (field not in ("vendor", "date", "total"))


def test_scoring_rules(tmp_path):
    """Vendor matching, equal decimals, both empty, currency not compared without a golden value."""
    result = scored(tmp_path, case("clean_exclusive"), golden(vendor="Sanyu Stationery Shop Sdn Bhd", total="12.5"))
    assert result["vendor"] and result["total"]
    result = scored(tmp_path, case("parking_ticket"), golden_for("parking_ticket", "a.png", currency=None))
    assert result["subtotal"] and result["tax"] and result["line_items"] and result["currency"] is None


@pytest.mark.parametrize(
    ("override", "right"),
    [
        ({"amount": "3.01"}, False), ({"quantity": "3"}, False), ({"unit_price": "1.55"}, False),
        ({"quantity": None, "unit_price": None}, True),  # not compared where golden is null
        ({"description": "PEN BLU"}, True), ({"description": "STAPLER"}, False), ({"amount": None}, False),
    ],
)
def test_line_item_rules(tmp_path, override, right):
    result = scored(tmp_path, case("clean_exclusive"), golden(line_item_overrides=override))
    assert result["line_items"] is right


def test_failed_documents_are_wrong_unless_golden_is_empty(tmp_path):
    result = scored(tmp_path, case("blank_page"), golden(subtotal=None, currency=None))
    assert (result["vendor"], result["total"], result["subtotal"], result["currency"]) == (False, False, True, None)


# --- Figures (REQ-45; AC-44; Rev-65) ---


@pytest.mark.parametrize(
    ("k", "n", "text"),
    [
        (4, 4, "4/4 (100 %), 95% lower bound 51.0 %"),
        (2, 3, "2/3 (66.7 %), 95% lower bound 20.8 %"),
        (0, 4, "0/4 (0 %), 95% lower bound 0.0 %"),
        (1, 2, "1/2 (50 %), 95% lower bound 9.5 %"),
        (0, 0, "0/0 (not measured)"),
    ],
)
def test_figure_format(k, n, text):
    assert format_ratio(k, n) == text


def test_band_precision():
    """AC-44: 3 HIGH documents of which 2 have the key values right."""
    pairs = [(Band.HIGH, True), (Band.HIGH, True), (Band.HIGH, False), (Band.MEDIUM, True)]
    assert band_precision(pairs) == {Band.FAILED: (0, 0), Band.LOW: (0, 0), Band.MEDIUM: (1, 1), Band.HIGH: (2, 3)}
    assert format_ratio(*band_precision(pairs)[Band.HIGH]).startswith("2/3 (66.7 %)")


def test_field_accuracy_leaves_out_uncompared():
    scores = [{**dict.fromkeys(FIELDS, True), "currency": None}, {**dict.fromkeys(FIELDS, False), "currency": True}]
    accuracy = field_accuracy(scores)
    assert accuracy["vendor"] == (1, 2) and accuracy["currency"] == (1, 1)


# --- Synthetic images (REQ-48) ---


def test_synthetic_images_are_the_committed_ones(tmp_path):
    """Generated once with a fixed seed: regenerating gives the same pixels."""
    written = write_synthetic(tmp_path)
    assert [p.name for p in written] == ["blank.png", "noise.png"]
    for path in written:
        with Image.open(path) as new, Image.open(config.SYNTHETIC_DIR / path.name) as committed:
            assert new.size == committed.size == config.SYNTHETIC_SIZE
            assert np.array_equal(np.asarray(new), np.asarray(committed)), path.name
    with Image.open(written[0]) as blank, Image.open(written[1]) as noise:
        assert blank.convert("L").getextrema() == (255, 255)
        assert np.asarray(noise).std() > 50
