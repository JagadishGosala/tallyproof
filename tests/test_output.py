"""CSV output (REQ-31, REQ-36–REQ-40; SPEC §8). Gate: AC-26, AC-29 (cells), AC-30, AC-36–AC-39."""

import codecs
import csv
import io

import pytest

from builders import CASES, PATCHED_MARKERS, SHA256, case, cited, document_result, primary_with
from tallyproof import config
from tallyproof.dates import Valid, parse_date
from tallyproof.models import Band, Field, Finding, Severity
from tallyproof.money import ParseError, format_amount, parse_amount, parse_quantity
from tallyproof.output import DocumentResult, write_csvs

RECEIPT_COLUMNS = [
    "review_priority", "band", "review_reasons", "file", "vendor", "date", "currency", "subtotal", "discount", "service_charge",
    "tax", "rounding", "total", "line_item_count", "missing_values", "finding_count", "finding_codes",
    "duplicate_of", "date_printed", "currency_printed", "ocr_lines", "content_size", "sharpness", "contrast",
    "sha256", "primary_source", "second_source",
]
LINE_COLUMNS = [
    "review_priority", "band", "file", "line_no", "description", "quantity", "unit_price", "amount", "grounded", "sha256",
]
AMOUNTS = ("subtotal", "discount", "service_charge", "tax", "rounding", "total")
VALUE_COLUMNS = RECEIPT_COLUMNS[4:13]


def read(path):
    return list(csv.DictReader(io.StringIO(path.read_bytes().decode("utf-8-sig"), newline="")))


def written(tmp_path, *results):
    receipts, lines = write_csvs(list(results), tmp_path / "out")
    return read(receipts), read(lines)


def one(tmp_path, evidence, **updates):
    rows, lines = written(tmp_path, document_result(evidence, **updates))
    return rows[0], lines


def test_headers_encoding_and_empty_run(tmp_path):
    """AC-36, AC-37 / §8.3: BOM, CRLF, header even with no documents."""
    receipts, lines = write_csvs([], tmp_path / "new" / "out")
    for path, columns in ((receipts, RECEIPT_COLUMNS), (lines, LINE_COLUMNS)):
        assert path.read_bytes() == codecs.BOM_UTF8 + (",".join(columns) + "\r\n").encode()
    assert (receipts.name, lines.name) == ("receipts.csv", "line_items.csv")


def test_clean_row(tmp_path):
    row, lines = one(tmp_path, case("clean_exclusive"))
    assert row == {
        "review_priority": "4", "band": "HIGH", "review_reasons": "", "file": "r.png", "vendor": "SANYU STATIONERY SHOP",
        "date": "2018-03-05", "currency": "MYR", "subtotal": "11.79", "discount": "", "service_charge": "",
        "tax": "0.71", "rounding": "", "total": "12.50", "line_item_count": "2", "missing_values": "",
        "finding_count": "0", "finding_codes": "", "duplicate_of": "", "date_printed": "05/03/2018",
        "currency_printed": "RM", "ocr_lines": "7", "content_size": "407x756", "sharpness": "4568.5",
        "contrast": "44.0", "sha256": SHA256, "primary_source": "claude-code-claude-sonnet-5/primary-v2",
        "second_source": "gemini-gemini-3.5-flash-lite/second-v2",
    }
    assert [(r["line_no"], r["description"], r["quantity"], r["unit_price"], r["amount"], r["grounded"])
            for r in lines] == [
        ("1", "PEN BLUE", "2", "1.50", "3.00", "yes"),
        ("2", "FILE A4", "1", "8.79", "8.79", "yes"),
    ]
    assert {(r["band"], r["file"], r["sha256"]) for r in lines} == {("HIGH", "r.png", SHA256)}


def test_negative_amounts_and_unknown_values(tmp_path):
    """AC-37: '12.50-' is -12.50; unknown is an empty cell, never 0."""
    row, lines = one(tmp_path, case("credit_note"))
    assert (row["total"], row["subtotal"], row["tax"]) == ("-12.50", "-11.79", "-0.71")
    assert lines[0]["quantity"] == "-1" and lines[0]["amount"] == "-5.00"
    row, _ = one(tmp_path, case("parking_ticket"))
    assert (row["subtotal"], row["tax"], row["line_item_count"]) == ("", "", "0")


