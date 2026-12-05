"""The single source of test fixtures (SPEC §11, Rev-04).

A layout is a list of printed lines. Each line becomes one numbered OCR line (L01, L02, ...)
and may carry the values the primary model "reads" from it; every value cites its line.
Values not on any line are null with `not_printed`. The second read sees the same printed
text. `case(name)` returns the Evidence for a clean layout or a named variant; `CASES` holds
each case's expected band and finding codes.

Clean layouts are hand-checked to reconcile under SPEC §6.3–§6.4 (AC-23):
  clean_exclusive         lines = subtotal 11.79; + GST 6% 0.71 = total 12.50
  clean_inclusive         lines 12.72 include GST; subtotal 12.00 + 0.72 = total 12.72
  zero_rated_mix          SR 6% on 10.00 = 0.60, ZR 0% on 3.00; 13.00 + 0.60 = 13.60
  gst_zero_period         GST 0% (July 2018); 7.50 + 0.00 = 7.50
  rounding_adj            8.98 + rounding 0.02 = 9.00
  service_charge          30.00 + SC 3.00 + GST 6% of 33.00 = 1.98 → 34.98
  member_discount         15.90 + discount line -2.00 = 13.90
  weighed_item            0.456 kg × 12.90 = 5.88; 5.88 + 3.60 = 9.48
  credit_note             negative amounts with trailing '-': -11.79 + -0.71 = -12.50
  parking_ticket          vendor, date, total only
  price_excl_amount_incl  2 × 10.00 × 1.06 = 21.20; subtotal 20.00 + GST 1.20 = 21.20

Named variants are one change to a clean layout; the numbers not mentioned are the base's.
CASES lists each variant's exact finding codes.

Grounding (B1):
  grounding_confusables   10.50 total only (nothing to add up); OCR misreads 1->1, 0->O
  grounding_boundary      OCR prints 112.50, primary says 12.50; 11.79 + 0.71 = 12.50 still
  bad_citation            clean_exclusive numbers; vendor cites L99
  ungrounded_total_unconfirmed  11.79 + 0.71 = 12.50; total cites L02; second total null
  line_item_not_grounded  OCR line 3 shows 8.00; primary says 3.00 (3.00 + 8.79 = 11.79)
  many_items_not_grounded 5 x (1 x 1.00 = 1.00) = subtotal 5.00 = total 5.00
  tax_summary_not_grounded      zero_rated_mix numbers; OCR line of the SR row is unreadable
  ocr_unavailable_second_agrees       clean_exclusive numbers; no OCR
  ocr_unavailable_total_unconfirmed   clean_exclusive numbers; no OCR; second total null

Arithmetic and plausibility (B2):
  total_mismatch          lines 11.79 = subtotal; 11.79 + 0.71 = 12.50, printed total 12.60;
                          tax 0.71 is still 6% of 11.79 (0.7074)
  lines_mismatch          lines 20.00 + 25.00 = 45.00, subtotal 46.00; 46.00 + SC 1.70 = 47.70
                          (so TOTAL_MISMATCH does not fire); 45.00 + 1.70 = 46.70, not 47.70
  line_amount_mismatch    2 x 3.50 = 7.00 (7.42 with 6%), printed 6.50 = subtotal = total
  rounding_too_large      8.98 + rounding 0.12 = 9.10; 0.12 > 0.05
  line_amount_missing     PEN amount illegible; 11.79 + 0.71 = 12.50 still
  rows_without_amount     two rows printed with no amount count 0: 3.00 + 0 + 8.79 + 0 = 11.79;
                          11.79 + 0.71 = 12.50
  no_printed_amounts      no row has an amount, so lines are not compared (Rev-32);
                          11.79 + 0.71 = 12.50
  no_quantities           clean_exclusive numbers with no quantity or unit price on any line
  tax_summary_mismatch    SR row tax 0.90, but 6% of 10.00 = 0.60 (inclusive 0.57); rows add to
                          0.90, TOTAL GST says 0.60; 13.00 + 0.60 = 13.60 still
  tax_rate_implausible    11.79 + 1.18 = 12.97, no rate printed; 1.18 > 6% of 11.79 (0.71)
  tax_rate_not_allowed    the same numbers with a printed rate of 10%
  currency_not_printed    3.00 total only, no marker
  currency_unrecognised   3.00 total only, marker € (not in CURRENCY_MARKERS)
  date_invalid            31/02/2018 (no 31 February in either order)
  date_future             05/03/2027, after the reference date 2026-12-05
  date_ambiguous          05/25/2018: no month 25 day-first, valid month-first

Agreement, completeness and document level (B3). Where not said, the numbers are
clean_exclusive's: 3.00 + 8.79 = 11.79; 11.79 + 0.71 = 12.50.
  total_disagrees         second total 12.80, primary 12.50
  date_disagrees          second 06/03/2018, primary 05/03/2018
  vendor_suffix_agree     both normalise to SANYU STATIONERY SHOP
  vendor_disagrees        a different second vendor
  currency_disagrees      second prints SGD (marker patched in), primary RM -> MYR
  second_read_unavailable / total_unconfirmed / date_unconfirmed   second read or value missing
  second_fills_gap        primary subtotal null; lines 11.79 + tax 0.71 = 12.50 still
  key_field_illegible     date partly legible
  other_fields_illegible  paid and change illegible (neither enters a sum)
  total_not_printed       no total; lines 11.79 = subtotal
  date_not_printed / vendor_not_printed   one key field absent
  amount_unparseable      total 12,50; lines 11.79 = subtotal; still grounded (digits 1250)
  other_amount_unparseable  tax 0,71, so the sums needing tax are N/A (Rev-23); lines = subtotal
  blank_page              nothing read
  no_evidence_hallucination / no_evidence_no_second   OCR is noise; second null / unavailable
  ocr_unavailable_no_second   no OCR and no second read
  extraction_failed       no primary response
  duplicate / duplicate_unreadable    same bytes as a.png
"""

import hashlib
import io
import json
import shutil
import subprocess
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import NamedTuple

import numpy as np
from PIL import Image, ImageDraw

from tallyproof.models import (
    Band,
    Evidence,
    Field,
    LineItem,
    OcrLine,
    PrimaryExtraction,
    SecondField,
    SecondRead,
    TaxSummaryRow,
)

