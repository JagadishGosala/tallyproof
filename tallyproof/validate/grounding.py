"""Grounding: is each value on the OCR lines it cites? (REQ-24; SPEC §6.2). Pure."""

import re
import unicodedata
from difflib import SequenceMatcher

from tallyproof import config
from tallyproof.models import Evidence, Field, Finding, OcrLine
from tallyproof.validate.findings import LABELS, amount, make, same_amount

# Summary fields checked one by one; total and tax_summary have their own rules below.
_SUMMARY_KINDS = {
    "vendor": "text",
    "date": "date",
    "currency": "currency",
    "subtotal": "number",
    "discount": "number",
    "service_charge": "number",
    "tax": "number",
    "tax_rate": "number",
    "rounding": "number",
    "paid": "number",
    "change": "number",
}
_ITEM_KINDS = {"description": "text", "quantity": "number", "unit_price": "number", "amount": "number"}
_ITEMS_NAMED = 3  # SPEC §6.2: "first 3 named"

_CONFUSABLES = str.maketrans({"O": "0", "S": "5", "I": "1", "L": "1", "|": "1"})
_COMMA_IN_NUMBER = re.compile(r"(?<=\d),(?=\d)")
_DATE_SEPARATOR = re.compile(r"(?<=\d)[/\-.](?=\d)")


def normalise(text: str) -> str:
    """NFKC, upper-case, collapsed whitespace; OCR confusables fixed inside tokens with a digit."""
    tokens = unicodedata.normalize("NFKC", text).upper().split()
    return " ".join(
        _COMMA_IN_NUMBER.sub("", token.translate(_CONFUSABLES)) if any(c.isdigit() for c in token) else token
        for token in tokens
    )


def _bounded(form: str, line: str) -> bool:
    """`form` occurs with no digit immediately before or after it."""
    return bool(form) and re.search(rf"(?<!\d){re.escape(form)}(?!\d)", line) is not None


def _matches(value: str, line: str, kind: str) -> bool:
    if kind == "number":
        return _bounded(re.sub(r"[^\d.]", "", unicodedata.normalize("NFKC", value)), line)
    wanted = normalise(value)
    if kind == "date":
        return _bounded(_DATE_SEPARATOR.sub("", wanted), _DATE_SEPARATOR.sub("", line))
    if kind == "currency":
        return re.search(rf"(?<![^\W\d_]){re.escape(wanted)}", line) is not None
    if wanted in line:
        return True
    width = len(wanted)
    return any(
        SequenceMatcher(None, wanted, line[start : start + width]).ratio() >= config.GROUND_TEXT_MIN_RATIO
        for start in range(max(1, len(line) - width + 1))
    )


def is_grounded(ocr_lines: list[OcrLine] | None, value: Field, kind: str) -> bool:
    """True when the value matches its cited lines, joined with single spaces in citation order (Rev-52).

    Cited ids that do not exist are skipped.
    """
    if value.text is None or not ocr_lines:
        return False
    by_id = {ocr.id: ocr.text for ocr in ocr_lines}
    cited = [by_id[i] for i in value.lines if i in by_id]
    return bool(cited) and _matches(value.text, normalise(" ".join(cited)), kind)


def kind_of(name: str) -> str:
    return _SUMMARY_KINDS.get(name, "number")


def _cited(evidence: Evidence, value: Field) -> str:
    if not value.lines:
        return "was not found: no OCR line was cited"
    known = {ocr.id for ocr in evidence.ocr_lines}
    ids = ", ".join(i if i in known else f"{i} (no such line)" for i in value.lines)
    return f"was not found on the cited OCR line(s) {ids}"


def _not_grounded(evidence: Evidence, name: str) -> Finding:
    value = getattr(evidence.primary, name)
    return make("NOT_GROUNDED", field=name, detail=f"{LABELS[name]} '{value.text}' {_cited(evidence, value)}.")


def _line_items(evidence: Evidence) -> list[Finding]:
    bad = []
    for number, row in enumerate(evidence.primary.line_items, start=1):
        values = [
            f"{name.replace('_', ' ')} '{value.text}'"
            for name, kind in _ITEM_KINDS.items()
            if (value := getattr(row, name)).text is not None and not is_grounded(evidence.ocr_lines, value, kind)
        ]
        if values:
            label = row.description.text or "no description"
            bad.append(f"line {number} ({label}: {', '.join(values)})")
    if not bad:
        return []
    items = "; ".join(bad[:_ITEMS_NAMED])
    if len(bad) > _ITEMS_NAMED:
        items += f"; and {len(bad) - _ITEMS_NAMED} more"
    return [make("LINE_ITEMS_NOT_GROUNDED", field="line_items", items=items)]


def _tax_summary(evidence: Evidence) -> list[Finding]:
    bad = [
        f"'{value.text}'"
        for row in evidence.primary.tax_summary
        for value in (row.rate, row.base, row.tax)
        if value.text is not None and not is_grounded(evidence.ocr_lines, value, "number")
    ]
    if not bad:
        return []
    detail = f"Tax summary value(s) {', '.join(bad)} were not found on their cited OCR lines."
    return [make("NOT_GROUNDED", field="tax_summary", detail=detail)]


def check(evidence: Evidence) -> list[Finding]:
    primary = evidence.primary
    findings: list[Finding] = []
    if not evidence.ocr_available:
        findings.append(make("OCR_UNAVAILABLE"))
    else:
        for name, kind in _SUMMARY_KINDS.items():
            value = getattr(primary, name)
            if value.text is not None and not is_grounded(evidence.ocr_lines, value, kind):
                findings.append(_not_grounded(evidence, name))
        findings += _tax_summary(evidence)
        findings += _line_items(evidence)

    total = primary.total
    if total.text is None or is_grounded(evidence.ocr_lines, total, "number"):
        return findings
    first = amount(total)
    second = amount(evidence.second.total) if evidence.second else None
    if second is None:
        reason = "was not found in the OCR text" if evidence.ocr_available else "could not be checked (no OCR text)"
        findings.append(make("TOTAL_UNSUPPORTED", field="total", total=total.text, reason=reason))
    elif evidence.ocr_available and first is not None and same_amount(first, second):
        findings.append(_not_grounded(evidence, "total"))
    return findings