def _formatted(text, kind):
    if text is None:
        return ""
    try:
        return format_amount(parse_quantity(text) if kind == "quantity" else parse_amount(text))
    except ParseError:
        return ""


@pytest.mark.parametrize("name", list(CASES))
def test_value_cells_come_only_from_parsed_primary_text(name, tmp_path, monkeypatch):
    """AC-30 / REQ-31, REQ-32, REQ-37."""
    for marker, iso in PATCHED_MARKERS.get(name, {}).items():
        monkeypatch.setitem(config.CURRENCY_MARKERS, marker, iso)
    evidence = case(name)
    result = document_result(evidence)
    rows, lines = written(tmp_path, result)
    row, primary = rows[0], evidence.primary
    if result.band == Band.FAILED:
        assert [row[c] for c in VALUE_COLUMNS + ["line_item_count", "date_printed", "currency_printed"]] == [""] * 12
        assert lines == []
        return
    assert row["vendor"] == (primary.vendor.text or "")
    parsed = parse_date(primary.date.text) if primary.date.text else None
    assert row["date"] == (parsed.value.isoformat() if isinstance(parsed, Valid) else "")
    assert row["currency"] == config.CURRENCY_MARKERS.get((primary.currency.text or "").upper(), "")
    for column in AMOUNTS:
        assert row[column] == _formatted(getattr(primary, column).text, "amount"), column
    if evidence.duplicate_of:
        assert lines == []
        return
    assert len(lines) == len(primary.line_items) == int(row["line_item_count"])
    for written_row, item in zip(lines, primary.line_items):
        assert written_row["quantity"] == _formatted(item.quantity.text, "quantity")
        assert written_row["unit_price"] == _formatted(item.unit_price.text, "amount")
        assert written_row["amount"] == _formatted(item.amount.text, "amount")


def test_named_never_invent_cases(tmp_path):
    """AC-30."""
    _, lines = one(tmp_path, case("member_discount"))
    assert lines[1]["description"] == "MEMBER DISC" and lines[1]["quantity"] == ""
    row, _ = one(tmp_path, case("second_fills_gap"))
    assert row["subtotal"] == "" and "subtotal: not printed" in row["missing_values"]


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("currency_not_printed", "currency: not printed"),  # AC-26
        ("currency_unrecognised", "currency: currency marker not recognised ('€')"),
        ("amount_unparseable", "total: could not be parsed ('12,50')"),  # AC-29
        ("key_field_illegible", "date: partly legible"),
        ("date_ambiguous", "date: ambiguous date order ('05/25/2018')"),
        ("date_invalid", "date: invalid date ('31/02/2018')"),
        ("vendor_not_printed", "vendor: not printed"),
    ],
)
def test_missing_values(tmp_path, name, expected):
    row, _ = one(tmp_path, case(name))
    assert expected in row["missing_values"].split("; ")
    assert row[expected.split(":")[0]] == ""


def test_missing_values_order_and_currency_printed(tmp_path):
    row, _ = one(tmp_path, case("parking_ticket"))
    assert row["missing_values"] == "subtotal: not printed; tax: not printed"
    row, _ = one(tmp_path, case("currency_unrecognised"))
    assert row["currency_printed"] == "€"


@pytest.mark.parametrize(
    "name", ["blank_page", "no_evidence_hallucination", "no_evidence_no_second", "ocr_unavailable_no_second"]
)
def test_failed_rows_are_empty(tmp_path, name):
    """AC-31 (CSV part)."""
    row, lines = one(tmp_path, case(name))
    assert row["band"] == "FAILED" and lines == []
    assert all(row[c] == "" for c in VALUE_COLUMNS + ["line_item_count"])
    assert row["missing_values"] == "; ".join(
        f"{f}: withheld (document failed)" for f in ("vendor", "date", "currency", "subtotal", "tax", "total")
    )


