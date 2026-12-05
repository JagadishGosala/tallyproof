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
"""

from collections.abc import Callable
from datetime import date
from typing import NamedTuple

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


def item(description: str, quantity: str | None, unit_price: str | None, amount: str) -> Line:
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


# Named variants: name → (base layout, change applied to the clean Evidence). Added by the
# batch B tasks together with their CASES entries.
VARIANTS: dict[str, tuple[str, Callable[[Evidence], Evidence]]] = {}

CASES: dict[str, Expected] = {name: Expected(Band.HIGH, ()) for name in LAYOUTS}


def case(name: str) -> Evidence:
    """Evidence for a clean layout or a named variant (SPEC §11)."""
    if name in LAYOUTS:
        ocr_lines, primary = build(LAYOUTS[name])
        return Evidence(
            ocr_lines=ocr_lines,
            primary=primary,
            second=second_from(primary),
            reference_date=REFERENCE_DATE,
        )
    base, change = VARIANTS[name]
    return change(case(base))


def primary_json(evidence: Evidence) -> str:
    """The primary response text for a case."""
    return evidence.primary.model_dump_json()


def second_json(evidence: Evidence) -> str:
    """The second-read response text for a case."""
    return evidence.second.model_dump_json()