REFERENCE_DATE = date(2026, 12, 5)

SUMMARY_FIELDS = (
    "vendor", "date", "currency", "subtotal", "discount", "service_charge",
    "tax", "rounding", "total", "paid", "change", "tax_rate",
)
SECOND_FIELDS = ("vendor", "date", "subtotal", "tax", "total", "currency")

Line = tuple[str, dict]


def line(text: str, **values: str) -> Line:
    """A printed line and the summary values read from it."""
    return (text, values)


def item(description: str, quantity: str | None, unit_price: str | None, amount: str | None) -> Line:
    """A line-item row; the OCR text is built from the printed parts."""
    middle = f"{quantity} x {unit_price}" if quantity and unit_price else (quantity or unit_price)
    text = " ".join(p for p in (description, middle, amount) if p)
    return (text, {"_item": (description, quantity, unit_price, amount)})


def tax_row(code: str, rate: str, base: str, tax: str) -> Line:
    """A row of a printed tax summary table, e.g. 'SR @6% 10.00 0.60'."""
    return (f"{code} @{rate} {base} {tax}", {"_tax_row": (rate, base, tax)})


LAYOUTS: dict[str, list[Line]] = {
    "clean_exclusive": [
        line("SANYU STATIONERY SHOP", vendor="SANYU STATIONERY SHOP"),
        line("DATE: 05/03/2018 14:22", date="05/03/2018"),
        item("PEN BLUE", "2", "1.50", "3.00"),
        item("FILE A4", "1", "8.79", "8.79"),
        line("SUB TOTAL 11.79", subtotal="11.79"),
        line("GST @6% 0.71", tax_rate="6%", tax="0.71"),
        line("TOTAL RM 12.50", total="12.50", currency="RM"),
    ],
    "clean_inclusive": [
        line("MYDIN MART", vendor="MYDIN MART"),
        line("12/04/2018 10:05", date="12/04/2018"),
        item("MILO 1KG", "2", "5.30", "10.60"),
        item("BREAD", "1", "2.12", "2.12"),
        line("TOTAL EXCL GST 12.00", subtotal="12.00"),
        line("GST 6% 0.72", tax_rate="6%", tax="0.72"),
        line("TOTAL INCL GST RM 12.72", total="12.72", currency="RM"),
    ],
    "zero_rated_mix": [
        line("AEON BIG", vendor="AEON BIG"),
        line("21/01/2018", date="21/01/2018"),
        item("SUGAR 1KG", "1", "3.00", "3.00"),
        item("SHAMPOO", "1", "10.00", "10.00"),
        line("SUBTOTAL 13.00", subtotal="13.00"),
        line("TOTAL GST 0.60", tax="0.60"),
        line("TOTAL RM 13.60", total="13.60", currency="RM"),
        tax_row("SR", "6%", "10.00", "0.60"),
        tax_row("ZR", "0%", "3.00", "0.00"),
    ],
    "gst_zero_period": [
        line("KEDAI MAKAN ALI", vendor="KEDAI MAKAN ALI"),
        line("15/07/2018", date="15/07/2018"),
        item("NOODLES", "3", "2.50", "7.50"),
        line("SUBTOTAL 7.50", subtotal="7.50"),
        line("GST 0% 0.00", tax_rate="0%", tax="0.00"),
        line("TOTAL RM 7.50", total="7.50", currency="RM"),
    ],
    "rounding_adj": [
        line("RESTORAN SRI MELAKA", vendor="RESTORAN SRI MELAKA"),
        line("12/02/2019 13:40", date="12/02/2019"),
        item("CHICKEN RICE", "1", "6.50", "6.50"),
        item("ICED TEA", "1", "2.48", "2.48"),
        line("SUBTOTAL 8.98", subtotal="8.98"),
        line("ROUNDING ADJ 0.02", rounding="0.02"),
        line("TOTAL RM 9.00", total="9.00", currency="RM"),
    ],
    "service_charge": [
        line("OLDTOWN WHITE COFFEE", vendor="OLDTOWN WHITE COFFEE"),
        line("03/11/2017 19:12", date="03/11/2017"),
        item("FRIED RICE", "2", "12.00", "24.00"),
        item("TEH TARIK", "2", "3.00", "6.00"),
        line("SUBTOTAL 30.00", subtotal="30.00"),
        line("SERVICE CHARGE 10% 3.00", service_charge="3.00"),
        line("GST 6% 1.98", tax_rate="6%", tax="1.98"),
        line("TOTAL RM 34.98", total="34.98", currency="RM"),
    ],
    "member_discount": [
        line("GIANT HYPERMARKET", vendor="GIANT HYPERMARKET"),
        line("08/06/2019", date="08/06/2019"),
        item("DETERGENT 3KG", "1", "15.90", "15.90"),
        item("MEMBER DISC", None, None, "-2.00"),
        line("SUBTOTAL 13.90", subtotal="13.90"),
        line("TOTAL RM 13.90", total="13.90", currency="RM"),
    ],
    "weighed_item": [
        line("TESCO EXTRA", vendor="TESCO EXTRA"),
        line("27/09/2017", date="27/09/2017"),
        item("BANANA", "0.456kg", "12.90", "5.88"),
        item("APPLE", "3", "1.20", "3.60"),
        line("SUBTOTAL 9.48", subtotal="9.48"),
        line("TOTAL RM 9.48", total="9.48", currency="RM"),
    ],
    "credit_note": [
        line("SENHENG ELECTRIC", vendor="SENHENG ELECTRIC"),
        line("CREDIT NOTE"),
        line("14/02/2018", date="14/02/2018"),
        item("RETURN MUG", "-1", "5.00", "5.00-"),
        item("RETURN PLATE", "-1", "6.79", "6.79-"),
        line("SUBTOTAL 11.79-", subtotal="11.79-"),
        line("GST 6% 0.71-", tax_rate="6%", tax="0.71-"),
        line("TOTAL RM 12.50-", total="12.50-", currency="RM"),
    ],
    "parking_ticket": [
        line("CENTRAL PARKING", vendor="CENTRAL PARKING"),
        line("ENTRY 20/08/2018 09:15", date="20/08/2018"),
        line("PARKING FEE RM 3.00", total="3.00", currency="RM"),
    ],
    "price_excl_amount_incl": [
        line("OFFICE DEPOT", vendor="OFFICE DEPOT"),
        line("10/10/2017", date="10/10/2017"),
        item("TONER", "2", "10.00", "21.20"),
        line("SUBTOTAL EXCL GST 20.00", subtotal="20.00"),
        line("GST 6% 1.20", tax_rate="6%", tax="1.20"),
        line("TOTAL RM 21.20", total="21.20", currency="RM"),
    ],
}


