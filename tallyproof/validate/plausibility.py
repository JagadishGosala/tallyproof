"""Tax, currency and date plausibility (REQ-26, REQ-27, REQ-28; SPEC §6.4). Pure."""

from datetime import timedelta
from decimal import Decimal

from tallyproof import config
from tallyproof.dates import Ambiguous, Invalid, Valid, parse_date
from tallyproof.models import Evidence, Finding, PrimaryExtraction
from tallyproof.money import ParseError, format_amount, parse_rate
from tallyproof.validate.arithmetic import terms
from tallyproof.validate.findings import amount, make

_CENT = Decimal("0.01")  # message formatting of a computed expectation


def currency_code(value) -> str | None:
    """The ISO code of a printed marker, or None if null or not recognised (§5.4)."""
    if value.text is None:
        return None
    return config.CURRENCY_MARKERS.get(value.text.strip().upper())


def _rate(value) -> Decimal | None:
    if value.text is None:
        return None
    try:
        return parse_rate(value.text)
    except ParseError:
        return None


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= config.TAX_TOLERANCE


def _tax_summary(primary: PrimaryExtraction) -> list[Finding]:
    problems = []
    row_taxes = []
    for number, row in enumerate(primary.tax_summary, start=1):
        rate, base, tax = _rate(row.rate), amount(row.base), amount(row.tax)
        row_taxes.append(tax)
        if rate is None or base is None or tax is None:
            continue
        if not (_close(tax, base * rate / 100) or _close(tax, base * rate / (100 + rate))):
            problems.append(
                f"row {number}: tax {format_amount(tax)} is not {format_amount(rate)}% of {format_amount(base)}"
            )
    printed = amount(primary.tax)
    if row_taxes and printed is not None and None not in row_taxes:  # Rev-24
        summed = sum(row_taxes, Decimal("0"))
        if not _close(summed, printed):
            problems.append(
                f"the rows add up to {format_amount(summed)} but the tax says {format_amount(printed)}"
            )
    return [make("TAX_SUMMARY_MISMATCH", field="tax_summary", problems="; ".join(problems))] if problems else []


def _implausible(detail: str) -> list[Finding]:
    return [make("TAX_RATE_IMPLAUSIBLE", field="tax", detail=detail)]


def _tax_rate(primary: PrimaryExtraction) -> list[Finding]:
    allowed = config.ALLOWED_TAX_RATES
    printed_rates = [_rate(primary.tax_rate), *(_rate(row.rate) for row in primary.tax_summary)]  # Rev-25
    for rate in printed_rates:
        if rate is not None and rate not in allowed:
            listed = ", ".join(f"{format_amount(r)}%" for r in sorted(allowed))
            return _implausible(f"Printed tax rate {format_amount(rate)}% is not one of {listed}.")

    tax, t = amount(primary.tax), terms(primary)
    if primary.tax_summary or tax is None or t is None:
        return []
    subtotal, total, rate = amount(primary.subtotal), amount(primary.total), _rate(primary.tax_rate)
    if rate is not None:
        if tax == 0:
            return []
        expected = []  # a formula whose input is missing is left out (Rev-25)
        if subtotal is not None:
            expected.append((subtotal - t["discount"] + t["service_charge"]) * rate / 100)
        if total is not None:
            expected.append((total - t["rounding"]) * rate / (100 + rate))
        if not expected or any(_close(tax, value) for value in expected):
            return []
        shown = " or ".join(format_amount(value.quantize(_CENT)) for value in expected)
        return _implausible(
            f"Tax {format_amount(tax)} does not match the printed rate {format_amount(rate)}% (expected {shown})."
        )

    if total is None:
        return []
    before_tax = total - tax - t["rounding"]
    highest = max(allowed)
    if abs(tax) <= abs(before_tax) * highest / 100 + config.TAX_TOLERANCE:
        return []
    return _implausible(
        f"Tax {format_amount(tax)} is more than {format_amount(highest)}% of the {format_amount(before_tax)} before tax."
    )


def _currency(primary: PrimaryExtraction) -> list[Finding]:
    value = primary.currency
    if value.null_reason == "not_printed":
        return [make("CURRENCY_NOT_PRINTED", field="currency")]
    if value.text is not None and currency_code(value) is None:
        return [make("CURRENCY_UNRECOGNISED", field="currency", text=value.text)]
    return []


def _date(evidence: Evidence) -> list[Finding]:
    value = evidence.primary.date
    if value.text is None:
        return []
    match parse_date(value.text):
        case Invalid():
            return [make("DATE_INVALID", field="date", text=value.text)]
        case Ambiguous():
            return [make("DATE_AMBIGUOUS", field="date", text=value.text)]
        case Valid(value=parsed):
            latest = evidence.reference_date + timedelta(days=config.FUTURE_DATE_SLACK_DAYS)
            if parsed > latest:
                return [
                    make(
                        "DATE_IN_FUTURE",
                        field="date",
                        date=parsed.isoformat(),
                        reference=evidence.reference_date.isoformat(),
                    )
                ]
    return []


def check(evidence: Evidence) -> list[Finding]:
    primary = evidence.primary
    return [*_tax_summary(primary), *_tax_rate(primary), *_currency(primary), *_date(evidence)]