def test_ocr_unavailable_with_agreeing_second_read_keeps_values(tmp_path):
    """AC-31 counter-case."""
    row, lines = one(tmp_path, case("ocr_unavailable_second_agrees"))
    assert (row["band"], row["total"], row["ocr_lines"]) == ("MEDIUM", "12.50", "0")
    assert [line["grounded"] for line in lines] == ["", ""]


def test_ungrounded_line_is_marked(tmp_path):
    _, lines = one(tmp_path, case("line_item_not_grounded"))
    assert [line["grounded"] for line in lines] == ["no", "yes"]


def test_document_without_a_response(tmp_path):
    """A file that never reached extraction: no sources, OCR count or quality."""
    failed = Finding(code="EXTRACTION_FAILED", severity=Severity.FAIL, message="Extraction failed: x.")
    result = DocumentResult(rel_path="scan.pdf", sha256=SHA256, band=Band.FAILED, findings=[failed])
    rows, lines = written(tmp_path, result)
    row = rows[0]
    assert (row["band"], row["review_reasons"], row["finding_count"]) == ("FAILED", "Extraction failed: x.", "1")
    assert [row[c] for c in ("ocr_lines", "content_size", "sharpness", "contrast", "primary_source")] == [""] * 5
    assert row["missing_values"].startswith("vendor: withheld (document failed)")
    assert lines == []


def test_review_reasons_order(tmp_path):
    """AC-39: hard before soft before info; codes in the same order."""
    findings = [
        Finding(code="C_INFO", severity=Severity.INFO, message="third"),
        Finding(code="B_SOFT", severity=Severity.SOFT, message="second"),
        Finding(code="A_HARD", severity=Severity.HARD, message="first"),
    ]
    row, _ = one(tmp_path, case("clean_exclusive"), findings=findings, band=Band.LOW)
    assert row["review_reasons"] == "first | second | third"
    assert row["finding_codes"] == "A_HARD;B_SOFT;C_INFO"
    assert row["finding_count"] == "3"
    evidence = primary_with(paid=Field(text=None, lines=[], null_reason="illegible"))(case("total_mismatch"))
    row, _ = one(tmp_path, evidence)
    assert row["finding_codes"] == "TOTAL_MISMATCH;FIELD_ILLEGIBLE"
    assert row["review_reasons"].startswith("Subtotal 11.79 + tax 0.71 = 12.50 but the total says 12.60. | ")


def test_sort_order(tmp_path):
    """AC-38 / §8.3: band, then more findings first, then file name; lines follow."""
    soft = Finding(code="S", severity=Severity.SOFT, message="m")

    def result(name, band, count):
        return document_result(case("clean_exclusive"), name, band=band, findings=[soft] * count)

    rows, lines = written(
        tmp_path,
        result("e-high.png", Band.HIGH, 0),
        result("d-medium.png", Band.MEDIUM, 1),
        result("c-low-few.png", Band.LOW, 1),
        result("b-low-many.png", Band.LOW, 3),
        result("z-failed.png", Band.FAILED, 1),
        result("a-low-few.png", Band.LOW, 1),
        result("B-medium.png", Band.MEDIUM, 1),
    )
    order = [
        "z-failed.png", "b-low-many.png", "a-low-few.png", "c-low-few.png",
        "B-medium.png", "d-medium.png", "e-high.png",
    ]
    assert [r["file"] for r in rows] == order
    assert [r["file"] for r in lines] == [name for name in order if name != "z-failed.png" for _ in range(2)]
    assert [r["line_no"] for r in lines] == ["1", "2"] * 6