def _printed(text: str | None, line_id: str) -> Field:
    if text is None:
        return Field(text=None, lines=[], null_reason="not_printed")
    return Field(text=text, lines=[line_id], null_reason=None)


def build(lines: list[Line]) -> tuple[list[OcrLine], PrimaryExtraction]:
    """Numbered OCR lines and the primary extraction for a list of printed lines."""
    width = max(2, len(str(len(lines))))
    ocr_lines: list[OcrLine] = []
    summary: dict[str, Field] = {}
    items: list[LineItem] = []
    rows: list[TaxSummaryRow] = []
    for number, (text, values) in enumerate(lines, start=1):
        line_id = f"L{number:0{width}d}"
        y = 20.0 * number
        ocr_lines.append(
            OcrLine(id=line_id, text=text, score=0.95, box=((0.0, y), (300.0, y), (300.0, y + 18), (0.0, y + 18)))
        )
        for key, value in values.items():
            if key == "_item":
                d, q, u, a = (_printed(v, line_id) for v in value)
                items.append(LineItem(description=d, quantity=q, unit_price=u, amount=a))
            elif key == "_tax_row":
                r, b, t = (_printed(v, line_id) for v in value)
                rows.append(TaxSummaryRow(rate=r, base=b, tax=t))
            else:
                summary[key] = _printed(value, line_id)
    fields = {name: summary.get(name, _printed(None, "")) for name in SUMMARY_FIELDS}
    return ocr_lines, PrimaryExtraction(**fields, line_items=items, tax_summary=rows)


def second_from(primary: PrimaryExtraction) -> SecondRead:
    """A second read that sees the same printed text as the primary."""
    return SecondRead(
        **{
            name: SecondField(text=getattr(primary, name).text, null_reason=getattr(primary, name).null_reason)
            for name in SECOND_FIELDS
        }
    )


class Expected(NamedTuple):
    band: Band
    codes: tuple[str, ...]


Change = Callable[[Evidence], Evidence]


def from_lines(lines: list[Line]) -> Evidence:
    """Evidence for a list of printed lines, with a second read that sees the same text."""
    ocr_lines, primary = build(lines)
    return Evidence(ocr_lines=ocr_lines, primary=primary, second=second_from(primary), reference_date=REFERENCE_DATE)


def reprinted(base: str, replaced: dict[int, Line]) -> Change:
    """The base layout with some printed lines (1-based, as in L01) replaced."""
    lines = [replaced.get(number, original) for number, original in enumerate(LAYOUTS[base], start=1)]
    return lambda evidence: from_lines(lines)


def changes(*steps: Change) -> Change:
    def apply(evidence: Evidence) -> Evidence:
        for step in steps:
            evidence = step(evidence)
        return evidence

    return apply


def evidence_with(**updates) -> Change:
    return lambda evidence: evidence.model_copy(update=updates)


def primary_with(**updates) -> Change:
    """Replace primary values; the OCR lines and the second read stay as printed."""
    return lambda e: e.model_copy(update={"primary": e.primary.model_copy(update=updates)})


def second_with(**texts: str | None) -> Change:
    """Replace second-read values; None means null with `not_printed`."""
    fields = {
        name: SecondField(text=text, null_reason=None if text is not None else "not_printed")
        for name, text in texts.items()
    }
    return lambda e: e.model_copy(update={"second": e.second.model_copy(update=fields)})


def ocr_text(replaced: dict[int, str]) -> Change:
    """Replace what OCR read on some lines; the models' values are unchanged."""

    def apply(evidence: Evidence) -> Evidence:
        lines = [
            ocr.model_copy(update={"text": replaced.get(number, ocr.text)})
            for number, ocr in enumerate(evidence.ocr_lines, start=1)
        ]
        return evidence.model_copy(update={"ocr_lines": lines})

    return apply


def cited(text: str, *line_ids: str) -> Field:
    return Field(text=text, lines=list(line_ids), null_reason=None)


# Named variants: name → (base layout, change applied to the clean Evidence).
VARIANTS: dict[str, tuple[str, Change]] = {}

CASES: dict[str, Expected] = {name: Expected(Band.HIGH, ()) for name in LAYOUTS}

# Currency markers a case needs added to config.CURRENCY_MARKERS while it runs (Rev-28).
PATCHED_MARKERS: dict[str, dict[str, str]] = {}


def variant(name: str, base: str, change: Change, band: Band, *codes: str) -> None:
    VARIANTS[name] = (base, change)
    CASES[name] = Expected(band, codes)


