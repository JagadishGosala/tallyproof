"""The confidence band (REQ-33–REQ-35; SPEC §7). Pure. First match wins."""

from tallyproof.models import Band, Evidence, Finding, Severity
from tallyproof.validate.agreement import parsed_date
from tallyproof.validate.findings import KEY_FIELDS, amount, same_amount
from tallyproof.validate.grounding import is_grounded, kind_of


def _key_values_confirmed(evidence: Evidence) -> bool:
    """H1–H3, checked from the evidence itself, not from the absence of findings."""
    primary, second = evidence.primary, evidence.second
    if not evidence.ocr_available or primary is None or second is None:
        return False
    if not all(is_grounded(evidence.ocr_lines, getattr(primary, name), kind_of(name)) for name in KEY_FIELDS):
        return False
    day, total, other_total = parsed_date(primary.date), amount(primary.total), amount(second.total)
    if day is None or total is None or other_total is None:
        return False
    return same_amount(total, other_total) and parsed_date(second.date) == day


def assign_band(findings: list[Finding], evidence: Evidence) -> Band:
    severities = {finding.severity for finding in findings}
    if Severity.FAIL in severities:
        return Band.FAILED
    if Severity.HARD in severities:
        return Band.LOW
    if Severity.SOFT not in severities and _key_values_confirmed(evidence):  # H4, then H1–H3
        return Band.HIGH
    return Band.MEDIUM
