"""Primary vs second read (REQ-29; SPEC §6.5) and vendor matching (§5.4). Pure.

Subtotal and tax are never compared.
"""

import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher

from tallyproof import config
from tallyproof.dates import Valid, parse_date
from tallyproof.models import Evidence, Finding
from tallyproof.money import format_amount
from tallyproof.validate.findings import amount, make, same_amount
from tallyproof.validate.grounding import is_grounded
from tallyproof.validate.plausibility import currency_code

_PARENTHESISED_NUMBER = re.compile(r"\([^()]*\d[^()]*\)")


def normalise_vendor(name: str) -> str:
    text = _PARENTHESISED_NUMBER.sub(" ", unicodedata.normalize("NFKC", name).upper())
    text = "".join(c for c in text if c.isalnum() or c.isspace())
    return " ".join(token for token in text.split() if token not in config.VENDOR_STOPWORDS)


def vendor_match(a: str, b: str) -> bool:
    first, second = normalise_vendor(a), normalise_vendor(b)
    if not first or not second:  # Rev-27: nothing left to compare is not a match
        return False
    if first in second or second in first:
        return True
    return SequenceMatcher(None, first, second).ratio() >= config.VENDOR_MATCH_MIN_RATIO


def parsed_date(value) -> date | None:
    """The date of a primary or second-read value, or None if null, invalid or ambiguous."""
    if value.text is None:
        return None
    result = parse_date(value.text)
    return result.value if isinstance(result, Valid) else None


def _as_read(value) -> str:
    return "nothing" if value.text is None else f"'{value.text}'"


def check(evidence: Evidence) -> list[Finding]:
    primary, second = evidence.primary, evidence.second
    if second is None:
        reason = evidence.second_unavailable_reason
        return [make("SECOND_READ_UNAVAILABLE", reason=f" ({reason})" if reason else "")]
    findings: list[Finding] = []

    total, other_total = amount(primary.total), amount(second.total)
    if total is not None and other_total is not None and not same_amount(total, other_total):
        findings.append(
            make("TOTAL_DISAGREES", field="total", primary=format_amount(total), second=format_amount(other_total))
        )
    if other_total is None and is_grounded(evidence.ocr_lines, primary.total, "number"):
        findings.append(
            make("TOTAL_UNCONFIRMED", field="total", primary=primary.total.text, second=_as_read(second.total))
        )

    day, other_day = parsed_date(primary.date), parsed_date(second.date)
    if day is not None:
        if other_day is None:
            findings.append(
                make("DATE_UNCONFIRMED", field="date", primary=day.isoformat(), second=_as_read(second.date))
            )
        elif other_day != day:
            findings.append(
                make("DATE_DISAGREES", field="date", primary=day.isoformat(), second=other_day.isoformat())
            )

    vendor, other_vendor = primary.vendor.text, second.vendor.text
    if vendor is not None and other_vendor is not None and not vendor_match(vendor, other_vendor):
        findings.append(make("VENDOR_DISAGREES", field="vendor", primary=vendor, second=other_vendor))

    code, other_code = currency_code(primary.currency), currency_code(second.currency)
    if code and other_code and code != other_code:
        findings.append(
            make(
                "CURRENCY_DISAGREES",
                field="currency",
                primary=f"'{primary.currency.text}' ({code})",
                second=f"'{second.currency.text}' ({other_code})",
            )
        )
    return findings