# --- B1: grounding ---
variant(
    "grounding_confusables", "parking_ticket",
    changes(
        lambda e: from_lines([
            line("SANYU STATIONERY SHOP", vendor="SANYU STATIONERY SHOP"),
            line("20/08/2018", date="20/08/2018"),
            line("TOTAL RM 10.50", total="10.50", currency="RM"),
        ]),
        ocr_text({1: "SANYU STAT1ONERY SHOP", 3: "TOTAL RM 1O.5O"}),
    ),
    Band.HIGH,
)
variant("grounding_boundary", "clean_exclusive", ocr_text({7: "TOTAL RM 112.50"}), Band.MEDIUM, "NOT_GROUNDED")
variant(
    "bad_citation", "clean_exclusive",
    primary_with(vendor=cited("SANYU STATIONERY SHOP", "L99")),
    Band.MEDIUM, "NOT_GROUNDED",
)
variant(
    "ungrounded_total_unconfirmed", "clean_exclusive",
    changes(primary_with(total=cited("12.50", "L02")), second_with(total=None)),
    Band.LOW, "TOTAL_UNSUPPORTED",
)
variant(
    "line_item_not_grounded", "clean_exclusive",
    ocr_text({3: "PEN BLUE 2 x 1.50 8.00"}),
    Band.HIGH, "LINE_ITEMS_NOT_GROUNDED",
)
variant(
    "many_items_not_grounded", "clean_exclusive",
    changes(
        lambda e: from_lines([
            line("SANYU STATIONERY SHOP", vendor="SANYU STATIONERY SHOP"),
            line("05/03/2018", date="05/03/2018"),
            *[item(f"ITEM {letter}", "1", "1.00", "1.00") for letter in "ABCDE"],
            line("SUBTOTAL 5.00", subtotal="5.00"),
            line("TOTAL RM 5.00", total="5.00", currency="RM"),
        ]),
        ocr_text({number: "~~~~" for number in range(3, 8)}),
    ),
    Band.HIGH, "LINE_ITEMS_NOT_GROUNDED",
)
variant("tax_summary_not_grounded", "zero_rated_mix", ocr_text({8: "~~~~"}), Band.HIGH, "NOT_GROUNDED")
variant(
    "ocr_unavailable_second_agrees", "clean_exclusive",
    evidence_with(ocr_lines=None),
    Band.MEDIUM, "OCR_UNAVAILABLE",
)
variant(
    "ocr_unavailable_total_unconfirmed", "clean_exclusive",
    changes(evidence_with(ocr_lines=None), second_with(total=None)),
    Band.LOW, "OCR_UNAVAILABLE", "TOTAL_UNSUPPORTED",
)


# --- B2: arithmetic and plausibility ---
def _total_only(*printed: Line) -> Change:
    return lambda e: from_lines([
        line("SANYU STATIONERY SHOP", vendor="SANYU STATIONERY SHOP"),
        line("05/03/2018", date="05/03/2018"),
        *printed,
    ])


variant(
    "total_mismatch", "clean_exclusive",
    reprinted("clean_exclusive", {7: line("TOTAL RM 12.60", total="12.60", currency="RM")}),
    Band.LOW, "TOTAL_MISMATCH",
)
variant(
    "lines_mismatch", "clean_exclusive",
    _total_only(
        item("ITEM A", "1", "20.00", "20.00"),
        item("ITEM B", "1", "25.00", "25.00"),
        line("SUBTOTAL 46.00", subtotal="46.00"),
        line("SERVICE CHARGE 1.70", service_charge="1.70"),
        line("TOTAL RM 47.70", total="47.70", currency="RM"),
    ),
    Band.LOW, "LINES_MISMATCH",
)
variant(
    "line_amount_mismatch", "clean_exclusive",
    _total_only(
        item("NASI LEMAK", "2", "3.50", "6.50"),
        line("SUBTOTAL 6.50", subtotal="6.50"),
        line("TOTAL RM 6.50", total="6.50", currency="RM"),
    ),
    Band.MEDIUM, "LINE_AMOUNT_MISMATCH",
)
variant(
    "rounding_too_large", "rounding_adj",
    reprinted("rounding_adj", {
        6: line("ROUNDING ADJ 0.12", rounding="0.12"),
        7: line("TOTAL RM 9.10", total="9.10", currency="RM"),
    }),
    Band.LOW, "ROUNDING_TOO_LARGE",
)
def _line_amount_null(index: int, reason: str) -> Change:
    def apply(evidence: Evidence) -> Evidence:
        rows = list(evidence.primary.line_items)
        value = Field(text=None, lines=[], null_reason=reason)
        rows[index] = rows[index].model_copy(update={"amount": value})
        return primary_with(line_items=rows)(evidence)

    return apply


variant(
    "line_amount_missing", "clean_exclusive",
    changes(
        reprinted("clean_exclusive", {3: item("PEN BLUE", "2", "1.50", None)}),
        _line_amount_null(0, "illegible"),
    ),
    Band.MEDIUM, "LINE_AMOUNT_MISSING", "FIELD_ILLEGIBLE",
)
variant(
    "rows_without_amount", "clean_exclusive",
    lambda e: from_lines([
        line("SANYU STATIONERY SHOP", vendor="SANYU STATIONERY SHOP"),
        line("DATE: 05/03/2018 14:22", date="05/03/2018"),
        item("PEN BLUE", "2", "1.50", "3.00"),
        item("FREE REFILL", None, None, None),
        item("FILE A4", "1", "8.79", "8.79"),
        item("GIFT WRAP", None, None, None),
        line("SUB TOTAL 11.79", subtotal="11.79"),
        line("GST @6% 0.71", tax_rate="6%", tax="0.71"),
        line("TOTAL RM 12.50", total="12.50", currency="RM"),
    ]),
    Band.HIGH,
)
variant(
    "no_quantities", "clean_exclusive",
    reprinted("clean_exclusive", {
        3: item("PEN BLUE", None, None, "3.00"),
        4: item("FILE A4", None, None, "8.79"),
    }),
    Band.HIGH,
)
variant(
    "tax_summary_mismatch", "zero_rated_mix",
    reprinted("zero_rated_mix", {8: tax_row("SR", "6%", "10.00", "0.90")}),
    Band.LOW, "TAX_SUMMARY_MISMATCH",
)
variant(
    "tax_rate_implausible", "clean_exclusive",
    reprinted("clean_exclusive", {
        6: line("TAX 1.18", tax="1.18"),
        7: line("TOTAL RM 12.97", total="12.97", currency="RM"),
    }),
    Band.MEDIUM, "TAX_RATE_IMPLAUSIBLE",
)
variant(
    "tax_rate_not_allowed", "clean_exclusive",
    reprinted("clean_exclusive", {
        6: line("TAX 10% 1.18", tax_rate="10%", tax="1.18"),
        7: line("TOTAL RM 12.97", total="12.97", currency="RM"),
    }),
    Band.MEDIUM, "TAX_RATE_IMPLAUSIBLE",
)
variant(
    "currency_not_printed", "parking_ticket",
    reprinted("parking_ticket", {3: line("PARKING FEE 3.00", total="3.00")}),
    Band.HIGH, "CURRENCY_NOT_PRINTED",
)
variant(
    "currency_unrecognised", "parking_ticket",
    reprinted("parking_ticket", {3: line("PARKING FEE € 3.00", total="3.00", currency="€")}),
    Band.MEDIUM, "CURRENCY_UNRECOGNISED",
)
variant(
    "date_invalid", "clean_exclusive",
    reprinted("clean_exclusive", {2: line("DATE: 31/02/2018", date="31/02/2018")}),
    Band.LOW, "DATE_INVALID",
)
variant(
    "date_future", "clean_exclusive",
    reprinted("clean_exclusive", {2: line("DATE: 05/03/2027", date="05/03/2027")}),
    Band.LOW, "DATE_IN_FUTURE",
)
variant(
    "date_ambiguous", "clean_exclusive",
    reprinted("clean_exclusive", {2: line("DATE: 05/25/2018", date="05/25/2018")}),
    Band.MEDIUM, "DATE_AMBIGUOUS",
)