@pytest.mark.parametrize("start", ["=", "+", "@", "-"])
def test_text_cells_cannot_start_a_formula(tmp_path, start):
    """Text cells get a leading apostrophe."""
    text = f"{start}HYPERLINK(1)"
    evidence = case("clean_exclusive")
    rows_in = list(evidence.primary.line_items)
    rows_in[0] = rows_in[0].model_copy(update={"description": cited(text, "L03")})
    evidence = primary_with(
        vendor=cited(text, "L01"), line_items=rows_in, currency=cited(text, "L07"), date=cited(text, "L02")
    )(evidence)
    findings = [Finding(code="X", severity=Severity.SOFT, message=text)]
    result = document_result(evidence, f"{start}file.png", findings=findings, band=Band.MEDIUM,
                             duplicate_of=None)
    rows, lines = written(tmp_path, result)
    for column in ("vendor", "review_reasons", "file", "date_printed", "currency_printed"):
        assert rows[0][column].startswith("'" + start), column
    assert lines[0]["description"] == "'" + text and lines[0]["file"] == f"'{start}file.png"


def test_amount_cells_are_not_escaped(tmp_path):
    """Negative amounts stay numbers."""
    row, lines = one(tmp_path, case("credit_note"))
    assert row["total"] == "-12.50"
    assert (lines[0]["quantity"], lines[0]["unit_price"], lines[0]["amount"]) == ("-1", "5.00", "-5.00")


def test_quoting_is_minimal_and_text_survives(tmp_path):
    evidence = primary_with(vendor=cited('KEDAI "A", B', "L01"))(case("clean_exclusive"))
    receipts, _ = write_csvs([document_result(evidence, findings=[], band=Band.HIGH)], tmp_path)
    assert ',"KEDAI ""A"", B",' in receipts.read_text(encoding="utf-8-sig")
    assert ",2018-03-05," in receipts.read_text(encoding="utf-8-sig")


def test_same_results_give_identical_bytes(tmp_path):
    """REQ-20: input order does not matter and there are no run timestamps."""
    results = [document_result(case(n), f"{n}.png") for n in ("total_mismatch", "clean_exclusive", "blank_page")]
    first = [p.read_bytes() for p in write_csvs(results, tmp_path / "a")]
    second = [p.read_bytes() for p in write_csvs(list(reversed(results)), tmp_path / "b")]
    assert first == second


@pytest.mark.parametrize("start", ["=", "+", "@", "-"])
def test_duplicate_of_and_source_cells_cannot_start_a_formula(tmp_path, start):
    """AC-37 area / REQ-39, Rev-54: the original's name and both source columns are escaped too."""
    row, _ = one(
        tmp_path,
        case("clean_exclusive"),
        duplicate_of=f"{start}original.png",
        primary_source=f"{start}primary",
        second_source=f"{start}second",
    )
    assert row["duplicate_of"] == f"'{start}original.png"
    assert row["primary_source"] == f"'{start}primary"
    assert row["second_source"] == f"'{start}second"


def test_dollar_receipt_values(tmp_path):
    """Rev-55, Rev-57: "$" is shown as printed; marker and tax code are not part of the amounts."""
    evidence = case("clean_exclusive")
    rows_in = list(evidence.primary.line_items)
    rows_in[0] = rows_in[0].model_copy(update={"amount": cited("$3.00 SR", "L03")})
    evidence = primary_with(currency=cited("$", "L07"), total=cited("$12.50", "L07"), line_items=rows_in)(evidence)
    row, lines = one(tmp_path, evidence)
    assert (row["currency"], row["total"], lines[0]["amount"]) == ("$", "12.50", "3.00")


def test_review_priority_makes_a_plain_sort_put_the_work_first(tmp_path):
    """AC-38 / Rev-73: 1 FAILED, 2 LOW, 3 MEDIUM, 4 HIGH, in both files."""
    bands = [Band.HIGH, Band.FAILED, Band.MEDIUM, Band.LOW]
    results = [
        document_result(case("clean_exclusive"), f"{n}.png", findings=[], band=band) for n, band in enumerate(bands)
    ]
    receipts, lines = written(tmp_path, *results)
    priority = {"FAILED": "1", "LOW": "2", "MEDIUM": "3", "HIGH": "4"}
    for table in (receipts, lines):
        assert all(row["review_priority"] == priority[row["band"]] for row in table)
        assert sorted(table, key=lambda row: int(row["review_priority"])) == table  # already in that order
    assert [row["review_priority"] for row in receipts] == ["1", "2", "3", "4"]
