"""Deterministic validation of one document's evidence (REQ-23). No I/O, no clock."""

from tallyproof.models import Evidence, Finding
from tallyproof.validate import agreement, arithmetic, completeness, grounding, plausibility

_CHECKS = (grounding.check, arithmetic.check, plausibility.check, agreement.check, completeness.check)


def validate(evidence: Evidence) -> list[Finding]:
    """All findings for one document; a `fail` finding is reported alone, apart from DUPLICATE (§6.1)."""
    failure = completeness.fail_finding(evidence)
    if failure:
        return [failure, *completeness.duplicate(evidence)]
    return [finding for check in _CHECKS for finding in check(evidence)]