# --- B3: agreement, completeness, document level ---
def _null(reason: str) -> Field:
    return Field(text=None, lines=[], null_reason=reason)


_NO_SECOND = evidence_with(second=None, second_unavailable_reason="no GEMINI_API_KEY")
_SECOND_READ_NOTHING = second_with(vendor=None, date=None, total=None)
_NOISE_OCR = ocr_text({number: "~~ ::" for number in range(1, 8)})
_DUPLICATE = evidence_with(duplicate_of="a.png")


def _blank(evidence: Evidence) -> Evidence:
    return from_lines([])


variant("total_disagrees", "clean_exclusive", second_with(total="12.80"), Band.LOW, "TOTAL_DISAGREES")
variant("date_disagrees", "clean_exclusive", second_with(date="06/03/2018"), Band.MEDIUM, "DATE_DISAGREES")
variant(
    "vendor_suffix_agree", "clean_exclusive",
    changes(
        reprinted("clean_exclusive", {
            1: line("SANYU STATIONERY SHOP SDN BHD (123456-X)", vendor="SANYU STATIONERY SHOP SDN BHD (123456-X)"),
        }),
        second_with(vendor="Sanyu Stationery Shop"),
    ),
    Band.HIGH,
)
variant(
    "vendor_disagrees", "clean_exclusive",
    second_with(vendor="KEDAI RUNCIT AH HOCK"),
    Band.MEDIUM, "VENDOR_DISAGREES",
)
variant("currency_disagrees", "clean_exclusive", second_with(currency="SGD"), Band.MEDIUM, "CURRENCY_DISAGREES")
PATCHED_MARKERS["currency_disagrees"] = {"SGD": "SGD"}
variant("second_read_unavailable", "clean_exclusive", _NO_SECOND, Band.MEDIUM, "SECOND_READ_UNAVAILABLE")
variant("total_unconfirmed", "clean_exclusive", second_with(total=None), Band.MEDIUM, "TOTAL_UNCONFIRMED")
variant("date_unconfirmed", "clean_exclusive", second_with(date=None), Band.MEDIUM, "DATE_UNCONFIRMED")
variant("second_fills_gap", "clean_exclusive", primary_with(subtotal=_null("not_printed")), Band.HIGH)
variant(
    "key_field_illegible", "clean_exclusive",
    primary_with(date=_null("partly_legible")),
    Band.LOW, "FIELD_ILLEGIBLE",
)
variant(
    "other_fields_illegible", "clean_exclusive",
    primary_with(paid=_null("illegible"), change=_null("partly_legible")),
    Band.MEDIUM, "FIELD_ILLEGIBLE",
)
variant(
    "total_not_printed", "clean_exclusive",
    reprinted("clean_exclusive", {7: line("TOTAL RM", currency="RM")}),
    Band.LOW, "KEY_FIELD_MISSING",
)
variant(
    "date_not_printed", "clean_exclusive",
    reprinted("clean_exclusive", {2: line("DATE:")}),
    Band.MEDIUM, "KEY_FIELD_MISSING",
)
variant(
    "vendor_not_printed", "clean_exclusive",
    reprinted("clean_exclusive", {1: line("RECEIPT")}),
    Band.MEDIUM, "KEY_FIELD_MISSING",
)
variant(
    "amount_unparseable", "clean_exclusive",
    reprinted("clean_exclusive", {7: line("TOTAL RM 12,50", total="12,50", currency="RM")}),
    Band.LOW, "AMOUNT_UNPARSEABLE", "TOTAL_UNCONFIRMED",
)
variant(
    "other_amount_unparseable", "clean_exclusive",
    reprinted("clean_exclusive", {6: line("GST @6% 0,71", tax_rate="6%", tax="0,71")}),
    Band.MEDIUM, "AMOUNT_UNPARSEABLE",
)
variant("blank_page", "clean_exclusive", _blank, Band.FAILED, "UNREADABLE")
variant(
    "no_evidence_hallucination", "clean_exclusive",
    changes(_NOISE_OCR, _SECOND_READ_NOTHING),
    Band.FAILED, "NO_EVIDENCE",
)
variant("no_evidence_no_second", "clean_exclusive", changes(_NOISE_OCR, _NO_SECOND), Band.FAILED, "NO_EVIDENCE")
variant(
    "ocr_unavailable_no_second", "clean_exclusive",
    changes(evidence_with(ocr_lines=None), _NO_SECOND),
    Band.FAILED, "NO_EVIDENCE",
)
variant(
    "extraction_failed", "clean_exclusive",
    evidence_with(primary=None, primary_error="claude exited with code 1"),
    Band.FAILED, "EXTRACTION_FAILED",
)
variant("duplicate", "clean_exclusive", _DUPLICATE, Band.LOW, "DUPLICATE")
variant("duplicate_unreadable", "clean_exclusive", changes(_blank, _DUPLICATE), Band.FAILED, "UNREADABLE", "DUPLICATE")


# --- Rev-52: values cited from several lines ---
#   wrapped_description / wrapped_description_unrelated   1 x 170.00 = 170.00 = total
def _wrapped(*description_lines: str) -> Change:
    def apply(evidence: Evidence) -> Evidence:
        built = from_lines([
            line("OJC MARKETING SDN BHD", vendor="OJC MARKETING SDN BHD"),
            line("02/01/2019", date="02/01/2019"),
            line("KINGS SAFETY"),
            line("SHOES KWD 805"),
            item(None, "1", "170.00", "170.00"),  # quantity and price on the next line
            line("TOTAL RM 170.00", total="170.00", currency="RM"),
        ])
        row = built.primary.line_items[0].model_copy(
            update={"description": cited("KINGS SAFETY SHOES KWD 805", *description_lines)}
        )
        return primary_with(line_items=[row])(built)

    return apply


