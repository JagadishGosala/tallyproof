"""The naive check TallyProof is compared with: do the line amounts add up to the subtotal? (REQ-49). Pure."""

from decimal import Decimal

from tallyproof import config
from tallyproof.models import PrimaryExtraction
from tallyproof.validate.findings import amount


def naive_check_flags(primary: PrimaryExtraction) -> bool:
    """True if the naive check would flag the document. A missing subtotal counts as a flag."""
    subtotal = amount(primary.subtotal)
    if subtotal is None:
        return True
    amounts = (amount(row.amount) for row in primary.line_items)
    lines = sum((value for value in amounts if value is not None), Decimal("0"))
    return abs(lines - subtotal) > config.AMOUNT_TOLERANCE