variant("wrapped_description", "clean_exclusive", _wrapped("L03", "L04"), Band.HIGH)
variant(
    "wrapped_description_unrelated", "clean_exclusive",
    _wrapped("L01", "L02"),
    Band.HIGH, "LINE_ITEMS_NOT_GROUNDED",
)


# --- D1: bands, shaped like the live smoke results ---
#   smoke_like_medium     clean_exclusive numbers; no currency marker; description cites the wrong
#                         line; tax rate partly legible
#   smoke_like_info_only  clean_exclusive numbers; no currency marker
def _no_marker(evidence: Evidence) -> Evidence:
    return reprinted("clean_exclusive", {7: line("TOTAL 12.50", total="12.50")})(evidence)


def _smoke_like(evidence: Evidence) -> Evidence:
    evidence = _no_marker(evidence)
    rows = list(evidence.primary.line_items)
    rows[0] = rows[0].model_copy(update={"description": cited("PEN BLUE", "L01")})
    return primary_with(
        line_items=rows, tax_rate=Field(text=None, lines=["L06"], null_reason="partly_legible")
    )(evidence)


variant(
    "smoke_like_medium", "clean_exclusive", _smoke_like,
    Band.MEDIUM, "CURRENCY_NOT_PRINTED", "LINE_ITEMS_NOT_GROUNDED", "FIELD_ILLEGIBLE",
)
variant("smoke_like_info_only", "clean_exclusive", _no_marker, Band.HIGH, "CURRENCY_NOT_PRINTED")


# --- Rev-57, Rev-58 ---
#   marker_in_amount      clean_exclusive numbers; the total is read as "RM12.50"
#   rate_without_digits   zero_rated_mix numbers; the zero row's rate is printed as ZR (0% of 3.00)
variant(
    "marker_in_amount", "clean_exclusive",
    reprinted("clean_exclusive", {7: line("TOTAL RM12.50", total="RM12.50", currency="RM")}),
    Band.HIGH, "MARKER_IN_AMOUNT",
)
variant(
    "rate_without_digits", "zero_rated_mix",
    reprinted("zero_rated_mix", {9: tax_row("ZR", "ZR/OS/EZ", "3.00", "0.00")}),
    Band.HIGH,
)


# Every SPEC §6 code that is built: (a case that triggers it, a case where it is not applicable).
COVERAGE: dict[str, tuple[str, str]] = {
    "OCR_UNAVAILABLE": ("ocr_unavailable_second_agrees", "clean_exclusive"),
    "NOT_GROUNDED": ("grounding_boundary", "ocr_unavailable_second_agrees"),
    "LINE_ITEMS_NOT_GROUNDED": ("line_item_not_grounded", "parking_ticket"),
    "TOTAL_UNSUPPORTED": ("ungrounded_total_unconfirmed", "total_not_printed"),
    "LINE_AMOUNT_MISMATCH": ("line_amount_mismatch", "no_quantities"),
    "LINE_AMOUNT_MISSING": ("line_amount_missing", "parking_ticket"),
    "LINES_MISMATCH": ("lines_mismatch", "line_amount_missing"),
    "TOTAL_MISMATCH": ("total_mismatch", "parking_ticket"),
    "ROUNDING_TOO_LARGE": ("rounding_too_large", "clean_exclusive"),
    "TAX_SUMMARY_MISMATCH": ("tax_summary_mismatch", "clean_exclusive"),
    "TAX_RATE_IMPLAUSIBLE": ("tax_rate_implausible", "parking_ticket"),
    "CURRENCY_NOT_PRINTED": ("currency_not_printed", "clean_exclusive"),
    "CURRENCY_UNRECOGNISED": ("currency_unrecognised", "currency_not_printed"),
    "DATE_INVALID": ("date_invalid", "date_not_printed"),
    "DATE_AMBIGUOUS": ("date_ambiguous", "date_not_printed"),
    "DATE_IN_FUTURE": ("date_future", "date_not_printed"),
    "SECOND_READ_UNAVAILABLE": ("second_read_unavailable", "clean_exclusive"),
    "TOTAL_DISAGREES": ("total_disagrees", "total_unconfirmed"),
    "TOTAL_UNCONFIRMED": ("total_unconfirmed", "total_not_printed"),
    "DATE_DISAGREES": ("date_disagrees", "date_unconfirmed"),
    "DATE_UNCONFIRMED": ("date_unconfirmed", "date_not_printed"),
    "VENDOR_DISAGREES": ("vendor_disagrees", "vendor_not_printed"),
    "CURRENCY_DISAGREES": ("currency_disagrees", "currency_not_printed"),
    "KEY_FIELD_MISSING": ("total_not_printed", "clean_exclusive"),
    "FIELD_ILLEGIBLE": ("key_field_illegible", "clean_exclusive"),
    "AMOUNT_UNPARSEABLE": ("amount_unparseable", "total_not_printed"),
    "EXTRACTION_FAILED": ("extraction_failed", "clean_exclusive"),
    "UNREADABLE": ("blank_page", "total_not_printed"),
    "NO_EVIDENCE": ("no_evidence_hallucination", "blank_page"),
    "DUPLICATE": ("duplicate", "clean_exclusive"),
    "MARKER_IN_AMOUNT": ("marker_in_amount", "clean_exclusive"),
}


variant(
    "no_printed_amounts", "clean_exclusive",
    reprinted("clean_exclusive", {
        3: item("PEN BLUE", "2", "1.50", None),
        4: item("FILE A4", "1", "8.79", None),
    }),
    Band.HIGH,
)


def case(name: str) -> Evidence:
    """Evidence for a clean layout or a named variant (SPEC §11)."""
    if name in LAYOUTS:
        return from_lines(LAYOUTS[name])
    base, change = VARIANTS[name]
    return change(case(base))


def primary_json(evidence: Evidence) -> str:
    """The primary response text for a case."""
    return evidence.primary.model_dump_json()


def second_json(evidence: Evidence) -> str:
    """The second-read response text for a case."""
    return evidence.second.model_dump_json()


# --- Extractors and cache (batch C) ---
SHA256 = "ab" * 32

# A helper model the CLI runs itself, and the model that did the transcription.
CLAUDE_USAGE = {
    "claude-haiku-4-5-20251001": {"inputTokens": 1430, "outputTokens": 11},
    "claude-sonnet-5": {"inputTokens": 4, "outputTokens": 1676},
}


def claude_envelope(structured: object = None, **overrides) -> str:
    """`claude -p --output-format json` stdout; `structured=None` leaves out structured_output."""
    envelope = {"type": "result", "subtype": "success", "is_error": False, "modelUsage": CLAUDE_USAGE}
    if structured is not None:
        envelope["structured_output"] = structured
        envelope["result"] = json.dumps(structured)
    envelope.update(overrides)
    return json.dumps(envelope)


class FakeRunner:
    """Stands in for subprocess.run: records each call and what the working directory held."""

    def __init__(self, stdout: str = "", returncode: int = 0, error: Exception | None = None):
        self.stdout, self.returncode, self.error = stdout, returncode, error
        self.calls: list[dict] = []

    def __call__(self, argv, **kwargs):
        files = {f.name: f.read_bytes() for f in Path(kwargs["cwd"]).iterdir()}
        self.calls.append({"argv": argv, "files": files, **kwargs})
        if self.error:
            raise self.error
        return subprocess.CompletedProcess(argv, self.returncode, stdout=self.stdout, stderr="")


def image_file(folder: Path) -> Path:
    """A stand-in preprocessed PNG; the extractors only pass its bytes on."""
    path = Path(folder) / "prepared.png"
    path.write_bytes(b"\x89PNG fake image bytes")
    return path


def extraction_request(folder: Path, role: str = "primary", layout: str | None = "clean_exclusive", **updates):
    """An ExtractionRequest for a clean layout; `layout=None` means OCR is unavailable."""
    from tallyproof import prompts
    from tallyproof.extractors.base import ExtractionRequest
    from tallyproof.models import primary_schema, second_schema

    values = {
        "sha256": SHA256,
        "role": role,
        "prompt_version": f"{role}-v1",
        "prompt_text": updates["prompt_text"] if "prompt_text" in updates else prompts.text(role),
        "image_path": image_file(folder),
        "ocr_lines": from_lines(LAYOUTS[layout]).ocr_lines if role == "primary" and layout else None,
        "output_schema": primary_schema() if role == "primary" else second_schema(),
        "request_meta": {"preprocess_version": "p1", "quality": {"contrast": 41.5}},
    }
    values.update(updates)
    return ExtractionRequest(**values)


# --- Images and ingest (batch C) ---
A4 = (2480, 3508)  # at 300 dpi
BLOCK = (600, 1800)  # the receipt-sized dark block centred on the page


def _page_with_block() -> Image.Image:
    page = Image.new("RGB", A4, "white")
    left, top = (A4[0] - BLOCK[0]) // 2, (A4[1] - BLOCK[1]) // 2
    ImageDraw.Draw(page).rectangle((left, top, left + BLOCK[0] - 1, top + BLOCK[1] - 1), fill=(20, 20, 20))
    return page


def image(kind: str, size: tuple[int, int] | None = None) -> Image.Image:
    """Pillow images: receipt, blank, noise, page_with_block, page_with_edge_line, exif6 (SPEC §11)."""
    if kind == "blank":
        return Image.new("RGB", size or (800, 600), "white")
    if kind == "noise":
        width, height = size or (400, 600)
        pixels = np.random.default_rng(7).integers(0, 256, (height, width, 3), dtype=np.uint8)
        return Image.fromarray(pixels)
    if kind == "receipt":
        width, height = size or (400, 600)
        page = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(page)
        for row in range(10):
            top = 60 + row * 40
            draw.rectangle((50, top, width - 50, top + 12), fill=(30, 30, 30))
        return page
    if kind == "page_with_block":
        return _page_with_block()
    if kind == "page_with_edge_line":
        page = _page_with_block()
        ImageDraw.Draw(page).rectangle((0, 0, 2, A4[1] - 1), fill="black")  # a scanner line
        return page
    if kind == "exif6":  # stored landscape, to be shown rotated by 90 degrees
        stored = Image.new("RGB", size or (800, 600), (210, 210, 210))
        exif = Image.Exif()
        exif[0x0112] = 6
        buffer = io.BytesIO()
        stored.save(buffer, format="JPEG", exif=exif)
        buffer.seek(0)
        return Image.open(buffer)
    raise ValueError(kind)


def save_image(folder: Path, name: str, kind: str, size: tuple[int, int] | None = None) -> Path:
    path = Path(folder) / name
    picture = image(kind, size)
    options = {"exif": picture.getexif()} if kind == "exif6" else {}
    picture.save(path, **options)
    return path


def ingest_folder(tmp: Path) -> Path:
    """The e2e input files without cache records: images, a duplicate, a corrupt file, notes and a PDF."""
    folder = Path(tmp) / "input"
    folder.mkdir()
    save_image(folder, "a.png", "receipt")
    save_image(folder, "b.png", "receipt", (420, 600))
    save_image(folder, "c.png", "receipt", (440, 600))
    shutil.copyfile(folder / "a.png", folder / "dup_of_a.png")
    (folder / "corrupt.png").write_bytes(b"this is not an image")
    (folder / "notes.txt").write_text("not a document", encoding="utf-8")
    (folder / "scan.pdf").write_bytes(b"%PDF-1.4 not really")
    return folder


# --- OCR (batch C) ---
def ocr_item(text: str, top: float, left: float = 10, score: float = 0.9):
    """(four corner points, text, score), as an OCR engine reports one line."""
    box = [[left, top], [left + 100, top], [left + 100, top + 15], [left, top + 15]]
    return (box, text, score)


class FakeOcr:
    """An injectable OCR engine."""

    def __init__(self, items=(), error: Exception | None = None, version: str = "9.9.9"):
        self.items, self.error, self.version = list(items), error, version
        self.calls = []

    def __call__(self, array):
        self.calls.append(array)
        if self.error:
            raise self.error
        return list(self.items)


# --- Results for the output stage (batch D) ---
def document_result(evidence: Evidence, rel_path: str = "r.png", **updates):
    """A DocumentResult as the pipeline builds it, from a case's evidence."""
    from tallyproof.confidence import assign_band
    from tallyproof.models import Quality
    from tallyproof.output import DocumentResult
    from tallyproof.validate import validate

    findings = validate(evidence)
    values = {
        "rel_path": rel_path,
        "sha256": SHA256,
        "band": assign_band(findings, evidence),
        "findings": findings,
        "evidence": evidence,
        "duplicate_of": evidence.duplicate_of,
        "quality": Quality(content_width=407, content_height=756, sharpness=4568.5, contrast=44.0),
        "primary_source": "claude-code-claude-sonnet-5/primary-v2" if evidence.primary else "",
        "second_source": "gemini-gemini-3.5-flash-lite/second-v2" if evidence.second else "",
    }
    values.update(updates)
    return DocumentResult(**values)


# --- End-to-end folder, cache records and fake backends (task D2) ---
E2E_CREATED_AT = "2026-12-05T10:00:00+00:00"
E2E_CASES = {"a.png": "clean_exclusive", "b.png": "clean_inclusive", "c.png": "gst_zero_period"}


def sha256_of(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def write_response_records(cache_dir: Path, sha256: str, evidence: Evidence) -> None:
    """Primary and second-read cache records for one document, as a live run writes them."""
    from tallyproof import cache, config, prompts

    meta = {
        "preprocess_version": config.PREPROCESS_VERSION,
        "quality": {"content_width": 400, "content_height": 600, "sharpness": 10.0, "contrast": 20.0},
    }
    lines = [line.model_dump(mode="json") for line in evidence.ocr_lines or []]
    for role, backend, model, served, raw in (
        ("primary", config.PRIMARY_BACKEND, config.CLAUDE_MODEL, "claude-sonnet-5", primary_json(evidence)),
        ("second", config.SECOND_BACKEND, config.GEMINI_MODEL, "gemini-served", second_json(evidence)),
    ):
        request_meta = {**meta, "served_model": served}
        if role == "primary":
            request_meta["ocr_lines"] = lines or None
        version = prompts.version(role)
        cache.write_record(
            cache.model_record_path(cache_dir, sha256, version, backend, model),
            {
                "format": cache.FORMAT, "sha256": sha256, "role": role, "prompt_version": version,
                "backend": backend, "model": model, "created_at": E2E_CREATED_AT,
                "request_meta": request_meta, "raw_text": raw,
            },
        )


def e2e_folder(tmp: Path) -> tuple[Path, Path]:
    """The SPEC §11 input folder and a cache holding records for a.png and b.png only."""
    folder = ingest_folder(tmp)
    cache_dir = Path(tmp) / "cache"
    for name in ("a.png", "b.png"):
        write_response_records(cache_dir, sha256_of(folder / name), case(E2E_CASES[name]))
    return folder, cache_dir


class FakeBackend:
    """A live backend stand-in: answers by file hash and records every request."""

    def __init__(self, role: str, answers: dict, served: str | None = None, error: Exception | None = None):
        from tallyproof import config

        self.role = role
        self.backend, self.model = (
            (config.PRIMARY_BACKEND, config.CLAUDE_MODEL)
            if role == "primary"
            else (config.SECOND_BACKEND, config.GEMINI_MODEL)
        )
        self.served = served or ("claude-sonnet-5" if role == "primary" else "gemini-served")
        self.answers, self.error, self.requests = answers, error, []

    def extract(self, request):
        from tallyproof.extractors.base import ExtractionResponse

        self.requests.append(request)
        if self.error:
            raise self.error
        evidence = case(self.answers[request.sha256])
        return ExtractionResponse(
            raw_text=primary_json(evidence) if self.role == "primary" else second_json(evidence),
            backend=self.backend,
            model=self.model,
            prompt_version=request.prompt_version,
            created_at=E2E_CREATED_AT,
            request_meta={"served_model": self.served},
        )


def e2e_answers(folder: Path) -> dict:
    return {sha256_of(folder / name): layout for name, layout in E2E_CASES.items()}


def e2e_ocr_items(layout: str = "clean_exclusive") -> list:
    """The printed lines of a layout as an OCR engine reports them."""
    return [ocr_item(text, 20 * number, score=0.95) for number, (text, _) in enumerate(LAYOUTS[layout], 1)]


# --- Golden files (batch E; SPEC §9.1) ---
MISSING = object()


def _override(target: dict, overrides: dict) -> None:
    for key, value in overrides.items():
        if value is MISSING:
            target.pop(key, None)
        else:
            target[key] = value


def golden(*, line_item_overrides: dict | None = None, **overrides) -> str:
    """A valid golden JSON file; an override sets or adds a key, MISSING removes it."""
    data = {
        "file": "a.png",
        "labelled_by": "claude-draft",
        "verified_by": "tester",
        "labelled_on": "2026-12-05",
        "vendor": "SANYU STATIONERY SHOP",
        "date": "2018-03-05",
        "currency": "MYR",
        "subtotal": "11.79",
        "tax": "0.71",
        "total": "12.50",
        "line_items": [
            {"description": "PEN BLUE", "quantity": "2", "unit_price": "1.50", "amount": "3.00"},
            {"description": "FILE A4", "quantity": "1", "unit_price": "8.79", "amount": "8.79"},
        ],
        "notes": "",
    }
    _override(data, overrides)
    if line_item_overrides:
        _override(data["line_items"][0], line_item_overrides)
    return json.dumps(data)


def golden_for(layout: str, file: str, **overrides) -> str:
    """The golden file that matches what a clean layout prints."""
    from tallyproof.dates import parse_date
    from tallyproof.money import format_amount, parse_amount, parse_quantity

    primary = case(layout).primary

    def money(field, parser=parse_amount):
        return None if field.text is None else format_amount(parser(field.text))

    values = {
        "file": file,
        "vendor": primary.vendor.text,
        "date": parse_date(primary.date.text).value.isoformat(),
        "currency": "MYR" if primary.currency.text else None,
        "subtotal": money(primary.subtotal),
        "tax": money(primary.tax),
        "total": money(primary.total),
        "line_items": [
            {
                "description": row.description.text,
                "quantity": money(row.quantity, parse_quantity),
                "unit_price": money(row.unit_price),
                "amount": money(row.amount),
            }
            for row in primary.line_items
        ],
    }
    values.update(overrides)
    return golden(**values)
